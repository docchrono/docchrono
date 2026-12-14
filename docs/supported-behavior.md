# Supported English extraction behavior

This reference describes standard extractor version 2 in the 0.2 development series. A claim represents an interpretation of cited source text. Its extraction score and inclusion in a case do not imply human review. The extractor uses finite English rules and can miss events in documents it processes successfully.

## Claims and participant roles

| Form | Example the extractor supports | Result | Nearby form that requires review |
| --- | --- | --- | --- |
| Active event | Jordan Ellis approved Contract #428. | `APPROVED` with an actor, an identified object where available, and an object description. | Approval of Contract #428 was discussed but never granted. |
| Passive event with a named agent | Contract #428 was approved by Jordan Ellis. | `APPROVED` with Jordan Ellis as the actor. | Contract #428 was approved. |
| Negated event | Jordan Ellis did not approve Contract #428. | `APPROVED` with `NEGATED` polarity. | Jordan Ellis denied approving Contract #428. |
| Possible event | Jordan Ellis might approve Contract #428. | `APPROVED` with `POSSIBLE` modality. | If Jordan Ellis approves Contract #428, payment can proceed. |
| Allegation | Jordan Ellis reportedly approved Contract #428. | `APPROVED` with `ALLEGED` modality. | The minutes say that Jordan Ellis approved Contract #428. |
| Meeting | Jordan Ellis met with Casey Ross. | `MET` with two participants. | Jordan Ellis apparently met with them. |
| Employment or office | Jordan Ellis works for Acme Corporation. | `WORKS_FOR` with source and target participants. The office rules can produce `OFFICER_OF`. | Jordan Ellis and Acme Corporation attended a conference. |
| Separate named actors | Jordan Ellis approved Contract #428, and Casey Ross paid Invoice #952. | Two claims with independent evidence. | Jordan Ellis approved Contract #428 and paid Invoice #952. |
| Explicit actor and object | Jordan Ellis approved Contract #428. | The clause records the named actor and the contract. | He approved it. Jordan Ellis approved it. |

The active event vocabulary includes approval, rejection, authorization, signing, execution, filing, submission, payment, transfer, purchase, sale, email, and notice. Questions, conditionals, attributed speech, more complex negation, and implicit actors fall outside these rules. The standard extractor can flag recognizable unsupported passages. Other unsupported passages can produce no claims and no flags.

## Email evidence

A parsed outer From, To, Cc, or Bcc field yields `HEADER_FROM`, `ADDRESSED_TO`, `COPIED_TO`, or `BLIND_COPIED_TO` for an observed mailbox. Each claim points to the exact mailbox span and records the document ID as its message participant. A header can yield its own claim even if the other fields are absent.

A draft with these fields yields address observations. Delivery, receipt, reading, and authorship require independent evidence. A To field supplies no Bcc information. A body statement such as "Jordan Ellis emailed Contract #428." can yield `EMAILED` with evidence from the body. Quoted headers and text following a recognizable forwarding delimiter stay in the source. Transport fields, quoted history, and attachments are outside automatic email claim extraction.

Version 1 used `SENT`, `RECEIVED`, and `EMAIL_SENT` for historical header-derived inferences. Saved version 1 claims keep those predicates and their evidence. See the decision on [email address headers](adr/0005-email-headers.md).

## Temporal evidence

| Form | Example | Result | Nearby limit |
| --- | --- | --- | --- |
| Document time | `Document date: 2026-08-14` or an outer email Date field | Kept as `DOCUMENT` time. | A document time supplies no date for an otherwise undated approval. |
| Clause-local date | Jordan Ellis approved Contract #428 on 2026-08-10, and Casey Ross paid Invoice #952 on 2026-08-18. | Each claim gets its own `EVENT` date. | Competing dates in one clause remain `UNATTRIBUTED`. |
| Calendar period | Jordan Ellis paid Invoice #952 during August 2026. | A month interval from August 1 to 31. | A month or day with no year can remain unresolved. |
| Relative event date | Jordan Ellis approved Contract #428 yesterday. | With a complete anchor dated August 14, the approval date is August 13. | With no anchor, the claim retains "yesterday" as an unresolved expression. |
| Ordering language | Jordan Ellis paid Invoice #952 before approval. | The phrase stays unresolved with its evidence. | The extractor leaves the referenced approval for review. |
| Locale ambiguity | Jordan Ellis paid Invoice #952 on 03/04/2026. | The numeric phrase stays unresolved. | The extractor requires a year-first ISO date or an English month name for a precise day. |
| Clock time | `2026-08-14T23:45:00-05:00` | The offset stays as written. | Clock times with ambiguous abbreviations or ambiguous local clock changes remain unresolved. |
| Undated claim | Jordan Ellis signed Order #684. | The claim has no attached time. | Observation and review timestamps cannot supply event time. |

The extractor checks complete `reference_datetime` and `document_datetime` values in that order. It then checks a single outer Date field. It uses the written calendar day for relative calendar expressions and records the anchor value and source. An outer Date anchor includes its raw text boundaries. Weeks run Monday through Sunday. "Last Tuesday" refers to Tuesday in the preceding calendar week. "Later", "before", and "after" can require a reference event and may remain unresolved even in a dated document.

Offset-free clock times require an explicit case timezone. The extractor preserves the source offset when present. Its calendar intervals retain their original day, month, or year precision. Overlap leaves ordering open. See the decision on [temporal uncertainty](adr/0008-temporal-uncertainty.md).

## Completeness, failures and uncertainty

The standard pipeline uses a local English spaCy tokenizer and finite rules. It makes no
automatic model download. Installing packages can use the network. An explicitly supplied
model can change results. An optional Python adapter runs as trusted code and can access
files and the network. Check the build manifest when reproducing a result.

An extraction score ranks proposals under a specific rule. It has no calibrated probability
meaning. Thresholds can retain a candidate or include it automatically. A later decision can
change inclusion. Check `case.review.status(claim.id)` for the basis and
`case.report.documents` for processing results.

| Document result | What to do |
| --- | --- |
| `events` | Inspect proposed event claims and the passages they cite. Some actions may be missing. |
| `no_events` | The rules found no event claims. Check for unsupported phrases such as “The balance cleared.” |
| `ambiguous` | Check the skipped passages, unresolved times, candidate events and modality. |
| `failed` | Read the processing stage and failure code. Keep the failure visible in any chronology. |

Unsupported types such as spreadsheets or Outlook MSG files can yield `UNSUPPORTED_FORMAT`.
Image-only PDF pages can require OCR. Encrypted or damaged inputs can return `ENCRYPTED`,
`OCR_REQUIRED` or `MALFORMED` as applicable. A budget can stop work with `LIMIT_EXCEEDED`.
A non-strict build can preserve useful documents and set `complete` to false. Strict mode
raises `BuildFailed`. Discovery failures can also appear on the overall report.
Check both report levels or the [CLI summary](getting-started.md#read-results-in-a-script).

## Verification

The offline fixtures run through the standard extractor and check published claims and source spans.

```sh
python -m pytest tests/extraction tests/integration/test_formats_and_failures.py tests/test_source_times.py
```
