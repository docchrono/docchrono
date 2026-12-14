# Start a local case

Use the [README example](../README.md#try-it) for the 0.1.0 release. The rest of this guide
uses the **0.2.0a1 development checkout** and the repository's fictional purchasing file.
Use CPython 3.11–3.13. Install from the repository root with the same interpreter you will run.

**Linux or macOS**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m docchrono.cli --version
.venv/bin/python examples/contract-review/run.py contract-demo
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m docchrono.cli --version
.\.venv\Scripts\python.exe examples/contract-review/run.py contract-demo
```

The script expects a new directory. Open `contract-demo/chronology.html` locally.
Look for the two accounts of approval, the undated filing and the March 11 settlement.
Follow the [six decisions](../examples/contract-review/) to make your own copy.

## Work with a directory

The examples below use `python` for the virtual environment interpreter.
Replace it with the full path above if you have not activated the environment.
The installed `docchrono` command also works in an activated environment.

```sh
python -m docchrono.cli build examples/contract-review/inputs --output opening.json --json
python -m docchrono.cli inspect opening.json --json
python -m docchrono.cli timeline opening.json --json
python -m docchrono.cli review opening.json --output my-review.json
```

Keep saved cases and exports outside the input tree. Choose a fresh output path.
`build` and `Case.save` can replace existing files. The workbench, `revise` and
`export` require a new destination when starting.

### Read results in a script

In this checkout, `--json` on `build`, `inspect`, `timeline`, `revise`, `diff` and `export`
writes one JSON value to stdout when a result is available. Keep stderr separate.
A printed destination is a diagnostic. `review` is interactive and prints a private link.

| Command outcome | Exit code | How to respond |
| --- | ---: | --- |
| Completed operation | 0 | Check `complete` on a build or inspection. Opening a partial case can succeed. |
| Non-strict build or revision with usable output and failures | 2 | Read `failures` and `document_failures`. Retain the incomplete warning. |
| Processing error, strict failure or unreadable case | 1 | Read stderr. There is no success value to parse. |
| Invalid command-line arguments | 2 | The parser prints usage to stderr. There is no JSON result. |

The [0.1.0 CLI](compatibility.md) can prefix JSON with a destination line when building
and saving in one command. Inspect the saved file in a separate command on that release.

## Check a passage from Python

```python
from docchrono import Case

case = Case.load("contract-demo/opening.json")
payment = next(c for c in case.claims if c.predicate == "PAID")
for span in case.evidence(payment):
    doc = next(d for d in case.documents if d.id == span.document_id)
    assert doc.raw_text[span.raw_start : span.raw_end] == span.quote
    print(span.quote, span.page, span.field)
print(case.review.status(payment.id).state)
print(len(case.timeline.dated), len(case.timeline.undated))
```

Iteration over `case.timeline` covers dated events. Use `case.timeline.all` to include
undated ones. Source claims include denials that do not appear as completed events.
To navigate related records, use `case.graph.neighbors(entity.id)` after checking
an entity's mentions. Name lookups can be ambiguous.

Next, [correct an interpretation and compare cases](review-workflow.md), or
[read which English forms the standard rules can handle](supported-behavior.md).
