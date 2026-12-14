# Compatibility and migration

DocChrono is alpha software. [0.1.0](https://pypi.org/project/docchrono/0.1.0/) is the first
non-RC publication. This checkout targets **0.2.0a1** for review. Pin a version and test with
copies of your cases before upgrading. Both versions target CPython 3.11, 3.12 and 3.13.

| Surface | 0.1.0 | 0.2 development checkout |
| --- | --- | --- |
| Python | `Case`, `CaseConfig`, build, evidence, timeline, graph, review, save and load | Adds status, manual interpretations, source dates, revision comparison and portable reports. Check the [API examples](review-workflow.md). |
| Commands | `build`, `inspect`, `timeline`. Saving during a JSON build can prefix stdout with a path. | Adds `review`, `revise`, `diff` and `export`. Machine output follows the [JSON and exit contract](getting-started.md#read-results-in-a-script). |
| Adapters | Explicit loader and extractor registries | Registration remains explicit. [Conformance checks](adr/0009-adapter-capabilities.md) are opt-in and require tested version strings. |
| Saved cases | Writes and reads schema 1.0 | Reads 1.0 checkpoints and 2.0 cases. Writes schema 2.0. Older readers cannot open 2.0. |
| Meaning of records | Historic grouping and email predicates | Rebuilding can change IDs, identity groups, email observations, temporal attachment, graph paths and pending reviews. |

## Open a 1.0 case

Keep a separate original. Loading verifies the envelope and payload, preserves the stored
interpretations and records the migration. A new save writes a 2.0 copy. This runnable
example opens the [historical fixture](../tests/fixtures/legacy-1.0.json).

```python
from docchrono import Case

old = Case.load("tests/fixtures/legacy-1.0.json")
assert old.data.migrated_from == "1.0"
assert old.data.historical_decisions == len(old.review_decisions)
```

A 1.0 case holds materialized results. Some pre-review states cannot be recovered. Its
earlier actions remain historical and cannot be undone from this checkpoint. For example,
an old header-derived `RECEIVED` claim remains in that file. To apply the new rules, build
from the original sources into a separate case and compare the results. Never silently
substitute a new interpretation for a historical one. See the [schema decision](adr/0011-case-schema.md).

New decisions replay against a frozen checkpoint. Retain parent files to follow changes
across revisions. Record IDs vary with evidence and grouping. Use the
[lineage links](adr/0010-case-lineage.md) to inspect splits and merges. Unknown schema
versions, invalid references, bad checksums and conflicting histories can prevent loading.
Recover the original or rebuild from trusted sources. Keep a sanitized copy separately.

## What callers may depend on

Use the documented `docchrono` entry points, the methods shown in the guides, the
`docchrono.domain` records those methods exchange, `docchrono.review.ClaimDraft`,
`docchrono.exports` and the documented `docchrono.advanced` adapter protocols.
Internal modules, private helpers, free-form messages, UI markup, record order outside
documented views and the number of proposals can change. Parse named JSON fields and
tolerate new fields. Check `complete` and the process exit code before using the output.

For a breaking change, record the affected surface, rationale, replacement, migration,
fixture and intended removal version in an issue or design decision and the changelog.
Prefer a documented warning period when an adapter or Python call can remain safe.
Document urgent integrity fixes immediately. There is no promised deprecation window or
long-term schema support during alpha. Pin the package, adapters, model and dependencies
when reproducing a build.

Run `python -m pytest tests/persistence tests/test_cli_json_contract.py tests/test_adapter_conformance.py`
with the development interpreter to exercise the current compatibility gates.
