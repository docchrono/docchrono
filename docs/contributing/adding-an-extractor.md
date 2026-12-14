# Add an extractor

Use the [development setup](../../CONTRIBUTING.md#development-setup) and run the
[approval line adapter](../../examples/custom-extractor/run.py) from the checkout root.

```sh
.venv/bin/python examples/custom-extractor/run.py
```

```powershell
.\.venv\Scripts\python.exe examples/custom-extractor/run.py
```

The script matches an uppercase approval line and prints `APPROVED DOC-7`.
It also checks an input without an approval line and builds a case with the
adapter enabled.

1. Implement [`Extractor`](../../src/docchrono/extraction/contracts.py) in
   your package. Choose a stable name and version and an integer order. The
   registry runs extractors by order, then by name and version.
2. Read `Document.normalized_text` and return an `ExtractionBatch`. Use
   zero-based Python string boundaries with an exclusive end. The core maps
   those offsets to raw text. On CRLF input, the normalized offset after a
   newline is one character smaller than the raw offset.
3. Give mentions and claims unique keys within the batch. Claim participants
   carry either a mention key from the batch or a literal value. Temporal
   references are zero-based indexes into the batch's `temporals` tuple.
   Keep scores between zero and one. Return an empty batch when the fixture
   contains no matching evidence.
4. Declare compatible core versions, network behavior, determinism, resource
   requirements, and applicable model and data licenses in `AdapterCapabilities`.
   Call `check_extractor` with a parsed synthetic document. It checks the
   running core version, offsets, scores, candidate references, and repeatability.
   Use the returned result to assert the raw evidence quote and the expected
   findings. Include a fixture with no match.
5. Pass the instance to `Pipeline.standard().with_extractor(extractor)`. The
   returned pipeline runs your extractor alongside the standard extractor.
   The pipeline records extraction failures in the build report and raises
   `BuildFailed` in strict mode.

The example uses the advanced extractor API from DocChrono 0.1.0. The
conformance helpers require the development checkout that contains this guide.
Test your adapter against every DocChrono version you publish support for.
Keep any extra dependencies in your own package and document their runtime
requirements. Read the [capability decision](../adr/0009-adapter-capabilities.md)
before adding a model or network service.
