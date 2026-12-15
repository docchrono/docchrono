import json
import subprocess
import sysconfig
from pathlib import Path

import pytest


def run_cli(*args: Path | str) -> subprocess.CompletedProcess[bytes]:
    command = Path(sysconfig.get_path("scripts")) / "docchrono"
    return subprocess.run([command, *args, "--json"], capture_output=True, check=False)


def test_installed_json_commands(tmp_path: Path) -> None:
    source = tmp_path / "明細 résumé 1.txt"
    source.write_text("Jordan Ellis approved Contract #428.", encoding="utf-8")
    saved = tmp_path / "édition 一.json"
    build = run_cli("build", source, "--output", saved)
    assert build.returncode == 0, build.stderr
    summary = json.loads(build.stdout)
    assert summary["complete"] and summary["events"] == 1
    assert b"Saved:" in build.stderr
    inspect = run_cli("inspect", saved)
    assert inspect.returncode == 0, inspect.stderr
    assert json.loads(inspect.stdout) == summary
    timeline = run_cli("timeline", saved)
    assert timeline.returncode == 0, timeline.stderr
    assert json.loads(timeline.stdout)[0]["sources"] == [source.name]
    assert json.loads(timeline.stdout)[0]["interpretations"][0]["state"] == "automatic"
    revised = tmp_path / "revised.json"
    result = run_cli("revise", saved, source, "--output", revised)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["events"] == 1
    assert json.loads(run_cli("diff", saved, revised).stdout)["changed"] is False
    original = saved.read_bytes()
    assert run_cli("revise", saved, source, "--output", saved).returncode == 1
    assert saved.read_bytes() == original
    for ext in ("html", "csv"):
        destination = tmp_path / ("résumé." + ext)
        describe = run_cli("export", saved, "--output", destination, "--preview")
        assert describe.returncode == 0 and not destination.exists()
        assert json.loads(describe.stdout)["quotes"] == "omitted"
        result = run_cli("export", saved, "--output", destination, "--include-quotes")
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["quotes"] == "included"
        assert b"Jordan Ellis approved Contract #428" in destination.read_bytes()
        assert b"Jordan Ellis approved Contract #428." not in destination.read_bytes()
        assert run_cli("export", saved, "--output", destination).returncode == 1
    assert run_cli("export", saved, "--output", saved).returncode == 1
    assert saved.read_bytes() == original


def test_partial_and_strict_build(tmp_path: Path) -> None:
    (tmp_path / "one.txt").write_text("No events here.", encoding="utf-8")
    (tmp_path / "other.csv").write_text("unsupported", encoding="utf-8")
    partial = run_cli("build", tmp_path)
    assert partial.returncode == 2, partial.stderr
    summary = json.loads(partial.stdout)
    assert not summary["complete"]
    assert summary["document_failures"] == 1
    assert summary["failures"] == [{"code": "UNSUPPORTED_FORMAT", "stage": "PARSE"}]
    strict = run_cli("build", tmp_path, "--strict")
    assert strict.returncode == 1
    assert not strict.stdout and b"strict mode" in strict.stderr


@pytest.mark.parametrize("command", ["build", "inspect", "timeline"])
def test_command_failure_has_no_partial_json(tmp_path: Path, command: str) -> None:
    result = run_cli(command, tmp_path / "missing.json")
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr.startswith(b"docchrono:")


@pytest.mark.parametrize("command", ["diff", "revise", "export"])
def test_missing_case_leaves_no_json_or_output(tmp_path: Path, command: str) -> None:
    source = tmp_path / "source.txt"
    source.write_text("Jordan Ellis approved Contract #428.", encoding="utf-8")
    valid = tmp_path / "valid.json"
    missing = tmp_path / "missing.json"
    revised = tmp_path / "next.json"
    report = tmp_path / "report.csv"
    build = run_cli("build", source, "--output", valid)
    assert build.returncode == 0, build.stderr
    args: dict[str, tuple[Path | str, ...]] = {
        "diff": (valid, missing),
        "revise": (missing, source, "-o", revised),
        "export": (missing, "-o", report),
    }
    result = run_cli(command, *args[command])
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr.startswith(b"docchrono:")
    assert not revised.exists()
    assert not report.exists()
