from pathlib import Path

import pytest

from docchrono import Case, ReviewDecisionError
from docchrono.review import ReviewEngine, grouped_event_id, merged_entity_id


@pytest.fixture
def source_case(tmp_path: Path) -> Case:
    for index, name in enumerate(["Robert Williams", "Robbert Williams", "Robert Wiliams"]):
        (tmp_path / f"record-{index}.txt").write_text(
            f"{name} approved Contract #{428 + index}.", encoding="utf-8"
        )
    return Case.build(tmp_path)


def test_merge_closes_candidate_and_unmerge_preserves_rejection(
    source_case: Case, tmp_path: Path
) -> None:
    item = next(i for i in source_case.review.pending if i.kind == "entity_merge_candidate")
    entities = [e.id for e in source_case.entities if set(item.target_ids) & set(e.mention_ids)]
    merge = source_case.review.merge_entities(entities)
    merged = source_case.review.apply(merge)
    assert item not in merged.review.pending
    claim = next(
        c for c in merged.claims if any(p.mention_id in item.target_ids for p in c.participants)
    )
    reject = merged.review.reject(claim.id, reason="Check against supplier record")
    rejected = merged.review.apply(reject)
    reverse = rejected.review.unmerge_entity(merged_entity_id(entities), supersedes=merge.id)
    restored = rejected.review.apply(reverse)
    assert item in restored.review.pending
    assert not next(c.accepted for c in restored.claims if c.id == claim.id)
    assert all(claim.id not in event.claim_ids for event in restored.events)
    assert restored.review.apply(reverse).data == restored.data
    assert ReviewEngine().replay(source_case.data, restored.review_decisions) == restored.data
    assert Case.load(restored.save(tmp_path / "reviewed.json")).data == restored.data


def test_group_survives_independent_edits_and_ungroup_keeps_them(source_case: Case) -> None:
    first, second, third = source_case.events
    targets = (first.id, second.id)
    group = source_case.review.group_events(targets)
    grouped = source_case.review.apply(group)
    name = grouped.review.set_canonical_name(third.participant_entity_ids[0], "Reviewed")
    renamed = grouped.review.apply(name)
    edited = renamed.review.apply(renamed.review.reject(third.claim_ids[0]))
    undo = edited.review.ungroup_event(grouped_event_id(targets), supersedes=group.id)
    restored = edited.review.apply(undo)
    assert restored.events == (first, second)
    assert any(e.canonical_name == "Reviewed" for e in restored.entities)


def test_keep_separate_blocks_transitive_merge(source_case: Case, tmp_path: Path) -> None:
    item = next(i for i in source_case.review.pending if i.kind == "entity_merge_candidate")
    decision = source_case.review.keep_separate(item.id, reason="Distinct people")
    kept = source_case.review.apply(decision)
    assert item not in kept.review.pending
    assert kept.review.outcome(item.id).decision_id == decision.id
    people = [e for e in kept.entities if e.type.value == "PERSON"]
    left, right = [e for e in people if e.mention_ids[0] in item.target_ids]
    bridge = next(e for e in people if e not in (left, right))
    pair = (left.id, bridge.id)
    merged = kept.review.apply(kept.review.merge_entities(pair))
    path = merged.save(tmp_path / "kept.json")
    reopened = Case.load(path)
    with pytest.raises(ReviewDecisionError, match="separate"):
        reopened.review.apply(reopened.review.merge_entities((merged_entity_id(pair), right.id)))


def test_note_on_a_removed_event_needs_revalidation_after_grouping(source_case: Case) -> None:
    first, second, _ = source_case.events
    note = source_case.review.note(first.id, "Verify the participant")
    noted = source_case.review.apply(note)
    group = noted.review.group_events((first.id, second.id))
    grouped = noted.review.apply(group)
    assert note.id in grouped.data.stale_decisions
    assert note not in grouped.review.effective
    restored = grouped.review.apply(grouped.review.undo(group.id))
    assert note in restored.review.effective
    assert not restored.data.stale_decisions


def test_replaying_many_notes_and_direct_claim_decisions_preserves_validation(
    source_case: Case, tmp_path: Path
) -> None:
    claim = source_case.claims[0]
    notes = [source_case.review.note(claim.id, f"Observation {i}") for i in range(120)]
    rejected = source_case.review.reject(claim.id)
    restored = source_case.review.accept(claim.id, supersedes=rejected.id)
    log = (*notes, rejected, restored)
    replayed = ReviewEngine().replay(source_case.data, log)
    checked = Case(replayed)
    assert checked.review.status(claim.id).decision_id == restored.id
    assert checked.review_decisions == log
    assert Case.load(checked.save(tmp_path / "history.json")).data == replayed
    bad = notes[0].model_copy(update={"id": "other"})
    with pytest.raises(ReviewDecisionError):
        ReviewEngine().replay(source_case.data, (bad, *log))
    with pytest.raises(ReviewDecisionError):
        ReviewEngine().replay(source_case.data, (*log, source_case.review.note("missing", "x")))
