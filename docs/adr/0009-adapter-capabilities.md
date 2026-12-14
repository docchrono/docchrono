# Check adapter capabilities before running conformance fixtures

## Problem

The public loader and extractor protocols describe operations and their output.
An adapter can also depend on a network service or produce different results
for repeated inputs. A contributor needs to know whether an adapter fits the
offline, deterministic checks before running an example.

## Decision

Publish two opt-in checks in `docchrono.advanced.conformance`. Pass an adapter,
a synthetic fixture, and an immutable declaration of compatible core versions,
network requirements, output determinism, resource requirements, and model and
data licenses. Each check requires the declaration to list the installed
DocChrono version and specify offline, deterministic behavior. It checks those
fields before calling the adapter.

Use explicit tested version strings and add new versions after running the
adapter's fixtures with those versions. Resource requirements and licenses are
information for the caller. The declaration is an assertion by the author.
The checks run trusted Python code with the process's permissions.

Use the existing registries for names, versions, loader suffixes and media
types, and extractor order. Run a loader on one local fixture through
`Ingestor`. Run an extractor on one parsed document through `ExtractionEngine`.
Repeat the operation and compare the results. Return the checked document or
extraction result so fixture tests can assert expected text, evidence, and
claims. Invalid output raises `AdapterContractError`. The checks reuse the
core's validation of raw loader segments, normalized candidate spans, and
references to mention keys and temporal candidates.

For example, an offline UTF-8 loader can declare that it supports DocChrono
`0.2.0a1`, uses a CPU, and has no external model or dataset. On text with CRLF
line endings, the loader uses raw text offsets and the extractor uses normalized
text offsets. The evidence quote retains the original raw text.

## Alternatives and compatibility

Adding capability fields to the protocols would make existing adapters
incompatible. A parallel manifest would duplicate metadata from the
registries. The explicit declaration can sit beside an adapter in its own
package. The registration APIs and default pipeline keep their current
behavior. Callers select an adapter explicitly through the Python API.

## Open questions

A future remote adapter would need its own consent, data-handling, and
verification design. The conformance checks cover the supplied fixtures and
cannot establish an adapter's behavior for all inputs.
