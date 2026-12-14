from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from docchrono import Case, ReviewDecisionError
from docchrono.domain import ClaimParticipant, Modality, TemporalExpression, TemporalPrecision
from docchrono.persistence import SanitizedCaseWarning
from docchrono.review import ClaimDraft, ReviewEngine


@pytest.fixture
def case(tmp_path: Path) -> Case:
    source = tmp_path / "review.txt"
    source.write_text(
        "Jordan Ellis approved Contract #428.\n"
        "Funding went through on March 5, 2026.\n"
        "Routed for countersignature.",
        encoding="utf-8",
    )
    return Case.build(source)


def test_source_selection_add_correct_split_undo_and_notes(case: Case, tmp_path: Path) -> None:
    document = case.documents[0]
    original = document.raw_text
    start = original.index("Funding")
    span = case.review.select(document.id, start, original.index("2026.") + len("2026."))
    when = TemporalExpression(
        original_text="March 5, 2026",
        resolved=True,
        precision=TemporalPrecision.DAY,
        start="2026-03-05",
    )
    draft = ClaimDraft(
        span=span,
        predicate="FUNDED",
        participants=(ClaimParticipant(role="object", literal="Contract #428"),),
        temporal=(when,),
    )
    addition = case.review.add_claim(draft, reason="Manual reading")
    audited = addition.model_copy(
        update={"recorded_at": datetime(2026, 3, 8, tzinfo=UTC), "actor": "Local reviewer"}
    )
    added = case.review.apply(audited)
    new = next(c for c in added.claims if c.predicate == "FUNDED")
    assert new.temporal[0].evidence_span_id == span.id
    assert added.evidence(new)[0].quote == "Funding went through on March 5, 2026."
    assert added.review.status(new.id).decision_id == addition.id
    assert added.review.status(case.claims[0].id).state == "automatic"
    assert added.review.apply(audited).data == added.data
    note = added.review.note(new.id, "Ask the reviewer about settlement")
    noted = added.review.apply(note)
    assert noted.claims == added.claims
    first = draft.model_copy(
        update={
            "predicate": "PAID",
            "temporal": (),
            "participants": (ClaimParticipant(role="beneficiary", literal="Elm"),),
        }
    )
    last = noted.review.select(document.id, original.index("Routed"), len(original))
    second = draft.model_copy(
        update={
            "predicate": "SUBMITTED",
            "span": last,
            "temporal": (),
            "modality": Modality.POSSIBLE,
        }
    )
    correction = noted.review.correct_claim(
        new.id, (first, second), reason="Split the source accounts"
    )
    corrected = noted.review.apply(correction)
    assert corrected.review.status(new.id).state == "superseded"
    assert not next(c.accepted for c in corrected.claims if c.id == new.id)
    assert {c.predicate for c in corrected.claims if c.accepted} == {
        "APPROVED",
        "PAID",
        "SUBMITTED",
    }
    assert len(corrected.events) == 2
    payment = next(c for c in corrected.claims if c.predicate == "PAID")
    assert payment.participants[0].role == "beneficiary" and not payment.temporal
    assert corrected.documents == case.documents
    reopened = Case.load(corrected.save(tmp_path / "revised.json"))
    assert reopened.data == corrected.data
    assert reopened.review_decisions[0].recorded_at == audited.recorded_at
    assert ReviewEngine().replay(case.data, reopened.review_decisions) == reopened.data
    undone = reopened.review.apply(reopened.review.undo(correction.id))
    assert undone.claims == noted.claims
    assert note in undone.review.effective
    reverted = undone.review.apply(undone.review.undo(addition.id))
    assert reverted.claims == case.claims
    assert note.id in reverted.data.stale_decisions
    assert any(i.kind == "stale_decision" for i in reverted.review.pending)
    assert reverted.documents[0].raw_text == original
    assert Case.load(reverted.save(tmp_path / "undone.json")).data == reverted.data


def test_reject_undo_and_direct_target_conflicts(case: Case) -> None:
    claim = case.claims[0]
    accept = case.review.accept(claim.id)
    approved = case.review.apply(accept)
    assert approved.review.status(claim.id).state == "reviewed"
    reject = approved.review.reject(claim.id, supersedes=accept.id)
    rejected = approved.review.apply(reject)
    assert rejected.review.status(claim.id).state == "rejected"
    assert not rejected.events
    restored = rejected.review.apply(rejected.review.undo(reject.id))
    assert restored.review.status(claim.id).decision_id == accept.id
    assert restored.events == approved.events
    with pytest.raises(ReviewDecisionError):
        restored.review.apply(restored.review.undo("nonexistent"))


def test_repeating_after_undo_is_a_new_action_but_delivery_is_idempotent(
    case: Case, tmp_path: Path
) -> None:
    target = case.claims[0].id
    actions: set[str] = set()
    for _ in range(3):
        decision = case.review.reject(target)
        assert decision.id not in actions
        actions.add(decision.id)
        case = case.review.apply(decision)
        assert case.review.status(target).state == "rejected"
        assert case.review.apply(decision).data == case.data
        case = case.review.apply(case.review.undo(decision.id))
        assert case.review.status(target).state == "automatic"
    assert Case.load(case.save(tmp_path / "rounds.json")).data == case.data


def test_selection_and_temporal_validation(case: Case, tmp_path: Path) -> None:
    document = case.documents[0]
    for start, end in ((-1, 3), (5, 5), (1, 10000)):
        with pytest.raises(ReviewDecisionError):
            case.review.select(document.id, start, end)
    span = case.review.select(document.id, 0, 12)
    draft = ClaimDraft(
        span=span,
        predicate="APPROVED",
        participants=(ClaimParticipant(role="actor", literal="Jordan Ellis"),),
    )
    for update in (
        {"span": span.model_copy(update={"quote": "different"})},
        {"participants": (ClaimParticipant(role="actor", mention_id="not-here"),)},
        {"temporal": (TemporalExpression(original_text="yesterday"),)},
        {
            "temporal": (
                TemporalExpression(
                    original_text="Jordan",
                    resolved=True,
                    precision=TemporalPrecision.DAY,
                    start="2026-02-31",
                ),
            )
        },
    ):
        with pytest.raises(ReviewDecisionError):
            case.review.apply(case.review.add_claim(draft.model_copy(update=update)))
    added = case.review.apply(case.review.add_claim(draft))
    with pytest.warns(SanitizedCaseWarning):
        stripped = Case.load(added.save_sanitized(tmp_path / "sanitized.json"))
    assert not stripped.documents[0].raw_text
    assert stripped.data.review_base and not stripped.data.review_base.documents[0].raw_text
    with pytest.raises(ReviewDecisionError):
        stripped.review.select(document.id, 0, 12)
    with pytest.raises(ReviewDecisionError):
        stripped.review.apply(stripped.review.add_claim(draft, reason="Again"))


@pytest.mark.parametrize(
    ("precision", "start", "end"),
    [
        (TemporalPrecision.INSTANT, "2026-03-05", None),
        (TemporalPrecision.INSTANT, "2026-03-05T12:00:00", None),
        (TemporalPrecision.DAY, "2026-03-05", "2026-03-06"),
        (TemporalPrecision.MONTH, "2026-03-05", "2026-03-31"),
        (TemporalPrecision.YEAR, "2026-01-01", "2026-08-31"),
    ],
)
def test_manual_time_must_match_its_precision(
    case: Case, precision: TemporalPrecision, start: str, end: str | None
) -> None:
    time = TemporalExpression(
        original_text="March 5, 2026", precision=precision, start=start, end=end, resolved=True
    )
    with pytest.raises(ReviewDecisionError, match="interval"):
        _add_funding(case, time)


def _add_funding(case: Case, time: TemporalExpression) -> Case:
    doc = case.documents[0]
    draft = ClaimDraft(
        span=case.review.select(doc.id, 0, len(doc.raw_text)),
        predicate="FUNDED",
        participants=(ClaimParticipant(role="object", literal="Funding"),),
        temporal=(time,),
    )
    return case.review.apply(case.review.add_claim(draft))


def test_bad_anchor_is_rejected_before_it_can_prevent_a_save(case: Case) -> None:
    time = TemporalExpression(
        original_text="March 5, 2026", anchor_text="Monday", anchor_raw_span=(0, 6)
    )
    with pytest.raises(ReviewDecisionError, match="anchor"):
        _add_funding(case, time)
