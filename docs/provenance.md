# Provenance contract

Source-linked evidence is DocChrono's primary integrity boundary.

## Required guarantees

- Original file bytes are SHA-256 hashed before parsing.
- Raw extracted text is immutable in a case snapshot.
- Normalized NLP text carries a monotonic boundary map back to raw text.
- An evidence span's quote equals `document.raw_text[raw_start:raw_end]`.
- Normalized evidence offsets map to the same raw interval.
- Page, paragraph, sentence, field, and bounding boxes are retained when a loader can supply them.
- Mentions reference evidence spans; claims reference evidence spans and participants; entities,
  events, and relationships trace through those records.
- Full save/load verifies referential and quotation integrity before returning a `Case`.

Normalization never replaces the source text. It produces a separate analysis string and an
offset map. A finding is rejected if an adapter emits an invalid or non-round-trippable span.

The payload SHA-256 detects accidental corruption. Someone who changes a case can recompute
it. Source authentication requires an independent process. Raw offsets count Unicode code points
in the loader's extracted string. They need not match byte offsets in a PDF, DOCX or message.

`save_sanitized()` removes full document text and replaces the offset maps. Quotations,
paths, metadata and decisions can remain. A reader cannot verify a quote against missing text.
Treat this copy as sensitive and see the [sharing guide](security-and-privacy.md).

An exact copy has its own source reference to the same document. Reviewers can separately
record a revision, quotation, forwarding or independent account. A later correction leaves
the earlier evidence in place. Neither a copy count nor a source link establishes truth.
See [source lineage](adr/0010-case-lineage.md) and [case migration](compatibility.md).

## Typed failures

Unsupported, missing, encrypted, malformed, oversized, and image-only sources are never silently
skipped. The build report retains a typed failure such as `UNSUPPORTED_FORMAT`, `ENCRYPTED`,
`MALFORMED`, `LIMIT_EXCEEDED`, or `OCR_REQUIRED`.

Non-strict builds can return useful findings from successfully processed documents while marking
the report incomplete. Strict builds raise `BuildFailed` with the partial report attached.
