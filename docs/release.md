# Release checklist

Only a maintainer publishes a release. An open PR, a passing build or a version in
`pyproject.toml` does not publish a package. The latest non-RC PyPI publication is
[0.1.0](https://pypi.org/project/docchrono/0.1.0/). The project remains alpha.

## Before tagging

1. Review the diff and optional dependencies, licenses, supported Python versions and
   pinned action revisions. Check both protected publishing environments, their reviewers,
   release tag rules and the trusted publisher configuration. Keep third-party credentials
   out of the source and workflow logs.
2. Set the same PEP 440 version in the project metadata and `docchrono.__version__`.
   Review the [compatibility policy](compatibility.md), an old-case migration, changed
   predicates, identity rules and adapter declarations. Run both conformance examples.
3. Run the [contributor checks](../CONTRIBUTING.md), including the browser walkthrough.
   Compare the [benchmark results](../benchmarks/reports/) at case level. Explain new misses,
   false merges, false splits and date errors. Preserve the preceding baseline. Include
   limitations, migration instructions and consented acknowledgments in the release notes.
4. Verify the exact commit has a successful `main` push run of [CI](../.github/workflows/ci.yml).
   It covers CPython 3.11–3.13, Windows, Intel macOS, Linux, migration, packaging, browser review
   and a resolved dependency audit. Investigate any failed, missing or skipped required check.

In a clean checkout with the [development environment](../CONTRIBUTING.md#development-setup)
active, run the package checks. Use an empty destination to avoid inspecting stale files.

```sh
python scripts/verify_release.py v0.2.0a1
python -m build --outdir candidate-dist
python -m twine check --strict "candidate-dist/*"
python scripts/check_distribution.py candidate-dist
```

Install the resulting wheel into a second, fresh environment with pytest. From the repository
root, run the installed interpreter in isolated mode.

```sh
python -I -m pytest -q tests/test_cli_json_contract.py tests/test_contract_review.py tests/persistence/test_migration.py tests/test_workbench.py tests/test_source_times.py
python -I examples/custom-loader/run.py
python -I examples/custom-extractor/run.py
```

Run the six [release-pinned example suites](use-cases.md) on the supported release, record
the interpreter and version tested and distinguish UiPath Studio execution from bridge tests.
Change pins only after checking example output on the new version.

## Publication and verification

1. Prepare a signed `v<version>` tag on the verified commit and a draft GitHub release.
   Publishing the GitHub release triggers the [release workflow](../.github/workflows/release.yml).
   The workflow checks the tag, release channel, main CI result and distributions.
2. For `a`, `b` or `rc` tags, mark the release as a prerelease. Review the protected
   `testpypi` deployment. Install ordinary dependencies from PyPI first, then install the
   exact candidate with `--index-url https://test.pypi.org/simple/ --no-deps`.
   Check the installed path, versions, migration and example.
3. For a final version, publish a separate non-prerelease after review of the candidate.
   Review the protected `pypi` deployment. Only the publishing job requests an OIDC
   token. Configure [Trusted Publishing](https://docs.pypi.org/trusted-publishers/) for
   `docchrono/docchrono`, `release.yml` and the matching environment on each index.
4. Inspect the workflow outcome and the actual index file hashes, metadata and attestations.
   Install the exact published version in a clean environment and rerun the smoke checks.
   Record the run and results. Use a new version if the artifact needs correction.
