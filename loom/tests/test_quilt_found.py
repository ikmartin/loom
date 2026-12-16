"""A command run in a folder of a quilt acts on the quilt, the nearest folder upward that holds `quilt.toml` or `.loom/`: each agent's command files on and reads the root's records, over MCP too, a path is read from where the command ran, and nothing makes a second `.loom/`."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from loom import records
from loom.cli import main
from loom.quiltfile import around
from loom.tex import Build
from test_records import SOURCE, Quilt


@pytest.fixture
def q(tmp_path: Path) -> Quilt:
    """SOURCE compiled at the top of a quilt that says it is one, with folders below it."""
    made = Quilt(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    (made.root / "quilt.toml").write_text("")
    (made.root / "notes" / "old").mkdir(parents=True)
    return made


def run(*words: str) -> Result:
    return CliRunner().invoke(main, words)


def looms(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob(".loom"))


def test_the_quilt_is_the_nearest_folder_upward_that_says_so_below_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    """A nested git repository is the quilt's, a quilt inside another is its own, and neither the home folder nor what holds it is ever taken."""
    home = tmp_path / "home"
    deep = home / "quilt" / "code" / "src"
    deep.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    for above in (home, tmp_path):
        (above / ".loom").mkdir()
        (above / "quilt.toml").write_text("")
    assert around(deep) == deep.resolve() and around(home) == home.resolve()
    (home / "quilt" / ".loom").mkdir()
    (home / "quilt" / "code" / ".git").mkdir()
    assert around(deep) == around(home / "quilt") == (home / "quilt").resolve()
    (home / "quilt" / "code" / "quilt.toml").write_text("")
    assert around(deep) == (home / "quilt" / "code").resolve()


def test_each_agent_s_command_two_folders_down_acts_on_the_root(q: Quilt, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(q.root / "notes" / "old")
    monkeypatch.setenv("CLAUDECODE", "1")
    got = run("comment", "Lemma 1", "--says", "Why even?")
    assert got.exit_code == 0 and got.stderr == f"loom: the quilt is {q.root}, and files are named from there\n"
    [c] = records.read(q.root).comments
    assert run("comment", "--reply", c, "--says", "Since.").exit_code == 0
    assert run("suggest", "Lemma 1", "--old", "an even cycle", "--new", "a cycle").exit_code == 0
    held = records.read(q.root)
    assert len(held.comments) == len(held.suggestions) == 1 and held.comments[c].thread
    assert run("resolve", "Lemma 1").stdout.startswith("Lemma 1, main.tex lines 4")
    assert run("library", "search", "x").stdout == "No result of the library matches.\n"
    assert run("lean").stdout.startswith("Lean has not been run on lean/ here")
    assert run("here").exit_code == 1
    assert run("blueprint").stdout.startswith("Wrote the blueprint of main.tex")
    assert looms(q.root) == [".loom"]
    refused = run("lean", "fetch")
    assert refused.exit_code == 2 and "the network, which is the person's to allow" in refused.stderr


def test_a_path_is_read_from_the_current_folder_and_then_from_the_quilt(q: Quilt, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    """A FILE:LINE, `--document` and a note's path; a suggestion's redo stands on the document its record names, whatever the current folder holds by that name."""
    (q.root / "notes" / "main.tex").write_text(SOURCE)
    (q.root / "notes" / "old" / "todo.md").write_text("# Things\n")
    old = records.file_suggestion(q.root, "main.tex", q.now(), "0", "an even cycle", "a cycle", by="person").id
    q.edit("an even cycle", "a long cycle")
    q.compile()
    records.ask(q.root, "main.tex", q.out, old, by="person")
    monkeypatch.chdir(q.root / "notes" / "old")
    for place in ("../../main.tex:4", "main.tex:4", f"{q.root}/main.tex:4"):
        got = run("resolve", place)
        assert got.stdout.startswith("Lemma 1, main.tex lines 4"), (place, got.output)
    for named in ("../../main.tex", "main.tex", f"{q.root}/main.tex"):
        assert run("resolve", "Lemma 1", "--document", named).stdout.startswith("Lemma 1, main.tex"), named
    assert run("resolve", "todo.md").stdout.startswith("notes/old/todo.md: Things")
    monkeypatch.chdir(q.root / "notes")
    assert run("suggest", "Lemma 1", "--old", "a long cycle", "--new", "a cycle", "--redoes", old).exit_code == 0
    assert [s.document for s in records.read(q.root).suggestions.values()] == ["main.tex", "main.tex"]


def test_a_quilt_named_is_taken_as_given_and_a_folder_in_none_as_before(q: Quilt, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    monkeypatch.chdir(q.root / "notes")
    named = run("comment", "Lemma 1", "--says", "x", "--quilt", ".")
    assert named.exit_code == 2 and f"no .tex file in {q.root / 'notes'} begins a document" in named.stderr
    assert run("lean", "--quilt", ".", "check").exit_code == 2 and looms(q.root) == []
    alone = tmp_path / "alone"
    alone.mkdir()
    monkeypatch.chdir(alone)
    got = run("comment", "Lemma 1", "--says", "x")
    assert got.exit_code == 2 and f"no .tex file in {alone} begins a document" in got.stderr and "loom:" not in got.stderr  # fmt: skip


def test_add_modes_and_serve_take_the_quilt_and_say_which(q: Quilt, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(q.root / "notes")
    said = run("add-modes").stderr
    assert said.startswith(f"loom: the quilt is {q.root}") and (q.root / ".claude/skills").is_dir()
    assert not (q.root / "notes/.claude").exists()
    command = [sys.executable, "-m", "loom", "serve", "--port", "0"]
    server = subprocess.Popen(command, stderr=subprocess.PIPE, text=True, cwd=q.root / "notes")
    assert server.stderr is not None
    lines = []
    while "loom serve: http" not in (line := server.stderr.readline()):
        assert line, lines
        lines.append(line)
    server.send_signal(signal.SIGTERM)
    server.communicate(timeout=20)
    assert lines[0].startswith(f"loom: the quilt is {q.root}") and "(1 document;" in line


def test_loom_mcp_started_in_a_folder_of_a_quilt_files_on_the_quilt_and_reads_a_path_from_there(q: Quilt) -> None:
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "loom_comment", "arguments": {"what": "../main.tex:4", "says": "Why?"}}}  # fmt: skip
    done = subprocess.run([sys.executable, "-m", "loom", "mcp"], input=json.dumps(message) + "\n", capture_output=True, text=True, cwd=q.root / "notes", env=dict(os.environ))  # fmt: skip
    got = json.loads(done.stdout)["result"]
    assert not got["isError"], got
    assert len(records.read(q.root).comments) == 1 and looms(q.root) == [".loom"]
