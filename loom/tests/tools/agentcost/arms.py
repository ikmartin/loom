"""The arms an agent's cost is measured in: plain Claude Code in a folder holding the paper, and the same with what v0.2 offers an agent.

An arm is the folder a session starts in and what the Claude call adds to the common one in `run.py`. `V02Arm` is v0.2's agent surface: its orientation and skills placed and `loom serve` started in `setup`, its MCP server in `flags`, its commands and tools in `allowed`; a person's act through loom's own surface in `act`, where a reply is sent through the running server as the viewer sends it, and Keep is still said; and in `replies`, how many of the person's replies to agents an agent answered.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loom import documents, modes, records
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
    #: The document the person chose to read, where the paper's folder holds several; '' where it holds one.
    main: str = ""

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

    def replies(self, cell: Cell) -> dict[str, int] | None:
        """How many records the person replied to an agent in (`asked`), and in how many an agent's reply now has the last word (`answered`); None where the arm has no replies."""
        return None

    def teardown(self, cell: Cell) -> None:
        """Stop whatever `setup` started."""


def watch(port: int, found: list[str]) -> Any:
    """`/api/state` as the viewer's page asks it, with the documents of `found` open and on screen."""
    query = urllib.parse.urlencode({"viewer": "agentcost", "said": 1, "open": found, "shown": found}, doseq=True)
    asked = urllib.request.Request(f"http://127.0.0.1:{port}/api/state?{query}", headers={"Sec-Fetch-Site": "same-origin"})  # fmt: skip
    with urllib.request.urlopen(asked, timeout=5) as got:
        return json.loads(got.read())


class V02Arm(Plain):
    """Plain, plus what v0.2 offers an agent, set up as the person would have it: this tree's `loom` first on PATH, run with its HOME and XDG folders in the cell's scratch home, and allowed as a Bash command; loom's modes as skills and its orientation as a rule, as `loom add-modes` places them; `loom serve` running on the folder with a document open in a tab, the script's `main` where the folder holds several, as it is while the person reads, so a printed number resolves; and `loom mcp` attached with `--mcp-config`, its tools allowed."""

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
        shim = self.shim(cell)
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

    def shim(self, cell: Cell) -> Path:
        """The `loom` the cell runs, first on its PATH."""
        return cell.rd / "bin" / "loom"

    def act(self, cell: Cell, turn: dict[str, Any]) -> str | None:
        """`agent-comment` files the turn's `comment` as an agent files one, with `loom comment` under an agent marker; `reply` replies as the person on the card of the comment an agent filed last, a POST to the running server as the viewer's page sends it. Any other act, or a reply with no server, is None."""
        if turn["name"] == "agent-comment":
            c = turn["comment"]
            argv = [str(self.shim(cell)), "comment", c["what"], "--quote", c["quote"], "--says", c["says"]]
            done = subprocess.run(argv, cwd=cell.work, env={**os.environ, "AI_AGENT": "agentcost"}, capture_output=True, text=True)  # fmt: skip
            return (done.stdout + done.stderr).strip()
        if turn["name"] != "reply" or self.port is None:
            return None
        filed = [n.id for n in records.read(cell.work).comments.values() if n.by != records.PERSON]
        own = f"http://127.0.0.1:{self.port}"
        asked = urllib.request.Request(
            f"{own}/api/reply",
            data=json.dumps({"id": filed[-1] if filed else "", "body": turn["body"]}).encode(),
            headers={"Content-Type": "application/json", "Origin": own, "Sec-Fetch-Site": "same-origin"},
        )
        try:
            with urllib.request.urlopen(asked, timeout=30) as got:
                return f"replied to {filed[-1]}: {got.read().decode()}"
        except OSError as no:
            return f"the reply was refused: {no}"

    def replies(self, cell: Cell) -> dict[str, int] | None:
        logs = records.read(cell.work)
        asked = {t.record for t in logs.tasks.values() if t.kind == "reply"}
        found = [logs.comments.get(rid) or logs.suggestions.get(rid) for rid in asked]
        return {
            "asked": len(asked),
            "answered": sum(r is not None and records.last(r) != records.PERSON for r in found),
        }

    def serve(self, cell: Cell, shim: Path) -> subprocess.Popen[bytes] | None:
        """`loom serve` on the folder, as the person runs it, with no agent marker, and the document open as the viewer's page keeps it, once its first compile has ended; None where it did not start (no TeX, no built viewer), its words in `serve.log`."""
        env = {k: v for k, v in os.environ.items() if k not in AGENT_MARKERS}
        log = cell.rd / "serve.log"
        with open(log, "wb") as out:
            p = subprocess.Popen([str(shim), "serve", str(cell.work), "--port", "0"], env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)  # fmt: skip
        end = time.monotonic() + SERVE_WAIT
        while p.poll() is None and time.monotonic() < end:
            if port := re.search(r"http://127\.0\.0\.1:(\d+)/", log.read_text(errors="replace")):
                found = [cell.main] if cell.main else documents.listed(cell.work)[:1]
                with contextlib.suppress(OSError, ValueError):
                    state = watch(int(port[1]), found)
                    if all(d["last"] is not None for d in state["docs"].values()):
                        self.port = int(port[1])
                        threading.Thread(target=self.reading, args=(p, self.port, found), daemon=True).start()
                        return p
            time.sleep(0.5)
        return p if p.poll() is None else None

    def reading(self, p: subprocess.Popen[bytes], port: int, found: list[str]) -> None:
        """Keep the document open while the server runs, as the viewer's page does by asking how it stands."""
        while p.poll() is None:
            with contextlib.suppress(OSError, ValueError):
                watch(port, found)
            time.sleep(10)

    def allowed(self, cell: Cell) -> list[str]:
        return ["Bash(loom)", "Bash(loom *)", "mcp__loom"]

    def flags(self, cell: Cell) -> list[str]:
        return ["--mcp-config", str(cell.rd / "mcp.json")]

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


ARMS: dict[str, type[Plain]] = {"plain": Plain, "v02": V02Arm}
