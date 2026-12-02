"""The server for one quilt: it compiles the main document on each save and serves the viewer, the last good PDF and how the compile stands.

The viewer reads these. `/api/state` says the document, whether a compile is running, how the last one ended (TeX's own message where it failed), the version of the PDF and that of the quilt's list of files; given `?since=N` it answers once the state is newer than version N, or after `WAIT` seconds, so the viewer hears of a change as it happens. `/api/pdf` is the last good PDF and `/api/report` its results as TeX placed them (`outlines`); given `?v=N` either answers 409 once version N is no longer the last, so a PDF and a report fetched apart are always of one compile. `/api/files` lists the quilt's files and how each opens (`loom.files`), `/api/file?path=P` is a PDF it lists, and a POST to `/api/open` with `{"path": P}` opens a file it lists in its own application, answering 204, or 4xx with `{"error": code}`. Everything else is the built viewer, with its `index.html` for any path it does not hold.
"""

from __future__ import annotations

import json
import mimetypes
import sys
import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from loom import files, texreport
from loom.tex import Build, Outcome

#: The port `loom serve` listens on unless told otherwise; apart from v0.1's.
DEFAULT_PORT = 8930
#: Seconds a request for a newer state waits before it is answered with the same one.
WAIT = 25.0
#: Seconds between two looks at the document's folder for a save.
POLL = 0.2
#: Seconds between two looks at the quilt's files for one added, removed or renamed.
LOOK = 1.0
#: The built viewer in a checkout of loom, where v0.2 runs from.
VIEWER = Path(__file__).resolve().parents[3] / "viewer" / "build"


class Session:
    """One document's compiles and what the viewer is told of them.

    A save, seen by a look at the document's folder every `poll` seconds, asks for a compile; one asked for while another runs runs once after it, however often it was asked. Each change to how the compile stands raises `version`; each new PDF raises the PDF's own version too, and a file added to the quilt, removed or renamed, seen every `look` seconds, that of its list of files.

    Parameters
    ----------
    build : Build
        The document's build.
    poll : float, default POLL
        Seconds between two looks at the document's folder.
    look : float, default LOOK
        Seconds between two looks at the quilt's files.
    told : callable, optional
        Called with each compile's outcome as it ends, from the thread that ran it.
    """

    def __init__(
        self, build: Build, *, poll: float = POLL, look: float = LOOK, told: Callable[[Outcome], None] = lambda o: None
    ) -> None:
        self.build = build
        self.poll = poll
        self.look = look
        self._files_version = 1
        self._told = told
        self._cond = threading.Condition()
        self._version = 0
        self._compiling = False
        self._wanted = False
        self._last: Outcome | None = None
        self._pdf: bytes | None = None
        self._report: dict[str, Any] = outlines(None)
        self._pdf_version = 0
        self._stopped = False
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        """Show the last good PDF of an earlier session, if there is one, and compile now and on every save."""
        if self.build.pdf.is_file():
            self._pdf, self._report, self._pdf_version = self.build.pdf.read_bytes(), outlines(self.build.report), 1
        for work in (self._watch, self._work):
            t = threading.Thread(target=work, name=f"loom-{work.__name__.strip('_')}", daemon=True)
            self._threads.append(t)
            t.start()
        self.want()

    def stop(self) -> None:
        """Take no more saves, end the compile under way and wait for the threads."""
        with self._cond:
            self._stopped = True
            self._cond.notify_all()
        self.build.stop()
        for t in self._threads:
            t.join(timeout=10)

    def want(self) -> None:
        """Ask for a compile: now, or once the one running has ended."""
        with self._cond:
            self._wanted = True
            self._cond.notify_all()

    def state(self, since: int | None = None, wait: float = WAIT) -> dict[str, Any]:
        """How the compile stands, as `/api/state` says it; given `since`, once the version is newer than it, or after `wait` seconds."""
        with self._cond:
            if since is not None:
                self._cond.wait_for(lambda: self._version > since or self._stopped, wait)
            last = self._last
            return {
                "version": self._version,
                "document": self.build.document,
                "compiling": self._compiling,
                "pdf": self._pdf_version or None,
                "files": self._files_version,
                "last": None
                if last is None
                else {
                    "ok": last.ok,
                    "seconds": round(last.seconds, 2),
                    "message": last.message,
                    "file": last.file,
                    "line": last.line,
                },
            }

    def pdf(self) -> tuple[bytes, int] | None:
        """The last good PDF and its version, or None before one is made."""
        with self._cond:
            return (self._pdf, self._pdf_version) if self._pdf is not None else None

    def report(self) -> tuple[dict[str, Any], int] | None:
        """The results of the last good PDF as the viewer draws them (`outlines`) and the PDF's version, or None before one is made."""
        with self._cond:
            return (self._report, self._pdf_version) if self._pdf is not None else None

    def listing(self) -> list[files.Listed]:
        """The quilt's files as `/api/files` lists them (`files.listing`)."""
        return files.listing(self.build.quilt, self.build.document, self.build.inputs())

    def _watch(self) -> None:
        seen, listed, looked = self.build.files(), files.walk(self.build.quilt), time.monotonic()
        while True:
            with self._cond:
                if self._cond.wait_for(lambda: self._stopped, self.poll):
                    return
            now = self.build.files()
            if now != seen:
                seen = now
                self.want()
            if time.monotonic() - looked >= self.look:
                looked, walked = time.monotonic(), files.walk(self.build.quilt)
                if walked != listed:
                    listed = walked
                    with self._cond:
                        self._files_version += 1
                        self._version += 1
                        self._cond.notify_all()

    def _work(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._wanted or self._stopped)
                if self._stopped:
                    return
                self._wanted, self._compiling = False, True
                self._version += 1
                self._cond.notify_all()
            try:
                outcome = self.build.compile()
            except OSError as exc:
                outcome = Outcome(False, 0.0, f"loom could not compile: {exc}")
            made = outcome.ok and (outcome.new_pdf or self._pdf is None)
            new = (self.build.pdf.read_bytes(), outlines(self.build.report)) if made else None
            with self._cond:
                self._compiling, self._last = False, outcome
                if new is not None:
                    (self._pdf, self._report), self._pdf_version = new, self._pdf_version + 1
                self._version += 1
                self._cond.notify_all()
            self._told(outcome)


def listen(
    session: Session,
    viewer: Path,
    port: int,
    host: str = "127.0.0.1",
    launch: Callable[[list[str]], None] = files.launch,
) -> ThreadingHTTPServer:
    """An HTTP server for `session` and the built viewer in `viewer`, bound to `host` and `port` (0 for any free one), not yet serving; `launch` starts the command that opens a file in its application.

    It answers only requests addressed to itself by name, so a web page that rebinds a name of its own to this machine reads nothing, and takes a POST only from its own pages, so another site cannot open a file.
    """
    viewer = viewer.resolve()
    hosts: set[str] = set()  # the server's own names, with the port it is bound to

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            if self.headers.get("Host") not in hosts:
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
            url = urlsplit(self.path)
            if url.path == "/api/state":
                since = parse_qs(url.query).get("since", [""])[0]
                body = session.state(int(since) if since.isdigit() else None)
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path in ("/api/pdf", "/api/report"):
                pdf, report = session.pdf(), session.report()
                if pdf is None or report is None:
                    return self._send(HTTPStatus.NOT_FOUND, b"no PDF yet", "text/plain")
                got = pdf if url.path == "/api/pdf" else report
                if parse_qs(url.query).get("v", [str(got[1])])[0] != str(got[1]):
                    return self._send(HTTPStatus.CONFLICT, b"a newer PDF replaced it", "text/plain")
                if url.path == "/api/pdf":
                    return self._send(HTTPStatus.OK, pdf[0], "application/pdf", {"X-Loom-Pdf": str(pdf[1])})
                return self._send(HTTPStatus.OK, json.dumps(report[0]).encode(), "application/json")
            if url.path == "/api/files":
                body = {
                    "quilt": session.build.quilt.name,
                    "document": session.build.document,
                    "files": session.listing(),
                }
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == "/api/file":
                rel = parse_qs(url.query).get("path", [""])[0]
                if {"path": rel, "opens": "pdf"} not in session.listing():
                    return self._send(HTTPStatus.NOT_FOUND, b"no such PDF in the quilt", "text/plain")
                return self._send(HTTPStatus.OK, (session.build.quilt / rel).read_bytes(), "application/pdf")
            if url.path.startswith("/api/"):
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            file = (viewer / unquote(url.path).lstrip("/")).resolve()
            if not file.is_file() or not file.is_relative_to(viewer):
                file = viewer / "index.html"
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self._send(HTTPStatus.OK, file.read_bytes(), kind)

        def do_POST(self) -> None:
            if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in {
                f"http://{h}" for h in hosts
            }:
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
            if urlsplit(self.path).path != "/api/open":
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            try:
                rel = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))["path"]
            except (ValueError, KeyError, TypeError):
                rel = None
            if not isinstance(rel, str):
                return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
            try:
                launch(files.open_command(session.build.quilt, rel, [f["path"] for f in session.listing()]))
            except files.Refused as no:
                return self._refuse(HTTPStatus.NOT_FOUND if no.code == "no-such-file" else HTTPStatus.CONFLICT, no.code)
            except OSError:
                return self._refuse(HTTPStatus.INTERNAL_SERVER_ERROR, "did-not-start")
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")

        def _refuse(self, status: HTTPStatus, code: str) -> None:
            self._send(status, json.dumps({"error": code}).encode(), "application/json")

        def _send(self, status: HTTPStatus, body: bytes, kind: str, headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    hosts.update(f"{name}:{server.server_port}" for name in ("127.0.0.1", "localhost", "[::1]"))
    return server


def outlines(path: Path | None) -> dict[str, Any]:
    """What the viewer draws from TeX's report at `path`: the text block and each result TeX placed on the page, in PDF points from the page's lower left.

    `block` is the text block (`paper` the paper's height, `top` the block's distance from its top edge); a result's `start` is its head's baseline and `stop` where it ends. A missing or unreadable report gives no results.
    """
    try:
        report = texreport.read(path) if path is not None else None
    except (OSError, ValueError):
        report = None
    if report is None or len(report.block) < 5:
        return {"block": None, "results": []}
    results = [
        {
            "id": r.id,
            "env": r.env,
            "printed": r.printed,
            "number": r.number,
            "note": r.note,
            "labels": r.labels,
            "file": r.file,
            "lines": [r.begin, r.end],
            "start": vars(r.start),
            "stop": vars(r.stop) if r.stop else None,
        }
        for r in report.results
        if r.start is not None
    ]
    return {
        "block": dict(zip(("paper", "left", "width", "top", "height"), report.block, strict=False)),
        "results": results,
    }


def say(outcome: Outcome) -> None:
    """Print a compile's outcome for the person running the server: its time, or TeX's error where it failed."""
    if outcome.ok:
        print(
            f"compiled in {outcome.seconds:.1f} s" + ("" if outcome.new_pdf else ", nothing changed"), file=sys.stderr
        )
        return
    where = f" ({outcome.file}, line {outcome.line})" if outcome.file and outcome.line else ""
    print(f"did not compile{where}:\n  " + outcome.message.replace("\n", "\n  "), file=sys.stderr)
