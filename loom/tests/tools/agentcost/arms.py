"""The arms an agent's cost is measured in: plain Claude Code in a folder holding the paper, and the same with what v0.2 offers an agent.

An arm is the folder a session starts in and what the Claude call adds to the common one in `run.py`. `V02` is where v0.2's agent surface comes in as it is built: its orientation and skills written in `setup`, its MCP server in `flags`, its commands in `allowed`, and a person's act through loom's own surface (Keep, a check) in `act`.
"""

from __future__ import annotations

import os
import shlex
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from loom import modes

#: This tree's loom, from the package's own environment (`uv sync` in loom/), never the `loom` on the person's PATH.
LOOM_BIN = Path(__file__).resolve().parents[3] / ".venv" / "bin" / "loom"


@dataclass
class Cell:
    """One scenario played in one arm, once: `rd` holds `work/` (the session's folder), `home/` (a scratch HOME for loom) and `log/`."""

    scenario: str
    arm: str
    rep: str
    rd: Path
    materials: Path  # the scenario's materials folder: its paper/ and patches/

    @property
    def work(self) -> Path:
        return self.rd / "work"

    @property
    def home(self) -> Path:
        return self.rd / "home"


class Plain:
    """Plain Claude Code: the paper's files in a folder, nothing else."""

    def setup(self, cell: Cell) -> None:
        """Fill `work/` with the scenario's paper."""
        paper = cell.materials / "paper"
        if not paper.is_dir():
            raise FileNotFoundError(f"no paper folder at {paper}")
        shutil.copytree(paper, cell.work, dirs_exist_ok=True)

    def allowed(self, cell: Cell) -> list[str]:
        """Tools allowed beyond the common list."""
        return []

    def flags(self, cell: Cell) -> list[str]:
        """Further arguments to `claude` (`--mcp-config FILE`, `--plugin-dir DIR`)."""
        return []

    def env(self, cell: Cell, env: dict[str, str]) -> dict[str, str]:
        """The Claude process's environment, given the common one."""
        return env

    def act(self, cell: Cell, name: str) -> str | None:
        """Perform the person's act NAME through the arm's own surface and say what was done; None where the arm has none, so the person says the turn's fallback to the agent."""
        return None

    def teardown(self, cell: Cell) -> None:
        """Stop whatever `setup` started."""


class V02(Plain):
    """Plain, plus what v0.2 offers an agent: this tree's `loom` first on PATH, run with its HOME and XDG folders in the cell's scratch home, and allowed as a Bash command; and loom's modes placed in the folder as skills. No orientation tells the agent of loom yet."""

    def __init__(self, loom_bin: Path = LOOM_BIN) -> None:
        self.loom_bin = loom_bin

    def setup(self, cell: Cell) -> None:
        super().setup(cell)
        if not self.loom_bin.exists():
            raise FileNotFoundError(f"no loom at {self.loom_bin}: run `uv sync` in loom/ first")
        home = cell.home
        xdg = {
            "XDG_CONFIG_HOME": ".config",
            "XDG_DATA_HOME": ".local/share",
            "XDG_STATE_HOME": ".local/state",
            "XDG_CACHE_HOME": ".cache",
        }
        exports = " ".join(f"{k}={shlex.quote(str(home / v))}" for k, v in xdg.items())
        shim = cell.rd / "bin" / "loom"
        shim.parent.mkdir(parents=True, exist_ok=True)
        shim.write_text(
            f'#!/bin/sh\nexport HOME={shlex.quote(str(home))} {exports}\nexec {shlex.quote(str(self.loom_bin))} "$@"\n'
        )
        shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        modes.place(cell.work)

    def allowed(self, cell: Cell) -> list[str]:
        return ["Bash(loom)", "Bash(loom *)"]

    def env(self, cell: Cell, env: dict[str, str]) -> dict[str, str]:
        return {**env, "PATH": os.pathsep.join([str(cell.rd / "bin"), env.get("PATH", "")])}


ARMS: dict[str, type[Plain]] = {"plain": Plain, "v02": V02}
