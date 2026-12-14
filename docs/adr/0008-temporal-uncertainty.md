# Preserve time evidence and leave uncertain attachment unresolved

## Context

A dated document can describe events before or after the document date. Two clauses can specify different event dates. A relative phrase can require a reference date or an earlier event that the extractor cannot identify.

## Decision

The standard extractor marks each temporal expression as `DOCUMENT`, `EVENT`, or `UNATTRIBUTED`. A parsed Date header and an explicit document-date label supply document time. Only defensible clause-local phrases attach to event claims. If the clause supplies more than one competing phrase, their spans remain available for review. An undated claim has no attached expression.

A relative expression can use a complete `reference_datetime`, a complete `document_datetime`, or a single valid outer Date header. It records the source and original anchor value. A header anchor also records the source span. Missing or conflicting anchors, ordering constraints without a known reference event, and ambiguous numeric dates stay unresolved. Ingestion and review timestamps remain independent of automatic event time.

An explicit numeric offset stays with the source time. A configured timezone can interpret otherwise unzoned clock time if that wall time identifies a unique instant. Calendar expressions retain intervals. The standard extractor never supplies today's date as an anchor.

## Consequences

The same clause can yield a claim and an unresolved time expression. A reviewer can act on the phrase and its preserved evidence. An uncertain interval supplies a range of possible dates and can overlap other claims. Existing expressions lack the new classifications and keep their historical values.