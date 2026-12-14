# Add a document loader

Use the [development setup](../../CONTRIBUTING.md#development-setup) and run the
[case note adapter](../../examples/custom-loader/run.py) from the checkout root.

```sh
.venv/bin/python examples/custom-loader/run.py
```

```powershell
.\.venv\Scripts\python.exe examples/custom-loader/run.py
```

The script checks a synthetic UTF-8 file twice, then builds a case with the
loader and prints the normalized text. The first line is `Café records`.

1. Implement [`DocumentLoader`](../../src/docchrono/ingestion/contracts.py) in
   your package. Give the loader a stable name and version, lowercase suffixes
   with their leading periods, and a media type. Bump the adapter version when
   you change how it parses data.
2. Read `LoadRequest.content` and return `LoadedDocument`. The request also
   provides the path, SHA-256 digest, suffix, and case configuration. Use raw
   Python string boundaries for segments. Offsets start at zero and the end
   excludes the character at that position. Preserve newlines in `raw_text`
   so ingestion can build the normalized-to-raw map.
3. Raise `LoaderFailure` with a typed `DocumentFailureCode` and a safe message
   for expected input failures. For example, the adapter reports `MALFORMED`
   when the bytes fail UTF-8 decoding. Use metadata made of JSON values.
4. Declare compatible core versions, network behavior, determinism, resource
   requirements, and applicable model and data licenses in `AdapterCapabilities`.
   Call `check_loader` on synthetic files in your tests. It checks the running
   core version, validates loader registration, and parses each file twice.
   Assert the expected text and segments in the returned document. Add a
   malformed fixture and check its error separately.
5. Pass the instance to `Pipeline.standard().with_loader(loader)` to select it.
   The returned pipeline keeps the built-in loaders and rejects suffix
   conflicts unless you explicitly request replacement.

The example uses the advanced loader API from DocChrono 0.1.0. The conformance
helpers require the development checkout that contains this guide. Test your
adapter against every DocChrono version you publish support for. Keep adapter
dependencies in its own package and document what it requires. The
[capability decision](../adr/0009-adapter-capabilities.md) describes which
adapters can run these offline checks.
