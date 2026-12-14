from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

from benchmarks.scorer.__main__ import DEFAULT_DATASET, evaluate
from benchmarks.scorer.evaluate import Expected, Proposed, Span, match, run_case
from benchmarks.scorer.fixtures import Dataset, FixtureCase, GoldEvent, Source, load_dataset
from docchrono.domain import Claim, ClaimKind, ClaimParticipant, Modality, Polarity

BENCHMARKS = DEFAULT_DATASET.parent.parent


def _example() -> Dataset:
    return load_dataset(BENCHMARKS / "data" / "example.json")


def test_published_case_scores_and_errors() -> None:
    reference = json.loads((BENCHMARKS / "reports" / "0.2.0a1.json").read_bytes())
    current = evaluate(load_dataset(DEFAULT_DATASET))
    for key in ("dataset_sha256", "annotation_status", "cases", "metrics"):
        assert current[key] == reference[key], f"Review and explain changes to {key}"


def _claim(id_: str, predicate: str = "PAID") -> Claim:
    return Claim(
        id=id_,
        kind=ClaimKind.EVENT,
        predicate=predicate,
        participants=(ClaimParticipant(role="actor", literal="Payer"),),
        evidence_span_ids=("span",),
        extractor_name="fixture",
        extractor_version="1",
        score=1,
    )


def test_matching_is_one_to_one_and_recovers_the_maximum() -> None:
    event = GoldEvent(
        id="payment",
        predicate="PAID",
        quote="payment",
        roles=(),
        time=(),
        polarity=Polarity.AFFIRMED,
        modality=Modality.ASSERTED,
    )
    expected = [
        Expected("receipt", event, Span("receipt", 0, 8)),
        Expected("receipt", event, Span("receipt", 0, 4)),
    ]
    proposed = [
        Proposed(_claim("p1"), (Span("receipt", 0, 4),)),
        Proposed(_claim("wrong-source"), (Span("other", 0, 8),)),
        Proposed(_claim("wrong-predicate", "FILED"), (Span("receipt", 0, 8),)),
        Proposed(_claim("p2"), (Span("receipt", 4, 8),)),
    ]

    assert match(expected, proposed, strict=True) == {1: 0}
    assert match(expected, proposed, strict=False) == {0: 3, 1: 0}
    assert len(match(expected, proposed[:1], strict=False)) == 1


def test_adjacent_spans_cannot_match() -> None:
    assert not Span("memo", 0, 10).overlaps(Span("memo", 10, 20), strict=False)


def test_dataset_fixture_schema_and_both_splits() -> None:
    dataset = load_dataset(DEFAULT_DATASET)
    assert {(case.origin, case.split) for case in dataset.cases} == {
        ("synthetic", "development"),
        ("synthetic", "held_out"),
        ("natural", "development"),
        ("natural", "held_out"),
    }
    assert len({case.family for case in dataset.cases}) < len(dataset.cases)
    assert json.loads((BENCHMARKS / "fixture.schema.json").read_text(encoding="utf-8")) == (
        Dataset.model_json_schema()
    )


def _replace_cases(*cases: FixtureCase) -> Dataset:
    return Dataset.model_validate({**_example().model_dump(), "cases": tuple(cases)})


def test_family_cannot_cross_splits() -> None:
    fixture = _example().cases[0]
    leaked = fixture.model_copy(update={"id": "leaked-case", "split": "held_out"})

    with pytest.raises(ValidationError, match="source family crosses splits"):
        _replace_cases(fixture, leaked)


def test_duplicate_and_near_duplicate_sources_cannot_cross_splits() -> None:
    fixture = _example().cases[0]
    source = fixture.sources[0]
    alternate = fixture.model_copy(
        update={"id": "other-case", "family": "other-family", "split": "held_out"}
    )
    with pytest.raises(ValidationError, match="duplicate inputs"):
        _replace_cases(fixture, alternate)

    captured = Source(
        id="release-log",
        format="txt",
        text="The conference archive includes eleven signed receipt pages and three typed forms.",
        events=(),
    )
    near = captured.model_copy(update={"text": f"{captured.text} Scanned."})
    with pytest.raises(ValidationError, match="near-duplicate crosses splits"):
        _replace_cases(
            fixture.model_copy(update={"sources": (source, captured)}),
            alternate.model_copy(update={"sources": (near,)}),
        )


def test_natural_inputs_require_a_rights_record() -> None:
    fixture = _example().cases[0]
    with pytest.raises(ValidationError, match="natural-source provenance"):
        FixtureCase.model_validate({**fixture.model_dump(), "origin": "natural"})


def test_real_case_reports_an_event_and_a_quiet_negative_control() -> None:
    score = run_case(_example().cases[0])

    assert score.counts["document.full"] == 2
    assert score.counts["matched.relaxed"] == 1
    assert score.counts["events.gold"] == 1
    assert score.counts["control.negative"] == 1
    assert score.counts["control.negative_failed"] == 0
    assert score.counts["evidence.valid"] == score.counts["evidence.total"] > 0


def test_negative_control_detects_a_false_positive_from_the_real_extractor() -> None:
    fixture = _example().cases[0]
    positive = fixture.sources[0]
    control = positive.model_copy(update={"events": (), "control": "no_events"})
    score = run_case(fixture.model_copy(update={"sources": (control,)}))

    assert score.counts["control.negative_failed"] == 1
    assert {
        "kind": "negative_control",
        "source": positive.id,
        "predicates": ["PAID"],
    } in score.errors


@pytest.mark.parametrize("keep_supported", [False, True])
def test_unsupported_document_stays_in_the_denominator(keep_supported: bool) -> None:
    fixture = _example().cases[0]
    positive, control = fixture.sources
    unsupported = positive.model_copy(update={"format": "dat", "control": "unprocessed"})
    sources = (unsupported, control) if keep_supported else (unsupported,)
    score = run_case(fixture.model_copy(update={"sources": sources}))

    assert score.counts["document.unsupported"] == 1
    assert score.counts["document.full"] == int(keep_supported)
    assert score.counts["events.gold"] == 1
    assert score.counts["matched.relaxed"] == 0
    assert any(
        error["kind"] == "missed_event" and error["source"] == positive.id for error in score.errors
    )


def test_unresolved_label_can_account_for_a_proposal_without_awarding_a_match() -> None:
    fixture = _example().cases[0]
    source = fixture.sources[0]
    unresolved = source.events[0].model_copy(update={"status": "unresolved"})
    score = run_case(
        fixture.model_copy(
            update={"sources": (source.model_copy(update={"events": (unresolved,)}),)}
        )
    )

    assert score.counts["events.unresolved"] == score.counts["events.unscored"] == 1
    assert score.counts["matched.relaxed"] == score.counts["events.proposed"] == 0


def test_cli_writes_a_repeatable_report(tmp_path: Path) -> None:
    report = tmp_path / "assessment.json"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "benchmarks.scorer",
            "--dataset",
            str(BENCHMARKS / "data" / "example.json"),
            "--output",
            str(report),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.stdout == ""
    parsed = cast(dict[str, object], json.loads(report.read_bytes()))
    assert parsed == evaluate(_example())
    assert str(tmp_path) not in report.read_text(encoding="utf-8")
