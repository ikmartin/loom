"""`loom mcp`'s server: the agent commands as MCP tools over stdio, each call run as the `loom` command it stands for; the modes as prompts; and what a link names as resources.

Every call runs as the `loom` command it stands for, in a process of loom's in the quilt's root under `AI_AGENT=1`, so the agent guard (K5) stands behind each one, and the command it ran is the command a person reruns. The server keeps one such process warm (`worker.py`, `Worker`), loom imported and what a scan derives from each text remembered, and sends it each call while it is idle; while it warms, a spare started beside it with loom imported takes the calls, so the first does not wait for the warming. A call that finds neither free, or one in `FRESH`, starts a process of its own; once loom's code on disk changes, both are started again from it. Reading tools run side by side; every other one takes one lock in the server, so an agent's own writes run in the order it sent them and not every write need be safe beside another. Ids are kept apart by the commands themselves (`loom.locks`), which is what holds across two servers or a shell beside one. A prompt and a resource read run reading commands the same way (`prompts.py`, `resources.py`); only the resource list, and the research state, which no command prints alone, are read in the server itself. The only module that imports the SDK.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from loom import own
from loom.ai.layout import ACTS, modes
from loom.mcp.prompts import TARGET, TARGET_SAID, link_argv, message, mode_argv, prompts
from loom.mcp.resources import TEMPLATES, NotAResource, reading
from loom.mcp.resources import listed as resources_listed
from loom.mcp.tools import CallRefused, ToolSpec, argv, hints, schema, tools
from loom.paths import scratch
from loom.sessions import ID as SESSION_ID
from loom.version import code_stamp

if TYPE_CHECKING:
    import mcp.types as types

#: A result longer than this many characters goes to a file the agent reads with its own tools: about ten thousand tokens, where Claude Code starts warning, and well under every client's own limit.
LARGE = 40_000
#: Commands whose result is never such a file: an agent attached over MCP may have no tool that reads one, and the orientation is what it works from.
WHOLE = frozenset({"ai orient"})
#: The most crops one result carries as images; the rest are counted.
MAX_IMAGES = 8


#: Commands that always start a process of their own: they run TeX or Lean, or a job long enough that the warm process would be kept from every other call meanwhile.
FRESH = frozenset({"build", "compile", "check", "doctor", "formal check", "library digest"})
#: The longest reply line the warm process may send: a result past `LARGE` goes to a file, but the command's own output is unbounded.
REPLY_LIMIT = 1 << 30


#: What a command does that makes the server bind its conversation's session first: its first look (`since`, a `write`) or any other write.
BINDS = frozenset({"write", "replace"})
#: The commands that write into a session, or look as one, and are given the bound session where a call names none.
INTO = frozenset({"session say", "since"})
#: The commands whose session is the conversation's and nothing a call sends: the server sets it in their environment (`cli.tasks_cmd.BOUND_SESSION`), and they take no session argument.
BOUND = frozenset({"ask", "tasks take", "tasks withdraw"})
#: The requests that are an agent's use of loom, and what the record's `last` calls each.
CALLS = {"tools/call": "tool", "prompts/get": "prompt", "resources/read": "resource"}
#: Where a client that sends no `initialize` puts who it is and the protocol it speaks: every request's `_meta`.
CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
PROTOCOL = "io.modelcontextprotocol/protocolVersion"


def serve(root: Path, name: str) -> None:
    """Serve the quilt at `root` to the agent `name` until the client closes stdin or stops the server with a signal, keeping this process's presence record (`loom.presence`) meanwhile.

    The worker and its spare are started before the SDK is imported, which takes about a quarter second, so that the spare is ready for a call sent as soon as the client has connected.
    """
    import anyio

    from loom.presence import Presence, prune

    with contextlib.suppress(Exception):  # the records are the viewer's; none of them may stop the server
        prune(root)
    here = Presence(root, name)
    taken = _end_on_signals(here)
    worker = Worker(root)

    async def main() -> None:
        async with anyio.create_task_group() as tg:
            await tg.start(_ended_by_signals, here, taken)
            worker.tasks = tg
            await worker.begin()
            server = _server(root, name, here, worker)
            from mcp.server.stdio import stdio_server

            try:
                async with stdio_server() as (read, write):
                    await server.run(read, write, server.create_initialization_options())
            finally:
                await worker.close()
            tg.cancel_scope.cancel()

    try:
        anyio.run(main)
    finally:
        here.end()


def _server(root: Path, name: str, here: Any, worker: Worker) -> Any:
    """The MCP server for `serve`, its handlers answering from `worker`; the SDK is imported here."""
    import anyio
    import mcp.types as types
    from mcp.server import Server
    from mcp.shared.exceptions import MCPError

    from loom.ai.orient import instructions
    from loom.version import __version__

    specs = {s.name: s for s in tools()}
    listed = [
        types.Tool(
            name=s.name,
            description=s.description,
            input_schema=schema(s),
            annotations=_annotations(s),
        )
        for s in specs.values()
    ]
    lock = anyio.Lock()
    # each call runs the loom on disk, while this server, its tools and its instructions are the one it started as
    started = code_stamp()

    async def on_list_tools(ctx: Any, params: Any) -> types.ListToolsResult:
        return types.ListToolsResult(tools=listed)

    def bind() -> str:
        """The session this conversation writes into: the one bound already while it stands open, else the conversation's own, found or made now."""
        from loom.clock import now
        from loom.sessions import for_conversation, sessions

        bound = here.data["session"]
        found = sessions(root).get(bound) if bound else None
        if found is None or found.state != "open":
            title = f"{name} · {now().astimezone():%Y-%m-%d %H:%M}"
            found = for_conversation(root, here.data["conversation"], name, title)
            here.bound(found.id)
        return found.id

    async def call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
        spec = specs.get(params.name)
        if spec is None:
            raise MCPError(code=types.INVALID_PARAMS, message=f"no tool {params.name}; tools/list names them")
        arguments = dict(params.arguments or {})
        try:
            if not arguments.get("session") and ACTS[spec.path] in BINDS and spec.path != "session new":
                bound = await anyio.to_thread.run_sync(bind)
                if spec.path in INTO:
                    arguments["session"] = bound
            words = argv(spec, arguments, as_name=name)
        except CallRefused as exc:
            return _error(str(exc), "")
        except Exception as exc:  # a session that cannot be made is said, not a protocol error
            return _error(f"loom could not open this conversation's session: {exc}", "")
        command = "loom " + shlex.join(words)
        opening = spec.path == "session new"
        try:
            if not opening:
                # logged before it runs: a write the app stops the server during still lands, and so does its line
                _log(root, arguments.get("session") or here.data["session"], command)
            fresh = spec.path in FRESH
            if ACTS[spec.path] == "read":
                done = await worker.run(words, fresh=fresh)
            else:
                session = await anyio.to_thread.run_sync(bind) if spec.path in BOUND else None
                async with lock:
                    done = await worker.run(words, session, fresh=fresh, retry=False)
            if opening and done.returncode == 0 and not arguments.get("no_use") and not arguments.get("dry_run"):
                # the agent opened a session to work in: its later calls write there
                made = _made(done.stdout.decode("utf-8", errors="replace"))
                if made:
                    here.bound(made)
            session = arguments.get("session") or here.data["session"]
            if opening:
                _log(root, session, command)
            return _result(root, spec, {**arguments, "session": session}, command, done)
        except Exception as exc:  # the SDK turns anything uncaught into a protocol error, which says nothing useful
            return _error(f"loom could not run {command}: {exc}", command)

    async def on_call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
        result = await call_tool(ctx, params)
        said = updated(started)
        if said:
            result.content.append(types.TextContent(type="text", text=said))
        return result

    async def read(words: list[str], why: str) -> tuple[str, str, int]:
        """Run a reading command for a prompt or a resource and log it with `why`; (stdout, stderr, exit), or MCPError when it refused or failed."""
        command = "loom " + shlex.join(words)
        done = await worker.run(words)
        _log(root, here.data["session"], command, why)
        out = done.stdout.decode("utf-8", errors="replace")
        err = done.stderr.decode("utf-8", errors="replace").strip()
        if done.returncode == 2 or (done.returncode != 0 and not out.strip()):
            code = types.INVALID_PARAMS if done.returncode == 2 else types.INTERNAL_ERROR
            raise MCPError(code=code, message=err or f"{command} exited {done.returncode}")
        return out, err, done.returncode

    async def on_list_prompts(ctx: Any, params: Any) -> types.ListPromptsResult:
        argument = types.PromptArgument(name=TARGET, description=TARGET_SAID, required=False)
        return types.ListPromptsResult(
            prompts=[
                types.Prompt(name=p.name, title=p.name, description=p.description, arguments=[argument])
                for p in prompts(root)
            ]
        )

    async def on_get_prompt(ctx: Any, params: types.GetPromptRequestParams) -> types.GetPromptResult:
        if params.name not in modes(root):
            raise MCPError(code=types.INVALID_PARAMS, message=f"no prompt {params.name}; prompts/list names them")
        given = dict(params.arguments or {})
        if set(given) - {TARGET}:
            raise MCPError(code=types.INVALID_PARAMS, message=f"{params.name} takes one argument, {TARGET}")
        target = str(given.get(TARGET) or "").strip()
        href, commands = "", []
        if target:
            out, _, _ = await read(link_argv(target), f"for the {params.name} prompt")
            href = out.strip().removeprefix("[](").removesuffix(")")
            commands.append("loom " + shlex.join(link_argv(target)))
        mode, _, _ = await read(mode_argv(params.name), f"for the {params.name} prompt")
        commands.append("loom " + shlex.join(mode_argv(params.name)))
        return types.GetPromptResult(
            description=f"loom's {params.name} mode" + (f" on {target}" if target else ""),
            messages=[
                types.PromptMessage(
                    role="user", content=types.TextContent(text=message(params.name, target, href, mode))
                )
            ],
            _meta={"loom/commands": commands},
        )

    async def on_list_resources(ctx: Any, params: Any) -> types.ListResourcesResult:
        from loom.scan.quilt import load_quilt
        from loom.scan.scan import scan

        try:
            result = await anyio.to_thread.run_sync(lambda: scan(load_quilt(root)))
        except Exception as exc:  # a quilt that does not read is said, not a protocol error
            raise MCPError(code=types.INTERNAL_ERROR, message=f"loom could not read the quilt: {exc}") from exc
        return types.ListResourcesResult(
            resources=[
                types.Resource(uri=r.uri, name=r.name, title=r.title, description=r.description, mime_type=r.mime)
                for r in resources_listed(result)
            ]
        )

    async def on_list_resource_templates(ctx: Any, params: Any) -> types.ListResourceTemplatesResult:
        return types.ListResourceTemplatesResult(
            resource_templates=[
                types.ResourceTemplate(
                    uri_template=t.uri, name=t.name, title=t.title, description=t.description, mime_type=t.mime
                )
                for t in TEMPLATES
            ]
        )

    async def on_read_resource(ctx: Any, params: types.ReadResourceRequestParams) -> types.ReadResourceResult:
        from loom.ai.orient import research_state
        from loom.scan.quilt import load_quilt

        quilt = load_quilt(root)
        try:
            how = reading(params.uri, quilt)
        except NotAResource as exc:
            raise MCPError(code=types.INVALID_PARAMS, message=str(exc)) from None
        if how.argv is None:
            # the research state, which no command prints alone: the block `loom ai orient` prints, its hash included
            lines = research_state(quilt)
            if lines[0].startswith("- research state: none yet"):
                raise MCPError(code=types.INVALID_PARAMS, message=lines[0].removeprefix("- "))
            command, text, code = "loom ai orient", "\n".join(lines).strip("\n") + "\n", 0
        else:
            command = "loom " + shlex.join(how.argv)
            out, err, code = await read(list(how.argv), f"reading {params.uri}")
            text = out if not err else out.rstrip("\n") + "\n\n" + err + "\n"
        meta: dict[str, Any] = {"loom/command": command, "loom/exit": code}
        if len(text) > LARGE:
            path = _keep(root, here.data["session"], (how.argv or ("state",))[0], text)
            text = f"The whole text is {len(text):,} characters, so it is in {path}; read or search that file.\n"
            meta["loom/file"] = path
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=params.uri, mime_type=how.mime, text=text)], _meta=meta
        )

    server = Server(
        "loom",
        version=__version__,
        instructions=instructions(root, name),
        on_list_tools=on_list_tools,
        on_call_tool=on_call_tool,
        on_list_prompts=on_list_prompts,
        on_get_prompt=on_get_prompt,
        on_list_resources=on_list_resources,
        on_list_resource_templates=on_list_resource_templates,
        on_read_resource=on_read_resource,
    )

    async def noted(ctx: Any, call_next: Any) -> Any:
        """Write the presence record at the first request of either kind, and note each call."""
        if ctx.request_id is not None:
            if not here.begun:
                here.begin(*_client(ctx))
            kind = CALLS.get(ctx.method)
            if kind is not None:
                params = ctx.params or {}
                here.called(kind, str(params.get("uri" if kind == "resource" else "name") or ""))
        return await call_next(ctx)

    server.middleware.append(noted)
    return server


def _client(ctx: Any) -> tuple[dict[str, str] | None, str | None]:
    """Who the client says it is and the protocol it speaks, from `initialize`'s own fields or, for a client that sends none, any request's `_meta`."""
    params = ctx.params or {}
    if ctx.method == "initialize":
        info, protocol = params.get("clientInfo"), params.get("protocolVersion")
    else:
        meta = ctx.meta or {}
        info, protocol = meta.get(CLIENT_INFO), meta.get(PROTOCOL) or ctx.protocol_version
    said = {k: str(info[k]) for k in ("name", "title", "version") if isinstance(info, dict) and info.get(k)}
    return said or None, str(protocol) if protocol else None


def _end_on_signals(here: Any) -> tuple[signal.Signals, ...]:
    """Remove the presence record when the app stops the server, then end as the signal's default does: Claude Code sends SIGINT, then SIGTERM, and never closes stdin, so nothing else would remove it. Returns the signals taken, which `_ended_by_signals` takes over once the event loop runs.

    This handler covers start-up only: once standard input's reader thread runs, the kernel may hand a signal to that thread, and a Python handler waits for the main thread, asleep in the event loop with nothing to wake it. SIGINT ends the process too, where Python's own handler would leave it waiting on that thread. A `loom` command running for a call is a process of its own and finishes its write. A signal already ignored stays ignored.
    """

    def handler(signum: int, frame: Any) -> None:
        _end(here, signum)

    taken = tuple(
        sig for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if signal.getsignal(sig) != signal.SIG_IGN
    )
    for sig in taken:
        signal.signal(sig, handler)
    return taken


async def _ended_by_signals(here: Any, taken: tuple[signal.Signals, ...], *, task_status: Any) -> None:
    """`_end_on_signals`'s ending, received in the event loop: the loop's wakeup pipe is written from whichever thread the signal lands on, so the main thread wakes and the server ends."""
    import anyio

    with anyio.open_signal_receiver(*taken) as received:
        task_status.started()
        async for signum in received:
            _end(here, signum)


def _end(here: Any, signum: int) -> None:
    """Remove the record, then end by `signum` at its default."""
    here.end()
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


#: How the server starts a worker: `worker.py`, Python in safe-path mode (`_run`).
WORKER = ("-P", "-m", "loom.mcp.worker")
#: The longest a call waits for the spare to start before it starts a process of its own: the spare started first, so it is ready before such a process would be, unless something holds it.
SPARE_PATIENCE = 5.0


class Worker:
    """The warm process the server keeps for its calls (`worker.py`): started with the server and again after it ends or loom's code on disk changes, warmed before its first call, and given one call at a time.

    `run` sends a call to it when it is warm, idle and as new as the code on disk; one older than the code is ended, or retired once the call it runs has answered, so a write is never cut short by an update. While it warms, a call goes to its `spare`, a worker started beside it `--cold`, loom imported and nothing read, waiting for it to finish starting if it has not; the spare takes one call at a time and is retired once the warm one is ready. A call neither can take starts a process of its own (`_run`); one a worker ends during, or one cancelled while it runs, ends it, and is then run again in a process of its own if it only reads, or reported as a command that crashed if it writes (`retry=False`), since its write may have landed.
    """

    def __init__(self, root: Path, *, cold: bool = False) -> None:
        self.root = root
        self.cold = cold
        self.tasks: Any = None
        self.proc: Any = None
        self.lines: Any = None
        self.stamp: tuple[int, int] | None = None
        self.starting = False
        self.spawned: Any = None  # set once a start has its process, or has failed
        self.opened: Any = None  # set when a start ends, ready or not
        self.ready = False
        self.busy = False
        self.retiring = False
        self.spare: Worker | None = None if cold else Worker(root, cold=True)

    def start(self) -> None:
        """Start a new process in the background, unless one is starting or running, and the spare beside it."""
        import anyio

        if self.proc is None and not self.starting and self.tasks is not None:
            self.starting = True
            self.spawned, self.opened = anyio.Event(), anyio.Event()
            self.tasks.start_soon(self._open)
            if self.spare is not None:
                self.spare.tasks = self.tasks
                self.spare.start()

    async def begin(self) -> None:
        """`start`, returning once the process and its spare are running, before either is ready."""
        self.start()
        for one in (self, self.spare):
            if one is not None and one.spawned is not None:
                await one.spawned.wait()

    async def _open(self) -> None:
        import anyio
        from anyio.streams.buffered import BufferedByteReceiveStream

        from loom.mcp.worker import COLD

        try:
            self.stamp = code_stamp()
            self.proc = proc = await anyio.open_process(
                [sys.executable, *WORKER, *([COLD] if self.cold else [])],
                cwd=self.root,
                env=_env(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,  # a signal to the server's group is the server's; the call it runs finishes
            )
            self.spawned.set()
            assert proc.stdout is not None
            self.lines = BufferedByteReceiveStream(proc.stdout)
            said = json.loads(await self.lines.receive_until(b"\n", REPLY_LIMIT))
            # closed or ended meanwhile, it is not this server's any more
            self.ready = said.get("ready") is True and self.proc is proc and not self.retiring
        except Exception:
            await self._end()
        finally:
            self.starting = False
            self.spawned.set()
            self.opened.set()
        if self.retiring:
            await self.retire()
        elif self.ready and self.spare is not None:
            await self.spare.retire()

    async def run(
        self, words: list[str], session: str | None = None, *, fresh: bool = False, retry: bool = True
    ) -> subprocess.CompletedProcess[bytes]:
        """`loom WORDS` as `_run` runs it, in the warm process when it can take the call, else in the spare while the warm one starts."""
        import base64

        import anyio

        if self.ready and self.stamp != code_stamp():
            # loom changed on disk: the next process is the new code's, once the call this one runs, a write perhaps, has answered
            await (self.retire() if self.busy else self._end())
        if not self.cold:
            self.start()
        if fresh:
            return await _run(self.root, words, session)
        if not self.ready and self.spare is not None:
            return await self.spare.run(words, session, retry=retry)
        if self.starting:
            with anyio.move_on_after(SPARE_PATIENCE):
                await self.opened.wait()
        if self.busy or not self.ready:
            return await _run(self.root, words, session)
        proc, lines = self.proc, self.lines
        self.busy = True
        try:
            try:
                await proc.stdin.send(json.dumps({"argv": words, "session": session}).encode() + b"\n")
            except Exception:
                await self._end()
                return await _run(self.root, words, session)
            said = json.loads(await lines.receive_until(b"\n", REPLY_LIMIT))
        except anyio.get_cancelled_exc_class():
            with anyio.CancelScope(shield=True):
                await self._end()
            raise
        except Exception as exc:
            await self._end()
            if retry:
                return await _run(self.root, words, session)
            return subprocess.CompletedProcess(
                words, 1, b"", f"loom's process for this call ended before it answered: {exc}".encode()
            )
        finally:
            self.busy = False
            if self.retiring:
                self.tasks.start_soon(self.retire)
        return subprocess.CompletedProcess(
            words, int(said["exit"]), base64.b64decode(said["out"]), base64.b64decode(said["err"])
        )

    async def _end(self) -> None:
        """Stop the process now, whatever it is running."""
        proc, self.proc, self.lines, self.ready = self.proc, None, None, False
        if proc is None:
            return
        with contextlib.suppress(Exception):
            proc.kill()
        with contextlib.suppress(Exception):
            await proc.aclose()

    async def retire(self) -> None:
        """Take no more calls; once it has started and answered the call it runs, if any, end the process and wait for it."""
        self.ready = False
        self.retiring = self.busy or self.starting
        if self.retiring:
            return
        proc = self.proc
        await self.close()
        if proc is not None:
            with contextlib.suppress(Exception):
                await proc.aclose()

    async def close(self) -> None:
        """Close the process's input, so it ends once the call it runs is done, and leave it to finish; the spare too."""
        proc, self.proc, self.lines, self.ready = self.proc, None, None, False
        if proc is not None:
            with contextlib.suppress(Exception):
                await proc.stdin.aclose()
        if self.spare is not None:
            await self.spare.close()


def _env(session: str | None = None) -> dict[str, str]:
    """The environment a call's process runs in: the server's, as an agent, with no progress lines, no log line of its own, Python in safe-path mode, and `session` as the conversation's for a command in `BOUND`."""
    from loom.cli.tasks_cmd import BOUND_SESSION

    env = {**os.environ, "AI_AGENT": "1", "LOOM_PROGRESS": "off", "LOOM_LOGGED": "1", "PYTHONSAFEPATH": "1"}
    # the conversation's session, which a command that asks or withdraws as it takes from here and from no argument
    env.pop(BOUND_SESSION, None)
    if session:
        env[BOUND_SESSION] = session
    return env


async def _run(root: Path, words: list[str], session: str | None = None) -> subprocess.CompletedProcess[bytes]:
    """`loom WORDS` in the quilt's root, as an agent: no progress lines, no log line of its own, no standard input, and `session`, the conversation's, for a command in `BOUND`.

    Python starts in safe-path mode (`-P`, and `PYTHONSAFEPATH` for any Python the command starts in turn): `-m` otherwise puts the working directory first on `sys.path`, and a `loom.py` or a `json.py` in the quilt's root, which an agent or a co-author can write, would run in loom's place on every call.
    """
    import anyio

    return await anyio.run_process(
        [sys.executable, "-P", "-m", "loom", *words], cwd=root, env=_env(session), check=False, stdin=subprocess.DEVNULL
    )


#: What every answer carries once loom has been updated under this server.
UPDATED = (
    "Loom was updated since this connection to it started, so the tools and instructions you have are the earlier "
    "version's. Ask the person to restart loom in their agent app, or to start a new conversation."
)


def updated(started: tuple[int, int]) -> str:
    """`UPDATED` once loom's code on disk is not what this server started as (`version.code_stamp`), else ''."""
    return UPDATED if code_stamp() != started else ""


def _result(
    root: Path,
    spec: ToolSpec,
    arguments: dict[str, Any],
    command: str,
    done: subprocess.CompletedProcess[bytes],
) -> types.CallToolResult:
    """A finished command as a tool result: exit 2, or a crash, is an error carrying what it said; exit 0 or 1 is the report, the exit in `_meta`."""
    import mcp.types as types

    out = done.stdout.decode("utf-8", errors="replace")
    err = done.stderr.decode("utf-8", errors="replace").strip()
    meta = {"loom/command": command, "loom/exit": done.returncode}
    if done.returncode == 2 or (done.returncode != 0 and not out.strip()):
        return _error(err or f"{command} exited {done.returncode}", command, done.returncode)
    as_json = bool(arguments.get("json"))
    text = out if as_json or not err else out.rstrip("\n") + "\n\n" + err + "\n"
    images, more = _crops(root, out)
    if more:
        text = (
            text.rstrip("\n")
            + f"\n\n{more} more crop{'s' if more != 1 else ''} than the {MAX_IMAGES} shown; each path is above.\n"
        )
    if len(text) > LARGE and spec.path not in WHOLE:
        path = _keep(root, arguments.get("session"), spec.name.removeprefix("loom_"), text)
        first = next((ln for ln in out.splitlines() if ln.strip()), "")
        said = f"{first}\n\nThe whole result is {len(text):,} characters, so it is in {path}; read or search that file."
        return types.CallToolResult(content=[types.TextContent(text=said), *images], _meta={**meta, "loom/file": path})
    structured = None
    if as_json:
        try:
            structured = json.loads(out)
        except json.JSONDecodeError:
            structured = None
    return types.CallToolResult(
        content=[types.TextContent(text=text), *images],
        structured_content=structured if isinstance(structured, dict) else None,
        _meta=meta,
    )


def _crops(root: Path, out: str) -> tuple[list[types.ImageContent], int]:
    """The crops a result names, as images an agent sees: each `crop` value in its JSON and each `crop:` line of its text, in order and once, kept only when it is a file under `.loom/cache/crops/`; at most `MAX_IMAGES`, and how many more there were.

    A crop is a picture of a page round a mark (`records.crops`), made by loom; what an agent reads off it is its own reading.
    """
    import base64
    import re

    import mcp.types as types

    from loom.paths import CROPS

    named: list[str] = []
    try:
        data: Any = json.loads(out)
    except json.JSONDecodeError:
        data = None

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "crop" and isinstance(v, str):
                    named.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    named += re.findall(r"^\s*crop: (\S+)", out, re.M)
    home = (root / CROPS).resolve()
    kept: list[Path] = []
    for rel in dict.fromkeys(named):
        path = (root / rel).resolve()
        if path.is_file() and path.parent == home and path.suffix == ".png":
            kept.append(path)
    images = [
        types.ImageContent(data=base64.b64encode(p.read_bytes()).decode("ascii"), mime_type="image/png")
        for p in kept[:MAX_IMAGES]
    ]
    return images, max(0, len(kept) - MAX_IMAGES)


def _annotations(spec: ToolSpec) -> types.ToolAnnotations:
    import mcp.types as types

    said = hints(spec)
    return types.ToolAnnotations(
        read_only_hint=said["read_only_hint"],
        destructive_hint=said["destructive_hint"],
        idempotent_hint=said["idempotent_hint"],
        open_world_hint=said["open_world_hint"],
    )


def _error(text: str, command: str, code: int = 2) -> types.CallToolResult:
    import mcp.types as types

    return types.CallToolResult(
        content=[types.TextContent(text=text)], is_error=True, _meta={"loom/command": command, "loom/exit": code}
    )


def _made(out: str) -> str | None:
    """The id of the session `loom session new` reports it opened, as text or as JSON."""
    try:
        said = json.loads(out)
        made = str(said.get("session", "")) if isinstance(said, dict) else ""
    except json.JSONDecodeError:
        made = (out.split() or [""])[0]
    return made if SESSION_ID.match(made) else None


def _session(root: Path, given: object) -> str | None:
    """The id of the session `given` names, the call's own or the conversation's bound one; None when it names none. Never the quilt's active session, which another conversation or the person may have chosen."""
    from loom.cli._common import find_session

    if not given:
        return None
    try:
        return str(find_session(root, str(given)).id)
    except Exception:
        return None


def _keep(root: Path, session: object, what: str, text: str) -> str:
    """Write a large result into the session's scratch, `.loom/agents/scratch/<session>/`, which an agent may read and write and nothing commits, named for `what` produced it; its quilt-relative path."""
    where = root / scratch(_session(root, session) or "none")
    own.mkdir(where, root=root)
    stem = datetime.now().strftime("%Y-%m-%dT%H-%M-%S") + "-" + what
    path, n = where / f"{stem}.txt", 2
    # created exclusively, so a second server keeping a result in the same second takes the next name
    while True:
        try:
            with own.open(path, "x", encoding="utf-8", root=root) as fh:
                fh.write(text)
            return path.relative_to(root).as_posix()
        except FileExistsError:
            path, n = where / f"{stem}-{n}.txt", n + 1


def _log(root: Path, given: object, command: str, why: str = "") -> None:
    """One line per call in the session's run.log, the command a person would rerun, and `why` when a prompt or a resource read ran it; the commands' own logging steps aside under the server. A tool call is logged as it starts, `session new` once it has opened the session it is logged in."""
    from loom.clock import stamp
    from loom.sessions import files_dir

    sid = _session(root, given)
    if sid is None:
        return
    from loom.sessions import sessions

    found = sessions(root).get(sid)
    if found is None:
        return
    p = files_dir(root, found)
    own.mkdir(p, root=root)
    with own.open(p / "run.log", "a", encoding="utf-8", root=root) as fh:
        fh.write(f"{stamp()}  {command}  (over MCP{', ' + why if why else ''})\n")
