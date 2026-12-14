# Review and revise a chronology

This guide uses the [fictional contract case](../examples/contract-review/) from the
0.2 development checkout. Keep the original documents, opening case and later copies
in separate locations under your control.

## Read what the case says

1. Check processing completeness before using the chronology. Open **Sources** for
   copied files, document dates, unattached expressions, skipped passages and failures.
   A processed document can contain no recognized events.
2. The browser's **Chronology** lists claims, including denials and earlier interpretations.
   The Python timeline and CLI `timeline` show the derived **events**. A denial can be
   material to the case without describing an occurrence to place on that timeline.
3. Select a row to see the passage in context. Search by participant, source or review status.
   Use **Filters** for calendar dates and unresolved issues. Clear date filters to inspect
   undated records. Page through results with **Next** and **Previous**.
4. Inspect the review queue. The same name can identify different people. Keep records
   separate when the match lacks support. Merge only after comparing evidence. An address
   identifies a mailbox observation. A header alone cannot prove delivery or authorship.
5. Compare flagged passages together. The rules look for matching predicates and roles,
   asserted modality, opposite polarity and compatible time. Missing dates weaken a flag.
   Check the actual event, identifiers and names before choosing compatible, potentially
   conflicting, different events or unresolved. An unresolved assessment stays in the queue.
   Silence in this view gives no assurance that all disagreements were found.

## Decide what to include

| Claim status | Basis |
| --- | --- |
| Candidate | Retained for inspection below the automatic inclusion threshold |
| Automatic | Included by the build policy. A migrated record can have a legacy checkpoint as its basis. |
| Reviewed | An explicit decision accepted, added or corrected this interpretation. Check the actor and reason, since a script can also record a decision. |
| Rejected | An explicit decision excluded this interpretation from the derived views |
| Superseded | A correction replaced the original claim. The earlier claim and its passage remain available. |

For **Correct**, select the exact passage and check every role, literal, polarity, modality and
date. Use **+ Split into another claim** for separate actions. A date phrase must occur in
its cited text. Use a complete interval for a month, year or range, and an offset for a clock
instant. Leave uncertain dates unresolved. Use **Note** to record your own question separately.

### Add a missed event in Python

```python
from docchrono import Case
from docchrono.domain import ClaimParticipant, TemporalExpression, TemporalPrecision
from docchrono.review import ClaimDraft

case = Case.load("contract-demo/opening.json")
phrase = "The balance cleared on March 11, 2026."
ledger = next(d for d in case.documents if phrase in d.raw_text)
start = ledger.raw_text.index(phrase)
draft = ClaimDraft(
    span=case.review.select(ledger.id, start, start + len(phrase)),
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
decision = case.review.add_claim(draft, reason="The ledger records clearance.")
checked = case.review.apply(decision)
assert checked.documents == case.documents
assert checked.review.apply(checked.review.undo(decision.id)).claims == case.claims
```

Use `correct_claim(claim_id, draft)` or pass several drafts to split a claim.
[The runnable script](../examples/contract-review/run.py) also links two versions,
records disagreement and adds a separate note. Raw offsets count Python characters from
zero, excluding the end. Select a specific occurrence when the same text repeats.

## Save and recover

Use **Save copy** before stopping the local process. Until saved, edits live in that process.
Subsequent saves update this session's copy. If another tab changed the case, refresh the
case before continuing. If another program changed the input or output file, download the
full case to a fresh protected location and compare the files. The workbench never merges
concurrent changes. A check before writing cannot protect against every filesystem race.

**History** retains the log. Undo records a new decision. Withdrawing a merge reopens the
relevant match and preserves independent rejections. If a later decision loses its subject,
inspect the revalidation task and withdraw or replace that decision. A superseding decision
requires an explicit link to the earlier one. A legacy checkpoint has a separate history
[limit](compatibility.md#open-a-10-case).

## Export or rebuild

Preview what leaves the case before choosing quotations. Use new paths for each export.

```sh
python -m docchrono.cli export contract-demo/reviewed.json -o review.csv --preview --json
python -m docchrono.cli export contract-demo/reviewed.json -o review.csv
python -m docchrono.cli export contract-demo/reviewed.json -o review.html --include-quotes
```

CSV has one claim row per evidence span, plus source, time, failure, queue and history
records. Filter by `record` before counting. HTML provides internal navigation and the
same disclosure choices. Use full case JSON for lossless interchange. Read the
[field and privacy guide](security-and-privacy.md) before sending any file.

Rebuild with the **entire desired input set**, including unchanged files. The following
commands replay the same input for a controlled comparison. To try a change, work on a copy
of that input directory and pass its path instead.

```sh
python -m docchrono.cli revise contract-demo/reviewed.json examples/contract-review/inputs -o next.json
python -m docchrono.cli diff contract-demo/reviewed.json next.json --json
python -m docchrono.cli review next.json --previous contract-demo/reviewed.json
```

The API counterparts are `old.revise(fresh)` and `old.diff(new)`. Inspect the **Changes**
view for new and missing sources, parsing, extractor and policy changes, altered dates,
opposing accounts and record links. Same-filename matches can be ambiguous. A match in a
comparison alone never approves a carryover. Changed evidence, incomplete processing or a
changed policy can require revalidation. Acknowledging a task records how you handled it.
Accept or correct the claim separately if warranted. Keep the parent file for its original history.
