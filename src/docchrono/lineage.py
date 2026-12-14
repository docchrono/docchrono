from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Literal

from docchrono.domain import CaseData, ReviewAction, ReviewDecision
from docchrono.domain.ids import stable_id
from docchrono.domain.models import FrozenModel, LineageLink, Transfer
from docchrono.errors import ReviewDecisionError
from docchrono.persistence import is_sanitized_case
from docchrono.review import ReviewBook, ReviewEngine, create_decision
from docchrono.review.decisions import distinguish_pending
from docchrono.review.interpretation import drafts

Kind = Literal["document", "entity", "claim", "event"]


class CaseDifference(FrozenModel):
    changed: bool
    added_sources: tuple[str, ...]
    removed_sources: tuple[str, ...]
    changed_sources: tuple[str, ...]
    parser_changes: tuple[str, ...]
    extractor_changes: tuple[str, ...]
    policy_changed: bool
    added_claims: tuple[str, ...]
    added_events: tuple[str, ...]
    changed_dates: tuple[str, ...]
    opposing_added: tuple[str, ...]
    review_changes: tuple[str, ...]
    revalidation: tuple[str, ...]
    links: tuple[LineageLink, ...]


def _fingerprints(data: CaseData) -> dict[str, str]:
    result: dict[str, str] = {}

    def record(key: str, value: object, dependencies: Iterable[str] = ()) -> None:
        result[key] = stable_id("content", value, sorted(result.get(k, k) for k in dependencies))

    for doc in data.documents:
        record(doc.id, doc.model_dump(mode="json", exclude={"source_reference_ids"}))
    for span in data.evidence_spans:
        record(span.id, span, [span.document_id])
    for time in data.source_times:
        record(stable_id("time", time), time, [time.evidence_span_id or ""])
    for mention in data.mentions:
        record(mention.id, mention, [mention.evidence_span_id])
    for entity in data.entities:
        record(entity.id, entity, entity.mention_ids)
    for claim in data.claims:
        refs = list(claim.evidence_span_ids)
        refs.extend(t.evidence_span_id for t in claim.temporal if t.evidence_span_id)
        refs.extend(k for p in claim.participants for k in (p.entity_id, p.mention_id) if k)
        record(claim.id, claim, refs)
    for event in data.events:
        record(event.id, event, (*event.claim_ids, *event.participant_entity_ids))
    for edge in data.relationships:
        record(edge.id, edge, (*edge.supporting_claim_ids, *edge.opposing_claim_ids))
    for item in data.review_items:
        record(item.id, item, (*item.target_ids, *item.evidence_span_ids))
    return result


def _sources(data: CaseData) -> Counter[tuple[str, str]]:
    return Counter((s.filename, s.content_sha256) for s in data.source_references)


def _build(data: CaseData) -> tuple[object, ...]:
    manifest = data.report.manifest
    return (
        data.schema_version,
        data.config,
        manifest.identity_policy,
        manifest.config_fingerprint,
        manifest.docchrono_version,
        manifest.adapter_versions,
        manifest.model_versions,
        manifest.dependency_versions,
        data.report.complete,
        sorted((f.stage, f.code) for f in data.report.failures),
    )


def revision_id(data: CaseData) -> str:
    return stable_id(
        "revision",
        data.parent_revision,
        sorted(_sources(data).elements()),
        _build(data),
        _fingerprints(data),
        [d.id for d in data.review_decisions],
        data.transfers,
    )


def _keys(data: CaseData, kind: Kind) -> dict[str, tuple[str, ...]]:
    if kind == "entity":
        return {e.id: e.mention_ids for e in data.entities}
    if kind == "event":
        return {e.id: e.claim_ids for e in data.events}
    names = {s.id: s.filename for s in data.source_references}
    files = {d.id: tuple(names[k] for k in d.source_reference_ids) for d in data.documents}
    if kind == "document":
        return files
    by_span = {s.id: files[s.document_id] for s in data.evidence_spans}
    return {
        c.id: tuple(
            stable_id("possible", name, c.kind, c.predicate, sorted(p.role for p in c.participants))
            for span in c.evidence_span_ids
            for name in by_span[span]
        )
        for c in data.claims
    }


def _links(
    kind: Kind, old: CaseData, new: CaseData, before: dict[str, str], after: dict[str, str]
) -> Iterable[LineageLink]:
    left, right = _keys(old, kind), _keys(new, kind)
    for key in sorted(left.keys() & right.keys()):
        del left[key], right[key]
        yield LineageLink(
            kind=kind,
            previous=(key,),
            current=(key,),
            relation="unchanged" if before[key] == after[key] else "replaced",
        )
    members: dict[str, set[str]] = defaultdict(set)
    records = left | right
    for key, tokens in records.items():
        for token in tokens:
            members[token].add(key)
    seen: set[str] = set()
    for key in sorted(records):
        if key in seen:
            continue
        pending = {key}
        component: set[str] = set()
        while pending:
            current = pending.pop()
            component.add(current)
            for token in records[current]:
                pending.update(members.pop(token, set()) - component)
        seen.update(component)
        previous = tuple(sorted(component.intersection(left)))
        current_ids = tuple(sorted(component.intersection(right)))
        if not previous:
            relation = "added"
        elif not current_ids:
            relation = "removed"
        elif len(previous) == len(current_ids) == 1:
            relation = "replaced"
        elif kind in {"claim", "document"} or min(len(previous), len(current_ids)) > 1:
            relation = "ambiguous"
        else:
            relation = "merged" if len(current_ids) == 1 else "split"
        yield LineageLink(kind=kind, previous=previous, current=current_ids, relation=relation)


def _versions(old: CaseData, new: CaseData) -> tuple[set[str], set[str], bool]:
    a, b = old.report.manifest, new.report.manifest
    changed = {
        k
        for k in a.adapter_versions.keys() | b.adapter_versions.keys()
        if a.adapter_versions.get(k) != b.adapter_versions.get(k)
    }
    policy = (
        old.config != new.config
        or a.identity_policy != b.identity_policy
        or (a.config_fingerprint != b.config_fingerprint or "docchrono.entity-resolver" in changed)
    )
    parsers = {d.parser_name for d in (*old.documents, *new.documents)}
    parsers.update(("text", "markdown", "python-docx", "pdfplumber", "stdlib-email"))
    extractors = changed - parsers - {"docchrono.entity-resolver"}
    if a.model_versions != b.model_versions:
        extractors.add("model versions")
    if a.docchrono_version != b.docchrono_version:
        extractors.add("DocChrono version")
    if a.dependency_versions != b.dependency_versions:
        extractors.add("dependencies")
    return changed & parsers, extractors, policy


def _pending(data: CaseData) -> set[str]:
    return {
        i.target_ids[0]
        for i in ReviewBook(data).pending
        if i.kind in {"revalidation", "stale_decision"}
    }


def compare(old: CaseData, new: CaseData) -> CaseDifference:
    before, after = _fingerprints(old), _fingerprints(new)
    kinds: tuple[Kind, ...] = ("document", "entity", "claim", "event")
    links = tuple(link for kind in kinds for link in _links(kind, old, new, before, after))
    a, b = _sources(old), _sources(new)
    added = Counter(name for name, _ in (b - a).elements())
    removed = Counter(name for name, _ in (a - b).elements())
    replaced = added & removed
    parsers, extractors, policy = _versions(old, new)
    parsers.update(d.id for d in new.documents if d.id in before and before[d.id] != after[d.id])

    def calendar(data: CaseData) -> dict[str, tuple[str, ...]]:
        return {
            c.id: tuple(
                sorted(
                    t.model_dump_json(exclude={"evidence_span_id", "anchor_raw_span"})
                    for t in c.temporal
                )
            )
            for c in data.claims
        }

    old_dates, new_dates = calendar(old), calendar(new)
    dates = tuple(
        link.current[0]
        for link in links
        if link.kind == "claim"
        and link.relation == "replaced"
        and old_dates[link.previous[0]] != new_dates[link.current[0]]
    )
    old_review = {d.id for d in old.review_decisions}
    new_review = {d.id for d in new.review_decisions}
    pending = _pending(new)
    old_items = {i.id for i in old.review_items}
    return CaseDifference(
        changed=(
            a != b
            or before != after
            or _build(old) != _build(new)
            or old_review != new_review
            or _pending(old) != pending
        ),
        added_sources=tuple(sorted((added - replaced).elements())),
        removed_sources=tuple(sorted((removed - replaced).elements())),
        changed_sources=tuple(sorted(replaced.elements())),
        parser_changes=tuple(sorted(parsers)),
        extractor_changes=tuple(sorted(extractors)),
        policy_changed=policy,
        added_claims=tuple(sorted(c.id for c in new.claims if c.id not in before)),
        added_events=tuple(sorted(e.id for e in new.events if e.id not in before)),
        changed_dates=dates,
        opposing_added=tuple(
            sorted(
                i.id
                for i in new.review_items
                if i.kind == "opposing_claims" and i.id not in old_items
            )
        ),
        review_changes=tuple(sorted(old_review ^ new_review)),
        revalidation=tuple(sorted(pending)),
        links=links,
    )


def _dependencies(decision: ReviewDecision, data: CaseData) -> set[str]:
    required = set(decision.target_ids)
    if decision.action == ReviewAction.LINK_SOURCES:
        required.add(str(decision.payload["earlier"]))
    if decision.action in {ReviewAction.ADD_CLAIM, ReviewAction.CORRECT_CLAIM}:
        for draft in drafts(decision):
            required.add(draft.span.document_id)
            required.update(p.mention_id for p in draft.participants if p.mention_id)
            required.update(
                t.evidence_span_id
                for t in draft.temporal
                if t.evidence_span_id and t.evidence_span_id != draft.span.id
            )
    required.update(e.id for e in data.entities if required.intersection(e.mention_ids))
    return required


def revise(parent: CaseData, fresh: CaseData) -> CaseData:
    if fresh.review_decisions or fresh.parent_revision or fresh.migrated_from:
        raise ReviewDecisionError("select a fresh, unreviewed build as the new case")
    if is_sanitized_case(parent) or is_sanitized_case(fresh):
        raise ReviewDecisionError("rebasing requires full case text")
    engine = ReviewEngine()
    base = parent.review_base or parent
    reason = ""
    if not parent.report.complete or not fresh.report.complete:
        reason = "Incomplete processing. Check missing or failed sources."
    elif parent.migrated_from or _build(parent) != _build(fresh):
        reason = "Schema, policy, parser, extractor or dependency version changed."
    pending = _pending(parent)
    transfers = [
        t for t in parent.transfers if t.decision_id is None and t.previous_decision_id in pending
    ]
    revision = revision_id(parent)
    result = fresh.model_copy(update={"parent_revision": revision, "transfers": tuple(transfers)})
    active = {d.id for d in ReviewBook(parent).effective}
    previous = base
    for index, decision in enumerate(parent.review_decisions):
        historical = index < base.historical_decisions
        if decision.action == ReviewAction.ACKNOWLEDGE or not (
            historical or decision.id in active or decision.id in parent.stale_decisions
        ):
            continue
        carried = None
        problem = reason
        if decision.id in parent.stale_decisions:
            problem = "A previous decision lost its subject."
        if not problem:
            left, right = _fingerprints(previous), _fingerprints(result)
            required = _dependencies(decision, previous) | _dependencies(decision, result)
            candidate = create_decision(
                decision.action,
                decision.target_ids,
                payload=decision.payload,
                reason=decision.reason,
                actor=decision.actor,
                recorded_at=decision.recorded_at,
            )
            try:
                previous = engine.apply(previous, (distinguish_pending(previous, candidate),))
                if any(k not in left or left[k] != right.get(k) for k in required):
                    problem = "Target, evidence, identity membership or interpretation changed."
                else:
                    candidate = distinguish_pending(result, candidate)
                    result = engine.apply(result, (candidate,))
                    carried = candidate.id
            except ReviewDecisionError:
                problem = "A prerequisite decision could not be replayed."
        transfers.append(
            Transfer(
                previous_decision_id=decision.id,
                decision_id=carried,
                action=decision.action,
                previous_targets=decision.target_ids,
                reason=problem or "Unchanged evidence and policy.",
            )
        )
    checkpoint = fresh.model_copy(
        update={
            "parent_revision": revision,
            "lineage": compare(parent, result).links,
            "transfers": tuple(transfers),
        }
    )
    return engine.replay(checkpoint, result.review_decisions)
