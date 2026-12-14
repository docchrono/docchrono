from __future__ import annotations

from pathlib import Path

import pytest

from docchrono.extraction import ExtractionEngine, TemporalNormalizer
from docchrono.ingestion import Ingestor


@pytest.mark.parametrize(
    ("phrase", "start", "end", "precision"),
    [
        ("yesterday", "2026-08-13", "2026-08-13", "DAY"),
        ("last week", "2026-08-03", "2026-08-09", "RANGE"),
        ("this month", "2026-08-01", "2026-08-31", "MONTH"),
        ("next year", "2027-01-01", "2027-12-31", "YEAR"),
    ],
)
def test_email_anchor_keeps_its_local_date_and_source_span(
    tmp_path: Path, phrase: str, start: str, end: str, precision: str
) -> None:
    path = tmp_path / "dated.eml"
    date = "Fri, 14 Aug 2026 23:45:00 -0500"
    path.write_text(
        f"Date: {date}\n\nJordan Ellis approved Contract #428 {phrase}.\n",
        encoding="utf-8",
    )
    doc = Ingestor().ingest(path).documents[0]

    result = ExtractionEngine.standard().extract([doc])

    (claim,) = result.claims
    (expression,) = claim.temporal
    assert (expression.start, expression.end, expression.precision) == (start, end, precision)
    assert expression.anchor_source == "headers.date"
    assert expression.anchor_text == date
    assert expression.anchor_raw_span is not None
    anchor_start, anchor_end = expression.anchor_raw_span
    assert doc.raw_text[anchor_start:anchor_end] == date


@pytest.mark.parametrize(
    ("phrase", "reason"),
    [
        ("yesterday", "missing_document_anchor"),
        ("three days later", "missing_event_anchor"),
        ("03/04/2026", "ambiguous_numeric_date"),
        ("March 3", "missing_year"),
        ("2026-11-01T01:30", "ambiguous_local_time"),
        ("2026-03-08T02:30", "ambiguous_local_time"),
    ],
)
def test_ambiguous_dates_and_clock_times_preserve_the_phrase(
    tmp_path: Path, phrase: str, reason: str
) -> None:
    path = tmp_path / "temporal.txt"
    path.write_text(phrase, encoding="utf-8")
    doc = Ingestor().ingest(path).documents[0]

    (candidate,) = TemporalNormalizer().find(doc, default_timezone="America/Chicago")

    assert candidate.expression.original_text == phrase
    assert not candidate.expression.resolved
    assert candidate.expression.start is None
    assert candidate.expression.unresolved_reason == reason


def test_default_timezone_preserves_source_offset(tmp_path: Path) -> None:
    path = tmp_path / "clock.txt"
    path.write_text("2026-08-14T23:45:00-05:00", encoding="utf-8")
    doc = Ingestor().ingest(path).documents[0]

    (candidate,) = TemporalNormalizer().find(doc, default_timezone="UTC")

    assert candidate.expression.source_offset == "-05:00"
    assert candidate.expression.start == "2026-08-14T23:45:00-05:00"


def test_competing_date_headers_do_not_anchor_events(tmp_path: Path) -> None:
    path = tmp_path / "two-dates.eml"
    path.write_text(
        "Date: Fri, 14 Aug 2026 23:45:00 -0500\n"
        "Date: Sat, 15 Aug 2026 01:45:00 -0500\n\n"
        "Jordan Ellis approved Contract #428 yesterday.\n",
        encoding="utf-8",
    )
    doc = Ingestor().ingest(path).documents[0]

    result = ExtractionEngine.standard().extract([doc])

    (claim,) = result.claims
    (expression,) = claim.temporal
    assert expression.original_text == "yesterday"
    assert expression.anchor_source is None
    assert expression.unresolved_reason == "missing_document_anchor"
    assert len([item for item in result.temporal_expressions if item.time_role == "DOCUMENT"]) == 2
