from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import normalize

from docchrono import Case
from docchrono.domain import Claim, ClaimKind, Document, DocumentFailureCode, EvidenceSpan
from docchrono.errors import BuildFailed
from docchrono.ingestion import Ingestor

from .fixtures import FixtureCase, GoldEvent

OMISSIONS = (
    "Semantic-support judgments need an independent reviewer and are not scored.",
    "Review burden, workflow completion effort, and alternative workflows need a pilot.",
    "Identity scores use only explicitly labeled mentions. Unmapped mentions remain visible.",
)


@dataclass(frozen=True, slots=True)
class Span:
    source: str
    start: int
    end: int

    def overlaps(self, other: Span, *, strict: bool) -> bool:
        if self.source != other.source:
            return False
        if strict:
            return self == other
        intersection = min(self.end, other.end) - max(self.start, other.start)
        union = max(self.end, other.end) - min(self.start, other.start)
        return intersection > 0 and 2 * intersection >= union


@dataclass(frozen=True, slots=True)
class Expected:
    source: str
    event: GoldEvent
    span: Span | None


@dataclass(frozen=True, slots=True)
class Proposed:
    claim: Claim
    spans: tuple[Span, ...]


def _agrees(gold: Expected, candidate: Proposed, *, strict: bool) -> bool:
    return (
        gold.event.predicate == candidate.claim.predicate
        and gold.span is not None
        and any(gold.span.overlaps(span, strict=strict) for span in candidate.spans)
    )


def match(expected: list[Expected], proposed: list[Proposed], *, strict: bool) -> dict[int, int]:
    """Find a maximum one-to-one matching, with a stable input-order tie break."""
    edges = [
        [
            index
            for index, candidate in enumerate(proposed)
            if _agrees(gold, candidate, strict=strict)
        ]
        for gold in expected
    ]
    owner: dict[int, int] = {}

    def assign(gold: int, visited: set[int]) -> bool:
        for candidate in edges[gold]:
            if candidate in visited:
                continue
            visited.add(candidate)
            if candidate not in owner or assign(owner[candidate], visited):
                owner[candidate] = gold
                return True
        return False

    for gold in range(len(expected)):
        assign(gold, set())
    return {gold: candidate for candidate, gold in sorted(owner.items())}


def _surface(text: str) -> str:
    return " ".join(normalize("NFKC", text).casefold().split())


def _locate(source: str, doc: Document | None, quote: str) -> Span | None:
    if doc is None:
        return None
    start = doc.raw_text.find(quote)
    if start < 0 or doc.raw_text.find(quote, start + 1) >= 0:
        raise ValueError(
            f"{source} gold quote is absent or ambiguous in loader raw text: {quote!r}"
        )
    return Span(source, start, start + len(quote))


def _valid_span(span: EvidenceSpan, document: Document | None) -> bool:
    if (
        document is None
        or not 0 <= span.raw_start < span.raw_end <= len(document.raw_text)
        or document.raw_text[span.raw_start : span.raw_end] != span.quote
    ):
        return False
    start, end = span.normalized_start, span.normalized_end
    return (start is None and end is None) or (
        start is not None
        and end is not None
        and 0 <= start < end <= len(document.normalized_text)
        and document.normalized_to_raw[start] == span.raw_start
        and document.normalized_to_raw[end] == span.raw_end
    )


def _location(span: Span) -> dict[str, object]:
    return {"source": span.source, "start": span.start, "end": span.end}


def _rate(correct: int, total: int) -> dict[str, int | float | None]:
    return {
        "count": correct,
        "total": total,
        "rate": round(correct / total, 6) if total else None,
    }


@dataclass(slots=True)
class CaseScore:
    counts: Counter[str] = field(default_factory=Counter[str])
    errors: list[dict[str, object]] = field(default_factory=list[dict[str, object]])
    environment: dict[str, object] = field(default_factory=dict[str, object])

    def metrics(self) -> dict[str, object]:
        counts = self.counts
        return {
            "documents": {
                name: counts[f"document.{name}"]
                for name in ("full", "partial", "failed", "unsupported")
            },
            "events": {
                label: {
                    "precision": _rate(counts[f"matched.{label}"], counts["events.proposed"]),
                    "recall": _rate(counts[f"matched.{label}"], counts["events.gold"]),
                }
                for label in ("strict", "relaxed")
            },
            "unresolved_event_labels": counts["events.unresolved"],
            "unscored_proposals": counts["events.unscored"],
            "controls": {
                "negative": counts["control.negative"],
                "failed_negative": counts["control.negative_failed"],
                "unprocessed_negative": counts["control.negative_unprocessed"],
                "unprocessed": counts["control.unprocessed"],
                "unexpected_full": counts["control.unprocessed_failed"],
            },
            "attributes_on_relaxed_matches": {
                attr: {
                    value: _rate(counts[f"{attr}.{value}.correct"], counts[f"{attr}.{value}.total"])
                    for value in sorted(
                        key.rsplit(".", 1)[0].split(".", 1)[1]
                        for key in counts
                        if key.startswith(f"{attr}.") and key.endswith(".total")
                    )
                }
                for attr in ("roles", "time", "polarity", "modality")
            },
            "evidence_integrity": _rate(counts["evidence.valid"], counts["evidence.total"]),
            "identity": {
                "labeled_mentions": counts["identity.labeled"],
                "mapped_mentions": counts["identity.mapped"],
                "distinct_pairs": counts["identity.distinct_pairs"],
                "same_pairs": counts["identity.same_pairs"],
                "false_merge": _rate(
                    counts["identity.false_merge"], counts["identity.distinct_mapped"]
                ),
                "false_split": _rate(
                    counts["identity.false_split"], counts["identity.same_mapped"]
                ),
                "mixed_clusters": counts["identity.mixed_clusters"],
            },
        }


def _identity(
    fixture: FixtureCase,
    case: Case | None,
    docs: dict[str, Document],
    spans: dict[str, Span],
    score: CaseScore,
) -> None:
    entities = case.entities if case is not None else ()
    cluster = {id_: entity.id for entity in entities for id_ in entity.mention_ids}
    clusters: dict[Span, set[str]] = defaultdict(set)
    for mention in case.mentions if case is not None else ():
        position = spans.get(mention.evidence_span_id)
        if position is not None and mention.id in cluster:
            clusters[position].add(cluster[mention.id])
    labels: list[tuple[str, str | None]] = []
    referents_by_cluster: dict[str, set[str]] = defaultdict(set)
    for source in fixture.sources:
        for label in source.identities:
            position = _locate(source.id, docs.get(source.id), label.quote)
            ids = clusters.get(position, set[str]()) if position is not None else set[str]()
            resolved = next(iter(ids)) if len(ids) == 1 else None
            labels.append((label.referent, resolved))
            if resolved is not None:
                referents_by_cluster[resolved].add(label.referent)
            else:
                score.errors.append(
                    {"kind": "unmapped_identity", "source": source.id, "referent": label.referent}
                )
    score.counts["identity.labeled"] += len(labels)
    score.counts["identity.mapped"] += sum(value is not None for _, value in labels)
    for (left, left_id), (right, right_id) in combinations(labels, 2):
        kind = "same" if left == right else "distinct"
        score.counts[f"identity.{kind}_pairs"] += 1
        if left_id is None or right_id is None:
            continue
        score.counts[f"identity.{kind}_mapped"] += 1
        if left == right and left_id != right_id:
            score.counts["identity.false_split"] += 1
        elif left != right and left_id == right_id:
            score.counts["identity.false_merge"] += 1
    for referents in sorted(sorted(values) for values in referents_by_cluster.values()):
        if len(referents) > 1:
            score.counts["identity.mixed_clusters"] += 1
            score.errors.append({"kind": "mixed_identity_cluster", "referents": referents})


def _attributes(
    gold: Expected, candidate: Proposed, surfaces: dict[str, str], score: CaseScore
) -> None:
    event, claim = gold.event, candidate.claim
    roles = Counter((part.role, _surface(part.text)) for part in event.roles)
    proposed_roles = Counter(
        (part.role, _surface(part.literal or surfaces.get(part.mention_id or "", "")))
        for part in claim.participants
        if part.role != "description"
    )
    time = Counter((part.precision, part.start, part.end, part.timezone) for part in event.time)
    proposed_time = Counter(
        (part.precision, part.start, part.end, part.timezone) for part in claim.temporal
    )
    values = [
        ("roles", "all", roles == proposed_roles),
        ("time", "all", time == proposed_time),
        ("polarity", event.polarity.value, event.polarity == claim.polarity),
        ("modality", event.modality.value, event.modality == claim.modality),
    ]
    for precision in sorted({value[0] for value in time}):
        values.append(("time", precision.value, time == proposed_time))
    if not time:
        values.append(("time", "undated", not proposed_time))
    mismatches: set[str] = set()
    for attr, label, ok in values:
        score.counts[f"{attr}.{label}.total"] += 1
        score.counts[f"{attr}.{label}.correct"] += ok
        if not ok:
            mismatches.add(attr)
    if mismatches:
        score.errors.append(
            {
                "kind": "event_attribute_mismatch",
                "source": gold.source,
                "event": event.id,
                "attributes": sorted(mismatches),
            }
        )


def run_case(fixture: FixtureCase) -> CaseScore:
    score = CaseScore()
    with TemporaryDirectory(prefix="docchrono-bench-") as folder:
        paths = [Path(folder, source.filename) for source in fixture.sources]
        for path, source in zip(paths, fixture.sources, strict=True):
            path.write_bytes(source.text.encode("utf-8"))
        try:
            case = Case.build(paths)
            report = case.report
            references = case.source_references
        except BuildFailed as error:
            case = None
            report = error.report
            references = Ingestor().ingest(paths).source_references

    ids = {ref.filename: ref.id for ref in references}
    if case is not None:
        if report.failures:
            score.errors.append(
                {
                    "kind": "case_processing",
                    "codes": sorted({item.code.value for item in report.failures}),
                }
            )
    else:
        score.errors.append(
            {
                "kind": "case_build_failed",
                "codes": sorted({item.code.value for item in report.failures}),
            }
        )
    score.environment = {
        "docchrono_version": report.manifest.docchrono_version,
        "python_version": report.manifest.python_version,
        "platform": report.manifest.platform,
        "dependency_versions": dict(report.manifest.dependency_versions),
        "adapter_versions": dict(report.manifest.adapter_versions),
        "model_versions": dict(report.manifest.model_versions),
        "config_fingerprint": report.manifest.config_fingerprint,
    }

    results = {item.source_reference_id: item for item in report.documents}
    documents = {doc.id: doc for doc in case.documents} if case is not None else {}
    docs: dict[str, Document] = {}
    source_by_document: dict[str, str] = {}
    processing: dict[str, str] = {}
    for source in fixture.sources:
        result = results.get(ids.get(source.filename, ""))
        failures: set[DocumentFailureCode] = (
            {item.code for item in result.failures} if result is not None else set()
        )
        if result is not None and result.document_id is not None:
            document = documents.get(result.document_id)
            if document is not None:
                docs[source.id] = document
                source_by_document[document.id] = source.id
        if (
            result is not None
            and case is not None
            and result.completed_stage == report.requested_stage
            and result.succeeded
        ):
            status = "full"
        elif DocumentFailureCode.UNSUPPORTED_FORMAT in failures:
            status = "unsupported"
        elif result is not None and result.completed_stage is not None:
            status = "partial"
        else:
            status = "failed"
        processing[source.id] = status
        score.counts[f"document.{status}"] += 1
        if status != "full":
            score.errors.append(
                {
                    "kind": "document_processing",
                    "source": source.id,
                    "status": status,
                    "codes": sorted(code.value for code in failures),
                    "completed_stage": result.completed_stage if result is not None else None,
                }
            )
        if result is not None and result.warnings:
            score.errors.append(
                {"kind": "document_warnings", "source": source.id, "count": len(result.warnings)}
            )
        if source.control == "unprocessed":
            score.counts["control.unprocessed"] += 1
            score.counts["control.unprocessed_failed"] += status == "full"

    spans: dict[str, Span] = {}
    if case is not None:
        for span in case.evidence_spans:
            source_id = source_by_document.get(span.document_id)
            valid = source_id is not None and _valid_span(span, documents.get(span.document_id))
            score.counts["evidence.total"] += 1
            score.counts["evidence.valid"] += valid
            if valid and source_id is not None:
                spans[span.id] = Span(source_id, span.raw_start, span.raw_end)
            else:
                score.errors.append(
                    {"kind": "invalid_evidence_span", "source": source_id, "start": span.raw_start}
                )
    _identity(fixture, case, docs, spans, score)

    claims = case.claims if case is not None else ()
    for source in fixture.sources:
        if source.control not in ("no_events", "header_only"):
            continue
        score.counts["control.negative"] += 1
        score.counts["control.negative_unprocessed"] += processing[source.id] != "full"
        bad = sorted(
            {
                claim.predicate
                for claim in claims
                if (claim.kind == ClaimKind.EVENT or claim.predicate in source.forbidden_predicates)
                and any(
                    spans[key].source == source.id
                    for key in claim.evidence_span_ids
                    if key in spans
                )
            }
        )
        if bad:
            score.counts["control.negative_failed"] += 1
            score.errors.append(
                {"kind": "negative_control", "source": source.id, "predicates": bad}
            )
    candidates = sorted(
        [
            Proposed(claim, tuple(spans[id_] for id_ in claim.evidence_span_ids if id_ in spans))
            for claim in claims
            if claim.kind == ClaimKind.EVENT
        ],
        key=lambda item: (
            tuple((s.source, s.start, s.end) for s in item.spans),
            item.claim.predicate,
            item.claim.id,
        ),
    )
    gold = [
        Expected(source.id, event, _locate(source.id, docs.get(source.id), event.quote))
        for source in fixture.sources
        for event in source.events
    ]
    expected = [item for item in gold if item.event.status == "scored"]
    unresolved = [item for item in gold if item.event.status == "unresolved"]
    score.counts["events.unresolved"] += len(unresolved)
    for item in unresolved:
        score.errors.append(
            {"kind": "unresolved_label", "source": item.source, "event": item.event.id}
        )
    if unresolved:
        eligible = [
            candidate
            for candidate in candidates
            if not any(_agrees(gold, candidate, strict=False) for gold in unresolved)
            or any(_agrees(gold, candidate, strict=False) for gold in expected)
        ]
        score.counts["events.unscored"] += len(candidates) - len(eligible)
        candidates = eligible
    strict = match(expected, candidates, strict=True)
    relaxed = match(expected, candidates, strict=False)
    score.counts["events.proposed"] += len(candidates)
    score.counts["events.gold"] += len(expected)
    score.counts["matched.strict"] += len(strict)
    score.counts["matched.relaxed"] += len(relaxed)
    matched_candidates = set(relaxed.values())
    surfaces = {mention.id: mention.text for mention in case.mentions} if case is not None else {}
    for index, item in enumerate(expected):
        if index in relaxed:
            _attributes(item, candidates[relaxed[index]], surfaces, score)
        else:
            score.errors.append(
                {
                    "kind": "missed_event",
                    "source": item.source,
                    "event": item.event.id,
                    "predicate": item.event.predicate,
                }
            )
    for index, item in enumerate(candidates):
        if index not in matched_candidates:
            score.errors.append(
                {
                    "kind": "spurious_event",
                    "predicate": item.claim.predicate,
                    "evidence": [_location(span) for span in item.spans],
                }
            )
    return score
