import csv
import json
import subprocess
import sys
from pathlib import Path

from docchrono import Case

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "contract-review"


def test_installed_contract_review(tmp_path: Path) -> None:
    output = tmp_path / "review"
    command = [sys.executable, "-I", str(EXAMPLE / "run.py"), str(output)]
    result = subprocess.run(command, capture_output=True, check=True)
    assert json.loads(result.stdout) == json.loads((EXAMPLE / "expected.json").read_bytes())
    original = Case.load(output / "opening.json")
    checked = Case.load(output / "reviewed.json")
    assert not original.review_decisions
    assert checked.documents == original.documents
    assert checked.diff(original).review_changes
    assert len(checked.timeline.undated) == 1
    assert any(
        d.payload.get("assessment") == "potentially_conflicting" for d in checked.review_decisions
    )
    deposit = next(c for c in checked.claims if c.predicate == "DEPOSIT_PAID")
    assert "Only the deposit" in checked.evidence(deposit)[0].quote
    assert checked.review.status(deposit.id).state == "reviewed"
    for claim in checked.claims:
        assert checked.evidence(claim)
        for span in checked.evidence(claim):
            doc = next(d for d in checked.documents if d.id == span.document_id)
            assert doc.raw_text[span.raw_start : span.raw_end] == span.quote
    with (output / "chronology.csv").open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert any(row["predicate"] == "PAID" and row["status"] == "superseded" for row in records)
    assert any(row["predicate"] == "SETTLED" and row["start"] == "2026-03-11" for row in records)
    assert "The balance cleared" in (output / "chronology.html").read_text(encoding="utf-8")
    assert subprocess.run(command, capture_output=True, check=False).returncode != 0
    assert Case.load(output / "reviewed.json").data == checked.data
