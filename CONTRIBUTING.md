# Contributing

DocChrono welcomes focused bug fixes, tests, documentation, and deterministic extraction rules.
Follow the [first contribution guide](docs/contributing/first-contribution.md) to run a
synthetic case and add a focused extraction test.

Start with a [ready issue](https://github.com/docchrono/docchrono/issues?q=is%3Aopen+is%3Aissue+label%3Aready).
Comment before starting so others can coordinate. You can [document a regression](docs/contributing/adding-a-regression-fixture.md),
[check an annotation](benchmarks/annotation-guide.md), [try the review workflow](docs/pilot.md),
or test a custom [loader](docs/contributing/adding-a-loader.md) or
[extractor](docs/contributing/adding-an-extractor.md). The [architecture tour](docs/contributing/architecture-tour.md)
follows one passage through the project.

## Development setup

Fork and clone the repository, then run these commands from the checkout root.
The project supports CPython 3.11, 3.12, and 3.13. These commands use Python 3.12
and select the virtual environment's interpreter directly.

On Linux or macOS, use a POSIX shell.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest tests/ingestion/test_normalization.py
```

On Windows, use PowerShell with the Python launcher.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest tests/ingestion/test_normalization.py
```

Run the test closest to your change during development. Before opening a pull
request, run the quality checks with the same interpreter. Set the variable for
your shell, then run its commands.

```sh
repo_python=.venv/bin/python
"$repo_python" -m ruff check .
"$repo_python" -m ruff format --check .
"$repo_python" -m pyright
"$repo_python" -m pytest --cov=docchrono --cov-report=term-missing
"$repo_python" -m build
"$repo_python" -m twine check --strict "dist/*"
```

```powershell
$repoPython = ".\.venv\Scripts\python.exe"
& $repoPython -m ruff check .
& $repoPython -m ruff format --check .
& $repoPython -m pyright
& $repoPython -m pytest --cov=docchrono --cov-report=term-missing
& $repoPython -m build
& $repoPython -m twine check --strict "dist/*"
```

For a browser change, install the optional test runner and Chromium in the same environment.
Use `.venv/bin/python` or `.\.venv\Scripts\python.exe` for `python` if the environment is inactive.
Browser installation uses the network. The test uses local synthetic records.

```sh
python -m pip install playwright==1.64.1
python -m playwright install chromium --only-shell
python -I scripts/check_workbench.py
```

For a rule change, compare the [per-case errors](benchmarks/reports/) before and after.
Explain any trade-off before updating the versioned result. The release checklist includes
[package inspection and isolated tests](docs/release.md).

## Propose a change

- Look for an existing issue. If you find one, add a minimal reproduction,
  test result, or proposed fix. Link the issue in your pull request.
- Use synthetic fixtures or fixtures you have permission to redistribute.
  Remove personal data, credentials, private paths, and confidential text.
- Add deterministic tests for new behavior and assert exact evidence offsets
  and quotes when provenance changes. Keep the standard pipeline offline.
- Discuss schema, identity, security, licensing, and public API changes with a
  maintainer before implementation. Document downstream obligations for any
  proposed optional dependency. Keep AGPL and commercial dependencies outside
  the base installation.
- If you used generation tools in a way that affects review, describe how and
  verify the submission's behavior, licensing, and provenance.

Read the [code of conduct](CODE_OF_CONDUCT.md) and the
[governance and review process](GOVERNANCE.md). Report security vulnerabilities
through the [private security channel](SECURITY.md).

By submitting a contribution, you agree that it may be distributed under Apache-2.0.
