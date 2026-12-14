import hashlib
import json
from pathlib import Path

import pytest

from docchrono import Case, CompatibilityError, IntegrityError, ReviewDecisionError
from docchrono.persistence import dumps_case_data, loads_case_data

LEGACY = Path(__file__).parents[1] / "fixtures" / "legacy-1.0.json"


def test_reviewed_legacy_snapshot_is_a_checkpoint(tmp_path: Path) -> None:
    before = LEGACY.read_bytes()
    case = Case.load(LEGACY)
    assert case.data.migrated_from == "1.0"
    assert case.report.manifest.identity_policy == "legacy-v1"
    assert case.data.historical_decisions == 1
    assert case.review.status(case.claims[0].id).state == "reviewed"
    assert case.review_decisions[0].reason == "Checked the approval text"
    assert case.events[0].temporal[0].start == "2026-03-01"
    assert case.evidence(case.events[0])[0].quote.startswith("Jordan Ellis approved")
    with pytest.raises(ReviewDecisionError):
        case.review.apply(case.review.undo(case.review_decisions[0].id))
    annotated = case.review.apply(case.review.note(case.claims[0].id, "Legacy review"))
    saved = annotated.save(tmp_path / "migrated.json")
    assert json.loads(saved.read_bytes())["schema_version"] == "2.0"
    assert Case.load(saved).data == annotated.data
    assert LEGACY.read_bytes() == before


def test_original_checksum_and_future_versions_are_checked() -> None:
    raw = LEGACY.read_bytes()
    with pytest.raises(IntegrityError, match="hash"):
        loads_case_data(raw.replace(b"Jordan", b"Morgan"))
    envelope = json.loads(raw)
    envelope["schema_version"] = "56.1"
    with pytest.raises(CompatibilityError, match=r"56\.1"):
        loads_case_data(json.dumps(envelope))


def test_replay_is_checked_even_with_valid_envelope(tmp_path: Path) -> None:
    path = tmp_path / "test.txt"
    path.write_text("Sarah Lee paid Invoice #527.", encoding="utf-8")
    case = Case.build(path)
    reviewed = case.review.apply(case.review.reject(case.claims[0].id))
    envelope = json.loads(dumps_case_data(reviewed.data))
    envelope["payload"]["review_decisions"][0]["reason"] = "forged"
    encoded = json.dumps(
        envelope["payload"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    envelope["payload_sha256"] = hashlib.sha256(encoded).hexdigest()
    with pytest.raises(IntegrityError, match="decision"):
        loads_case_data(json.dumps(envelope))
    with pytest.raises(IntegrityError, match="replay"):
        dumps_case_data(reviewed.data.model_copy(update={"claims": case.claims}))
