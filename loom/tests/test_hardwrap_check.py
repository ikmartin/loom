"""The hard-wrap check (`scripts/checks/hardwrap.py`) reads a diff whose lines are not all UTF-8, as the deletion of a Latin-1 file makes one."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

HARDWRAP = Path(__file__).resolve().parents[2] / "scripts" / "checks" / "hardwrap.py"


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def hardwrap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("hardwrap_check", HARDWRAP)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    git(tmp_path, "init", "-q")
    return module


def test_a_deleted_latin1_file_does_not_stop_the_check(hardwrap: ModuleType, tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "old.md").write_bytes(b"caf\xe9 au lait\n")
    (docs / "kept.md").write_text("One paragraph.\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    (docs / "old.md").unlink()
    (docs / "kept.md").write_text("One paragraph.\n\nA second, broken\nacross two lines.\n")
    assert hardwrap.added_lines("HEAD") == {"docs/kept.md": {2, 3, 4}}
