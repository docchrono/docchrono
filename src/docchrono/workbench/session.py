from __future__ import annotations

from datetime import UTC, datetime
from pathlib import PureWindowsPath
from typing import Literal

from pydantic import Field

from docchrono.case import Case
from docchrono.domain import ClaimKind, ClaimParticipant, Modality, Polarity, TemporalExpression
from docchrono.domain.models import FrozenModel
from docchrono.errors import ReviewDecisionError
from docchrono.exports import claim_title, ordered_claims, participant_names, preview
from docchrono.persistence import is_sanitized_case
from docchrono.review import ClaimDraft


class Selection(FrozenModel):
    document_id: str
    raw_start: int = Field(ge=0, strict=True)
    raw_end: int = Field(ge=1, strict=True)
    predicate: str
    participants: tuple[ClaimParticipant, ...]
    kind: ClaimKind = ClaimKind.EVENT
    polarity: Polarity = Polarity.AFFIRMED
    modality: Modality = Modality.ASSERTED
    temporal: tuple[TemporalExpression, ...] = ()

    def select(self, case: Case) -> ClaimDraft:
        return ClaimDraft(
            span=case.review.select(self.document_id, self.raw_start, self.raw_end),
            predicate=self.predicate,
            participants=self.participants,
            kind=self.kind,
            polarity=self.polarity,
            modality=self.modality,
            temporal=self.temporal,
        )


class Revision(FrozenModel):
    revision: str


class Command(Revision):
    action: Literal[
        "accept",
        "reject",
        "note",
        "undo",
        "add",
        "correct",
        "assess",
        "acknowledge",
        "merge",
        "separate",
        "link",
        "group",
        "rename",
    ]
    actor: str | None = Field(None, max_length=128)
    reason: str | None = Field(None, max_length=8000)
    target: str = ""
    targets: tuple[str, ...] = ()
    supersedes: str | None = None
    text: str = ""
    earlier: str = ""
    drafts: tuple[Selection, ...] = Field(default=(), max_length=32)

    def apply(self, case: Case) -> Case:
        book = case.review
        action = self.action
        if action in {"accept", "reject"}:
            decide = book.accept if action == "accept" else book.reject
            item = decide(self.target, reason=self.reason, supersedes=self.supersedes)
        elif action == "note":
            item = book.note(self.target, self.text)
        elif action == "undo":
            item = book.undo(self.target, reason=self.reason)
        elif action == "assess":
            item = book.assess(
                self.target, self.text, reason=self.reason, supersedes=self.supersedes
            )
        elif action == "acknowledge":
            item = book.acknowledge(self.target, reason=self.reason or "")
        elif action == "separate":
            item = book.keep_separate(self.target, reason=self.reason)
        elif action == "merge":
            item = book.merge_entities(self.targets, reason=self.reason)
        elif action == "rename":
            item = book.set_canonical_name(
                self.target, self.text, reason=self.reason, supersedes=self.supersedes
            )
        elif action == "group":
            item = book.group_events(self.targets, reason=self.reason)
        elif action == "link":
            item = book.link_sources(
                self.target, self.earlier, self.text, reason=self.reason, supersedes=self.supersedes
            )
        elif action == "add":
            if len(self.drafts) != 1:
                raise ReviewDecisionError("Select one passage for the new claim.")
            item = book.add_claim(self.drafts[0].select(case), reason=self.reason)
        else:
            item = book.correct_claim(
                self.target, [d.select(case) for d in self.drafts], reason=self.reason
            )
        if any(d.id == item.id for d in book.decisions):
            raise ReviewDecisionError("This decision is already recorded.")
        return book.apply(
            item.model_copy(update={"recorded_at": datetime.now(UTC), "actor": self.actor})
        )


def state(case: Case) -> dict[str, object]:
    book = case.review
    names = {s.id: PureWindowsPath(s.filename).name for s in case.source_references}
    people = participant_names(case)
    active = {d.id for d in book.effective}
    status = book.interpretations
    return {
        "preview": preview(case),
        "sanitized": is_sanitized_case(case.data),
        "parent": case.data.parent_revision,
        "legacy": case.data.migrated_from,
        "source_times": [t.model_dump(mode="json") for t in case.source_times],
        "documents": [
            {
                "id": d.id,
                "files": [names[k] for k in d.source_reference_ids],
                "parser": d.parser_name,
                "version": d.parser_version,
            }
            for d in case.documents
        ],
        "sources": [
            {
                "name": names[r.source_reference_id],
                "document_id": r.document_id,
                "interpretation": r.interpretation,
                "abstentions": r.abstention_span_ids,
                "failures": [f"{f.stage} / {f.code}" for f in r.failures],
            }
            for r in case.report.documents
        ],
        "failures": [f"{f.stage} / {f.code}" for f in case.report.failures],
        "claims": [
            {
                **c.model_dump(mode="json"),
                "title": claim_title(c, people),
                "status": status[c.id].model_dump(mode="json"),
            }
            for c in ordered_claims(case)
        ],
        "mentions": {
            m.id: {
                "text": m.text,
                "span": m.evidence_span_id,
                "type": m.entity_type,
                "status": status[m.id].model_dump(mode="json"),
            }
            for m in case.mentions
        },
        "spans": {
            s.id: s.model_dump(mode="json", exclude={"quote", "boxes"}) for s in case.evidence_spans
        },
        "entities": [
            {"name": e.canonical_name, "id": e.id, "members": e.mention_ids} for e in case.entities
        ],
        "events": [
            {"id": e.id, "title": e.title, "claims": e.claim_ids} for e in case.timeline.all
        ],
        "pending": [i.model_dump(mode="json") for i in book.pending],
        "transfers": [t.model_dump(mode="json") for t in case.data.transfers],
        "decisions": [
            {
                **d.model_dump(mode="json", exclude={"payload"}),
                "active": d.id in active,
                "stale": d.id in case.data.stale_decisions,
                "historical": index < case.data.historical_decisions,
                "details": {
                    key: d.payload[key]
                    for key in ("text", "assessment", "relation", "earlier", "canonical_name")
                    if key in d.payload
                },
            }
            for index, d in enumerate(book.decisions)
        ],
    }
