import csv
import json
from io import StringIO
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from docchrono import Case
from docchrono.domain import ClaimParticipant, Modality, Polarity
from docchrono.exports import export_csv, export_html, preview
from docchrono.persistence import dumps_case_data
from docchrono.review import ClaimDraft


@pytest.fixture
def reviewed(tmp_path: Path) -> Case:
    message = "Jordan Ellis approved Contract #428 on March 3, 2026."
    for name in ("approval.txt", "copy.txt"):
        (tmp_path / name).write_text(message, encoding="utf-8")
    (tmp_path / "denial.txt").write_text(
        "Jordan Ellis did not approve Contract #428 on March 3, 2026.", encoding="utf-8"
    )
    (tmp_path / "memo.txt").write_text(
        "Funds cleared yesterday.\n<img src='https://invalid.test/a'>", encoding="utf-8"
    )
    (tmp_path / "unsupported.xyz").write_bytes(b"missing")
    case = Case.build(tmp_path)
    original = next(c for c in case.claims if c.polarity == "AFFIRMED")
    case = case.review.apply(case.review.accept(original.id, reason="Checked the signed minutes"))
    doc = next(d for d in case.documents if d.raw_text.startswith("Funds"))
    draft = ClaimDraft(
        span=case.review.select(doc.id, 0, len(doc.raw_text)),
        predicate="SETTLED",
        participants=(ClaimParticipant(role="object", literal="Invoice #197"),),
    )
    case = case.review.apply(case.review.add_claim(draft))
    return case.review.apply(case.review.note(original.id, "<script>not evidence</script>"))


def test_report_contract_and_omissions(reviewed: Case, tmp_path: Path) -> None:
    raw = dumps_case_data(reviewed.data)
    output = export_csv(reviewed)
    records = list(csv.DictReader(StringIO(output)))
    claims = [r for r in records if r["record"] == "claim"]
    assert len(claims) == 3
    assert all(r["revision"] == reviewed.revision_id and r["schema"] == "2.0" for r in records)
    assert all(r["processing"] == "incomplete" and r["quotes"] == "omitted" for r in records)
    assert "Funds cleared yesterday" not in output
    assert str(tmp_path) not in output
    assert "UNSUPPORTED_FORMAT" in output
    assert "identity" in output
    approval = next(
        r for r in claims if r["predicate"] == "APPROVED" and r["polarity"] == "AFFIRMED"
    )
    assert approval["event_id"] in {e.id for e in reviewed.events}
    assert approval["status"] == "reviewed"
    assert approval["decision_id"] == reviewed.review_decisions[0].id
    assert approval["reason"] == "Checked the signed minutes"
    assert approval["start"] == "2026-03-03" and approval["precision"] == "DAY"
    assert approval["original_time"] == "March 3, 2026"
    assert "actor" in approval["participants"] and "Jordan Ellis" in approval["participants"]
    assert sorted(json.loads(approval["sources"])) == ["approval.txt", "copy.txt"]
    assert approval["opposing_claims"]
    assert any(r["record"] == "reviewer_note" and "not evidence" in r["note"] for r in records)
    assert any(r["status"] == "automatic" and "threshold" in r["basis"] for r in claims)
    assert claims[-1]["predicate"] == "SETTLED" and "undated" in claims[-1]["flags"]
    quoted = export_csv(reviewed, include_quotes=True)
    assert "Funds cleared yesterday" in quoted
    assert "Funds cleared yesterday" not in json.dumps(preview(reviewed))
    assert dumps_case_data(reviewed.data) == raw


def test_report_titles_keep_denials_and_uncertainty_visible(reviewed: Case) -> None:
    doc = next(d for d in reviewed.documents if d.raw_text.startswith("Funds"))
    draft = ClaimDraft(
        span=reviewed.review.select(doc.id, 0, 13),
        predicate="TRANSFERRED",
        participants=(ClaimParticipant(role="object", literal="Funds"),),
        polarity=Polarity.UNKNOWN,
        modality=Modality.POSSIBLE,
    )
    case = reviewed.review.apply(reviewed.review.add_claim(draft))
    records = list(csv.DictReader(StringIO(export_csv(case))))
    titles = {row["title"] for row in records if row["record"] == "claim"}
    assert "Jordan Ellis · Did not approve · Contract #428" in titles
    assert "Possible · Unknown polarity · Transferred · Funds" in titles
    report = BeautifulSoup(export_html(case), "html.parser")
    assert {link.get_text() for link in report.select("tbody a")} == titles
    for link in report.select("tbody a"):
        heading = report.select_one(str(link["href"]) + " h3")
        assert heading is not None and heading.get_text() == link.get_text()


def test_inert_report_links_and_source_text(reviewed: Case, tmp_path: Path) -> None:
    omitted = export_html(reviewed)
    assert "Funds cleared yesterday" not in omitted and str(tmp_path) not in omitted
    report = export_html(reviewed, include_quotes=True)
    html = BeautifulSoup(report, "html.parser")
    assert not html.select("script, iframe, link, img, form, object, [src], [onclick]")
    assert "default-src 'none'" in report and "Content-Security-Policy" in report
    assert "<img src='https://invalid.test/a'>" in html.get_text()
    assert "<script>not evidence</script>" in html.get_text()
    assert "Reviewer note" in html.get_text() and "UNSUPPORTED_FORMAT" in html.get_text()
    anchors = html.select("a")
    assert anchors
    for link in anchors:
        target = str(link.get("href"))
        assert target.startswith("#") and html.find(id=target[1:]) is not None
    for claim in reviewed.claims:
        assert claim.id in report and claim.evidence_span_ids[0] in report


@pytest.mark.parametrize(
    "value",
    [
        "=2+2",
        "+2",
        "-1",
        "@name",
        "   =x",
        "\tvalue",
        "\rnext",
        "\nnext",
        "\uff1d2",
        "\uff0b2",
        "\uff0d2",
        "\uff20x",
        '=2",=3',
        "\ufeff=1",
    ],
)
def test_formula_fields_are_inert_after_csv_parsing(reviewed: Case, value: str) -> None:
    case = reviewed.review.apply(reviewed.review.note(reviewed.documents[0].id, value))
    records = list(csv.DictReader(StringIO(export_csv(case))))
    assert any(r["note"] == "'" + value for r in records)


def test_empty_claims_show_processing_and_no_false_event(tmp_path: Path) -> None:
    source = tmp_path / "empty.txt"
    source.write_text("Nothing to report.", encoding="utf-8")
    case = Case.build(source)
    rows = list(csv.DictReader(StringIO(export_csv(case))))
    assert rows and all(r["record"] != "claim" for r in rows)
    assert any("no_events" in r["flags"] for r in rows)
    assert "No claims" in export_html(case)
