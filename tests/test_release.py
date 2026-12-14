import os
import subprocess
import sys
from pathlib import Path

import pytest

VERIFY = Path(__file__).resolve().parents[1] / "scripts" / "verify_release.py"


@pytest.mark.parametrize(
    ("version", "channel", "allowed"),
    [
        ("0.2.0a1", "true", True),
        ("0.2.0b2", "true", True),
        ("0.2.0rc3", "false", False),
        ("0.2.0a1", "false", False),
        ("0.2.0", "true", False),
        ("0.2.0", "false", True),
    ],
)
def test_tag_and_publication_channel(
    tmp_path: Path, version: str, channel: str, allowed: bool
) -> None:
    package = tmp_path / "src" / "docchrono"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(f'__version__ = "{version}"\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nversion = "{version}"\n', encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, VERIFY, f"v{version}"],
        cwd=tmp_path,
        env={**os.environ, "RELEASE_PRERELEASE": channel},
        check=False,
        capture_output=True,
    )
    assert result.returncode == (0 if allowed else 1)
    if not allowed:
        assert b"release channel" in result.stderr
