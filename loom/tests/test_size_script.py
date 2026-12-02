"""`scripts/size` counts each package's non-blank source and test lines, in the working tree and at a commit."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

SIZE = Path(__file__).resolve().parents[2] / "scripts" / "size"


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=root, check=True, capture_output=True
    )


def write(root: Path, rel: str, text: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


@pytest.fixture
def size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    loader = importlib.machinery.SourceFileLoader("size_script", str(SIZE))
    spec = importlib.util.spec_from_loader("size_script", loader)
    assert spec
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    git(tmp_path, "init", "-q")
    return module


def test_source_and_tests_are_counted_apart_and_configuration_not_at_all(size: ModuleType, tmp_path: Path) -> None:
    write(tmp_path, "loom/src/loom/a.py", "x = 1\n\n\ny = 2\n")
    write(tmp_path, "loom/tests/test_a.py", "def test() -> None:\n    pass\n")
    write(tmp_path, "loom/pyproject.toml", "[project]\nname = 'x'\n")
    write(tmp_path, "viewer/src/routes/+page.svelte", "<main></main>\n")
    write(tmp_path, "viewer/src/lib/x.test.ts", "it('x', () => {});\n")
    write(tmp_path, "viewer/src/generated/big.ts", "export const x = 1;\n" * 50)
    write(tmp_path, ".gitignore", "generated/\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    write(tmp_path, "loom/src/loom/b.py", "z = 3\n")
    assert size.counts("HEAD") == {
        ("loom", "source"): 2,
        ("loom", "tests"): 2,
        ("viewer", "source"): 1,
        ("viewer", "tests"): 1,
    }
    now = size.counts()
    assert (now["loom", "source"], now["viewer", "source"]) == (3, 1)
