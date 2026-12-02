"""`loom --version` names this package's version: the command group, the installed `loom` script and `python -m loom`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from loom import __version__
from loom.cli import main


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_names_the_package_version(flag: str) -> None:
    result = CliRunner().invoke(main, [flag])
    assert result.exit_code == 0
    assert result.output == f"loom {__version__}\n"


@pytest.mark.parametrize(
    "command", [[str(Path(sys.executable).parent / "loom")], [sys.executable, "-m", "loom"]], ids=["script", "module"]
)
def test_the_entry_points_answer_version(command: list[str], isolated_home: Path) -> None:
    done = subprocess.run([*command, "--version"], capture_output=True, text=True, check=True)
    assert done.stdout == f"loom {__version__}\n"
    assert not any(isolated_home.iterdir())
