# DocChrono extraction benchmark

Run the scorer from the repository root in the environment you use to test DocChrono.

~~~console
python -m benchmarks.scorer --validate
python -m benchmarks.scorer --dataset benchmarks/data/example.json
python -m benchmarks.scorer --output benchmark-result.json
~~~

On Windows, use `.\.venv\Scripts\python.exe` in place of `python` if you have not activated the virtual environment. On Linux and macOS, use `.venv/bin/python`.

The scorer validates the whole manifest before selecting a split. Use `--split development` or `--split held_out` to select one. It materializes the manifest's UTF-8 inputs in a temporary directory, builds each case through the installed DocChrono API, and removes those temporary files. It never downloads sources or models. The report contains fixture IDs, offsets, counters, and error codes. It omits source text, parser error messages, and absolute source paths. Run the scorer only on local manifests you trust.

[Dataset card](dataset-card.md) · [Annotation guide](annotation-guide.md) · [Manifest schema](fixture.schema.json) · [Example manifest](data/example.json) · [Versioned results](reports/README.md)

## How the scorer counts

**Coverage.** Each supplied source contributes one document result. A full result reaches the requested build stage without failure. A source with a completed earlier stage is partial. The remainder are failed or unsupported. Any scored reference on a failed source stays in the event recall denominator. A source whose gold quote disappears or becomes ambiguous in a loaded document causes a validation error. Parser warnings appear as counts.

**Event proposals.** Compare each EVENT claim, including propositions marked negated, possible, or unaccepted, with the source's annotated claims. Relationships are excluded from event precision and recall. A one-to-one match requires the same predicate and source. Strict matching requires exact raw boundaries on a valid evidence span. Relaxed matching requires at least 50% span intersection over union. Each mode independently maximizes the number of matches with deterministic traversal order. Extra proposals are false positives. Any proposal that overlaps an unresolved label under the relaxed rule and has no eligible scored match is counted separately. Unresolved labels never enter the recall denominator.

**Attributes.** Use relaxed matches to compare role and surface-text multisets, event time bounds, precision and timezone, polarity, and modality. Case and whitespace differences in participant text are ignored. Free-text descriptions are outside role scoring. Time category counts refer to the gold precision, and a match must get the full time set right. An exact date string on the wrong event earns no credit. Empty denominators produce `null`.

**Identity.** A labeled mention maps to a single output cluster only when the mention's evidence exactly covers its unique quote. Report false merges among distinct-referent pairs and false splits among same-referent pairs. The rate denominators use pairs with both mentions mapped. Total pair and mapped-mention counts remain visible. Report mixed clusters and their reference referents to show the consequences of a merge.

**Evidence and controls.** Check raw code point ranges, exact quotes, and normalized-to-raw bounds for each emitted evidence span. With negative controls, flag any event and any explicitly forbidden relationship cited to the source. Count negative controls that did not fully process separately. This checks structural grounding and source attribution. A human semantic-support review still needs to assess whether the text justifies a proposition.

The report provides per-case errors and micro-averaged counts by origin and split. Inspect missed events, spurious events, attribute mismatches, ambiguous identity, and processing failures alongside the ratios. The benchmark has no accuracy threshold or claim of workflow improvement.
