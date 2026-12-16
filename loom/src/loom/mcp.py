"""`loom mcp`: an MCP server over stdio whose tools are the agent's commands (`cli.AGENT_COMMANDS`), each call run as the `loom` command it stands for, in the quilt and under an agent marker, so the table and its guard stand behind every call.

A tool keeps its command's name (`loom lean check` is `loom_lean_check`), its options are its arguments (`--says` is `says`), and its description is the command's help. The protocol is JSON-RPC, one message a line; the server answers `initialize`, `ping`, `tools/list` and `tools/call`, which is all a client needs of it, so no MCP library is used. A file a command hands the agent (`here.HANDOVER`), a crop, comes back as image content and is deleted.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import IO, Any

import click

from loom import __version__, here

#: The protocol versions spoken: a client's own where it is one of them, else the latest.
VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
#: The options the server supplies itself, or that a call has no use for.
SUPPLIED = ("--quilt", "--help")
#: The marker a call runs under where the client's environment sets none.
MARKER = "loom-mcp"


class Refused(Exception):
    """A request the server cannot answer, with its JSON-RPC error code."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def tools() -> dict[str, tuple[str, click.Command]]:
    """Each tool by its name, with the command path it runs and the command: every one of `AGENT_COMMANDS` but `mcp` itself."""
    from loom.cli import AGENT_COMMANDS, main

    out = {}
    for path in AGENT_COMMANDS:
        if path == "mcp":
            continue
        cmd: click.Command = main
        for word in path.split():
            cmd = cmd.commands[word]  # type: ignore[attr-defined]
        out["loom_" + path.replace(" ", "_")] = (path, cmd)
    return out


def _params(cmd: click.Command) -> list[tuple[str, click.Parameter, dict[str, Any]]]:
    """A command's parameters as a tool's arguments: each one's name, the parameter, and its schema. An argument that takes several words is one string, the name it is (`Lemma 3.2`), unless its metavar lists several (`[DECL]...`), a list."""
    out = []
    for p in cmd.params:
        if isinstance(p, click.Option) and (set(p.opts) & set(SUPPLIED) or p.hidden):
            continue
        prop: dict[str, Any] = {"type": "string"}
        if isinstance(p, click.Option) and p.is_flag:
            prop = {"type": "boolean"}
        elif isinstance(p.type, click.types.IntParamType):
            prop = {"type": "integer"}
        elif isinstance(p, click.Argument) and p.nargs == -1 and (p.metavar or "").endswith("..."):
            prop = {"type": "array", "items": {"type": "string"}}
        if isinstance(p, click.Option) and p.help:
            prop["description"] = p.help
        name = (p.name or "") if isinstance(p, click.Argument) else _flag(p).lstrip("-").replace("-", "_")
        out.append((name, p, prop))
    return out


def _flag(p: click.Parameter) -> str:
    """An option's long name, `--says`."""
    return next((o for o in p.opts if o.startswith("--")), p.opts[0])


def listed() -> list[dict[str, Any]]:
    """`tools/list`'s tools: name, description and input schema."""
    out = []
    for name, (_, cmd) in tools().items():
        params = _params(cmd)
        schema = {
            "type": "object",
            "properties": {n: prop for n, _, prop in params},
            "required": [n for n, p, _ in params if p.required],
            "additionalProperties": False,
        }
        out.append({"name": name, "description": (cmd.help or "").strip(), "inputSchema": schema})
    return out


def argv(name: str, arguments: dict[str, Any], quilt: Path) -> list[str]:
    """The command line after `loom` that a call stands for; `Refused` for an unknown tool or argument, a missing one, one of the wrong kind, a text of `-`, which a shell reads from stdin and a call has none of, or one that is not UTF-8."""
    if name not in (known := tools()):
        raise Refused(-32602, f"no tool {name}; tools/list names them")
    path, cmd = known[name]
    params = _params(cmd)
    unknown = set(arguments) - {n for n, _, _ in params}
    missing = [n for n, p, _ in params if p.required and arguments.get(n) in (None, "", [])]
    if unknown or missing:
        raise Refused(-32602, f"{name} takes no {', '.join(sorted(unknown))}" if unknown else f"{name} needs {', '.join(missing)}")  # fmt: skip
    options, words = [*path.split(), "--quilt", str(quilt)], []
    for n, p, prop in params:
        value = arguments.get(n)
        kind = {"string": str, "integer": int, "boolean": bool, "array": list}[prop["type"]]
        if value is None:
            continue
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise Refused(-32602, f"{name}: {n} is a {prop['type']}, not {type(value).__name__}")
        given = [str(v) for v in value] if isinstance(value, list) else [str(value)]
        if any(v.strip() == "-" for v in given):
            raise Refused(-32602, f"{name}: {n} is -, which a shell reads from stdin; give the text itself")
        if any("\ud800" <= c <= "\udfff" for v in given for c in v):  # half a character, which JSON can spell
            raise Refused(-32602, f"{name}: {n} is not UTF-8")
        if isinstance(p, click.Argument):
            words += given
        elif prop["type"] == "boolean":
            options += [_flag(p)] if value else []
        else:
            options += [_flag(p), *given]
    return options + (["--", *words] if words else [])


def call(name: str, arguments: dict[str, Any], quilt: Path) -> dict[str, Any]:
    """`tools/call`: the command run in the quilt under an agent marker, in the folder the client started loom in where that stands in the quilt, so a path means what it means to the client; its output as text, the files it handed over as images, and `isError` where it exited other than 0."""
    line = argv(name, arguments, quilt)
    handover = Path(tempfile.mkdtemp(prefix="loom-mcp-"))
    env = {**os.environ, "AI_AGENT": os.environ.get("AI_AGENT") or MARKER, here.HANDOVER: str(handover)}
    try:
        done = subprocess.run(
            [sys.executable, "-m", "loom", *line],
            cwd=folder if quilt in (folder := Path.cwd()).parents else quilt,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        images = [
            {"type": "image", "data": base64.b64encode(p.read_bytes()).decode(), "mimeType": "image/png"}
            for p in sorted(handover.glob("*.png"))
        ]
    finally:
        shutil.rmtree(handover, ignore_errors=True)
    text = "\n".join(t.rstrip("\n") for t in (done.stdout, done.stderr) if t.strip()) or f"(exit {done.returncode})"
    return {"content": [{"type": "text", "text": text}, *images], "isError": done.returncode != 0}


def answer(method: str, params: dict[str, Any], quilt: Path) -> dict[str, Any]:
    """The result of one request; `Refused` for a method the server does not answer."""
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in VERSIONS else VERSIONS[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "loom", "version": __version__},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": listed()}
    if method == "tools/call":
        return call(str(params.get("name")), dict(params.get("arguments") or {}), quilt)
    raise Refused(-32601, f"loom mcp does not answer {method}")


def serve(quilt: Path, lines: Iterable[str] = sys.stdin, out: IO[str] = sys.stdout) -> None:
    """Answer each request read from `lines` on `out`, one at a time, until the client closes the input; a notification is read and answered with nothing.

    Parameters
    ----------
    quilt : Path
        The quilt's folder, where each command runs.
    lines : iterable of str, default stdin
        The client's messages, one a line.
    out : text stream, default stdout
        Where the answers go, one a line.
    """
    for line in lines:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict):
                raise ValueError
        except ValueError:
            reply: dict[str, Any] = {"id": None, "error": {"code": -32700, "message": "not a JSON-RPC message"}}
        else:
            if "id" not in msg:
                continue
            try:
                reply = {"id": msg["id"], "result": answer(str(msg.get("method")), msg.get("params") or {}, quilt)}
            except Refused as no:
                reply = {"id": msg["id"], "error": {"code": no.code, "message": str(no)}}
        out.write(json.dumps({"jsonrpc": "2.0", **reply}) + "\n")
        out.flush()
