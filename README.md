# DocChrono

Build a chronology from English documents and check each claim against its source passage.
DocChrono runs locally and keeps disagreements, missing dates and reviewer decisions visible.

**Was the contract approved before payment?** In the [fictional purchasing file](examples/contract-review/),
two copies of the minutes say yes. A correction disputes the approval. A ledger entry covers only a deposit.

| Source passage | What a reviewer sees |
| --- | --- |
| Jordan Ellis approved Contract #428 on March 3, 2026. | An approval claim with two copies of the same minutes |
| Jordan Ellis did not approve Contract #428 on March 3, 2026. | A denial alongside the first account. The shared name still needs checking. |
| Riley Chen filed Contract #428. | Filing, date unknown |
| The balance cleared on March 11, 2026. | Missed by the rules. A reviewer selects the sentence and adds settlement. |

## Try it

[PyPI 0.1.0](https://pypi.org/project/docchrono/0.1.0/) is the first non-RC publication.
**DocChrono is alpha software.** APIs, case schemas and extraction behavior can change.
Use CPython 3.11–3.13 in a fresh virtual environment.

```sh
python -m pip install "docchrono==0.1.0"
```

Run this with that interpreter. It works on both 0.1.0 and this checkout.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from docchrono import Case

with TemporaryDirectory() as root:
    path = Path(root) / "note.txt"
    path.write_text(
        "Jordan Ellis approved Contract #428 on March 3, 2026.\nRiley Chen filed Contract #428.",
        encoding="utf-8",
    )
    case = Case.build(path, strict=True)
    for claim in case.claims:
        print(claim.predicate, case.evidence(claim)[0].quote)
    print(len(case.timeline), len(case.timeline.undated))  # 1 dated, 1 undated
```

### Review the contract in a browser

**Development checkout only, 0.2.0a1.** From the repository root in a separate activated
[virtual environment](CONTRIBUTING.md#development-setup), run the following commands.

```sh
python -m pip install -e .
python examples/contract-review/run.py contract-demo
python -m docchrono.cli review contract-demo/opening.json
```

Choose the payment, read the next sentence and correct the claim. Add the missing settlement,
save a new case and export HTML or CSV. The [walkthrough with a screenshot](examples/contract-review/)
explains all six scripted decisions and the 14 items left open. Keep the private browser link local.

## Where it works

- The standard pipeline reads TXT, Markdown, text PDFs, DOCX and EML. Installation downloads
  dependencies. Processing with the built-in English rules needs no network service, API key or model download.
- An incomplete build reports failures. A successful build can still miss events. Inspect the
  [language examples and limits](docs/supported-behavior.md) and [measured errors](benchmarks/reports/).
- Start with [contract review and the examples gallery](docs/use-cases.md). A spreadsheet can work
  well for a short file. DocChrono keeps evidence offsets, opposing statements and correction history
  together as the file grows. It cannot authenticate a document, determine the true account or perform OCR.

[CLI and Python guide](docs/getting-started.md) · [Review and revision guide](docs/review-workflow.md) ·
[Compatibility](docs/compatibility.md) · [Architecture](docs/architecture.md) ·
[Ontology](docs/ontology.md) · [Provenance](docs/provenance.md)

## Contribute

[Pick a ready issue](https://github.com/docchrono/docchrono/issues?q=is%3Aissue+is%3Aopen+label%3Aready),
[write your first regression test](docs/contributing/first-contribution.md) or
[help evaluate the workflow](docs/pilot.md). Read the [roadmap](ROADMAP.md) and
[contributing guide](CONTRIBUTING.md) before changing a public contract.

Cases and reports can disclose source text, names and reviewer notes. Read the
[privacy guide](docs/security-and-privacy.md) before sharing. [Report vulnerabilities privately](SECURITY.md).
Code is licensed under [Apache-2.0](LICENSE). [Dataset terms](benchmarks/dataset-card.md) vary by source.
