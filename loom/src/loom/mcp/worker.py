"""The process `loom mcp` keeps for its calls: loom imported once, each call's command run in it as `python -m loom` would run it, and what a scan derives from a file's text kept between calls (`scan.memo`, `records.selectors`), so a call pays for reading the quilt again but not for importing loom or tokenizing and placing quotes in text it has met before.

Started by the server (`server.Worker`) as `python -P -m loom.mcp.worker` in the quilt's root, with the environment a call's own process has. It reads one request a line on standard input, `{"argv": [...], "session": ...}`, and answers each with one line, `{"exit": n, "out": ..., "err": ...}`, the streams base64; before the first it warms itself with `loom status` and says `{"ready": true}`. Started `--cold`, it says so once loom is imported: the server keeps such a one only while the warm one warms, for the calls that come meanwhile. Its standard error is `/dev/null`, which stands in for the other two between calls. A call's standard output and error are files of its own at the descriptor level, so what a process it starts writes is the call's too; its standard input is empty. It ends when standard input closes, after the call it is running.

Nothing a call reads is kept beyond what is keyed by the text or the file's stat it was made from, so an answer is never staler than the files: every call scans again. The calls run inside one memo reading that spans `SPAN` of them, so what one command derives and the next scan does not ask for (a library's bibliographies, read by `lint`) is still there for the command's next call, and what no call in a span asked for, an edited file's old text among it, is let go when the span ends.
"""

from __future__ import annotations

import base64
import contextlib
import contextvars
import json
import os
import sys
import tempfile
import traceback
import warnings
from collections.abc import Sequence
from typing import IO

#: The command the worker warms itself with: it scans the quilt and places every annotation's quote.
WARM = ("status",)
#: The argument that starts a worker cold: ready once loom is imported, for the calls that come while the warm one warms.
COLD = "--cold"
#: How many calls one memo reading spans.
SPAN = 16
#: How click names the program in a usage line, as `python -m loom` does.
PROG = "python -m loom"


def main(cold: bool = False) -> None:
    """Serve requests on standard input until it closes; `cold`, ready once loom is imported, without warming."""
    requests = os.fdopen(os.dup(0), "rb")
    replies = os.fdopen(os.dup(1), "wb")
    # standard error is the server's /dev/null, which stands in for the other two between calls
    os.dup2(2, 0)
    os.dup2(2, 1)
    from loom.scan.memo import reading

    here = os.getcwd()
    with contextlib.ExitStack() as span:
        span.enter_context(reading())
        if cold:
            import loom.cli  # noqa: F401
        else:
            call(WARM, None, here)
        if not _say(replies, {"ready": True}):
            return
        calls = 0
        for line in requests:
            if not line.strip():
                continue
            if calls == SPAN:
                span.close()
                span.enter_context(reading())
                calls = 0
            asked = json.loads(line)
            code, out, err = call(asked["argv"], asked.get("session"), here)
            calls += 1
            said = {"exit": code, "out": base64.b64encode(out).decode(), "err": base64.b64encode(err).decode()}
            if not _say(replies, said):
                return


def call(words: Sequence[str], session: str | None, here: str) -> tuple[int, bytes, bytes]:
    """`loom WORDS` in this process: its exit, standard output and standard error.

    The call's environment, working directory and context variables are its own: `session` is set as `BOUND_SESSION` for it alone, and whatever it changes of the others is put back.
    """
    from loom.cli.tasks_cmd import BOUND_SESSION

    env = dict(os.environ)
    os.environ.pop(BOUND_SESSION, None)
    if session:
        os.environ[BOUND_SESSION] = session
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        sys.stdout.flush()
        sys.stderr.flush()
        kept = os.dup(1), os.dup(2)
        os.dup2(out.fileno(), 1)
        os.dup2(err.fileno(), 2)
        try:
            # a warning shown once in a fresh process is shown again on each call
            with warnings.catch_warnings():
                code = contextvars.Context().run(_invoke, list(words))
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(kept[0], 1)
            os.dup2(kept[1], 2)
            os.close(kept[0])
            os.close(kept[1])
            if dict(os.environ) != env:
                os.environ.clear()
                os.environ.update(env)
            if os.getcwd() != here:
                os.chdir(here)
        out.seek(0)
        err.seek(0)
        return code, out.read(), err.read()


def _invoke(words: list[str]) -> int:
    """Run the command and return its exit as the interpreter would end with it."""
    from loom.cli import main as loom

    try:
        loom.main(args=words, prog_name=PROG)
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int):
            return e.code or 0
        print(e.code, file=sys.stderr)
        return 1
    except Exception:
        traceback.print_exc()
        return 1
    return 0


def _say(replies: IO[bytes], said: dict[str, object]) -> bool:
    """Write one reply line; False when the server is gone."""
    try:
        replies.write(json.dumps(said).encode() + b"\n")
        replies.flush()
    except (BrokenPipeError, OSError):
        return False
    return True


if __name__ == "__main__":
    main(cold=sys.argv[1:] == [COLD])
