"""The MCP server's warm process (`mcp/worker.py`, `server.Worker`): it answers a call as the call's own process would, sees an edit made between two calls, and hands a call it cannot take to a process of its own."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import pytest

from tests.unit._quilts import demo

PATIENCE = 60.0
#: A worker whose warm process never says it is ready, while its spare starts `--cold` as `worker.py`'s does.
NEVER_WARM = "import sys\nfrom loom.mcp import worker\nif sys.argv[1:] == [worker.COLD]:\n    worker.main(cold=True)\nelse:\n    sys.stdin.read()\n"


def warm(q: Path, body: Callable[[Any], Awaitable[None]]) -> None:
    """Run `body` with a `Worker` for `q` once its process is warm, then close it."""
    from loom.mcp.server import Worker

    async def main() -> None:
        async with anyio.create_task_group() as tg:
            worker = Worker(q)
            worker.tasks = tg
            worker.start()
            with anyio.fail_after(PATIENCE):
                while not worker.ready:
                    await anyio.sleep(0.05)
            try:
                await body(worker)
            finally:
                proc = worker.proc
                await worker.close()
                if proc is not None:
                    with anyio.fail_after(PATIENCE):
                        await proc.wait()

    anyio.run(main)


def no_own_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any call that would start a process of its own, so what follows runs in the warm one."""

    async def refused(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("ran in a process of its own")

    monkeypatch.setattr("loom.mcp.server._run", refused)


@pytest.mark.parametrize(
    "words",
    [["status"], ["lint", "--json"], ["deps", "dm-9999"], ["status", "--bogus"], ["source", "dm-0002"]],
    ids=["report", "json", "refusal", "usage", "source"],
)
def test_the_warm_process_answers_as_the_calls_own_would(tmp_path: Path, words: list[str]) -> None:
    from loom.mcp.server import _run

    q = demo(tmp_path)

    async def body(worker: Any) -> None:
        own = await _run(q, words)
        got = await worker.run(words)
        assert (got.returncode, got.stdout, got.stderr) == (own.returncode, own.stdout, own.stderr)

    warm(q, body)


def test_an_edit_between_two_calls_is_seen_by_the_second(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    q = demo(tmp_path)
    no_own_process(monkeypatch)
    (where,) = [p for p in (q / "drafting").rglob("*.tex") if "\\label{dm-0002}" in p.read_text()]

    async def body(worker: Any) -> None:
        before = (await worker.run(["source", "dm-0002"])).stdout.decode()
        assert "Unheardof" not in before
        where.write_text(where.read_text().replace("\\label{dm-0002}", "\\label{dm-0002}\nUnheardof words."))
        after = await worker.run(["source", "dm-0002"])
        assert after.returncode == 0 and "Unheardof words." in after.stdout.decode()

    warm(q, body)


def test_a_call_the_warm_process_cannot_take_runs_in_its_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Busy with another call: the call starts a process of its own. Started before loom's code on disk changed: the outdated warm process is ended, a new one and its spare are started, and the spare takes the call.

    The new warm process never says it is ready and the spare is waited for as long as it takes, since a spare retired by a warm one ready first, or slower to start than `SPARE_PATIENCE`, rightly leaves the call to a process of its own.
    """
    import loom.mcp.server as server

    q = demo(tmp_path)
    ran: list[list[str]] = []
    own = server._run
    monkeypatch.setattr(server, "SPARE_PATIENCE", PATIENCE)

    async def counted(root: Path, words: list[str], session: str | None = None) -> Any:
        ran.append(words)
        return await own(root, words, session)

    monkeypatch.setattr("loom.mcp.server._run", counted)

    async def body(worker: Any) -> None:
        worker.busy = True
        assert (await worker.run(["status"])).returncode == 0 and ran == [["status"]]
        worker.busy = False
        await worker.run(["status"], fresh=True)
        assert len(ran) == 2
        await worker.run(["status"])
        assert len(ran) == 2
        with anyio.fail_after(PATIENCE):
            await worker.spare.opened.wait()  # the first spare is retired, so the next start makes a new one
        old = worker.proc
        monkeypatch.setattr(server, "code_stamp", lambda: (0, 0))
        monkeypatch.setattr(server, "WORKER", ("-P", "-c", NEVER_WARM))
        assert (await worker.run(["status"])).returncode == 0
        assert len(ran) == 2 and worker.proc is not old and not worker.ready
        with anyio.fail_after(PATIENCE):
            await old.wait()

    warm(q, body)


def test_the_server_module_leaves_the_sdk_unimported() -> None:
    """`serve` starts the worker and its spare before it imports the SDK, about a quarter second, so importing the module that holds it must not import the SDK."""
    import subprocess
    import sys

    said = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, loom.mcp.server; print(sorted(m for m in sys.modules if m.split('.')[0] == 'mcp'))",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert said.stdout.strip() == "[]"


def test_a_call_made_while_the_warm_process_warms_does_not_wait_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first calls after the server starts are answered by the spare, loom imported and nothing read, while the warm process has not said it is ready: here it never does."""
    import loom.mcp.server as server

    q = demo(tmp_path)
    own = anyio.run(server._run, q, ["source", "dm-0002"])
    monkeypatch.setattr(server, "WORKER", ("-P", "-c", NEVER_WARM))
    monkeypatch.setattr(server, "SPARE_PATIENCE", PATIENCE)  # a spare slow to start would leave the call to its own
    no_own_process(monkeypatch)

    async def main() -> None:
        async with anyio.create_task_group() as tg:
            worker = server.Worker(q)
            worker.tasks = tg
            worker.start()
            with anyio.fail_after(PATIENCE):
                first = await worker.run(["source", "dm-0002"])
                second = await worker.run(["source", "dm-0002"])
            assert not worker.ready and worker.spare is not None and worker.spare.ready
            for got in (first, second):
                assert (got.returncode, got.stdout, got.stderr) == (own.returncode, own.stdout, own.stderr)
            procs = [worker.proc, worker.spare.proc]
            await worker.close()
            with anyio.fail_after(PATIENCE):
                for proc in procs:
                    await proc.wait()

    anyio.run(main)


#: A worker whose call `write PATH` writes PATH in two steps, holding between them until a file `go` beside it appears; every other call answers at once.
WRITE_HELD = """import pathlib, sys, time
from loom.mcp import worker

def held(words):
    if words[:1] != ["write"]:
        return 0
    mark = pathlib.Path(words[1])
    mark.write_text("begun\\n")
    while not mark.with_name("go").exists():
        time.sleep(0.01)
    mark.write_text("begun\\nended\\n")
    print("written")
    return 0

worker._invoke = held
worker.main(cold=sys.argv[1:] == [worker.COLD])
"""


def test_a_write_in_the_warm_process_is_answered_whole_after_loom_changes_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read that arrives while the warm process runs a write, after loom's code changed on disk, runs elsewhere; the write finishes and is answered, and only then is the process retired."""
    import subprocess

    import loom.mcp.server as server

    monkeypatch.setattr(server, "WORKER", ("-P", "-c", WRITE_HELD))
    mark, go = tmp_path / "written", tmp_path / "go"
    reads: list[list[str]] = []

    async def own(root: Path, words: list[str], session: str | None = None) -> Any:
        reads.append(words)
        return subprocess.CompletedProcess(words, 0, b"read alone", b"")

    monkeypatch.setattr(server, "_run", own)

    async def body(worker: Any) -> None:
        answered: dict[str, Any] = {}

        async def write() -> None:
            answered["write"] = await worker.run(["write", str(mark)], retry=False)

        try:
            worker.tasks.start_soon(write)
            with anyio.fail_after(PATIENCE):
                while not mark.exists():
                    await anyio.sleep(0.01)
            old = worker.proc
            monkeypatch.setattr(server, "code_stamp", lambda: (0, 0))
            read = await worker.run(["status"])
        finally:
            go.touch()
        with anyio.fail_after(PATIENCE):
            while "write" not in answered:
                await anyio.sleep(0.01)
            await old.wait()  # retired once the write has answered
        done = answered["write"]
        assert (done.returncode, done.stdout, done.stderr) == (0, b"written\n", b"")
        assert mark.read_text() == "begun\nended\n"
        assert (read.returncode, read.stdout) == (0, b"read alone") and reads == [["status"]]

    warm(tmp_path, body)
