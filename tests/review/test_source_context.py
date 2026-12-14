from pathlib import Path

import pytest

from docchrono import Case, ReviewDecisionError


def test_competing_claims_keep_time_and_modality_context(tmp_path: Path) -> None:
    for index, sentence in enumerate(
        (
            "Jordan Ellis approved Contract #428 on March 3, 2026.",
            "Jordan Ellis did not approve Contract #428 on March 3, 2026.",
            "Jordan Ellis did not approve Contract #428 on June 8, 2026.",
            "Jordan Ellis might approve Contract #428 on March 3, 2026.",
            "Jordan Ellis did not approve Contract #532 on March 3, 2026.",
            "Taylor Reid did not approve Contract #428 on March 3, 2026.",
        )
    ):
        (tmp_path / f"{index}.txt").write_text(sentence, encoding="utf-8")
    case = Case.build(tmp_path)
    opposing = [i for i in case.review.pending if i.kind == "opposing_claims"]
    assert len(opposing) == 1
    item = opposing[0]
    assert "identity" in item.reason and "time" in item.reason and "APPROVED" in item.reason
    quotes = {case.evidence(target)[0].quote for target in item.target_ids}
    assert len(quotes) == 2 and all("March 3" in q and "#428" in q for q in quotes)
    assess = case.review.assess(item.id, "unresolved")
    unsure = case.review.apply(assess)
    assert item in unsure.review.pending
    different = unsure.review.assess(item.id, "different_events", supersedes=assess.id)
    reviewed = unsure.review.apply(different)
    assert item not in reviewed.review.pending
    assert case.events == reviewed.events
    assert reviewed.review.outcome(item.id).decision_id == different.id
    assert Case.load(reviewed.save(tmp_path / "changed.json")).data == reviewed.data
    with pytest.raises(ReviewDecisionError):
        reviewed.review.apply(reviewed.review.assess(item.id, "truth"))
    with pytest.raises(ReviewDecisionError):
        case.review.apply(case.review.accept(item.id))


def test_copies_and_explicit_revisions_keep_original_claims(tmp_path: Path) -> None:
    for name in ("one", "copy"):
        (tmp_path / f"{name}.txt").write_text(
            "Jordan Ellis approved Contract #428.", encoding="utf-8"
        )
    (tmp_path / "correction.txt").write_text(
        "Jordan Ellis rejected Contract #428.", encoding="utf-8"
    )
    case = Case.build(tmp_path)
    assert len(case.documents) == 2 and len(case.source_references) == 3
    earlier = next(d for d in case.documents if len(d.source_reference_ids) == 2)
    later = next(d for d in case.documents if d.id != earlier.id)
    link = case.review.link_sources(
        later.id, earlier.id, "revision_of", reason="Explicit correction"
    )
    linked = case.review.apply(link)
    assert linked.events == case.events
    assert len(linked.claims) == 2
    assert Case.load(linked.save(tmp_path / "linked.json")).review.effective == (link,)
    with pytest.raises(ReviewDecisionError, match="cycle"):
        linked.review.apply(linked.review.link_sources(earlier.id, later.id, "quoted_from"))
    with pytest.raises(ReviewDecisionError):
        case.review.apply(case.review.link_sources(earlier.id, "absent", "forwarded_from"))


def test_undo_cannot_restore_a_source_cycle(tmp_path: Path) -> None:
    for index in range(3):
        (tmp_path / f"{index}.txt").write_text(f"Version {index}.", encoding="utf-8")
    case = Case.build(tmp_path)
    a, b, c = (d.id for d in case.documents)
    original = case.review.link_sources(a, b, "revision_of")
    linked = case.review.apply(original)
    replacement = linked.review.link_sources(a, c, "revision_of", supersedes=original.id)
    revised = linked.review.apply(replacement)
    result = revised.review.apply(revised.review.link_sources(b, a, "quoted_from"))
    with pytest.raises(ReviewDecisionError, match="cycle"):
        result.review.apply(result.review.undo(replacement.id))


def test_clock_offsets_control_order_and_opposition(tmp_path: Path) -> None:
    for name, action, clock in (
        ("early", "approved", "2026-03-05T00:15:00+02:00"),
        ("same", "did not approve", "2026-03-04T22:15:00Z"),
        ("later", "approved", "2026-03-04T23:00:00-05:00"),
    ):
        (tmp_path / f"{name}.txt").write_text(
            f"Jordan Ellis {action} Contract #428 on {clock}.", encoding="utf-8"
        )
    case = Case.build(tmp_path)
    assert len(case.claims) == 3
    (pair,) = [item for item in case.review.pending if item.kind == "opposing_claims"]
    assert {case.evidence(i)[0].quote.split(" on ")[1] for i in pair.target_ids} == {
        "2026-03-05T00:15:00+02:00",
        "2026-03-04T22:15:00Z",
    }
    assert [e.temporal[0].start for e in case.timeline] == [
        "2026-03-05T00:15:00+02:00",
        "2026-03-04T23:00:00-05:00",
    ]
