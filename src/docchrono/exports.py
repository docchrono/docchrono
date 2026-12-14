"""Portable presentation reports. Use Case.save for lossless machine interchange."""

from __future__ import annotations

import csv
import json
import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from html import escape
from io import StringIO
from pathlib import PureWindowsPath

from docchrono.case import Case
from docchrono.domain import Claim, ReviewAction, ReviewItem
from docchrono.domain.models import ordered_time

_FIELDS = [
    "record",
    "revision",
    "schema",
    "processing",
    "pending",
    "quotes",
    "event_id",
    "claim_id",
    "title",
    "predicate",
    "kind",
    "participants",
    "polarity",
    "modality",
    "original_time",
    "start",
    "end",
    "precision",
    "timezone",
    "times",
    "document_id",
    "sources",
    "source_relation",
    "evidence_id",
    "raw_start",
    "raw_end",
    "page",
    "paragraph",
    "field",
    "quote",
    "status",
    "basis",
    "decision_id",
    "reason",
    "opposing_claims",
    "flags",
    "targets",
    "note",
    "actor",
    "recorded_at",
]


def preview(case: Case, *, include_quotes: bool = False) -> dict[str, object]:
    """Describe disclosure without echoing the source into a terminal or log."""
    return {
        "fields": _FIELDS.copy(),
        "quotes": "included" if include_quotes else "omitted",
        "processing": "complete" if case.report.complete else "incomplete",
        "documents": len(case.documents),
        "sources": len(case.source_references),
        "claims": len(case.claims),
        "pending": len(case.review.pending),
        "sensitive": [
            "Filenames and identifiers",
            "Participant names, descriptions and dates",
            "Review decisions, reasons, notes, reviewer names and timestamps",
            *(["Selected evidence quotations"] if include_quotes else []),
        ],
        "omits": ["Absolute source paths", "Full document bodies", "Parser metadata"],
    }


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _display(value: int | None) -> str:
    return "" if value is None else str(value)


def ordered_claims(case: Case) -> list[Claim]:
    def order(claim: Claim) -> tuple[bool, str, str]:
        start = min(
            (ordered_time(t.start) for t in claim.temporal if t.resolved and t.start), default=""
        )
        return (not start, start, claim.id)

    return sorted(case.claims, key=order)


def participant_names(case: Case) -> dict[str, str]:
    names = {e.id: e.canonical_name for e in case.entities}
    names.update({m.id: m.text for m in case.mentions})
    return names


def claim_title(claim: Claim, names: dict[str, str]) -> str:
    def first(*roles: str) -> str:
        for p in claim.participants:
            if p.role in roles:
                return p.literal or names.get(p.mention_id or p.entity_id or "", "")
        return ""

    subject = first("actor", "source")
    detail = first("object", "target", "address", "beneficiary") or first("description")
    verb = claim.predicate.replace("_", " ").capitalize()
    if claim.polarity == "NEGATED":
        verb = "Did not approve" if claim.predicate == "APPROVED" else f"Negated · {verb}"
    elif claim.polarity == "UNKNOWN":
        verb = f"Unknown polarity · {verb}"
    if claim.modality != "ASSERTED":
        verb = f"{claim.modality.capitalize()} · {verb}"
    return " · ".join(part for part in (subject, verb, detail) if part)


def _rows(case: Case, quotes: bool) -> Iterator[dict[str, str]]:
    sources = {s.id: PureWindowsPath(s.filename).name for s in case.source_references}
    files = {
        d.id: _json(sorted(sources[k] for k in d.source_reference_ids)) for d in case.documents
    }
    spans = {s.id: s for s in case.evidence_spans}
    people = participant_names(case)
    events = {claim_id: e for e in case.events for claim_id in e.claim_ids}
    book = case.review
    decisions = {d.id: d for d in book.decisions}
    active = {d.id for d in book.effective}
    relations = {
        d.target_ids[0]: f"{d.payload['relation']} {d.payload['earlier']}"
        for d in book.effective
        if d.action == ReviewAction.LINK_SOURCES
    }
    statuses = book.interpretations
    issues: dict[str, set[str]] = defaultdict(set)
    opposing: dict[str, list[str]] = defaultdict(list)
    for item in book.items:
        if item.kind == "opposing_claims":
            for target in item.target_ids:
                opposing[target].extend(k for k in item.target_ids if k != target)
    for item in book.pending:
        for target in item.target_ids:
            issues[target].add(_issue_name(item))

    for claim in ordered_claims(case):
        event = events.get(claim.id)
        status = statuses[claim.id]
        decision = decisions.get(status.decision_id or "")
        flags = set(issues.get(claim.id, ()))
        roles: list[dict[str, str]] = []
        for p in claim.participants:
            flags.update(issues.get(p.mention_id or "", ()))
            roles.append(
                {
                    "role": p.role,
                    "value": p.literal or people.get(p.mention_id or p.entity_id or "", ""),
                    "entity": p.entity_id or "",
                    "mention": p.mention_id or "",
                }
            )
        if not claim.temporal:
            flags.add("undated")
        if any(not t.resolved for t in claim.temporal):
            flags.add("unresolved time")
        if any(t.resolved and t.end and t.end != t.start for t in claim.temporal):
            flags.add("interval")
        title = claim_title(claim, people)
        for key in claim.evidence_span_ids:
            span = spans[key]
            yield {
                "record": "claim",
                "event_id": event.id if event else "",
                "claim_id": claim.id,
                "title": title,
                "predicate": claim.predicate,
                "kind": claim.kind,
                "participants": _json(roles),
                "polarity": claim.polarity,
                "modality": claim.modality,
                "original_time": " | ".join(t.original_text for t in claim.temporal),
                "start": " | ".join(t.start or "" for t in claim.temporal),
                "end": " | ".join(t.end or "" for t in claim.temporal),
                "precision": " | ".join(t.precision for t in claim.temporal),
                "timezone": " | ".join(t.timezone or t.source_offset or "" for t in claim.temporal),
                "times": _json(
                    [t.model_dump(mode="json", exclude_none=True) for t in claim.temporal]
                ),
                "document_id": span.document_id,
                "sources": files[span.document_id],
                "source_relation": relations.get(span.document_id, ""),
                "evidence_id": span.id,
                "raw_start": str(span.raw_start),
                "raw_end": str(span.raw_end),
                "page": _display(span.page),
                "paragraph": _display(span.paragraph),
                "field": span.field or "",
                "quote": span.quote if quotes else "",
                "status": status.state,
                "basis": status.basis,
                "decision_id": status.decision_id or "",
                "reason": status.reason or "",
                "opposing_claims": " ".join(opposing[claim.id]),
                "flags": ", ".join(sorted(flags)),
                "targets": " ".join(decision.target_ids) if decision else "",
            }
    for time in case.source_times:
        span = spans[time.evidence_span_id or ""]
        yield {
            "record": "source_time",
            "document_id": span.document_id,
            "sources": files[span.document_id],
            "evidence_id": span.id,
            "raw_start": str(span.raw_start),
            "raw_end": str(span.raw_end),
            "flags": time.time_role,
            "original_time": time.original_text,
            "start": time.start or "",
            "end": time.end or "",
            "precision": time.precision,
            "timezone": time.timezone or time.source_offset or "",
            "times": _json([time.model_dump(mode="json", exclude_none=True)]),
            "quote": span.quote if quotes else "",
        }
    for result in case.report.documents:
        failures = [f"{f.stage} {f.code}" for f in result.failures]
        yield {
            "record": "source",
            "document_id": result.document_id or "",
            "sources": sources[result.source_reference_id],
            "source_relation": relations.get(result.document_id or "", ""),
            "flags": ", ".join([result.interpretation, *failures]),
            "evidence_id": " ".join(result.abstention_span_ids),
        }
    for failure in case.report.failures:
        yield {"record": "failure", "flags": f"{failure.stage} {failure.code}"}
    for item, outcome in zip(book.items, book.outcomes, strict=True):
        yield {
            "record": "review_item",
            "flags": _issue_name(item),
            "targets": " ".join(item.target_ids),
            "reason": item.reason,
            "decision_id": outcome.decision_id or "",
            "status": outcome.state,
            "evidence_id": " ".join(item.evidence_span_ids),
        }
    for index, d in enumerate(book.decisions):
        state = "historical" if index < case.data.historical_decisions else "inactive"
        if d.id in active:
            state = "active"
        elif d.id in case.data.stale_decisions:
            state = "needs_revalidation"
        note = d.action == ReviewAction.NOTE
        yield {
            "record": "reviewer_note" if note else "decision",
            "basis": d.action,
            "status": state,
            "decision_id": d.id,
            "reason": d.reason or "",
            "actor": d.actor or "",
            "recorded_at": d.recorded_at.isoformat() if d.recorded_at else "",
            "note": str(d.payload["text"]) if note else "",
            "targets": " ".join(d.target_ids),
            "flags": str(d.payload.get("assessment") or d.payload.get("relation") or ""),
        }


def _issue_name(item: ReviewItem) -> str:
    return "unresolved identity" if item.kind == "entity_merge_candidate" else item.kind


def _cell(value: str) -> str:
    for char in unicodedata.normalize("NFKC", value):
        if char in "=+-@\t\r\n":
            return "'" + value
        if not char.isspace() and unicodedata.category(char) not in {"Cf", "Cc"}:
            break
    return value


def export_csv(case: Case, *, include_quotes: bool = False) -> str:
    stream = StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(_FIELDS)
    common = {
        "revision": case.revision_id,
        "schema": case.data.schema_version,
        "processing": "complete" if case.report.complete else "incomplete",
        "pending": str(len(case.review.pending)),
        "quotes": "included" if include_quotes else "omitted",
    }
    for row in _rows(case, include_quotes):
        writer.writerow(_cell(row.get(k, common.get(k, ""))) for k in _FIELDS)
    return stream.getvalue()


_STYLE = """
:root {color:#183039;background:#f6f7f4;font:16px/1.5 system-ui,sans-serif}
body {max-width:68rem;margin:auto;padding:2rem 5vw 5rem}
h1,h2 {font-family:Georgia,serif;font-weight:500;line-height:1.2}
h1 {font-size:clamp(2rem,6vw,3.5rem);margin:.4em 0}
h2 {font-size:1.8rem;margin:1.5em 0 .7em}
header {border-top:.3rem solid #167265;padding-top:1rem}
a {color:#006d5f;text-underline-offset:.15em}
article, table {background:white;border:1px solid #cad6d2;overflow-wrap:anywhere}
article {padding:1rem 1.4rem;margin-bottom:1rem;break-inside:avoid}
h3 {margin:.4rem 0}
blockquote {margin:1rem 0;border-left:.24rem solid #398979;padding:.6rem 1rem;
white-space:pre-wrap;background:#eef6f2}
table {border-collapse:collapse;width:100%;text-align:left}
td,th {padding:.55rem;border-bottom:1px solid #dbe2de;vertical-align:top}
dt {font-weight:600} dd {margin:0}
dl {display:grid;grid-template-columns:minmax(7rem,20%) 1fr;gap:.4rem 1rem;font-size:.9rem}
small {font-size:.85rem;color:#3b595a} :target{outline:2px solid #167265}
@media screen and (max-width:36rem) {
  thead {position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
  table,tbody,tbody tr,td,dl {display:block}
  td {border:0;padding:.2rem .85rem}
  tbody tr {padding:.65rem 0}
  tbody tr+tr {border-top:1px solid #cad6d2}
  td:first-child {font-weight:600}
  td:last-child {font-size:.9rem;color:#3b595a}
  dt {margin-top:.65rem}
  article {padding:.85rem}
}
@media print {body{padding:0} article{break-inside:auto} a{color:inherit}}
"""


def _details(row: dict[str, str], skip: set[str]) -> str:
    return (
        "<dl>"
        + "".join(
            f"<dt>{key.replace('_', ' ').capitalize()}</dt><dd>{escape(value)}</dd>"
            for key, value in row.items()
            if value and key not in skip
        )
        + "</dl>"
    )


def export_html(case: Case, *, include_quotes: bool = False) -> str:
    """An offline index and evidence register. Only local numeric anchors are links."""
    state = "Complete processing" if case.report.complete else "Incomplete processing"
    disclosure = "included" if include_quotes else "omitted"
    index: list[str] = []
    entries: list[str] = []
    history: list[str] = []
    for row in _rows(case, include_quotes):
        if row["record"] != "claim":
            title = row["record"].replace("_", " ").capitalize()
            history.append(f"<article><h3>{title}</h3>{_details(row, {'record'})}</article>")
            continue
        n = len(index) + 1
        title = escape(row["title"])
        date = escape(row["start"] or row["original_time"] or "Undated")
        if row["end"] and row["end"] != row["start"]:
            date += " to " + escape(row["end"])
        status = escape(row["status"])
        scope = f"{escape(row['polarity'])} · {escape(row['modality'])}"
        index.append(
            f'<tr><td>{date}</td><td><a href="#entry-{n}">{title}</a><br>'
            f"<small>{scope}</small></td><td>{status}<br>{escape(row['flags'])}</td></tr>"
        )
        excerpt = f"<blockquote>{escape(row['quote'])}</blockquote>" if include_quotes else ""
        details = _details(row, {"title", "quote", "record"})
        entries.append(
            f'<article id="entry-{n}"><small>{date} · {status}</small><h3>{title}</h3>'
            f'{scope}{excerpt}{details}<a href="#index">Back to chronology</a></article>'
        )
    chronology = (
        "<table><thead><tr><th>Claimed time</th><th>Interpretation</th><th>Review</th>"
        "</tr></thead><tbody>" + "".join(index) + "</tbody></table>"
        if index
        else "<p>No claims were extracted or added. Inspect the source register.</p>"
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DocChrono · Chronology and evidence</title><style>{_STYLE}</style></head>
<body><header><strong>DocChrono</strong> · {case.revision_id} ·
Schema {escape(case.data.schema_version)}
<h1>Chronology and evidence</h1>
<p><strong>{state}</strong> · {len(case.documents)} unique documents ·
{len(case.source_references)} source files · {len(case.review.pending)} pending reviews</p>
<p>Evidence quotations {disclosure}. Names, descriptions, dates and reviewer notes may be
sensitive. Check sharing permission before distribution.</p></header>
<main><h2 id="index">Interpretations</h2>
<p>Each row cites one passage for a claim. Repeated copies do not establish independent support.
Review concerns the reading of a source. Source authenticity and the event itself remain unverified.
Automatic inclusion follows a score threshold. Overlapping periods have no implied order.</p>
{chronology}<p><a href="#register">Source register and review history</a></p>
<h2>Evidence</h2>{"".join(entries)}
<h2 id="register">Source register and review history</h2>
<p>Source results describe the initial build. Reviewer notes are separate from cited claims.</p>
{"".join(history)}</main></body></html>
"""
