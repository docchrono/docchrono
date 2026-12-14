from __future__ import annotations

from collections.abc import Iterable
from graphlib import CycleError, TopologicalSorter
from typing import Protocol, TypeVar

from docchrono.domain import (
    CaseData,
    Claim,
    Entity,
    Event,
    Relationship,
    ReviewAction,
    ReviewDecision,
    ReviewItem,
    TemporalExpression,
)
from docchrono.domain.ids import stable_id
from docchrono.errors import ReviewDecisionError
from docchrono.extraction import ExtractionResult
from docchrono.resolution import EntityResolver
from docchrono.resolution.opposing import opposing_items
from docchrono.review.decisions import distinguish_pending, expected_decision_id
from docchrono.review.interpretation import apply_interpretation

_INCLUSION = {ReviewAction.ACCEPT, ReviewAction.REJECT}
_COMBINE = {ReviewAction.GROUP_EVENTS, ReviewAction.MERGE_ENTITIES}
_UNDO = {ReviewAction.RETRACT, ReviewAction.UNMERGE_ENTITY, ReviewAction.UNGROUP_EVENT}
_MANUAL = {ReviewAction.ADD_CLAIM, ReviewAction.CORRECT_CLAIM}


class ReviewEngine:
    """Apply review logs to their original build, preserving independent decisions."""

    def apply(self, data: CaseData, decisions: Iterable[ReviewDecision]) -> CaseData:
        log = _append_unique(data.review_decisions, tuple(decisions))
        result = data
        for index in range(len(data.review_decisions), len(log)):
            decision = log[index]
            if decision.action in _MANUAL and any(
                d.metadata.get("docchrono_sanitized_text") for d in data.documents
            ):
                raise ReviewDecisionError("select new evidence in a full case")
            result = self._append(result, decision)
        return result

    def replay(
        self,
        base: CaseData,
        decisions: Iterable[ReviewDecision] | None = None,
    ) -> CaseData:
        if base.review_base is not None or len(base.review_decisions) != base.historical_decisions:
            raise ReviewDecisionError(
                "replay requires an unreviewed build or historical checkpoint"
            )
        log = _append_unique(base.review_decisions, tuple(decisions or ()))
        new = log[base.historical_decisions :]
        if not new:
            return base
        # Only these targets survive every prefix without a change of identity.
        claims = {c.id for c in base.claims}
        notes = claims | {doc.id for doc in base.documents}
        reserved = {t.previous_decision_id for t in base.transfers if not t.decision_id}
        if all(
            len(d.target_ids) == 1
            and d.id not in reserved
            and (
                (d.action in _INCLUSION and d.target_ids[0] in claims)
                or (d.action == ReviewAction.NOTE and d.target_ids[0] in notes)
            )
            for d in new
        ):
            projected = _project(base, self.effective_decisions(new))
            return projected.model_copy(update={"review_base": base, "review_decisions": log})
        result = base
        for decision in new:
            result = self._append(result, decision)
        return result

    def _append(self, current: CaseData, decision: ReviewDecision) -> CaseData:
        base = current.review_base or current
        if distinguish_pending(current, decision).id != decision.id:
            raise ReviewDecisionError("create a fresh decision for this revision")
        log = (*current.review_decisions, decision)
        active = self.effective_decisions(log[base.historical_decisions :])
        _validate_subject(current, decision, active)
        result = _project(base, active)
        if decision.id in result.stale_decisions:
            raise ReviewDecisionError("the target is no longer available for review")
        return result.model_copy(update={"review_base": base, "review_decisions": log})

    def effective_decisions(
        self, decisions: Iterable[ReviewDecision]
    ) -> tuple[ReviewDecision, ...]:
        log = _append_unique((), tuple(decisions))
        active: dict[str, ReviewDecision] = {}
        replaced: dict[str, ReviewDecision] = {}
        by_subject: dict[tuple[str, ...], str] = {}
        for decision in log:
            _validate_shape(decision)
            prior = active.get(decision.supersedes or "")
            key = _subject(decision)
            if decision.action in _UNDO:
                if prior is None:
                    raise ReviewDecisionError("undo requires an active decision")
                _validate_undo(decision, prior)
                del active[prior.id]
                by_subject.pop(_subject(prior), None)
                if prior.id in replaced:
                    restored = replaced[prior.id]
                    active[restored.id] = restored
                    by_subject[_subject(restored)] = restored.id
                continue
            if decision.supersedes:
                if prior is None or _subject(prior) != key:
                    raise ReviewDecisionError("cannot supersede an unrelated or inactive decision")
                replaced[decision.id] = prior
                del active[prior.id]
            elif key in by_subject:
                raise ReviewDecisionError("conflicting decision; set supersedes explicitly")
            by_subject[key] = decision.id
            active[decision.id] = decision
        return tuple(d for d in log if d.id in active)


def _subject(decision: ReviewDecision) -> tuple[str, ...]:
    if decision.action in _INCLUSION:
        return ("inclusion", *decision.target_ids)
    if decision.action in {ReviewAction.ADD_CLAIM, ReviewAction.NOTE}:
        return (decision.id,)
    return (decision.action.value, *decision.target_ids)


def _validate_shape(decision: ReviewDecision) -> None:
    if decision.id != expected_decision_id(decision):
        raise ReviewDecisionError("review decision id does not match its content")
    targets = decision.target_ids
    if not targets or len(targets) != len(set(targets)) or any(not t for t in targets):
        raise ReviewDecisionError("review targets must be nonempty and unique")
    if decision.action in _COMBINE:
        if len(targets) < 2:
            raise ReviewDecisionError("group or merge requires at least two subjects")
    elif len(targets) != 1:
        raise ReviewDecisionError("expected a single review subject")
    if decision.action in {ReviewAction.NOTE, ReviewAction.SET_CANONICAL_NAME}:
        key = "text" if decision.action == ReviewAction.NOTE else "canonical_name"
        value = decision.payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ReviewDecisionError(f"{key} must not be blank")
    if decision.action == ReviewAction.ASSESS_CONFLICT and decision.payload.get(
        "assessment"
    ) not in ("compatible", "potentially_conflicting", "unresolved", "different_events"):
        raise ReviewDecisionError("unknown assessment")


def _validate_undo(decision: ReviewDecision, prior: ReviewDecision) -> None:
    target = decision.target_ids[0]
    if decision.action == ReviewAction.RETRACT:
        valid = target == prior.id
    elif decision.action == ReviewAction.UNMERGE_ENTITY:
        valid = prior.action == ReviewAction.MERGE_ENTITIES and target == merged_entity_id(
            prior.target_ids
        )
    else:
        valid = prior.action == ReviewAction.GROUP_EVENTS and target == grouped_event_id(
            prior.target_ids
        )
    if not valid:
        raise ReviewDecisionError("undo must identify the decision and its resulting record")


def _validate_subject(
    data: CaseData, decision: ReviewDecision, active: tuple[ReviewDecision, ...]
) -> None:
    target = decision.target_ids[0]
    action = decision.action
    if action in _INCLUSION:
        if any(item.id == target for item in data.review_items):
            raise ReviewDecisionError("use a claim or mention ID for inclusion decisions")
        if any(
            d.action == ReviewAction.CORRECT_CLAIM and d.target_ids[0] == target for d in active
        ):
            raise ReviewDecisionError("review the current replacement or withdraw its correction")
    elif action == ReviewAction.KEEP_SEPARATE:
        item = _find_item(data, target, "entity_merge_candidate")
        if any(set(item.target_ids) <= set(e.mention_ids) for e in data.entities):
            raise ReviewDecisionError("undo the merge before keeping these mentions separate")
    elif action == ReviewAction.CORRECT_CLAIM:
        if not any(c.id == target for c in data.claims):
            raise ReviewDecisionError("unknown claim to correct")
    elif action == ReviewAction.NOTE:
        if target not in _all_record_ids(data):
            raise ReviewDecisionError("unknown note target")
    elif action == ReviewAction.LINK_SOURCES:
        _validate_source_link(data, decision)
    elif action == ReviewAction.ACKNOWLEDGE:
        if not any(
            t.previous_decision_id == target and t.decision_id is None for t in data.transfers
        ):
            raise ReviewDecisionError("unknown revalidation task")
    elif action == ReviewAction.ASSESS_CONFLICT:
        _find_item(data, target, "opposing_claims")


def _validate_source_link(data: CaseData, decision: ReviewDecision) -> None:
    earlier = decision.payload.get("earlier")
    newer = decision.target_ids[0]
    ids = {d.id for d in data.documents}
    if newer not in ids or not isinstance(earlier, str) or earlier not in ids or newer == earlier:
        raise ReviewDecisionError("select two distinct case documents")
    if decision.payload.get("relation") not in (
        "revision_of",
        "quoted_from",
        "forwarded_from",
        "independent",
    ):
        raise ReviewDecisionError("unknown source relationship")


def _find_item(data: CaseData, target: str, kind: str) -> ReviewItem:
    for item in data.review_items:
        if item.id == target and item.kind == kind:
            return item
    raise ReviewDecisionError(f"unknown {kind} item")


def _project(base: CaseData, decisions: tuple[ReviewDecision, ...]) -> CaseData:
    data = base
    stale: set[str] = set()
    included: dict[str, bool] = {}
    corrected: set[str] = set()
    subjects = {c.id for c in data.claims} | {m.id for m in data.mentions}
    links: TopologicalSorter[str] = TopologicalSorter()
    for d in decisions:
        if d.action in _MANUAL:
            if d.action == ReviewAction.CORRECT_CLAIM:
                if not any(c.id == d.target_ids[0] for c in data.claims):
                    stale.add(d.id)
                    continue
                corrected.add(d.target_ids[0])
            data = apply_interpretation(data, d)
            subjects.update(c.id for c in data.claims)
        elif d.action in _INCLUSION:
            target = d.target_ids[0]
            if target not in subjects:
                stale.add(d.id)
                continue
            included[target] = d.action == ReviewAction.ACCEPT
        elif d.action == ReviewAction.LINK_SOURCES and d.payload["relation"] != "independent":
            links.add(d.target_ids[0], str(d.payload["earlier"]))
    try:
        links.prepare()
    except CycleError as error:
        raise ReviewDecisionError("source relationship cycle") from error

    mentions = tuple(
        m.model_copy(update={"accepted": included[m.id]}) if m.id in included else m
        for m in data.mentions
    )
    claims = tuple(
        c.model_copy(update={"accepted": included[c.id]})
        if c.id in included and c.id not in corrected
        else c
        for c in data.claims
    )
    if mentions != data.mentions:
        if base.historical_decisions:
            raise ReviewDecisionError("rebuild a historical checkpoint before changing mentions")
        resolution = EntityResolver().resolve(
            ExtractionResult(evidence_spans=data.evidence_spans, mentions=mentions, claims=claims),
            config=data.config,
        )
        data = data.model_copy(
            update={
                "mentions": mentions,
                "claims": resolution.claims,
                "entities": resolution.entities,
                "events": resolution.events,
                "relationships": resolution.relationships,
                "review_items": _unique_records((*data.review_items, *resolution.review_items)),
            }
        )
    elif included or data.claims != base.claims:
        events, relationships = EntityResolver.derive_views(claims)
        data = data.model_copy(
            update={"claims": claims, "events": events, "relationships": relationships}
        )

    separate = {d.target_ids[0] for d in decisions if d.action == ReviewAction.KEEP_SEPARATE}
    constraints = [set(item.target_ids) for item in data.review_items if item.id in separate]
    for d in decisions:
        if d.action in {ReviewAction.MERGE_ENTITIES, ReviewAction.SET_CANONICAL_NAME}:
            if not set(d.target_ids) <= {e.id for e in data.entities}:
                stale.add(d.id)
                continue
            if d.action == ReviewAction.MERGE_ENTITIES:
                members = {m for e in data.entities if e.id in d.target_ids for m in e.mention_ids}
                if any(pair <= members for pair in constraints):
                    raise ReviewDecisionError("merge would join mentions marked keep separate")
                data = _merge_entities(data, d)
            else:
                data = _set_canonical_name(data, d)
    for d in decisions:
        if d.action == ReviewAction.GROUP_EVENTS:
            if not set(d.target_ids) <= {event.id for event in data.events}:
                stale.add(d.id)
                continue
            data = _group_events(data, d)
    opposing = opposing_items(
        data.claims,
        data.mentions,
        limit=data.config.max_resolution_candidates,
        separate={frozenset(pair) for pair in constraints},
    )
    retained = tuple(i for i in data.review_items if i.kind != "opposing_claims")
    current_ids = {item.id for item in opposing}
    stale.update(
        d.id
        for d in decisions
        if d.action == ReviewAction.ASSESS_CONFLICT and d.target_ids[0] not in current_ids
    )
    data = data.model_copy(update={"review_items": _unique_records((*retained, *opposing))})
    records = _all_record_ids(data)
    stale.update(
        d.id for d in decisions if d.action == ReviewAction.NOTE and d.target_ids[0] not in records
    )
    return data.model_copy(update={"stale_decisions": tuple(sorted(stale))})


def merged_entity_id(target_ids: Iterable[str]) -> str:
    return stable_id("entity", "review-merge", tuple(sorted(set(target_ids))))


def grouped_event_id(target_ids: Iterable[str]) -> str:
    return stable_id("event", "review-group", tuple(sorted(set(target_ids))))


def _append_unique(
    existing: tuple[ReviewDecision, ...],
    additions: tuple[ReviewDecision, ...],
) -> tuple[ReviewDecision, ...]:
    result = list(existing)
    by_id = {decision.id: decision for decision in existing}
    for decision in additions:
        previous = by_id.get(decision.id)
        if previous is not None:
            if previous != decision:
                raise ReviewDecisionError(
                    f"duplicate decision id has different content: {decision.id}"
                )
            continue
        result.append(decision)
        by_id[decision.id] = decision
    return tuple(result)


def _merge_entities(data: CaseData, decision: ReviewDecision) -> CaseData:
    target_ids = set(decision.target_ids)
    entities = tuple(entity for entity in data.entities if entity.id in target_ids)
    if {entity.id for entity in entities} != target_ids:
        missing = sorted(target_ids - {entity.id for entity in entities})
        raise ReviewDecisionError(f"cannot merge unknown entity ids: {', '.join(missing)}")
    types = {entity.type for entity in entities}
    if len(types) != 1:
        raise ReviewDecisionError("entities with different types cannot be merged")

    canonical_payload = decision.payload.get("canonical_name")
    if canonical_payload is not None and (
        not isinstance(canonical_payload, str) or not canonical_payload.strip()
    ):
        raise ReviewDecisionError("canonical_name must be a non-blank string or null")
    canonical_name = (
        canonical_payload
        if isinstance(canonical_payload, str)
        else min(
            entities,
            key=lambda entity: (
                -len(entity.canonical_name),
                entity.canonical_name.casefold(),
                entity.canonical_name,
                entity.id,
            ),
        ).canonical_name
    )
    aliases = {
        alias
        for entity in entities
        for alias in (entity.canonical_name, *entity.aliases)
        if alias != canonical_name
    }
    merged_id = merged_entity_id(target_ids)
    if any(entity.id == merged_id and entity.id not in target_ids for entity in data.entities):
        raise ReviewDecisionError(f"merged entity id already exists: {merged_id}")
    merged = Entity(
        id=merged_id,
        type=entities[0].type,
        canonical_name=canonical_name,
        aliases=tuple(sorted(aliases, key=lambda value: (value.casefold(), value))),
        mention_ids=tuple(sorted({item for entity in entities for item in entity.mention_ids})),
        score=max(entity.score for entity in entities),
    )
    updated_entities = (
        *sorted(
            (entity for entity in data.entities if entity.id not in target_ids),
            key=lambda entity: entity.id,
        ),
        merged,
    )
    updated_entities = tuple(sorted(updated_entities, key=lambda entity: entity.id))

    claims = tuple(_remap_claim_entities(claim, target_ids, merged_id) for claim in data.claims)
    events = tuple(_remap_event_entities(event, target_ids, merged_id) for event in data.events)
    relationships = _coalesce_relationships(
        _remap_relationship_nodes(relationship, target_ids, merged_id)
        for relationship in data.relationships
    )
    return data.model_copy(
        update={
            "entities": updated_entities,
            "claims": claims,
            "events": events,
            "relationships": relationships,
        }
    )


def _set_canonical_name(data: CaseData, decision: ReviewDecision) -> CaseData:
    target_id = decision.target_ids[0]
    canonical_name = decision.payload["canonical_name"]
    assert isinstance(canonical_name, str)
    found = False
    entities: list[Entity] = []
    for entity in data.entities:
        if entity.id != target_id:
            entities.append(entity)
            continue
        found = True
        aliases = set(entity.aliases)
        if entity.canonical_name != canonical_name:
            aliases.add(entity.canonical_name)
            aliases.discard(canonical_name)
        entities.append(
            entity.model_copy(
                update={
                    "canonical_name": canonical_name,
                    "aliases": tuple(sorted(aliases, key=lambda value: (value.casefold(), value))),
                }
            )
        )
    if not found:
        raise ReviewDecisionError(f"unknown entity id for canonical name: {target_id}")
    return data.model_copy(update={"entities": tuple(entities)})


def _group_events(data: CaseData, decision: ReviewDecision) -> CaseData:
    target_ids = set(decision.target_ids)
    events = tuple(event for event in data.events if event.id in target_ids)
    if {event.id for event in events} != target_ids:
        missing = sorted(target_ids - {event.id for event in events})
        raise ReviewDecisionError(f"cannot group unknown event ids: {', '.join(missing)}")
    event_types = {event.type for event in events}
    if len(event_types) != 1:
        raise ReviewDecisionError("events with different types cannot be grouped")

    group_id = grouped_event_id(target_ids)
    grouped = Event(
        id=group_id,
        type=events[0].type,
        title=" / ".join(sorted({event.title for event in events})),
        claim_ids=tuple(sorted({claim_id for event in events for claim_id in event.claim_ids})),
        participant_entity_ids=tuple(
            sorted({entity_id for event in events for entity_id in event.participant_entity_ids})
        ),
        temporal=_unique_temporals(events),
        score=max(event.score for event in events),
        provisional=False,
    )
    remaining = (event for event in data.events if event.id not in target_ids)
    updated_events = tuple(sorted((*remaining, grouped), key=lambda event: event.id))
    relationships = _coalesce_relationships(
        _remap_relationship_nodes(relationship, target_ids, group_id)
        for relationship in data.relationships
    )
    return data.model_copy(update={"events": updated_events, "relationships": relationships})


def _remap_claim_entities(claim: Claim, old_ids: set[str], new_id: str) -> Claim:
    participants = tuple(
        participant.model_copy(update={"entity_id": new_id})
        if participant.entity_id in old_ids
        else participant
        for participant in claim.participants
    )
    return claim.model_copy(update={"participants": participants})


def _remap_event_entities(event: Event, old_ids: set[str], new_id: str) -> Event:
    participants = {
        new_id if entity_id in old_ids else entity_id for entity_id in event.participant_entity_ids
    }
    return event.model_copy(update={"participant_entity_ids": tuple(sorted(participants))})


def _remap_relationship_nodes(
    relationship: Relationship,
    old_ids: set[str],
    new_id: str,
) -> Relationship:
    source_id = new_id if relationship.source_id in old_ids else relationship.source_id
    target_id = new_id if relationship.target_id in old_ids else relationship.target_id
    return relationship.model_copy(
        update={
            "id": stable_id("relationship", source_id, target_id, relationship.type),
            "source_id": source_id,
            "target_id": target_id,
        }
    )


def _coalesce_relationships(
    relationships: Iterable[Relationship],
) -> tuple[Relationship, ...]:
    grouped: dict[tuple[str, str, str], list[Relationship]] = {}
    for relationship in relationships:
        key = (relationship.source_id, relationship.target_id, relationship.type)
        grouped.setdefault(key, []).append(relationship)
    result: list[Relationship] = []
    for (source_id, target_id, relationship_type), values in sorted(grouped.items()):
        result.append(
            Relationship(
                id=stable_id("relationship", source_id, target_id, relationship_type),
                source_id=source_id,
                target_id=target_id,
                type=relationship_type,
                supporting_claim_ids=tuple(
                    sorted({claim for value in values for claim in value.supporting_claim_ids})
                ),
                opposing_claim_ids=tuple(
                    sorted({claim for value in values for claim in value.opposing_claim_ids})
                ),
                score=max(value.score for value in values),
            )
        )
    return tuple(result)


class _HasId(Protocol):
    id: str


_RecordT = TypeVar("_RecordT", bound=_HasId)


def _unique_records(items: Iterable[_RecordT]) -> tuple[_RecordT, ...]:
    by_id = {item.id: item for item in items}
    return tuple(by_id[item_id] for item_id in sorted(by_id))


def _unique_temporals(events: tuple[Event, ...]) -> tuple[TemporalExpression, ...]:
    by_content: dict[str, TemporalExpression] = {}
    for event in events:
        for temporal in event.temporal:
            key = stable_id("temporal", temporal)
            by_content[key] = temporal
    return tuple(by_content[key] for key in sorted(by_content))


def _all_record_ids(data: CaseData) -> set[str]:
    collections = (
        data.source_references,
        data.documents,
        data.evidence_spans,
        data.mentions,
        data.claims,
        data.entities,
        data.events,
        data.relationships,
        data.review_items,
    )
    return {item.id for collection in collections for item in collection}
