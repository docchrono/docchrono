import csv
from io import StringIO
from pathlib import Path

import pytest

from docchrono import Case, IntegrityError
from docchrono.exports import export_csv
from docchrono.persistence import dumps_case_data
from docchrono.workbench.session import state


def test_retain_unattributed_calendar_values_in_the_source_register(tmp_path: Path) -> None:
    source = tmp_path / "record.txt"
    source.write_text(
        "Document date: 2026-03-05\nJordan Ellis approved Contract #428.\n"
        "Reminder for March 18, 2026.",
        encoding="utf-8",
    )
    case = Case.build(source)
    assert not case.events[0].temporal
    assert {(t.time_role, t.start) for t in case.source_times} == {
        ("DOCUMENT", "2026-03-05"),
        ("UNATTRIBUTED", "2026-03-18"),
    }
    reopened = Case.load(case.save(tmp_path / "dates.json"))
    assert reopened.source_times == case.source_times
    assert state(reopened)["source_times"]
    records = list(csv.DictReader(StringIO(export_csv(reopened))))
    assert {r["flags"] for r in records if r["record"] == "source_time"} == {
        "DOCUMENT",
        "UNATTRIBUTED",
    }
    assert all(r["start"] == "" for r in records if r["record"] == "claim")
    bad = case.source_times[0].model_copy(update={"evidence_span_id": "absent"})
    with pytest.raises(IntegrityError):
        dumps_case_data(case.data.model_copy(update={"source_times": (bad,)}))


def test_relative_anchor_must_round_trip_in_the_cited_document(tmp_path: Path) -> None:
    source = tmp_path / "letter.eml"
    source.write_text(
        "Date: Fri, 14 Aug 2026 23:45:00 -0500\n\nJordan Ellis approved Contract #428 yesterday.\n",
        encoding="utf-8",
    )
    case = Case.build(source)
    claim = case.claims[0]
    time = claim.temporal[0]
    assert time.anchor_raw_span and time.anchor_text
    for values in [{"anchor_raw_span": (0, 1)}, {"anchor_text": "different"}]:
        bad = claim.model_copy(update={"temporal": (time.model_copy(update=values),)})
        with pytest.raises(IntegrityError, match="anchor"):
            dumps_case_data(case.data.model_copy(update={"claims": (bad,)}))
