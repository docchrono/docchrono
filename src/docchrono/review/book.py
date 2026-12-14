from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Generic, TypeVar, cast, overload

from docchrono.domain import CaseData, EvidenceSpan, ReviewAction, ReviewDecision, ReviewItem
from docchrono.domain.ids import stable_id
from docchrono.errors import ReviewDecisionError
from docchrono.extraction import ExtractionEngine
from docchrono.review.decisions import create_decision, distinguish_pending
from docchrono.review.engine import ReviewEngine, merged_entity_id
from docchrono.review.interpretation import (
    ClaimDraft,
    Interpretation,
    Outcome,
    drafts,
    replacement_id,
)

SnapshotT = TypeVar("SnapshotT")


class ReviewBook(Generic[SnapshotT]):
    """The small interface for inspecting and applying auditable review decisions."""

    __slots__ = ("_case_factory", "_data", "_engine")

    @overload
    def __init__(
        self: ReviewBook[CaseData],
        data: CaseData,
        *,
        engine: ReviewEngine | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        data: CaseData,
        *,
        engine: ReviewEngine | None = None,
        case_factory: Callable[[CaseData], SnapshotT],
    ) -> None: ...

    def __init__(
        self,
        data: CaseData,
        *,
        engine: ReviewEngine | None = None,
        case_factory: Callable[[CaseData], SnapshotT] | None = None,
    ) -> None:
        self._data = data
        self._engine = engine or ReviewEngine()
        self._case_factory = case_factory or cast("Callable[[CaseData], SnapshotT]", _identity)

    @property
    def decisions(self) -> tuple[ReviewDecision, ...]:
        return self._data.review_decisions

    @property
    def effective(self) -> tuple[ReviewDecision, ...]:
        active = self._engine.effective_decisions(self.decisions[self._data.historical_decisions :])
        return tuple(d for d in active if d.id not in self._data.stale_decisions)

    @property
    def items(self) -> tuple[ReviewItem, ...]:
        extra = [
            ReviewItem(
                id=stable_id("review", "revalidate", t.previous_decision_id),
                kind="revalidation",
                target_ids=(t.previous_decision_id,),
                reason=t.reason,
            )
            for t in self._data.transfers
            if t.decision_id is None
        ]
        extra.extend(
            ReviewItem(
                id=stable_id("review", "stale", identifier),
                kind="stale_decision",
                target_ids=(identifier,),
                reason="The subject changed. Check and withdraw the dependent decision.",
            )
            for identifier in self._data.stale_decisions
        )
        return tuple(sorted((*self._data.review_items, *extra), key=lambda item: item.id))

    @property
    def outcomes(self) -> tuple[Outcome, ...]:
        active = self.effective
        historical = self.decisions[: self._data.historical_decisions]
        direct = {
            target: d
            for d in (*historical, *active)
            if d.action
            in {
                ReviewAction.ACCEPT,
                ReviewAction.REJECT,
                ReviewAction.KEEP_SEPARATE,
                ReviewAction.CORRECT_CLAIM,
                ReviewAction.ASSESS_CONFLICT,
                ReviewAction.ACKNOWLEDGE,
            }
            for target in d.target_ids
        }
        merged: dict[str, ReviewDecision] = {}
        for decision in (*historical, *active):
            if decision.action == ReviewAction.MERGE_ENTITIES:
                merged[merged_entity_id(decision.target_ids)] = decision
        entity_by_mention = {m: e.id for e in self._data.entities for m in e.mention_ids}
        outcomes: list[Outcome] = []
        for item in self.items:
            resolved = direct.get(item.id)
            if item.kind == "entity_merge_candidate":
                members = {entity_by_mention.get(m) for m in item.target_ids}
                if None in members:
                    outcomes.append(
                        Outcome(
                            item_id=item.id,
                            state="invalidated",
                            decision_id=next(
                                (direct[t].id for t in item.target_ids if t in direct), None
                            ),
                        )
                    )
                    continue
                if len(members) == 1:
                    resolved = merged.get(next(iter(members)) or "")
            elif item.kind == "stale_decision":
                outcomes.append(
                    Outcome(
                        item_id=item.id, state="needs_revalidation", decision_id=item.target_ids[0]
                    )
                )
                continue
            elif item.kind != "opposing_claims" and not resolved and len(item.target_ids) == 1:
                resolved = direct.get(item.target_ids[0])
            if resolved:
                if resolved.action == ReviewAction.CORRECT_CLAIM:
                    state = "superseded"
                elif (
                    resolved.action == ReviewAction.ASSESS_CONFLICT
                    and resolved.payload.get("assessment") == "unresolved"
                ):
                    state = "unresolved"
                else:
                    state = "resolved"
                outcomes.append(Outcome(item_id=item.id, state=state, decision_id=resolved.id))
            else:
                outcomes.append(
                    Outcome(
                        item_id=item.id,
                        state="needs_revalidation" if item.kind == "revalidation" else "unresolved",
                    )
                )
        return tuple(outcomes)

    def outcome(self, item_id: str) -> Outcome:
        for outcome in self.outcomes:
            if outcome.item_id == item_id:
                return outcome
        raise ReviewDecisionError("unknown review item")

    @property
    def pending(self) -> tuple[ReviewItem, ...]:
        return tuple(
            item
            for item, outcome in zip(self.items, self.outcomes, strict=True)
            if outcome.state in {"unresolved", "needs_revalidation"}
        )

    @property
    def interpretations(self) -> dict[str, Interpretation]:
        result = {
            item.id: Interpretation(
                state="automatic" if item.accepted else "candidate",
                basis="legacy checkpoint"
                if self._data.migrated_from
                else f"score threshold {self._data.config.auto_accept_threshold:g}",
            )
            for item in (*self._data.claims, *self._data.mentions)
        }
        targets = {i.id: i.target_ids for i in self._data.review_items}
        for decision in (*self.decisions[: self._data.historical_decisions], *self.effective):
            target = decision.target_ids[0]
            if decision.action in {ReviewAction.ACCEPT, ReviewAction.REJECT}:
                for key in targets.get(target, (target,)):
                    result[key] = Interpretation(
                        state="reviewed" if decision.action == ReviewAction.ACCEPT else "rejected",
                        decision_id=decision.id,
                        basis=decision.action.value,
                        reason=decision.reason,
                    )
            if decision.action in {ReviewAction.ADD_CLAIM, ReviewAction.CORRECT_CLAIM}:
                if decision.action == ReviewAction.CORRECT_CLAIM:
                    result[target] = Interpretation(
                        state="superseded",
                        decision_id=decision.id,
                        basis=decision.action.value,
                        reason=decision.reason,
                    )
                for index in range(len(drafts(decision))):
                    result[replacement_id(decision, index)] = Interpretation(
                        state="reviewed",
                        decision_id=decision.id,
                        basis=decision.action.value,
                        reason=decision.reason,
                    )
        return result

    def status(self, record_id: str) -> Interpretation:
        try:
            return self.interpretations[record_id]
        except KeyError as exc:
            raise ReviewDecisionError("select a claim or mention") from exc

    def _record_id(self, target_id: str) -> str:
        item = next((i for i in self._data.review_items if i.id == target_id), None)
        if item and len(item.target_ids) == 1 and item.kind.startswith(("claim", "mention")):
            return item.target_ids[0]
        return target_id

    def _decision(
        self,
        action: ReviewAction,
        targets: Iterable[str],
        *,
        payload: Mapping[str, object] | None = None,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        decision = create_decision(
            action, targets, payload=payload, reason=reason, supersedes=supersedes
        )
        decision = distinguish_pending(self._data, decision)
        for previous in self.decisions[self._data.historical_decisions :]:
            if previous.supersedes == decision.id and previous.action in {
                ReviewAction.RETRACT,
                ReviewAction.UNMERGE_ENTITY,
                ReviewAction.UNGROUP_EVENT,
            }:
                decision = create_decision(
                    action,
                    decision.target_ids,
                    reason=reason,
                    supersedes=supersedes,
                    payload={**decision.payload, "after_undo": previous.id},
                )
        return distinguish_pending(self._data, decision)

    def keep_separate(self, item_id: str, *, reason: str | None = None) -> ReviewDecision:
        return self._decision(ReviewAction.KEEP_SEPARATE, (item_id,), reason=reason)

    def undo(self, decision_id: str, *, reason: str | None = None) -> ReviewDecision:
        return self._decision(
            ReviewAction.RETRACT, (decision_id,), supersedes=decision_id, reason=reason
        )

    def select(self, document_id: str, start: int, end: int) -> EvidenceSpan:
        document = next((d for d in self._data.documents if d.id == document_id), None)
        if document is None or not 0 <= start < end <= len(document.raw_text):
            raise ReviewDecisionError("select a nonempty range within a full document")
        return ExtractionEngine.raw_evidence(document, start, end)

    def add_claim(self, draft: ClaimDraft, *, reason: str | None = None) -> ReviewDecision:
        return self._decision(
            ReviewAction.ADD_CLAIM,
            (draft.span.document_id,),
            payload={"drafts": [draft.model_dump(mode="json")]},
            reason=reason,
        )

    def correct_claim(
        self,
        claim_id: str,
        replacement: ClaimDraft | Iterable[ClaimDraft],
        *,
        reason: str | None = None,
    ) -> ReviewDecision:
        items = (replacement,) if isinstance(replacement, ClaimDraft) else tuple(replacement)
        return self._decision(
            ReviewAction.CORRECT_CLAIM,
            (claim_id,),
            payload={"drafts": [d.model_dump(mode="json") for d in items]},
            reason=reason,
        )

    def note(self, target_id: str, text: str) -> ReviewDecision:
        return self._decision(ReviewAction.NOTE, (target_id,), payload={"text": text})

    def assess(
        self,
        item_id: str,
        assessment: str,
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.ASSESS_CONFLICT,
            (item_id,),
            payload={"assessment": assessment},
            reason=reason,
            supersedes=supersedes,
        )

    def link_sources(
        self,
        document_id: str,
        earlier_id: str,
        relation: str,
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.LINK_SOURCES,
            (document_id,),
            payload={"earlier": earlier_id, "relation": relation},
            reason=reason,
            supersedes=supersedes,
        )

    def acknowledge(self, previous_decision_id: str, *, reason: str) -> ReviewDecision:
        if not reason.strip():
            raise ReviewDecisionError("explain the outcome of revalidation")
        return self._decision(ReviewAction.ACKNOWLEDGE, (previous_decision_id,), reason=reason)

    def accept(
        self,
        target_id: str,
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.ACCEPT,
            (self._record_id(target_id),),
            reason=reason,
            supersedes=supersedes,
        )

    def reject(
        self,
        target_id: str,
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.REJECT,
            (self._record_id(target_id),),
            reason=reason,
            supersedes=supersedes,
        )

    def merge_entities(
        self,
        entity_ids: Iterable[str],
        *,
        canonical_name: str | None = None,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        targets = tuple(sorted(set(entity_ids)))
        if len(targets) < 2:
            raise ReviewDecisionError("merging entities requires at least two entity ids")
        return self._decision(
            ReviewAction.MERGE_ENTITIES,
            targets,
            payload={"canonical_name": canonical_name},
            reason=reason,
            supersedes=supersedes,
        )

    def unmerge_entity(
        self,
        entity_id: str,
        *,
        supersedes: str,
        reason: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.UNMERGE_ENTITY,
            (entity_id,),
            reason=reason,
            supersedes=supersedes,
        )

    def set_canonical_name(
        self,
        entity_id: str,
        canonical_name: str,
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        if not canonical_name.strip():
            raise ReviewDecisionError("canonical name must not be blank")
        return self._decision(
            ReviewAction.SET_CANONICAL_NAME,
            (entity_id,),
            payload={"canonical_name": canonical_name},
            reason=reason,
            supersedes=supersedes,
        )

    def group_events(
        self,
        event_ids: Iterable[str],
        *,
        reason: str | None = None,
        supersedes: str | None = None,
    ) -> ReviewDecision:
        targets = tuple(sorted(set(event_ids)))
        if len(targets) < 2:
            raise ReviewDecisionError("grouping events requires at least two event ids")
        return self._decision(
            ReviewAction.GROUP_EVENTS,
            targets,
            reason=reason,
            supersedes=supersedes,
        )

    def ungroup_event(
        self,
        event_id: str,
        *,
        supersedes: str,
        reason: str | None = None,
    ) -> ReviewDecision:
        return self._decision(
            ReviewAction.UNGROUP_EVENT,
            (event_id,),
            reason=reason,
            supersedes=supersedes,
        )

    def apply(self, decisions: Iterable[ReviewDecision] | ReviewDecision) -> SnapshotT:
        items = (decisions,) if isinstance(decisions, ReviewDecision) else tuple(decisions)
        return self._case_factory(self._engine.apply(self._data, items))


def _identity(data: CaseData) -> CaseData:
    return data
