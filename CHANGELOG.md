# Changelog

DocChrono is alpha software. Pin versions and review the [compatibility guide](docs/compatibility.md)
before upgrading. Version numbers follow PEP 440.

## 0.2.0a1 (unreleased)

### Review a chronology

- Adds a local browser workbench, a [six-file contract example](examples/contract-review/),
  manual evidence selection, additions, corrections, splitting, notes, undo and history.
- Separates automatically included claims from explicit review. Claims mark denials
  and uncertainty. Reviewers can compare potentially opposing accounts, keep identities
  separate and link copies to revisions or forwarded material.
- Adds CSV and self-contained HTML with a disclosure preview. Quotations are opt-in.
  Reports can still reveal names, dates, filenames and reviewer notes.

### Changes that affect integrations

- New saves use schema 2.0. The reader imports 1.0 as a checkpoint and preserves historical
  decisions. Retain the original. `revise` checks whether earlier decisions transfer safely.
  `diff` compares case meaning across revisions.
- Shared names, acronyms and unscoped identifiers can require review. Rebuilding may
  change entity groupings, graph paths and record IDs.
- New email header claims describe addresses. They carry no inference of delivery or
  receipt. Dates distinguish source time from event time. Ambiguous expressions can remain unresolved.
- JSON commands emit one result to stdout when available and send save notices to stderr
  in JSON mode. Non-strict partial builds still return exit code 2.

### Evaluation and limitations

On the [versioned evaluation set](benchmarks/reports/), failed negative controls fell from
3/18 to 0/18. Both labeled same-referent pairs in the small identity case were split.
Relaxed event recall fell from 17/31 to 16/31 on synthetic held-out inputs and from 1/13
to 0/13 on naturally authored held-out excerpts. Independent annotation, full-document
evaluation and a practitioner pilot remain open.

## 0.1.0 — 2026-08-14

First non-RC [PyPI publication](https://pypi.org/project/docchrono/0.1.0/).
This version retained the release candidate's functionality and alpha maturity.

## 0.1.0rc1 — 2026-08-14

Initial local ingestion, extraction, entity resolution, chronology, evidence graph,
review, persistence, Python API and CLI.
