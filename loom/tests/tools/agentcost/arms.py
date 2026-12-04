"""The arms an agent's cost is measured in: plain Claude Code in a folder holding the paper, and the same with what v0.2 offers an agent.

An arm is the folder a session starts in and what the Claude call adds to the common one in `run.py`. `V02` is v0.2's agent surface: its orientation and skills placed and `loom serve` started in `setup`, its MCP server in `flags`, its commands and tools in `allowed`; a person's act through loom's own surface in `act`, where a check is recorded through the running server as the viewer records it, and Keep is still said.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loom import modes
from loom.cli import AGENT_MARKERS

#: This tree's loom, from the package's own environment (`uv sync` in loom/), never the `loom` on the person's PATH.
LOOM_BIN = Path(__file__).resolve().parents[3] / ".venv" / "bin" / "loom"
#: Seconds `loom serve` may take to start and end its first compile.
SERVE_WAIT = 180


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

    def act(self, cell: Cell, turn: dict[str, Any]) -> str | None:
        """Perform the person's act, the script's `turn`, through the arm's own surface and say what was done; None where the arm has none, so the person says the turn's fallback to the agent."""
        return None

    def teardown(self, cell: Cell) -> None:
        """Stop whatever `setup` started."""


class V02(Plain):
    """Plain, plus what v0.2 offers an agent, set up as the person would have it: this tree's `loom` first on PATH, run with its HOME and XDG folders in the cell's scratch home, and allowed as a Bash command; loom's modes as skills and its orientation as a rule, as `loom add-modes` places them; `loom serve` running on the folder, as it does while the person reads, so a printed number resolves; and `loom mcp` attached with `--mcp-config`, its tools allowed."""

    def __init__(self, loom_bin: Path = LOOM_BIN) -> None:
        self.loom_bin = loom_bin
        self.served: subprocess.Popen[bytes] | None = None
        self.port: int | None = None  # the running `loom serve`'s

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
        config = {
            "mcpServers": {"loom": {"command": str(shim), "args": ["mcp"]}}
        }  # as `claude mcp add loom -- loom mcp` has it
        (cell.rd / "mcp.json").write_text(json.dumps(config))
        self.served = self.serve(cell, shim)

    def serve(self, cell: Cell, shim: Path) -> subprocess.Popen[bytes] | None:
        """`loom serve` on the folder, as the person runs it, with no agent marker, once its first compile has ended; None where it did not start (no TeX, no built viewer), its words in `serve.log`."""
        env = {k: v for k, v in os.environ.items() if k not in AGENT_MARKERS}
        log = cell.rd / "serve.log"
        with open(log, "wb") as out:
            p = subprocess.Popen([str(shim), "serve", str(cell.work), "--port", "0"], env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)  # fmt: skip
        end = time.monotonic() + SERVE_WAIT
        while p.poll() is None and time.monotonic() < end:
            if port := re.search(r"http://127\.0\.0\.1:(\d+)/", log.read_text(errors="replace")):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port[1]}/api/state", timeout=5) as got:
                        if (state := json.loads(got.read())).get("last") is not None or state.get("document") is None:
                            self.port = int(port[1])
                            return p
                except (OSError, ValueError):
                    pass
            time.sleep(0.5)
        return p if p.poll() is None else None

    def allowed(self, cell: Cell) -> list[str]:
        return ["Bash(loom)", "Bash(loom *)", "mcp__loom"]

    def flags(self, cell: Cell) -> list[str]:
        return ["--mcp-config", str(cell.rd / "mcp.json")]

    def act(self, cell: Cell, turn: dict[str, Any]) -> str | None:
        """The person's checks of the results the turn's `checks` name by their printed heads, recorded as the viewer records them, through the running `loom serve`; None where nothing serves, the turn names none or a check is refused, the reason on stderr, so the person says it instead."""
        heads = turn.get("checks")
        if not heads or self.port is None:
            return None
        try:
            made = [f"{head} ({self.check(head)})" for head in heads]
        except (OSError, ValueError, LookupError) as e:
            print(f"{cell.rd.name}: {turn['name']} not recorded through loom serve, said instead: {e}", file=sys.stderr)
            return None
        return "checked through loom serve: " + ", ".join(made)

    def check(self, head: str) -> str:
        """Record the person's check of the result whose head the PDF prints as `head`, a POST to `/api/checks` as the viewer's page sends it, and give the check's id; a save not yet compiled is waited for, up to `SERVE_WAIT` seconds."""
        end = time.monotonic() + SERVE_WAIT
        while time.monotonic() < end:
            state = self._call("/api/state")[1]
            status, report = (0, {}) if state["compiling"] or not state["pdf"] else self._call(f"/api/report?v={state['pdf']}")  # fmt: skip
            if status == 200:
                ids = [r["id"] for r in report["results"] if r["printed"] == head]
                if not ids:
                    raise LookupError(f"the PDF prints no {head}")
                status, said = self._call("/api/checks", {"v": state["pdf"], "result": ids[0]})
                if status == 201:
                    return str(said["id"])
                if said.get("error") not in ("changed", "stale-pdf"):  # anything but a save still compiling
                    raise ValueError(f"{head}: {said.get('message') or status}")
            time.sleep(1)
        raise TimeoutError(f"{head}: the saved paper did not compile within {SERVE_WAIT} s")

    def _call(self, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        """GET `path` from the running server, or POST `body` there with the headers a browser sets on the viewer's own page; the status and the JSON answered, {} for none."""
        own = f"http://127.0.0.1:{self.port}"
        sent = {"Content-Type": "application/json", "Origin": own, "Sec-Fetch-Site": "same-origin"}
        data = None if body is None else json.dumps(body).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(own + path, data, sent if data else {}), timeout=30) as got:  # fmt: skip
                status, raw = got.status, got.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, {}

    def teardown(self, cell: Cell) -> None:
        if self.served is not None and self.served.poll() is None:
            os.killpg(self.served.pid, signal.SIGTERM)
            try:
                self.served.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(self.served.pid, signal.SIGKILL)
        self.served, self.port = None, None

    def env(self, cell: Cell, env: dict[str, str]) -> dict[str, str]:
        return {**env, "PATH": os.pathsep.join([str(cell.rd / "bin"), env.get("PATH", "")])}


ARMS: dict[str, type[Plain]] = {"plain": Plain, "v02": V02}
