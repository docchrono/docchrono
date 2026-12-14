# DocChrono ontology

The domain model connects a source passage to a reviewable interpretation.

> Who did what, when, with whom, according to which exact source passage?

## Core terms

| Term | Meaning |
|---|---|
| `SourceReference` | One observed source path and its content hash. |
| `Document` | Parsed immutable content. Multiple references can point to identical bytes. |
| `EvidenceSpan` | Exact raw-text interval with optional page, paragraph, field, and boxes. |
| `Mention` | A source expression that may refer to an entity. |
| `Claim` | A source-scoped assertion with polarity, modality, participants, time, and evidence. |
| `Entity` | A conservatively resolved identity backed by mentions. |
| `Event` | A provisional grouping of compatible event claims. |
| `Relationship` | A derived view over supporting and opposing claims. |
| `ReviewItem` | An ambiguity or low-confidence item requiring a human decision. |
| `ReviewDecision` | A recorded interpretation or review action. A person or script can produce one. |
| `TemporalExpression` | A cited phrase, its precision and any unresolved anchor, separate from review time. |
| `LineageLink` | A possible correspondence between records in two revisions, including splits and merges. |
| `Transfer` | A prior decision carried into a child revision or held for revalidation. |

## Epistemic rules

1. A claim describes what a source says. Verify the underlying event independently.
2. Conflicting claims remain parallel records.
3. Every accepted finding must resolve to source evidence.
4. A relationship cannot exist without at least one supporting claim.
5. Entity identity does not depend on the mutable display name.
6. Missing dates and unresolved time expressions remain visible.
7. Ambiguous entity or event grouping becomes review work instead of a silent merge.

## Vocabulary

The English vocabulary covers selected communications, meetings, decisions, transactions
and other actions. A header names a mailbox. Delivery and authorship need separate support.
Denials remain available as claims. Use the [language reference](supported-behavior.md) for
predicates and [review guide](review-workflow.md) for status meanings.

DocChrono uses Python records. It provides no OWL reasoner, RDF mapping or SPARQL endpoint.
