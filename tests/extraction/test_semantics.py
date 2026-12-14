from __future__ import annotations

from pathlib import Path

import pytest

from docchrono.domain import ClaimKind, Modality, Polarity
from docchrono.extraction import ExtractionEngine
from docchrono.ingestion import Ingestor


@pytest.mark.parametrize(
    ("sentence", "polarity", "modality"),
    [
        ("Jordan Ellis approved Contract #428.", Polarity.AFFIRMED, Modality.ASSERTED),
        ("Contract #428 was approved by Jordan Ellis.", Polarity.AFFIRMED, Modality.ASSERTED),
        ("Jordan Ellis did not approve Contract #428.", Polarity.NEGATED, Modality.ASSERTED),
        ("Jordan Ellis might not approve Contract #428.", Polarity.NEGATED, Modality.POSSIBLE),
        ("Jordan Ellis reportedly approved Contract #428.", Polarity.AFFIRMED, Modality.ALLEGED),
        ("If Jordan Ellis approves Contract #428, payment can proceed.", None, None),
        ("The minutes say that Jordan Ellis approved Contract #428.", None, None),
        ('The minutes say "Jordan Ellis approved Contract #428."', None, None),
        ("Approval of Contract #428 was discussed but never granted.", None, None),
        ("He approved Contract #428.", None, None),
        ("Jordan Ellis approved it.", None, None),
        ("Jordan Ellis approved Contract #428?", None, None),
        ("Jordan Ellis did not approve Contract #428 and paid Invoice #952.", None, None),
    ],
)
def test_approval_minimal_pairs(
    tmp_path: Path, sentence: str, polarity: Polarity | None, modality: Modality | None
) -> None:
    path = tmp_path / "approval.txt"
    path.write_text(sentence, encoding="utf-8")

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    if polarity is None:
        assert not result.claims
        return
    (claim,) = result.claims
    assert (claim.predicate, claim.polarity, claim.modality) == ("APPROVED", polarity, modality)
    actor = next(
        participant.mention_id for participant in claim.participants if participant.role == "actor"
    )
    assert (
        next(mention.text for mention in result.mentions if mention.id == actor) == "Jordan Ellis"
    )
    assert not claim.temporal
    span = next(item for item in result.evidence_spans if item.id in claim.evidence_span_ids)
    assert span.quote == sentence.rstrip(".")


def test_document_approval_and_payment_dates_stay_separate(tmp_path: Path) -> None:
    path = tmp_path / "clause-dates.txt"
    path.write_text(
        "Document date: 2026-08-14\n"
        "Jordan Ellis approved Contract #428 on 2026-08-10, and Casey Ross paid Invoice #952 "
        "on 2026-08-18.\n"
        "Levi Mills signed Order #684.\n",
        encoding="utf-8",
    )

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    events = {claim.predicate: claim for claim in result.claims if claim.kind == ClaimKind.EVENT}
    assert set(events) == {"APPROVED", "PAID", "SIGNED"}
    assert [(t.start, t.time_role) for t in events["APPROVED"].temporal] == [
        ("2026-08-10", "EVENT")
    ]
    assert [(t.start, t.time_role) for t in events["PAID"].temporal] == [("2026-08-18", "EVENT")]
    assert not events["SIGNED"].temporal
    assert [
        (t.start, t.time_role) for t in result.temporal_expressions if t.time_role == "DOCUMENT"
    ] == [("2026-08-14", "DOCUMENT")]


@pytest.mark.parametrize(
    ("phrase", "reason"),
    [
        ("on 03/04/2026", "ambiguous_numeric_date"),
        ("before approval", "missing_event_anchor"),
        ("after 2026-08-14", "ordering_constraint"),
        ("during March", "missing_year"),
    ],
)
def test_an_unresolved_event_phrase_stays_linked(tmp_path: Path, phrase: str, reason: str) -> None:
    path = tmp_path / "unresolved.txt"
    path.write_text(f"Jordan Ellis paid Invoice #952 {phrase}.", encoding="utf-8")

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    (claim,) = result.claims
    (expression,) = claim.temporal
    assert expression.start is None
    assert not expression.resolved
    assert expression.unresolved_reason == reason
    assert expression.time_role == "EVENT"
    span = next(item for item in result.evidence_spans if item.id == expression.evidence_span_id)
    assert span.quote == expression.original_text


def test_attached_leading_day_and_trailing_month_keep_their_precision(tmp_path: Path) -> None:
    path = tmp_path / "periods.txt"
    path.write_text(
        "On 2026-08-14, Jordan Ellis signed Contract #428; "
        "Casey Ross paid Invoice #952 during August 2026.",
        encoding="utf-8",
    )

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    dates = {claim.predicate: claim.temporal[0] for claim in result.claims}
    assert dates["SIGNED"].start == dates["SIGNED"].end == "2026-08-14"
    assert (dates["PAID"].start, dates["PAID"].end) == ("2026-08-01", "2026-08-31")


def test_a_date_modifying_the_document_stays_unattributed(tmp_path: Path) -> None:
    path = tmp_path / "dated-object.txt"
    path.write_text(
        "Jordan Ellis signed the contract dated 2026-08-14.",
        encoding="utf-8",
    )

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    (claim,) = result.claims
    assert claim.predicate == "SIGNED"
    assert not claim.temporal
    (expression,) = result.temporal_expressions
    assert expression.time_role == "UNATTRIBUTED"


def test_multiple_competing_dates_are_kept_without_guessing_a_winner(tmp_path: Path) -> None:
    path = tmp_path / "competing.txt"
    path.write_text(
        "Jordan Ellis paid Invoice #952 on 2026-08-10 or on 2026-08-18.",
        encoding="utf-8",
    )

    result = ExtractionEngine.standard().extract(Ingestor().ingest(path).documents)

    (claim,) = result.claims
    assert not claim.temporal
    assert {(t.start, t.time_role) for t in result.temporal_expressions} == {
        ("2026-08-10", "UNATTRIBUTED"),
        ("2026-08-18", "UNATTRIBUTED"),
    }
