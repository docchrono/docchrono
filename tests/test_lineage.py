from pathlib import Path

import pytest

from docchrono import Case, CaseConfig, IntegrityError, ReviewDecisionError
from docchrono.domain import ClaimParticipant
from docchrono.persistence import SanitizedCaseWarning, dumps_case_data
from docchrono.review import ClaimDraft


@pytest.fixture
def parent(tmp_path: Path) -> Case:
    file = tmp_path / "approval.txt"
    file.write_text("Jordan Ellis approved Contract #411 on March 3, 2026.", encoding="utf-8")
    case = Case.build(file)
    return case.review.apply(case.review.accept(case.claims[0].id, reason="Read the approval"))


def test_rebuild_carries_only_unchanged_evidence(parent: Case, tmp_path: Path) -> None:
    original = dumps_case_data(parent.data)
    other = tmp_path / "payment.txt"
    other.write_text("Riley Chen paid Invoice #522.", encoding="utf-8")
    fresh = Case.build(tmp_path)
    child = parent.revise(fresh)
    assert child.data.parent_revision == parent.revision_id
    assert child.revision_id != parent.revision_id
    assert child.review.status(parent.claims[0].id).state == "reviewed"
    assert child.data.transfers[0].decision_id == parent.review_decisions[0].id
    diff = parent.diff(child)
    assert diff.added_sources == ("payment.txt",)
    assert len(diff.added_events) == len(diff.added_claims) == 1
    assert not diff.revalidation and not diff.policy_changed
    assert dumps_case_data(parent.data) == original
    assert Case.load(child.save(tmp_path / "child.json")).data == child.data
    assert child.revision_id == parent.revise(fresh).revision_id
    with pytest.raises(ReviewDecisionError):
        parent.revise(child)


def test_changed_evidence_policy_and_versions_require_review(parent: Case, tmp_path: Path) -> None:
    path = tmp_path / "approval.txt"
    fresh = Case.build(path)
    manifest = fresh.report.manifest
    changed = manifest.model_copy(
        update={
            "adapter_versions": {**manifest.adapter_versions, "docchrono.standard-english": "999"}
        }
    )
    upgraded = Case(
        fresh.data.model_copy(
            update={"report": fresh.report.model_copy(update={"manifest": changed})}
        )
    )
    comparison = parent.diff(upgraded)
    assert comparison.extractor_changes and not comparison.added_sources
    path.write_text(
        "Minutes. Jordan Ellis approved Contract #411 on March 4, 2026.", encoding="utf-8"
    )
    moved = Case.build(path)
    updated = parent.revise(moved)
    assert parent.diff(updated).changed_dates
    assert parent.diff(updated).changed_sources == ("approval.txt",)
    assert any(x.relation == "replaced" and x.kind == "document" for x in updated.data.lineage)
    reconfigured = Case(
        fresh.data.model_copy(update={"config": CaseConfig(auto_merge_threshold=0.99)})
    )
    assert parent.diff(reconfigured).policy_changed
    for candidate in (upgraded, moved, reconfigured):
        child = parent.revise(candidate)
        assert not child.review_decisions
        assert child.data.transfers[0].reason
        assert parent.diff(child).revalidation == (parent.review_decisions[0].id,)
        item = next(i for i in child.review.pending if i.kind == "revalidation")
        assert child.review.outcome(item.id).state == "needs_revalidation"
        acknowledged = child.review.apply(
            child.review.acknowledge(item.target_ids[0], reason="Checked manually")
        )
        assert not any(i.kind == "revalidation" for i in acknowledged.review.pending)
        assert acknowledged.review.status(candidate.claims[0].id).state == "automatic"
        assert Case.load(acknowledged.save(tmp_path / "result.json")).data == acknowledged.data


def test_changed_interpretation_or_span_never_inherits_approval(
    parent: Case, tmp_path: Path
) -> None:
    fresh = Case.build(tmp_path)
    claim = fresh.claims[0]
    doc = fresh.documents[0]
    changed = claim.model_copy(update={"predicate": "SIGNED"})
    span = next(s for s in fresh.evidence_spans if s.id == claim.evidence_span_ids[0])
    shifted = span.model_copy(
        update={"raw_start": 1, "quote": span.quote[1:], "normalized_start": 1}
    )
    for data in (
        fresh.data.model_copy(update={"claims": (changed,)}),
        fresh.data.model_copy(
            update={
                "evidence_spans": tuple(shifted if s == span else s for s in fresh.evidence_spans)
            }
        ),
        fresh.data.model_copy(
            update={"documents": (doc.model_copy(update={"parser_version": "changed"}),)}
        ),
    ):
        revised = parent.revise(Case(data))
        assert not revised.review_decisions and revised.data.transfers[0].decision_id is None


def test_manual_additions_replay_and_reorder_is_not_a_change(parent: Case, tmp_path: Path) -> None:
    doc = parent.documents[0]
    draft = ClaimDraft(
        span=parent.review.select(doc.id, 0, 12),
        predicate="NAMED",
        participants=(ClaimParticipant(role="actor", literal="Jordan Ellis"),),
    )
    added = parent.review.apply(parent.review.add_claim(draft))
    copy = tmp_path / "copy.txt"
    copy.write_bytes((tmp_path / "approval.txt").read_bytes())
    child = added.revise(Case.build(tmp_path))
    assert {c.predicate for c in child.claims} == {"NAMED", "APPROVED"}
    assert all(t.decision_id for t in child.data.transfers)
    assert len(child.documents) == 1 and len(child.source_references) == 2
    reordered = Case(
        child.data.model_copy(update={"claims": child.claims[::-1], "events": child.events[::-1]})
    )
    assert not child.diff(reordered).changed
    assert child.revision_id == reordered.revision_id
    with pytest.warns(SanitizedCaseWarning):
        reduced = Case.load(parent.save_sanitized(tmp_path / "reduced.json"))
    with pytest.raises(ReviewDecisionError):
        reduced.revise(Case.build(copy))
    with pytest.raises(IntegrityError):
        dumps_case_data(child.data.model_copy(update={"parent_revision": None}))


def test_explain_merged_and_split_membership(tmp_path: Path) -> None:
    path = tmp_path / "history.txt"
    path.write_text(
        "Jordan Ellis approved Contract #428. Jordan Ellis signed Contract #428.", encoding="utf-8"
    )
    fresh = Case.build(path)
    people = tuple(e.id for e in fresh.entities if e.canonical_name == "Jordan Ellis")
    merged = fresh.review.apply(fresh.review.merge_entities(people))
    assert any(x.relation == "merged" for x in fresh.diff(merged).links)
    assert any(x.relation == "split" for x in merged.diff(fresh).links)
    carried = merged.revise(Case.build(path))
    assert carried.entities == merged.entities
    assert not carried.diff(merged).changed


def test_revalidation_persists_across_generations_until_acknowledged(
    parent: Case, tmp_path: Path
) -> None:
    source = tmp_path / "approval.txt"
    source.write_text("Minutes. " + source.read_text(encoding="utf-8"), encoding="utf-8")
    fresh = Case.build(source)
    child = parent.revise(fresh)
    assert not parent.diff(child).changed_dates
    grandchild = child.revise(fresh)
    task = next(i for i in grandchild.review.pending if i.kind == "revalidation")
    assert task.target_ids == (parent.review_decisions[0].id,)
    checked = grandchild.review.apply(
        grandchild.review.acknowledge(task.target_ids[0], reason="Retain new wording")
    )
    assert not checked.revise(fresh).data.transfers
    assert Case.load(grandchild.save(tmp_path / "latest.json")).data == grandchild.data


def test_partial_build_and_version_changes_cannot_inherit_review(
    parent: Case, tmp_path: Path
) -> None:
    (tmp_path / "bad.xyz").write_bytes(b"unsupported")
    partial = Case.build(tmp_path)
    assert not partial.report.complete
    child = parent.revise(partial)
    assert child.data.transfers[0].decision_id is None
    assert "Incomplete" in child.data.transfers[0].reason
    assert parent.review_decisions[0].id in parent.diff(child).revalidation


def test_effective_decision_supersedes_across_revisions(parent: Case, tmp_path: Path) -> None:
    decision = parent.review.reject(parent.claims[0].id, supersedes=parent.review_decisions[0].id)
    rejected = parent.review.apply(decision)
    carry = rejected.revise(Case.build(tmp_path))
    assert carry.review.status(parent.claims[0].id).state == "rejected"
    assert carry.data.transfers[0].previous_decision_id == decision.id
    assert len(carry.review_decisions) == 1
    assert Case.load(carry.save(tmp_path / "carried.json")).data == carry.data


def test_new_review_cannot_take_the_id_of_an_unresolved_transfer(
    parent: Case, tmp_path: Path
) -> None:
    fresh = Case.build(tmp_path, config=CaseConfig(auto_merge_threshold=0.99))
    child = parent.revise(fresh)
    original = parent.review_decisions[0]
    record = parent.claims[0].id
    decision = child.review.accept(record, reason=original.reason)
    checked = child.review.apply(decision)
    grandchild = checked.revise(fresh)
    restored = Case.load(grandchild.save(tmp_path / "checked.json"))
    assert decision.id != original.id
    assert restored.review.status(record).decision_id == decision.id
    assert restored.data == grandchild.data
    assert {item.target_ids for item in restored.review.pending if item.kind == "revalidation"} == {
        (original.id,)
    }
    acknowledged = restored.review.apply(
        restored.review.acknowledge(original.id, reason="Explicitly checked under new policy")
    )
    assert not acknowledged.diff(acknowledged.revise(fresh)).revalidation


def test_an_unchanged_rebuild_preserves_an_explicit_reinstatement(
    parent: Case, tmp_path: Path
) -> None:
    fresh = Case.build(tmp_path)
    key = parent.claims[0].id
    rejected = fresh.review.apply(fresh.review.reject(key))
    decision = rejected.review.accept(
        key, reason="Checked", supersedes=rejected.review_decisions[0].id
    )
    checked = rejected.review.apply(decision)
    next_case = checked.revise(fresh)
    assert next_case.review.status(key).state == "reviewed"
    assert next_case.data.transfers[0].previous_decision_id == decision.id
    assert len(next_case.review_decisions) == 1
    assert not any(i.kind == "revalidation" for i in next_case.review.pending)
    assert Case.load(next_case.save(tmp_path / "next.json")).data == next_case.data


def test_a_transferred_note_that_loses_its_target_is_revalidated_once(tmp_path: Path) -> None:
    path = tmp_path / "letter.txt"
    path.write_text("Jordan Ellis approved Contract #428.", encoding="utf-8")
    fresh = Case.build(path)
    note = fresh.review.note(fresh.events[0].id, "Check date")
    child = fresh.review.apply(note).revise(fresh)
    rejected = child.review.apply(child.review.reject(child.claims[0].id))
    assert note.id in rejected.data.stale_decisions
    grandchild = rejected.revise(fresh)
    saved = Case.load(grandchild.save(tmp_path / "note.json"))
    assert not saved.events
    assert saved.diff(saved).revalidation == (note.id,)
    assert len([t for t in saved.data.transfers if t.previous_decision_id == note.id]) == 1


def test_lineage_cannot_mislabel_or_reuse_members(tmp_path: Path) -> None:
    source = tmp_path / "one.txt"
    source.write_text("A sample document.", encoding="utf-8")
    original = Case.build(source)
    child = original.revise(original)
    link = next(x for x in child.data.lineage if x.kind == "document")
    assert link.relation == "unchanged"
    for changes in (
        {"relation": "merged"},
        {"current": ()},
        {"current": ("unrelated",)},
        {"previous": link.previous * 2},
    ):
        invalid = link.model_copy(update=changes)
        with pytest.raises(IntegrityError, match="lineage"):
            dumps_case_data(child.data.model_copy(update={"lineage": (invalid,)}))
    with pytest.raises(IntegrityError, match="lineage"):
        dumps_case_data(child.data.model_copy(update={"lineage": (link, link)}))


def test_repeated_prior_decision_must_be_made_in_the_new_revision(
    parent: Case, tmp_path: Path
) -> None:
    child = parent.revise(Case.build(tmp_path, config=CaseConfig(auto_merge_threshold=0.99)))
    with pytest.raises(ReviewDecisionError, match="fresh decision"):
        child.review.apply(parent.review_decisions[0])
