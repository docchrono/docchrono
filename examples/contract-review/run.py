"""Reproduce the fictional review in a new output directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from docchrono import Case
from docchrono.domain import ClaimParticipant, ReviewDecision, TemporalExpression, TemporalPrecision
from docchrono.exports import export_csv, export_html
from docchrono.review import ClaimDraft

ROOT = Path(__file__).resolve().parent


def apply(case: Case, decision: ReviewDecision) -> Case:
    return case.review.apply(decision.model_copy(update={"actor": "Scripted walkthrough"}))


def review(case: Case) -> Case:
    approval = next(
        c for c in case.claims if c.predicate == "APPROVED" and c.polarity == "AFFIRMED"
    )
    opposition = next(item for item in case.review.pending if item.kind == "opposing_claims")
    earlier = case.evidence(approval)[0].document_id
    correction = next(d for d in case.documents if "A second signature" in d.raw_text)
    case = apply(
        case,
        case.review.link_sources(
            correction.id,
            earlier,
            "revision_of",
            reason="The later minutes identify a correction. Retain both accounts.",
        ),
    )
    case = apply(case, case.review.accept(approval.id, reason="The minutes state approval."))
    case = apply(
        case,
        case.review.assess(
            opposition.id,
            "potentially_conflicting",
            reason="Same printed contract number, day and name. Signer identity remains uncertain.",
        ),
    )
    payment = next(c for c in case.claims if c.predicate == "PAID")
    citation = case.evidence(payment)[0]
    ledger = next(d for d in case.documents if d.id == citation.document_id)
    text = ledger.raw_text
    deposit = case.review.select(
        ledger.id, citation.raw_start, text.index("entry.") + len("entry.")
    )
    corrected = ClaimDraft(
        span=deposit,
        predicate="DEPOSIT_PAID",
        participants=tuple(p.model_copy(update={"entity_id": None}) for p in payment.participants),
        temporal=payment.temporal,
    )
    case = apply(
        case,
        case.review.correct_claim(
            payment.id, corrected, reason="The next sentence limits the entry to a deposit."
        ),
    )
    start = text.index("The balance cleared")
    evidence = case.review.select(ledger.id, start, text.index("2026.", start) + len("2026."))
    settlement = ClaimDraft(
        span=evidence,
        predicate="SETTLED",
        participants=(ClaimParticipant(role="object", literal="The balance"),),
        temporal=(
            TemporalExpression(
                original_text="March 11, 2026",
                start="2026-03-11",
                precision=TemporalPrecision.DAY,
                resolved=True,
            ),
        ),
    )
    case = apply(case, case.review.add_claim(settlement, reason="The ledger records clearance."))
    return apply(
        case,
        case.review.note(
            ledger.id, "Obtain independent confirmation of settlement before closing the file."
        ),
    )


def run(output: Path) -> dict[str, object]:
    initial = Case.build(ROOT / "inputs", strict=True)
    checked = review(initial)
    output.mkdir(parents=True, exist_ok=False)
    initial.save(output / "opening.json")
    reopened = Case.load(checked.save(output / "reviewed.json"))
    if reopened.data != checked.data:
        raise RuntimeError("Reopened records differ from the reviewed case")
    (output / "chronology.csv").write_bytes(export_csv(reopened, include_quotes=True).encode())
    (output / "chronology.html").write_bytes(export_html(reopened, include_quotes=True).encode())
    return {
        "files": len(initial.source_references),
        "unique_documents": len(initial.documents),
        "opening_claims": len(initial.claims),
        "opening_events": len(initial.events),
        "review_actions": len(reopened.review_decisions),
        "claims_with_history": len(reopened.claims),
        "final_events": len(reopened.events),
        "pending": len(reopened.review.pending),
        "settlement_date": next(
            c.temporal[0].start for c in reopened.claims if c.predicate == "SETTLED"
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new directory outside inputs")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to((ROOT / "inputs").resolve()):
        parser.error("choose a directory outside inputs")
    try:
        print(json.dumps(run(args.output), indent=2, sort_keys=True))
    except FileExistsError:
        parser.error("choose a new directory to preserve your previous work")
