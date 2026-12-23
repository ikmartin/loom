"""`loom mcp` (`loom.mcp`): the agent's commands as MCP tools over stdio, read off the one table, each call run as its command under an agent marker; spoken to here as a client speaks to it, one JSON-RPC message a line, through a real process."""

# ruff: noqa: F811 -- out and served, fixtures, are imported and then named by the tests that take them
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from loom import mcp, records
from loom.cli import AGENT_COMMANDS
from loom.tex import Build
from test_here import _place, served  # noqa: F401
from test_pdfmap import out  # noqa: F401
from test_records import SOURCE, Quilt


def talk(quilt: Path, *messages: dict[str, Any] | str) -> list[dict[str, Any]]:
    """Each answer `loom mcp QUILT` gives to these messages, sent as a client sends them."""
    lines = "".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in messages)
    done = subprocess.run([sys.executable, "-m", "loom", "mcp", str(quilt)], input=lines, capture_output=True, text=True, timeout=120)  # fmt: skip
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in done.stdout.splitlines()]


def calling(n: int, name: str, **arguments: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def test_the_tools_are_the_table_s_commands_with_their_options_as_arguments() -> None:
    tools = {t["name"]: t for t in mcp.listed()}
    assert set(tools) == {"loom_" + c.replace(" ", "_") for c in AGENT_COMMANDS if c != "mcp"}
    note = tools["loom_comment"]["inputSchema"]
    assert (
        set(note["properties"])
        == {"what", "says", "quote", "variant", "reply", "resolve", "discard", "for", "as", "document"}
        and note["required"] == []
    )
    # WHAT is a name, one string, though --reply leaves it out
    assert note["properties"]["what"]["type"] == "string" and not note["additionalProperties"]
    assert tools["loom_resolve"]["inputSchema"]["required"] == ["what"]
    assert tools["loom_lean_check"]["inputSchema"]["properties"]["names"]["type"] == "array"
    assert tools["loom_lean_check"]["inputSchema"]["properties"]["record"]["type"] == "boolean"
    assert tools["loom_resolve"]["description"].startswith("Show the result of a document that WHAT names")
    assert (
        "whose thread ends in their reply"
        in tools["loom_suggest"]["inputSchema"]["properties"]["redoes"]["description"]
    )
    assert mcp.argv("loom_comment", {"what": "Lemma 1", "says": "Why?"}, Path("/q")) == [
        "comment", "--quilt", "/q", "--says", "Why?", "--", "Lemma 1"
    ]  # fmt: skip
    assert mcp.argv("loom_comment", {"reply": "m-aaaaaaaa", "says": "Yes."}, Path("/q")) == [
        "comment", "--quilt", "/q", "--says", "Yes.", "--reply", "m-aaaaaaaa"
    ]  # fmt: skip


def test_a_client_lists_the_tools_and_each_call_runs_its_command_as_an_agent_s(tmp_path: Path) -> None:
    q = Quilt(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    init = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}  # fmt: skip
    answers = talk(
        q.root,
        init,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        calling(2, "loom_resolve", what="Lemma 1"),
        calling(3, "loom_comment", what="Lemma 1", quote="an even cycle", says="Why even?"),
        calling(4, "loom_comment", what="Lemma 1", says="-"),
        calling(5, "loom_resolve", what="Lemma 9"),
        calling(6, "loom_keep", id="s-aaaaaaaa"),
        calling(7, "loom_comment", what="Lemma 1", quilt="/elsewhere"),
        {"jsonrpc": "2.0", "id": 8, "method": "resources/list"},
        "not json",
    )
    assert [a.get("id") for a in answers] == [0, 1, 2, 3, 4, 5, 6, 7, 8, None]
    assert answers[0]["result"]["protocolVersion"] == "2025-06-18" and "tools" in answers[0]["result"]["capabilities"]
    assert len(answers[1]["result"]["tools"]) == len(AGENT_COMMANDS) - 1
    resolved = answers[2]["result"]
    assert not resolved["isError"] and resolved["content"][0]["text"].startswith("Lemma 1, main.tex lines 4–6")
    assert answers[3]["result"]["content"][0]["text"] == "Filed a comment on Lemma 1 (main.tex:4), on the words quoted."
    [note] = records.read(q.root).comments.values()
    assert (note.by, note.quote, note.body) == ("agent", "an even cycle", "Why even?")
    assert "is -, which a shell reads from stdin" in answers[4]["error"]["message"]
    assert answers[5]["result"]["isError"] and "names no result" in answers[5]["result"]["content"][0]["text"]
    assert answers[6]["error"]["code"] == -32602 and answers[7]["error"]["message"] == "loom_comment takes no quilt"
    assert answers[8]["error"]["code"] == -32601 and answers[9]["error"]["code"] == -32700


def test_what_the_person_has_open_comes_back_with_its_crop_as_an_image_and_leaves_no_file(
    served: tuple[Path, int], out: Path
) -> None:
    quilt, port = served
    place = {
        "view": "docs",
        "opened": "main.tex",
        "v": 1,
        "top": {"page": 1, "y": 710},
        "bottom": {"page": 1, "y": 600},
        "selection": None,
    }
    assert _place(port, place) == 204
    [got] = talk(quilt, calling(1, "loom_here"))
    text, image = got["result"]["content"]
    assert text["text"].splitlines()[1:] == ["In view: Lemma 1 (main.tex:5–7); Lemma 2 (main.tex:8–12).", "A crop of the region is attached."]  # fmt: skip
    assert image["mimeType"] == "image/png" and base64.b64decode(image["data"]).startswith(b"\x89PNG")
    assert sorted(p.name for p in quilt.iterdir()) == ["main.tex"]
