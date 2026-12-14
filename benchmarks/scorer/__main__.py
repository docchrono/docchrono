from __future__ import annotations

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import docchrono

from .evaluate import OMISSIONS, CaseScore, run_case
from .fixtures import Dataset, load_dataset

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = ROOT / "benchmarks" / "data" / "v1.json"


def _revision() -> str | None:
    source = Path(docchrono.__file__).resolve().parent
    if source.parent.name != "src" or not (source.parents[1] / "pyproject.toml").is_file():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def _core_digest() -> str:
    root = Path(docchrono.__file__).resolve().parent
    digest = sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def evaluate(dataset: Dataset, *, split: str = "all") -> dict[str, object]:
    cases: list[dict[str, object]] = []
    slices: dict[str, CaseScore] = {}
    environments: list[dict[str, object]] = []
    for fixture in dataset.cases:
        if split != "all" and fixture.split != split:
            continue
        result = run_case(fixture)
        slice_key = f"{fixture.origin}/{fixture.split}"
        slices.setdefault(slice_key, CaseScore()).counts.update(result.counts)
        if result.environment not in environments:
            environments.append(result.environment)
        cases.append(
            {
                "case": fixture.id,
                "family": fixture.family,
                "origin": fixture.origin,
                "split": fixture.split,
                "metrics": result.metrics(),
                "errors": result.errors,
            }
        )
    if not cases:
        raise ValueError(f"dataset contains no cases for split {split!r}")
    return {
        "report_version": "1",
        "dataset_version": dataset.dataset_version,
        "dataset_sha256": sha256(dataset.model_dump_json().encode("utf-8")).hexdigest(),
        "annotation_status": dataset.annotation_status,
        "core_revision": _revision(),
        "core_python_sha256": _core_digest(),
        "environment": environments,
        "split": split,
        "omissions": [*dataset.omissions, *OMISSIONS],
        "metrics": {key: value.metrics() for key, value in sorted(slices.items())},
        "cases": cases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate or score the offline DocChrono corpus.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--split", choices=("all", "development", "held_out"), default="all")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--validate", action="store_true")
    modes.add_argument("--schema", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.schema:
            report = Dataset.model_json_schema()
        else:
            dataset = load_dataset(args.dataset)
            report = (
                {"version": dataset.dataset_version, "cases": len(dataset.cases)}
                if args.validate
                else evaluate(dataset, split=args.split)
            )
        output = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        if args.output is None:
            print(output, end="")
        else:
            if args.output.resolve() == args.dataset.resolve():
                raise ValueError("output must differ from the source dataset")
            args.output.write_bytes(output.encode("utf-8"))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
