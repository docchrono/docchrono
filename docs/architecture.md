# Architecture

The standard pipeline runs locally. Start with `Case.build`.

```text
source discovery
  -> parsing and normalized-to-raw offset maps
  -> mention, time, and claim extraction
  -> conservative entity resolution
  -> provisional event and relationship derivation
  -> chronology and evidence graph views
  -> integrity-checked persistence
```

`Case` is an immutable snapshot. Non-strict builds can return a snapshot with an incomplete
report. Review returns a new snapshot and keeps an ordered log against a frozen build.

## Module boundaries

- `docchrono.domain` owns immutable Pydantic records and enumerations.
- `docchrono.ingestion` owns source discovery, hashing, loaders, deduplication, parsing, and raw
  provenance.
- `docchrono.extraction` owns spaCy/rule processing, temporal normalization, thresholds, and
  evidence-span construction.
- `docchrono.resolution` owns alias clustering, provisional events, and relationships derived
  from claims.
- `docchrono.views` owns read-only chronology and graph queries.
- `docchrono.review` owns decision construction and deterministic replay.
- `docchrono.persistence` owns schema-aware, atomic JSON save/load and integrity validation.
- `docchrono.advanced` orchestrates stages and exposes loader/extractor seams.
- `docchrono.lineage` compares revisions and checks whether a decision can be carried forward.
- `docchrono.exports` renders CSV and HTML from the same case used by the CLI and workbench.
- `docchrono.workbench` serves one local case and sends edits through `Case.review`.

The standard pipeline has no remote dependencies. A user-supplied Python adapter is trusted
code and may, independently of DocChrono, perform arbitrary I/O.

## Determinism boundary

Semantic identifiers are hashes of canonical semantic inputs rather than timestamps or random
UUIDs. Source traversal, record collections, timeline output, graph queries, failures, and review
items all use stable ordering with an identifier tie-breaker.

The build manifest records DocChrono, Python, dependency, adapter, model, and configuration
versions. Reproducibility requires those inputs to match. Machine/runtime metadata is descriptive
and is not used to create semantic identifiers.

## Extension seams

Document loaders receive immutable bytes and return loader-neutral parsed text plus structural
segments. Extractors receive normalized documents and return offset-based candidates. The core
validates adapter names, versions, scores, offsets, referenced candidates, and provenance before
creating public domain records.

Start with the [architecture tour](contributing/architecture-tour.md), the
[loader](contributing/adding-a-loader.md) and [extractor](contributing/adding-an-extractor.md)
guides or the [design decisions](adr/). See the [public compatibility boundaries](compatibility.md)
before adding dependencies or changing a record.
