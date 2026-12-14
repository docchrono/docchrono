from __future__ import annotations

from datetime import date, datetime
from typing import Literal, cast

from pydantic import ValidationError

from docchrono.domain import (
    CaseData,
    Claim,
    ClaimKind,
    ClaimParticipant,
    EvidenceSpan,
    Modality,
    Polarity,
    ReviewAction,
    ReviewDecision,
    TemporalExpression,
    TemporalPrecision,
)
from docchrono.domain.ids import stable_id
from docchrono.domain.models import FrozenModel
from docchrono.errors import ReviewDecisionError
from docchrono.extraction import ExtractionEngine
from docchrono.extraction.temporal import TemporalNormalizer


class ClaimDraft(FrozenModel):
    span: EvidenceSpan
    predicate: str
    participants: tuple[ClaimParticipant, ...]
    kind: ClaimKind = ClaimKind.EVENT
    polarity: Polarity = Polarity.AFFIRMED
    modality: Modality = Modality.ASSERTED
    temporal: tuple[TemporalExpression, ...] = ()


class Interpretation(FrozenModel):
    state: Literal["candidate", "automatic", "reviewed", "rejected", "superseded"]
    basis: str
    decision_id: str | None = None
    reason: str | None = None


class Outcome(FrozenModel):
    item_id: str
    state: Literal["unresolved", "resolved", "superseded", "invalidated", "needs_revalidation"]
    decision_id: str | None = None


def replacement_id(decision: ReviewDecision, index: int) -> str:
    return stable_id("claim", "review", decision.id, index)


def drafts(decision: ReviewDecision) -> tuple[ClaimDraft, ...]:
    values = decision.payload.get("drafts")
    if not isinstance(values, (list, tuple)) or not values:
        raise ReviewDecisionError("a manual interpretation requires evidence")
    try:
        return tuple(ClaimDraft.model_validate(v) for v in cast("tuple[object, ...]", values))
    except ValidationError as exc:
        raise ReviewDecisionError("invalid interpretation fields") from exc


def _validate_time(time: TemporalExpression, span: EvidenceSpan) -> None:
    if not time.original_text.strip() or time.original_text not in span.quote:
        raise ReviewDecisionError("the temporal phrase must appear in the cited evidence")
    if not time.resolved:
        if time.start or time.end or time.precision != TemporalPrecision.UNRESOLVED:
            raise ReviewDecisionError("unresolved time cannot specify a date")
        return
    if not time.start or time.precision == TemporalPrecision.UNRESOLVED:
        raise ReviewDecisionError("a resolved time requires a start and precision")
    try:
        if time.precision == TemporalPrecision.INSTANT:
            clock = datetime.fromisoformat(time.start)
            if clock.tzinfo is None or time.end not in (None, time.start):
                raise ValueError
            return
        first, last = date.fromisoformat(time.start), date.fromisoformat(time.end or time.start)
        if first.isoformat() != time.start or last.isoformat() != (time.end or time.start):
            raise ValueError
        if time.precision == TemporalPrecision.RANGE:
            if not time.end or first > last:
                raise ValueError
        elif (time.start, time.end or time.start) != TemporalNormalizer.calendar_bounds(
            first, time.precision
        ):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ReviewDecisionError("invalid temporal interval") from exc


def apply_interpretation(data: CaseData, decision: ReviewDecision) -> CaseData:
    items = drafts(decision)
    target = decision.target_ids[0]
    claims = {claim.id: claim for claim in data.claims}
    if decision.action == ReviewAction.CORRECT_CLAIM:
        if target not in claims:
            raise ReviewDecisionError("unknown correction target")
        claims[target] = claims[target].model_copy(update={"accepted": False})
    elif len(items) != 1 or items[0].span.document_id != target:
        raise ReviewDecisionError("a new claim must cite its target document")
    documents = {d.id: d for d in data.documents}
    evidence = {e.id: e for e in data.evidence_spans}
    mentions = {m.id for m in data.mentions}
    entities = {mid: e.id for e in data.entities for mid in e.mention_ids}
    for index, draft in enumerate(items):
        span = draft.span
        document = documents.get(span.document_id)
        if document is None or not span.quote.strip() or not draft.predicate.strip():
            raise ReviewDecisionError("choose source text and a nonempty predicate")
        if document.metadata.get("docchrono_sanitized_text") is True:
            if (
                span.id
                != stable_id("evidence", document.id, span.raw_start, span.raw_end, span.quote)
                or len(span.quote) != span.raw_end - span.raw_start
            ):
                raise ReviewDecisionError("invalid retained selection")
        elif span.raw_end > len(document.raw_text) or span != ExtractionEngine.raw_evidence(
            document, span.raw_start, span.raw_end
        ):
            raise ReviewDecisionError("selection does not match the source text and offsets")
        evidence.setdefault(span.id, span)
        if not draft.participants:
            raise ReviewDecisionError("add at least one participant or description")
        participants: list[ClaimParticipant] = []
        for p in draft.participants:
            if (
                not p.role.strip()
                or p.entity_id is not None
                or (p.mention_id is None) == (p.literal is None)
                or (p.mention_id is not None and p.mention_id not in mentions)
                or (p.literal is not None and not p.literal.strip())
            ):
                raise ReviewDecisionError("use one known mention or nonempty literal per role")
            participants.append(
                p.model_copy(update={"entity_id": entities.get(p.mention_id or "")})
            )
        times: list[TemporalExpression] = []
        for time in draft.temporal:
            cited = evidence.get(time.evidence_span_id or span.id)
            if cited is None or cited.document_id != document.id:
                raise ReviewDecisionError("the time must cite evidence in the same document")
            if not time.matches_anchor(document):
                raise ReviewDecisionError("the temporal anchor must match the cited document")
            _validate_time(time, cited)
            times.append(
                time.model_copy(update={"evidence_span_id": cited.id, "time_role": "EVENT"})
            )
        identifier = replacement_id(decision, index)
        claims[identifier] = Claim(
            id=identifier,
            kind=draft.kind,
            predicate=draft.predicate.strip(),
            participants=tuple(participants),
            evidence_span_ids=(span.id,),
            polarity=draft.polarity,
            modality=draft.modality,
            temporal=tuple(times),
            extractor_name="docchrono.reviewer",
            extractor_version="1",
            accepted=True,
            score=1.0,
        )
    return data.model_copy(
        update={
            "claims": tuple(claims[key] for key in sorted(claims)),
            "evidence_spans": tuple(evidence[key] for key in sorted(evidence)),
        }
    )
