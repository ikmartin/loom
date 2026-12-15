"""The server for one quilt: it compiles the main document on each save and serves the viewer, the last good PDF and how the compile stands.

The viewer reads these. `/api/state` says the document (None in a quilt without one, which compiles nothing), whether a compile is running, how the last one ended (TeX's own message where it failed), the version of the PDF, that of the quilt's list of files, that of its markup (`pages`, raised when a `.md`, `.org`, `.tex` or `.sty` file changes), that of its records (`records`, raised when a log of `LOGS` changes, whoever wrote it), that of the person's own settings (`settings`, raised when their file changes, whoever wrote it) and that of the review copy (`review`, raised when the document's folder or the suggestions change); given `?since=N` it answers once the state is newer than version N, or after `WAIT` seconds, so the viewer hears of a change as it happens. `/api/pdf` is the last good PDF and `/api/report` its results as TeX placed them (`outlines`); given `?v=N` either answers 409 once version N is no longer the last, so a PDF and a report fetched apart are always of one compile. `/api/place?page=P&y=Y` is the `.tex` file and line SyncTeX gives for that height of the last good PDF, and `/api/place?file=F&line=L` the page and height it sets that line at. `/api/files` lists the quilt's files and how each opens, and under `folders` those holding none of them (`loom.files`), `/api/file?path=P` is a PDF or an image it lists, served sandboxed, and a POST to `/api/open` with `{"path": P}` opens a file it lists in its own application, answering 204, or 4xx with `{"error": code}`. `/api/page?path=P` is a Markdown or Org file it lists, rendered (`loom.markup.Page`), with a POST to `/api/box` to check or uncheck a checkbox of it (`boxed`), `/api/source?path=P` such a file, or a `.tex` one, as it stands, and `/api/macros` the quilt's macros for MathJax. `/api/records` gives the document's comments and suggestions, where each stands on the last good PDF and where its words print there, and, for each result whose `\\lean` names its Lean, that Lean beside its statement with Lean's verdict and how the person's confirmation of it stands (`shown`); a POST to `/api/selection` says where a selection on that PDF came from in the source (`selection`), to `/api/comments` or `/api/suggestions` files one on a result, a proof or a paragraph of the PDF it names, to `/api/keep` or `/api/undo` keeps a suggestion or takes it back out, to `/api/confirm` records the person's confirmation that a result's Lean states what it states, to `/api/redo` asks an agent to redo a stale suggestion, to `/api/reply` replies in a record's thread and to `/api/unreply` takes a reply back, and to one of `ACTS` resolves, deletes or reopens a comment, discards or reopens a suggestion, withdraws a confirmation, or drops a task (`record`). `/api/waiting` is everything that waits for the person, in one list, and the version of the PDF it was read against (`loom.waiting`). `/api/settings` is the person's own settings, where they are kept and what of that file loom passed over, and a POST to it with `{table: {key: value}}` writes those (`loom.person`), answering the same, or 409 with why. The file tree lists LaTeX's files and the agents' config files as those settings say. `/api/quilt` is the quilt's own settings, in `quilt.toml`, its variants a list, with the documents a main one is chosen from (`shared`), and a POST to it writes those (`loom.quiltfile`), Claude Code's permission file with them, and the orientation where loom placed it when the variants change; a POST to `/api/deny` with `{"path": P, "folder": F}` lets agents write the listed P or keeps them out of it, as a click on its mark in the file tree does, and `/api/files` says which files and folders agents may not write (`denied`). The document shown is the one `quilt.toml` names, followed as it changes, unless `loom serve` was given one. A POST to `/api/modes` places loom's modes in the quilt as skills, sparing those the person edited, and answers what was done with each (`loom.modes.place`). A POST to `/api/review` compiles the review copy and answers with its PDF, what became of each pending suggestion and where each applied one prints in its `X-Loom-Review` header (`loom.review`). A POST to `/api/here` says where the person is reading (`here.place`), held in memory alone, and `/api/here` reads it against the last good compile (`looking`) for a command or the viewer's own page, never for another site's. `/api/notes` is the person's notes, the quilt's Markdown and Org files, each with what it links to (`loom.notes`), and a rendered page's links to results resolve by the last good PDF's labels; a POST to `/api/note` makes a new note on a result or a paragraph, running the person's command or writing it in the notes folder, and to `/api/label` files the person's suggestion giving a result a label (`noted`), the label loom proposes read from it first (`proposal`); the new-note command, sent to `/api/settings`, is set only once the person chooses Set in loom's dialog outside the browser (`saved`). `/api/library` and the paths under it are the library's, for the Library view (`loom.library.api`), a POST to its `DROP` taking a PDF's bytes as its body, read only within its `LARGEST`, and each good compile makes the library's references and stubs (`loom.library.gather`). Everything else is the built viewer, with its `index.html` for any path it does not hold, every file of it served with the viewer's content policy (`_policy`), under which script runs only from the viewer's own files: no inline script, event handler or `javascript:` URL, whatever a rendered page holds. A build that holds no policy, or no `index.html`, is answered at every path with a page, without script, that says to build the viewer.
"""

from __future__ import annotations

import base64
import contextlib
import html
import json
import mimetypes
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from loom import (
    allow,
    confirmations,
    door,
    files,
    formal,
    here,
    lean,
    markup,
    modes,
    notes,
    pdfmap,
    person,
    quiltfile,
    records,
    review,
    texreport,
    texsource,
    waiting,
)
from loom import resolve as resolving
from loom.library import api as library
from loom.library import confirm as library_confirm
from loom.library import gather, store
from loom.tex import Build, NoMainDocument, Outcome, documents, main_document

#: The port `loom serve` listens on unless told otherwise; apart from v0.1's.
DEFAULT_PORT = 8930
#: Seconds a request for a newer state waits before it is answered with the same one.
WAIT = 25.0
#: Seconds between two looks at the document's folder for a save.
POLL = 0.2
#: Seconds between two looks at the quilt's files for one added, removed or renamed.
LOOK = 1.0
#: The POSTs of the person's acts on a record, a confirmation or a task, each with the event it appends (`records.act`); `/api/withdraw` takes back a confirmation, `/api/redo` asks an agent to redo a stale suggestion.
ACTS = {
    "/api/resolve": "resolved",
    "/api/delete": "deleted",
    "/api/reopen": "reopened",
    "/api/discard": "discarded",
    "/api/drop": "dropped",
    "/api/withdraw": "withdrawn",
}
#: The POSTs that file, keep and undo records, confirm a result's Lean, and act on what waits.
RECORDS = (
    "/api/comments",
    "/api/suggestions",
    "/api/keep",
    "/api/undo",
    "/api/confirm",
    "/api/redo",
    "/api/reply",
    "/api/unreply",
    *ACTS,
)
#: The logs whose change the viewer hears of as a new version of the records, Lean's among them, since its verdicts show beside the confirmations.
LOGS = (
    records.COMMENTS,
    records.SUGGESTIONS,
    records.TASKS,
    confirmations.CONFIRMATIONS,
    lean.LOG,
    store.LOG,
    library_confirm.LOG,
)
#: The POST that maps a selection on the PDF to its source, writing nothing.
SELECTION = "/api/selection"
#: The most characters of a file's lines `loom here` gives for words selected on its page or source.
QUOTED = 8000
#: The POST that compiles the review copy and answers with its PDF (`loom.review`).
REVIEW = "/api/review"
#: Who files and keeps through the viewer; their name goes beside it (`records.signed`).
PERSON = records.PERSON
#: The person's own settings, read and written.
SETTINGS = "/api/settings"
#: The quilt's settings in `quilt.toml`, read and written, and the toggle of where agents may not write from the file tree.
QUILT, DENY = "/api/quilt", "/api/deny"
#: The person's notes, read; a new note made; a label suggested for a result a note cannot link to yet.
NOTES, NOTE, LABEL = "/api/notes", "/api/note", "/api/label"
#: The POST that checks or unchecks a checkbox of a Markdown or Org file.
BOX = "/api/box"
#: What a file of the quilt is served with, so that one opened by itself runs nothing as the viewer.
SANDBOXED = {"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}
#: Where the built viewer's `index.html` holds the content policy SvelteKit wrote, with the hash of its one inline script.
_POLICY = re.compile(r'<meta http-equiv="content-security-policy" content="([^"]*)"', re.I)
#: The command that builds the viewer, and the page every path shows where it is not built.
_BUILD = "npm ci && npm run build"
_UNBUILT = f"<!doctype html><meta charset=utf-8><title>loom: viewer not built</title><h1>The viewer is not built</h1><p>Build it, then reload: run <code>{_BUILD}</code> in the checkout's <code>viewer/</code> folder.</p>"
#: The policy that lets that page load and run nothing.
_NOTHING = "default-src 'none'; frame-ancestors 'none'"
#: The files whose saves the viewer hears of as a new version of the quilt's pages.
PAGES = (*markup.MARKUP, ".tex", ".sty")
#: The built viewer in a checkout of loom, where v0.2 runs from.
VIEWER = Path(__file__).resolve().parents[3] / "viewer" / "build"


class Session:
    """One document's compiles and what the viewer is told of them.

    A save, seen by a look at the document's folder every `poll` seconds, asks for a compile; one asked for while another runs runs once after it, however often it was asked. After a compile in which loom's hooks supplied `\\lean` or `\\uses` to a paper that uses them undefined, loom offers it their definitions (`formal.offer`). Each change to how the compile stands raises `version`; each new PDF raises the PDF's own version too, a file or folder added to the quilt, removed or renamed, seen every `look` seconds, that of its list of files, and a markup file saved that of its pages. A change to `quilt.toml` raises that of the settings, and the session follows it (`settle`).

    Parameters
    ----------
    build : Build or None
        The document's build; None for a quilt without a document, which compiles nothing.
    quilt : Path, optional
        The quilt's folder, where there is no build.
    poll : float, default POLL
        Seconds between two looks at the document's folder.
    look : float, default LOOK
        Seconds between two looks at the quilt's files.
    told : callable, optional
        Called with each compile's outcome as it ends, from the thread that ran it.
    pinned : bool, default False
        Whether the command line named the document, which then stays whatever `quilt.toml` says.
    """

    def __init__(
        self,
        build: Build | None,
        *,
        quilt: Path | None = None,
        poll: float = POLL,
        look: float = LOOK,
        told: Callable[[Outcome], None] = lambda o: None,
        pinned: bool = False,
    ) -> None:
        self.build = build
        self.pinned = pinned
        #: Why Claude Code's permission file lags `quilt.toml`, as `quiltfile.claude` last said it; '' where it does not.
        self.lags = ""
        self._compiled: tuple[str, str] | None = None
        self.quilt = build.quilt if build is not None else (quilt or Path(".")).resolve()
        self.poll = poll
        self.look = look
        self._files_version = 1
        self._pages_version = 1
        self._records_version = 1
        self._settings_version = 1
        self._told = told
        self._cond = threading.Condition()
        self._version = 0
        self._compiling = False
        self._wanted = False
        self._last: Outcome | None = None
        self._pdf: bytes | None = None
        self._report: dict[str, Any] = outlines(None)
        self._pdf_version = 0
        self._read: tuple[int, list[list[pdfmap.Word]], pdfmap.Macros] | None = None
        self._reading = threading.Lock()
        self._reviewing = threading.Lock()
        self._reviewed = 1
        self._stopped = False
        self._threads: list[threading.Thread] = []
        self._place: tuple[dict[str, Any], float] | None = None

    def tell(self, place: dict[str, Any]) -> None:
        """Hold where the person is reading, as the viewer posts it (`here.place`): in memory alone, forgotten when the server stops."""
        with self._cond:
            self._place = (place, time.monotonic())

    def told(self) -> tuple[dict[str, Any], float] | None:
        """Where the person is reading and how many seconds ago the viewer said so; None before it has."""
        with self._cond:
            return None if self._place is None else (self._place[0], time.monotonic() - self._place[1])

    def start(self) -> None:
        """Show the last good PDF of an earlier session, if there is one, and compile now and on every save."""
        if self.build is not None and self.build.pdf.is_file():
            self._pdf, self._report, self._pdf_version = self.build.pdf.read_bytes(), outlines(self.build.report), 1
        self.lags, self._compiled = quiltfile.claude(self.quilt), self._shown()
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
        if self.build is not None:
            self.build.stop()
        for t in self._threads:
            t.join(timeout=10)

    def settle(self) -> None:
        """Follow `quilt.toml` as it now stands: show its main document, unless the command line named one, compile with its engine, and keep Claude Code's permission file to match where the quilt has one."""
        self.lags = quiltfile.claude(self.quilt)
        if not self.pinned:
            try:
                self.switch(main_document(self.quilt))
            except NoMainDocument:
                self.switch(None)
        if self._shown() != self._compiled:  # a change of where agents may write compiles nothing
            self._compiled = self._shown()
            self.want()

    def _shown(self) -> tuple[str, str] | None:
        """The document shown and the engine it compiles with, as `quilt.toml` and its own first lines say now."""
        build = self.build
        return None if build is None else (build.document, quiltfile.engine(self.quilt, build.document))

    def switch(self, document: str | None) -> None:
        """Show `document` in place of the one shown, from its last good PDF of an earlier session where there is one, and compile it on every save; None shows the quilt's files alone."""
        old = self.build
        if (old.document if old is not None else None) == document:
            return
        new = Build(self.quilt, document, carry=records.carry(self.quilt, document)) if document else None
        if old is not None:
            old.stop()
        kept = new is not None and new.pdf.is_file()
        with self._cond:
            self.build, self._last = new, None
            self._pdf = new.pdf.read_bytes() if new is not None and kept else None
            self._report = outlines(new.report if new is not None and kept else None)
            self._pdf_version += 1
            self._version += 1
            self._cond.notify_all()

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
                "document": self.build.document if self.build is not None else None,
                "compiling": self._compiling,
                "pdf": self._pdf_version if self._pdf is not None else None,
                "files": self._files_version,
                "pages": self._pages_version,
                "records": self._records_version,
                "settings": self._settings_version,
                "review": self._reviewed,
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

    def page(self) -> tuple[int, list[list[pdfmap.Word]], pdfmap.Macros] | None:
        """The last good PDF's version, its words on each page (`pdfmap.pages`) and the quilt's macros (`markup.macros`), read once for each PDF; None before one is made."""
        with self._reading:
            got = self.pdf()
            if got is None:
                return None
            if self._read is None or self._read[0] != got[1]:
                known = markup.macros(self.quilt, [f["path"] for f in self.listing()])
                self._read = (got[1], pdfmap.pages(got[0]), known)
            return self._read

    def review(self) -> tuple[review.Review, int]:
        """The review copy compiled now (`review.build`), one at a time, and the version of the source and suggestions it stands for, `review` in the state; one they changed under while it compiled has no PDF."""
        assert self.build is not None  # asked only with a build
        with self._reviewing:
            basis = self._reviewed
            made = review.build(self.build)
        if self._reviewed != basis:
            made = review.Review(None, failed="the source or the suggestions changed while it compiled; ask again")
        return made, basis

    def listing(self, found: files.Found | None = None) -> list[files.Listed]:
        """The quilt's files as `/api/files` lists them (`files.listing`), LaTeX's own and the agents' config files as the person's settings say."""
        hide = person.read().settings["files"]
        aux, agents = not hide["hide_aux"], not hide["hide_agent_config"]
        if self.build is None:
            return files.listing(self.quilt, None, aux=aux, agents=agents, found=found)
        read = self.build.inputs()
        return files.listing(self.quilt, self.build.document, read, aux=aux, agents=agents, found=found)

    def place(self, query: dict[str, str]) -> dict[str, Any] | None:
        """`/api/place`: given `page` and `y`, the `.tex` file, quilt-relative, and line SyncTeX gives at that height of the last good PDF; given `file` and `line`, the page and height it sets that line at. None where SyncTeX does not say."""
        build = self.build
        if build is None or self._pdf is None:
            return None
        try:
            report = texreport.read(build.report)
            stage, base = Path(os.path.realpath(build.stage)), Path(build.document).parent
            if "file" in query:
                at = report.place_of(str(stage / Path(query["file"]).relative_to(base)), int(query["line"]))
                return {"page": at[0], "y": round(at[1], 2)} if at else None
            page, y = int(query["page"]), float(query["y"])
            found = report.line_at(page, (report.block[1] if len(report.block) > 1 else 0) + 1, y)
            if found is None:
                return None
            real = Path(os.path.realpath(build.report.parent / found[0]))
            return {"file": (base / real.relative_to(stage)).as_posix(), "line": found[1]}
        except (OSError, ValueError, KeyError):
            return None

    def _pages(self, walked: list[str]) -> dict[str, tuple[int, int]]:
        """Each markup file of `walked` by its time and size, a change in which is a new version of the pages."""
        seen = {}
        for rel in walked:
            if rel.lower().endswith(PAGES):
                with contextlib.suppress(OSError):
                    st = (self.quilt / rel).stat()
                    seen[rel] = (st.st_mtime_ns, st.st_size)
        return seen

    def _logged(self) -> list[tuple[int, int] | None]:
        """Each log of `LOGS` by its time and size, None where there is none; a change to the suggestions' outdates the review copy, and to any the records."""
        stats: list[tuple[int, int] | None] = []
        for log in LOGS:
            try:
                st = (self.quilt / log).stat()
                stats.append((st.st_mtime_ns, st.st_size))
            except OSError:
                stats.append(None)
        return stats

    def _watch(self) -> None:
        build = self.build
        # what the state follows first: the look at the quilt asks git, and a change made meanwhile is still a change
        seen, logged = build.files() if build else {}, self._logged()
        mine, listed = (person.stamp(), quiltfile.stamp(self.quilt)), files.walk(self.quilt)
        pages, looked = self._pages(listed.files), time.monotonic()
        while True:
            with self._cond:
                if self._cond.wait_for(lambda: self._stopped, self.poll):
                    return
            if build is not self.build:  # another document shown since the last look
                build, seen = self.build, self.build.files() if self.build else {}
            now, told, said = (
                build.files() if build else {},
                self._logged(),
                (person.stamp(), quiltfile.stamp(self.quilt)),
            )
            # the review copy the viewer shows may no longer stand for the files or the suggestions
            if now != seen or told != logged or said != mine:
                with self._cond:
                    self._reviewed += now != seen or told[1] != logged[1]
                    self._records_version += told != logged
                    self._settings_version += said != mine
                    self._version += 1
                    self._cond.notify_all()
                logged, mine, moved = told, said, said[1] != mine[1]
                if moved:
                    self.settle()
            if now != seen:
                seen = now
                self.want()
            if time.monotonic() - looked >= self.look:
                looked, walked = time.monotonic(), files.walk(self.quilt, listed.ignored)
                if walked != listed:
                    walked = files.walk(self.quilt)
                saved, moved = self._pages(walked.files), walked[:2] != listed[:2]
                if moved or saved != pages:
                    with self._cond:
                        self._files_version += moved
                        self._pages_version += saved != pages
                        self._version += 1
                        self._cond.notify_all()
                listed, pages = walked, saved

    def _work(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._wanted or self._stopped)
                if self._stopped:
                    return
                self._wanted, build = False, self.build
                if build is None:
                    continue
                self._compiling = True
                self._version += 1
                self._cond.notify_all()
            try:
                outcome = build.compile()
            except OSError as exc:
                outcome = Outcome(False, 0.0, f"loom could not compile: {exc}")
            if outcome.ok:  # a paper that uses \lean or \uses undefined is offered their definitions
                with contextlib.suppress(OSError, ValueError, records.Refused):
                    formal.offer(self.quilt, build.document, build.out)
                with contextlib.suppress(OSError, ValueError, records.Refused):  # the library's references and stubs
                    gather.gather(self.quilt, build.document, build.out)
            made = outcome.ok and (outcome.new_pdf or self._pdf is None)
            new = (build.pdf.read_bytes(), outlines(build.report)) if made else None
            with self._cond:
                self._compiling = False
                if build is self.build:  # not a document switched away from while it compiled
                    self._last = outcome
                if new is not None and build is self.build:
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

    It answers only requests addressed to itself by name, so a web page that rebinds a name of its own to this machine reads nothing, and takes a POST only where the browser says it came from its own page (`Origin`, and `Sec-Fetch-Site: same-origin`, which a browser sets itself and no page's script can), so another site cannot open a file or write, and a command that does not forge both headers, as none of loom's does, files nothing as the person and neither keeps nor undoes.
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
            if url.path == "/api/records":
                pdf, v = session.pdf(), parse_qs(url.query).get("v", [""])[0]
                if pdf is not None and v and v != str(pdf[1]):
                    return self._send(HTTPStatus.CONFLICT, b"a newer PDF replaced it", "text/plain")
                return self._send(HTTPStatus.OK, json.dumps(shown(session)).encode(), "application/json")
            if url.path == SETTINGS:
                return self._send(HTTPStatus.OK, json.dumps(mine(person.read())).encode(), "application/json")
            if url.path == QUILT:
                return self._send(HTTPStatus.OK, json.dumps(shared(session)).encode(), "application/json")
            if url.path == NOTES:
                found = notes.index(session.quilt, [f["path"] for f in session.listing()])
                body = {"folder": notes.folder(session.quilt), "notes": [vars(n) for n in found]}
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == "/api/waiting":
                pdf, build = session.pdf(), session.build
                items, decided = waiting.listed(build.quilt, build.document, build.out) if build else ([], [])
                body = {"pdf": pdf[1] if pdf else None, "items": items, "decided": decided}
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == LABEL:
                status, said = proposal(session, query)
                return self._send(status, json.dumps(said).encode(), "application/json")
            if url.path in ("/api/files", "/api/file", "/api/page", "/api/source", "/api/macros"):
                listed = {f["path"]: f["opens"] for f in session.listing()} if url.path != "/api/files" else {}
                return self._quilt(url.path, query.get("path", ""), listed)
            if url.path == "/api/place":
                place = session.place(query)
                if place is None:
                    return self._send(HTTPStatus.NOT_FOUND, b"SyncTeX does not say", "text/plain")
                return self._send(HTTPStatus.OK, json.dumps(place).encode(), "application/json")
            if url.path == "/api/here":
                # read by a command, which sends neither header, or by the person's own tab; never by another site's page
                site, origin = self.headers.get("Sec-Fetch-Site", "none"), self.headers.get("Origin")
                if site not in ("same-origin", "none") or origin not in (None, *(f"http://{h}" for h in hosts)):
                    return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
                body = looking(session, crop=query.get("crop") == "1")
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == library.PREFIX or url.path.startswith(library.PREFIX + "/"):
                return self._send(*library.get(session, url.path, query))
            if url.path.startswith("/api/"):
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            policy = _policy(viewer)
            if policy is None:
                return self._send(
                    HTTPStatus.OK, _UNBUILT.encode(), "text/html; charset=utf-8", {"Content-Security-Policy": _NOTHING}
                )
            file = (viewer / unquote(url.path).lstrip("/")).resolve()
            if not file.is_file() or not file.is_relative_to(viewer):
                file = viewer / "index.html"
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            served = dressed(file.read_bytes()) if file == viewer / "index.html" else file.read_bytes()
            self._send(HTTPStatus.OK, served, kind, {"Content-Security-Policy": policy})

        def do_POST(self) -> None:
            if (
                self.headers.get("Host") not in hosts
                or self.headers.get("Origin") not in {f"http://{h}" for h in hosts}
                or self.headers.get("Sec-Fetch-Site") != "same-origin"
            ):
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
            path = urlsplit(self.path).path
            if (
                path
                not in (
                    "/api/open",
                    "/api/modes",
                    "/api/here",
                    SELECTION,
                    REVIEW,
                    SETTINGS,
                    QUILT,
                    DENY,
                    NOTE,
                    LABEL,
                    BOX,
                )
                and path not in RECORDS
                and not path.startswith(library.PREFIX + "/")
            ):
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            if path == library.DROP:
                size = int(self.headers.get("Content-Length") or 0)
                if size > library.LARGEST:
                    return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too-large")
                query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
                dropped = {"work": query.get("work", ""), "replace": query.get("replace") == "1", "data": self.rfile.read(size)}  # fmt: skip
                status, answer = library.post(session, path, dropped)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            try:
                asked = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                rel = asked["path"] if path == "/api/open" else None
            except (ValueError, KeyError, TypeError):
                asked = rel = None
            if not isinstance(asked, dict) or (path == "/api/open" and not isinstance(rel, str)):
                return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
            if path.startswith(library.PREFIX + "/"):
                status, answer = library.post(session, path, asked)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path in RECORDS or path in (SELECTION, QUILT, DENY):
                status, answer = (record if path in RECORDS else selection if path == SELECTION else quilted)(
                    session, path, asked
                )
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path == BOX:
                status, answer = boxed(session, asked)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path in (NOTE, LABEL):
                status, answer = noted(session, path, asked)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path == SETTINGS:
                try:
                    return self._send(HTTPStatus.OK, json.dumps(mine(saved(asked))).encode(), "application/json")
                except (person.Refused, notes.Refused) as no:
                    code = no.code if isinstance(no, notes.Refused) else "refused"
                    body = json.dumps({"error": code, "message": str(no)}).encode()
                    return self._send(HTTPStatus.CONFLICT, body, "application/json")
            if path == "/api/here":
                try:
                    session.tell(here.place(asked))
                except (ValueError, KeyError, TypeError):
                    return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
                return self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")
            if path == "/api/modes":
                body = json.dumps({"modes": modes.place(session.quilt)}).encode()
                return self._send(HTTPStatus.OK, body, "application/json")
            if path == REVIEW:
                return self._review()
            try:
                launch(files.open_command(session.quilt, str(rel), [f["path"] for f in session.listing()]))
            except files.Refused as no:
                return self._refuse(HTTPStatus.NOT_FOUND if no.code == "no-such-file" else HTTPStatus.CONFLICT, no.code)
            except OSError:
                return self._refuse(HTTPStatus.INTERNAL_SERVER_ERROR, "did-not-start")
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")

        def _quilt(self, path: str, rel: str, listed: dict[str, str | None]) -> None:
            """What the quilt's files answer: their list, a PDF or an image, a page, a source, the macros."""
            if path == "/api/files":
                document = session.build.document if session.build is not None else None
                listing = session.listing(found := files.walk(session.quilt))
                paths = [f["path"] for f in listing]
                folders = files.bare(found, paths)
                denied = quiltfile.marks(session.quilt, paths, [d["path"] for d in folders])
                body: Any = {"quilt": session.quilt.name, "document": document, "files": listing, "denied": denied}
                body["folders"] = folders
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if path == "/api/macros":
                return self._send(
                    HTTPStatus.OK, json.dumps(markup.macros(session.quilt, listed)).encode(), "application/json"
                )
            suffix, opens = Path(rel).suffix.lower(), listed.get(rel, "none")
            try:
                if path == "/api/file" and rel in listed and suffix in (".pdf", *allow.IMAGES):
                    kind = mimetypes.guess_type(rel)[0] or "application/octet-stream"
                    return self._send(HTTPStatus.OK, (session.quilt / rel).read_bytes(), kind, SANDBOXED)
                if path == "/api/page" and opens == "markup":
                    report = session.report()
                    heads = report[0].get("printed", {}).get("heads", {}) if report else {}
                    body = vars(markup.render(session.quilt, rel, listed, heads))
                    return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
                if path == "/api/source" and (
                    opens in ("markup", "source") or (opens == "document" and suffix == ".tex")
                ):
                    return self._send(HTTPStatus.OK, (session.quilt / rel).read_bytes(), "text/plain; charset=utf-8")
            except OSError:
                pass
            self._send(HTTPStatus.NOT_FOUND, b"no such file in the quilt", "text/plain")

        def _review(self) -> None:
            """The review copy's PDF, what became of each pending suggestion in `X-Loom-Review`; 409 with why where no compile made one."""
            if session.build is None:
                return self._refuse(HTTPStatus.CONFLICT, "no-document")
            made, basis = session.review()
            if made.pdf is None:
                body = json.dumps({"error": "no-review", "message": made.failed}).encode()
                return self._send(HTTPStatus.CONFLICT, body, "application/json")
            left = [{"id": k, "why": why, "message": said} for k, (why, said) in made.left.items()]
            said = json.dumps({"basis": basis, "red": made.red, "unmarked": made.unmarked, "left": left, "at": made.at})
            self._send(HTTPStatus.OK, made.pdf, "application/pdf", {"X-Loom-Review": said})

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


def _policy(viewer: Path) -> str | None:
    """The content policy every file of the built viewer is served with, read from its `index.html` at each request, so a rebuild takes effect on a reload; None where the build holds none.

    SvelteKit wrote it there with its bootstrap's hash; `frame-ancestors 'none'`, which a page's own policy cannot carry, is added, so no other page frames the viewer to steer its clicks. A build without one, or without an `index.html`, is no build: the caller answers with the page that says to build it, never a blank one.
    """
    try:
        found = _POLICY.search((viewer / "index.html").read_text(encoding="utf-8"))
    except OSError:
        return None
    return html.unescape(found[1]) + "; frame-ancestors 'none'" if found else None


def unbuilt(viewer: Path) -> str | None:
    """The line `loom serve` prints at start where the viewer in `viewer` will not show, or None.

    Says so for a build with no policy or no `index.html`, and, in a checkout's `viewer/` (`src/` and `package.json` beside `build/`), for one older than `src/`, `package.json` or `package-lock.json`. One walk, nothing per request; the build is still served.
    """
    if _policy(viewer) is None:
        return f"loom serve: the viewer in {viewer} is not built, and shows a page saying so; run {_BUILD} in the checkout's viewer/ folder"
    root = viewer.parent
    if not (root / "src").is_dir() or not (root / "package.json").is_file():
        return None
    built = (viewer / "index.html").stat().st_mtime
    sources = [root / "package.json", root / "package-lock.json"]
    sources += (p for p in (root / "src").rglob("*") if p.is_file())
    if any(p.stat().st_mtime > built for p in sources if p.exists()):
        return f"loom serve: the viewer in {viewer} was built before its source last changed; run {_BUILD} in the checkout's viewer/ folder"
    return None


def shown(session: Session) -> dict[str, Any]:
    """The document's comments neither resolved nor deleted, and its suggestions neither discarded nor replaced, as `/api/records` gives them: each with its fields, the variant it carries among them by its id ('' for none), its `thread` of replies and the task waiting for an agent to answer the person's last (`answering`, None for none), its state, a suggestion with the open task asking an agent to redo it (`task`, None for none) and, stale, whether its new text already stands (`made`), the result it stands on, or whose proof it stands on, by its id in `/api/report` (None for prose), its span in its unit's text and the words standing there now (`now`), where its unit begins on the PDF (`at`, its page and height), and where its words print there (`boxes`, each [page, left, bottom, right, top] in PDF points; none for a record on its unit whole, or one whose words were not found on the page); each result whose `\\lean` names its Lean, by its id, with that Lean and the person's confirmation as they stand (`confirmations.shown`); and each log line that did not read."""
    build = session.build
    if build is None:
        return {"comments": [], "suggestions": [], "confirmations": [], "problems": []}
    now, spots = records.place(build.quilt, build.document, build.out)
    logs = records.read(build.quilt)
    page = session.page()

    def where(rid: str, kept: bool = False) -> dict[str, Any]:
        spot = records.Spot("kept") if kept else spots.get(rid, records.Spot("removed"))
        u = now.unit(spot.statement) if now is not None else None
        r = u.result if u is not None else None
        result = r.report.id if r is not None and r.report is not None else None
        extent = r.report if r is not None and u is not None and u.proof is None else None
        if u is not None and now is not None and extent is None:
            extent = pdfmap.extent(now.report, u.file, u.begin, u.end)
        boxes: list[list[float]] = []
        if u is not None and now is not None and extent is not None and spot.span and spot.state == "placed" and page:
            held = pdfmap.region(extent, now.report.block, page[1])
            boxes = [
                [p, *(round(v, 2) for v in box)] for p, *box in pdfmap.boxes(u.text, spot.span, page[1], held, page[2])
            ]
        span = list(spot.span) if spot.span else None
        said = u.text[spot.span[0] : spot.span[1]] if u is not None and spot.span else ""
        at = {"page": extent.start.page, "y": round(extent.start.y, 2)} if extent and extent.start else None
        return {"state": spot.state, "result": result, "span": span, "now": said, "at": at, "boxes": boxes}

    def talk(r: records.Comment | records.Suggestion) -> dict[str, Any]:
        t = logs.answering(r.id)
        return {"thread": [asdict(x) for x in r.thread], "answering": t.id if t else None}

    comments = [
        {
            "id": n.id,
            "by": n.by,
            "name": n.name,
            "variant": n.variant,
            "time": n.time,
            "quote": n.quote,
            "body": n.body,
            **talk(n),
            **where(n.id),
        }
        for n in logs.comments.values()
        if n.document == build.document and not (n.resolved or n.deleted)
    ]
    suggestions = []
    for s in logs.suggestions.values():
        if s.document == build.document and not (s.discarded or s.redone):
            said = {"id": s.id, "by": s.by, "name": s.name, "variant": s.variant, "time": s.time, "old": s.old}
            said |= {"new": s.new, "body": s.body}
            u = now.unit(spots[s.id].statement) if now is not None and s.id in spots and not s.kept else None
            made = u is not None and spots[s.id].state == "stale" and s.made(u.text)
            task = t.id if (t := logs.asked(s.id)) else None
            suggestions.append({**said, **talk(s), **where(s.id, bool(s.kept)), "task": task, "made": made})
    confirmed: list[dict[str, Any]] = []
    if now is not None:
        current = texsource.read(build.quilt / build.document, now.report, build.out / ".sources")
        for i, said in confirmations.shown(build.quilt, build.document, current, now.report).items():
            if (reported := current[i].report) is not None:
                confirmed.append({"result": reported.id, **said})
    return {"comments": comments, "suggestions": suggestions, "confirmations": confirmed, "problems": logs.problems}


def mine(read: person.Read) -> dict[str, Any]:
    """The person's settings as `/api/settings` gives them: where they are kept, each setting, and what of the file loom passed over, each with the table it concerns ('' for the file whole)."""
    problems = [{"table": table, "said": said} for table, said in read.problems]
    return {"where": person.shown(), "settings": read.settings, "problems": problems}


def shared(session: Session) -> dict[str, Any]:
    """The quilt's settings as `/api/quilt` gives them: where they are kept, each setting, the variants as a list each with its id, and what of the file loom passed over, the documents a main one is chosen from, the one shown and whether the command line named it, the engine its own `% !TEX program` line names, what agents never write, and why Claude Code's permission file lags, '' where it does not."""
    read, document = quiltfile.read(session.quilt), session.build.document if session.build is not None else None
    return {
        "where": quiltfile.FILE,
        "settings": {**read.settings, "variants": [{"id": k, **v} for k, v in read.settings["variants"].items()]},
        "problems": [{"table": table, "said": said} for table, said in read.problems],
        "documents": documents(session.quilt),
        "document": document,
        "pinned": session.pinned,
        "program": quiltfile.program(session.quilt, document) if document else None,
        "always": list(quiltfile.ALWAYS),
        "lags": session.lags,
    }


def quilted(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `/api/quilt`, `{table: {key: value}}` written into `quilt.toml`, or to `/api/deny`, where agents may not write toggled for `asked["path"]`, a listed file or a folder of the tree (`asked["folder"]`); the status and `shared`'s answer, the file tree's marks with it, or `{"error": code, "message": why}`."""
    found = files.walk(session.quilt)
    listed = [f["path"] for f in session.listing(found)]
    bare = [d["path"] for d in files.bare(found, listed)]
    try:
        if path == QUILT:
            _, session.lags = quiltfile.save(session.quilt, asked)
            if "variants" in asked:  # the orientation lists them, where loom placed it
                modes.orient(session.quilt)
        else:
            rel, folder = asked.get("path"), asked.get("folder") is True
            shown = rel in listed if not folder else rel in bare or any(f.startswith(f"{rel}/") for f in listed)
            if not isinstance(rel, str) or not shown:
                return HTTPStatus.NOT_FOUND, {"error": "no-such-file", "message": f"{rel} is not listed"}
            _, session.lags = quiltfile.toggle(session.quilt, rel, folder, listed, bare)
    except person.Refused as no:
        return HTTPStatus.CONFLICT, {"error": "refused", "message": str(no)}
    return HTTPStatus.OK, {**shared(session), "denied": quiltfile.marks(session.quilt, listed, bare)}


def saved(asked: dict[str, Any]) -> person.Read:
    """A POST to `SETTINGS`: the new-note command set through loom's dialog outside the browser (`notes.set_command`), the rest written as they are (`person.save`)."""
    said = person.read()
    if isinstance(asked.get("notes"), dict) and "command" in asked["notes"]:
        said = notes.set_command(str(asked["notes"]["command"]))
        asked = {k: v for k, v in asked.items() if k != "notes"}
    return person.save(asked) if asked else said


def proposal(session: Session, query: dict[str, str]) -> tuple[HTTPStatus, dict[str, Any]]:
    """`LABEL` read: the label the result `query["result"]` of the PDF version `query["v"]` has, else the one a pending suggestion gives it (`notes.waiting`), else the one loom proposes (`notes.proposed`); 404 for none, 409 once a newer PDF replaced it."""
    build, pdf = session.build, session.pdf()
    now = records.compiled(build.out, build.document) if build is not None else None
    if pdf is None or now is None or query.get("v") != str(pdf[1]):
        return HTTPStatus.CONFLICT, {"error": "stale-pdf"}
    r = next((r for r in now.results if r.report is not None and str(r.report.id) == query.get("result")), None)
    if r is None or r.report is None:
        return HTTPStatus.NOT_FOUND, {"error": "no-such-result"}
    return HTTPStatus.OK, {"label": r.label or _proposed(session, now, r)}


def _proposed(session: Session, now: records.Compiled, r: texsource.Result) -> str:
    """The label for a result without one: a pending suggestion's, else one loom proposes from its name as it prints, else its words."""
    assert session.build is not None and r.report is not None
    taken = {*now.report.labels, *(x for s in now.results for x in s.labels)}
    found = notes.waiting(session.quilt, session.build.document, r.fingerprint)
    return found or notes.proposed(r.env, notes.named(r.report.note, _cites(session)), r.text, taken)


def _cites(session: Session) -> dict[str, str]:
    """What the last good PDF prints for each citation key."""
    report = session.report()
    return report[0].get("printed", {}).get("cites", {}) if report else {}


def noted(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `NOTE`, a new note on the result `asked["result"]` (an id in `/api/report` of the PDF version `asked["v"]`) or on paragraph `asked["paragraph"]`, given its quoted source and title, linking back by the result's label or the paragraph's section's (`notes.run`); or to `LABEL`, a suggestion of the person's giving that result `asked["label"]` (`notes.label_edit`). A note on a result without a label links to the one a pending suggestion gives it, else to `asked["label"]` or the one `_proposed` gives, filed as that suggestion in the same act, so the link reaches it once the person keeps it; a label refused is refused before any note is written. A title not given is the result's own name as it prints, else its label, else the paragraph's section's title. The status and the answer: how the note was made (`how`, and `path` or what the command `said`), its `link`, '' for none, and the label it `suggested`, '' for none; the suggestion's `id`; or `{"error": code, "message": why}`."""
    build = session.build
    pdf, now = session.pdf(), records.compiled(build.out, build.document) if build is not None else None
    if build is None or pdf is None or now is None or asked.get("v") != pdf[1]:
        return HTTPStatus.CONFLICT, {"error": "stale-pdf", "message": "a newer PDF replaced the one this was asked on"}
    try:
        i = next((k for k, r in enumerate(now.results) if r.report is not None and r.report.id == asked.get("result")), -1)  # fmt: skip
        u = now.unit(
            f"p{int(asked['paragraph'])}" if asked.get("paragraph") is not None else f"{i}" if i >= 0 else None
        )
        if u is None:
            return HTTPStatus.NOT_FOUND, {"error": "no-such-result", "message": "the last good compile has no such result"}  # fmt: skip
        if path == LABEL:
            if u.result is None:
                raise records.Refused("no-such-result", "a label is given to a result")
            taken, given = (
                {*now.report.labels, *(x for r in now.results for x in r.labels)},
                str(asked["label"]).strip(),
            )
            old, new = notes.label_edit(u.result.text, given, taken)
            why = f"A label, {given}, so that your notes can link to this result."
            got = records.file_suggestion(build.quilt, build.document, now, f"{i}", old, new, body=why, by=PERSON)
            return HTTPStatus.CREATED, {"id": got.id}
        r, suggested, edit = u.result, "", None
        label = r.label if r is not None else u.heading.label if u.heading is not None else ""
        if r is not None and r.report is not None and not label:
            label = suggested = notes.waiting(build.quilt, build.document, r.fingerprint)
            if not label:  # the label the card shows, else loom's, checked before any note is written
                label = suggested = str(asked.get("label") or "").strip() or _proposed(session, now, r)
                taken = {*now.report.labels, *(x for s in now.results for x in s.labels)}
                edit = notes.label_edit(r.text, label, taken)
        name = notes.named(r.report.note, _cites(session)) if r is not None and r.report is not None else ""
        title = str(asked.get("title") or "").strip() or name or label or (u.heading.title if u.heading else "")
        req = notes.request(build.quilt, label, str(asked.get("quote") or ""), title)
        done = notes.run(build.quilt, req, [f["path"] for f in session.listing()])
        if edit is not None:
            why = f"A label, {suggested}, so that your notes can link to this result."
            records.file_suggestion(build.quilt, build.document, now, f"{i}", *edit, body=why, by=PERSON)
        return HTTPStatus.OK, {"how": done.how, "path": done.path, "said": done.said, "link": req.link, "suggested": suggested}  # fmt: skip
    except (notes.Refused, records.Refused) as no:
        return HTTPStatus.CONFLICT, {"error": no.code, "message": str(no)}
    except (KeyError, TypeError, ValueError):
        return HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": "the request lacks a field or holds one of the wrong kind"}  # fmt: skip


def boxed(session: Session, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `BOX`, as the person: the box on line `asked["line"]` of the listed markup file `asked["path"]`, drawn from the file `asked["digest"]` names, checked or not as `asked["checked"]` says (`markup.tick`); the status and the file's digest now, or `{"error": code, "message": why}`, `changed` where the file is no longer that one."""
    rel, digest, line, checked = (asked.get(k) for k in ("path", "digest", "line", "checked"))
    if not isinstance(rel, str) or not isinstance(digest, str) or type(line) is not int or type(checked) is not bool:
        return HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": "the request lacks a field or holds one of the wrong kind"}  # fmt: skip
    listed = {f["path"]: f["opens"] for f in session.listing()}
    if listed.get(rel) != "markup":
        return HTTPStatus.NOT_FOUND, {"error": "no-such-file", "message": f"{rel} is not a note of this quilt"}
    try:
        return HTTPStatus.OK, {"digest": markup.tick(session.quilt, rel, listed, digest, line, checked)}
    except door.Refused as no:
        code = "changed" if isinstance(no, door.Changed) else "refused"
        return HTTPStatus.CONFLICT, {"error": code, "message": str(no)}
    except OSError as no:
        return HTTPStatus.CONFLICT, {"error": "refused", "message": f"{rel} could not be written: {no.strerror}"}


def dressed(page: bytes) -> bytes:
    """The viewer's `index.html` in the person's colours from its first paint: their theme, and their dark pages under the dark theme, as attributes on `<html>`, with the colour scheme the browser paints before any stylesheet; no script could set them sooner under the content policy.

    The values are `person.CHOICES`'s, so nothing the file holds reaches the page unchecked.
    """
    look = person.read().settings["appearance"]
    theme, dark = look["theme"], look["theme"] == "dark" and look["dark_pages"]
    said = (f' data-theme="{theme}"' if theme != "auto" else "") + (' data-pages="dark"' if dark else "")
    scheme = f'<meta name="color-scheme" content="{"light dark" if theme == "auto" else theme}">'
    page = re.sub(rb"<html\b", b"<html" + said.encode(), page, count=1)
    return re.sub(rb"<head>", b"<head>" + scheme.encode(), page, count=1)


def record(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to one of `RECORDS`, as the person: a comment or suggestion filed on the result `asked["result"]` (an id in `/api/report` of the PDF version `asked["v"]`), on its proof `asked["proof"]` where given, or on paragraph `asked["paragraph"]` of that PDF's prose; or that result's Lean confirmed as both stand, unless it changed since that PDF; or a suggestion `asked["id"]` kept or undone, or asked of an agent to redo (`/api/redo`); a reply `asked["body"]` in the thread of the record `asked["id"]` (`/api/reply`), answered with the reply as filed and the task it asked of an agent (`task`, None for none), or the reply `asked["reply"]` taken back (`/api/unreply`); or one of `ACTS` on the record, task or confirmation `asked["id"]`; the status and the answer, `{"error": code, "message": why}` where refused."""
    build = session.build
    if build is None:
        return HTTPStatus.CONFLICT, {"error": "no-document", "message": "this quilt has no document to file on"}
    try:
        if path in ("/api/keep", "/api/undo"):
            rid = str(asked["id"])
            if path == "/api/keep":
                return HTTPStatus.OK, {"act": records.keep(build.quilt, build.document, build.out, rid, by=PERSON)}
            return HTTPStatus.OK, {"act": records.undo(build.quilt, rid, by=PERSON)}
        if path == "/api/reply":
            task = records.reply(build.quilt, str(asked["id"]), str(asked["body"]), by=PERSON)
            logs = records.read(build.quilt)
            r = logs.comments.get(str(asked["id"])) or logs.suggestions[str(asked["id"])]
            return HTTPStatus.CREATED, {"task": task or None, "reply": asdict(r.thread[-1])}
        if path == "/api/unreply":
            records.withdraw(build.quilt, str(asked["id"]), int(asked["reply"]), by=PERSON)
            return HTTPStatus.OK, {}
        if path == "/api/redo":
            task = records.ask(build.quilt, build.document, build.out, str(asked["id"]), by=PERSON)
            return HTTPStatus.CREATED, {"id": task}
        if path == "/api/withdraw":
            confirmations.withdraw(build.quilt, str(asked["id"]), by=PERSON)
            return HTTPStatus.OK, {}
        if path in ACTS:
            records.act(build.quilt, str(asked["id"]), ACTS[path], by=PERSON)
            return HTTPStatus.OK, {}
        pdf, now = session.pdf(), records.compiled(build.out, build.document)
        if pdf is None or now is None or asked.get("v") != pdf[1]:
            return HTTPStatus.CONFLICT, {
                "error": "stale-pdf",
                "message": "a newer PDF replaced the one this was filed on",
            }
        if path == "/api/confirm":
            current = texsource.read(build.quilt / build.document, now.report, build.out / ".sources")
            i = next((k for k, r in enumerate(current) if r.report is not None and r.report.id == asked["result"]), -1)
            if i < 0:
                raise records.Refused("no-such-result", "the last good compile has no such result")
            if current[i].state == "changed":
                raise records.Refused("changed", "it has changed since the PDF you see; confirm it once that save compiles")  # fmt: skip
            made = confirmations.confirm(build.quilt, build.document, now, current, i, by=PERSON)
            return HTTPStatus.CREATED, {"id": made.id}
        i = next((k for k, r in enumerate(now.results) if r.report is not None and r.report.id == asked["result"]), -1)
        unit = f"{i}" if asked.get("proof") is None else f"{i}/{int(asked['proof'])}"
        if asked.get("paragraph") is not None:
            unit = f"p{int(asked['paragraph'])}"
        if path == "/api/comments":
            a, b = asked.get("span") or (0, 0)
            span = (int(a), int(b)) if asked.get("span") else None
            got: records.Comment | records.Suggestion = records.file_comment(
                build.quilt,
                build.document,
                now,
                unit,
                str(asked.get("body", "")),
                quote=str(asked.get("quote", "")),
                span=span,
                variant=str(asked.get("variant") or ""),
                by=PERSON,
            )
        else:
            got = records.file_suggestion(
                build.quilt,
                build.document,
                now,
                unit,
                str(asked["old"]),
                str(asked["new"]),
                offset=asked.get("at"),
                body=str(asked.get("body", "")),
                variant=str(asked.get("variant") or ""),
                by=PERSON,
            )
        return HTTPStatus.CREATED, {"id": got.id}
    except records.Refused as no:
        missing = no.code in ("no-such-record", "no-such-result")
        return HTTPStatus.NOT_FOUND if missing else HTTPStatus.CONFLICT, {"error": no.code, "message": str(no)}
    except (KeyError, TypeError, ValueError):
        return HTTPStatus.BAD_REQUEST, {
            "error": "bad-request",
            "message": "the request lacks a field or holds one of the wrong kind",
        }


def selection(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `SELECTION`: where a selection on PDF version `asked["v"]` came from (`pdfmap.pick`), given its page, a point in it (`x`, `y`, PDF points) and its text; the result's id in `/api/report`, with the index of its proof where the words are in one (`proof`), or the paragraph of prose (`paragraph`), all None where the words are in none of them; what the words stand in as the filing box heads it (`head`); the span of its text and the source there (`quote`, '' for the unit whole), and whether a display was taken whole."""
    build = session.build
    try:
        page, x, y, text = int(asked["page"]), float(asked["x"]), float(asked["y"]), str(asked["text"])
    except (KeyError, TypeError, ValueError):
        return HTTPStatus.BAD_REQUEST, {
            "error": "bad-request",
            "message": "the request lacks a field or holds one of the wrong kind",
        }
    read, now = session.page(), records.compiled(build.out, build.document) if build is not None else None
    if read is None or now is None or asked.get("v") != read[0]:
        return HTTPStatus.CONFLICT, {
            "error": "stale-pdf",
            "message": "a newer PDF replaced the one this was selected on",
        }
    got = pdfmap.pick(now.results, now.report, page, x, y, text, read[2], now.prose.paragraphs, read[1])
    u = now.unit(got.statement) if got is not None else None
    if got is None or u is None:
        nothing = {"result": None, "proof": None, "paragraph": None, "head": ""}
        return HTTPStatus.OK, {**nothing, "span": None, "quote": "", "display": False}
    r = u.result
    return HTTPStatus.OK, {
        "result": r.report.id if r is not None and r.report is not None else None,
        "proof": u.proof,
        "paragraph": int(u.key[1:]) if u.key.startswith("p") else None,
        "head": resolving.named(u),
        "span": list(got.span) if got.span else None,
        "quote": u.text[got.span[0] : got.span[1]] if got.span else "",
        "display": got.display,
    }


def looking(session: Session, crop: bool = False) -> dict[str, Any]:
    """`/api/here`: where the person is reading, as the viewer last said (`Session.told`), read against the last good compile.

    `place` is None before a viewer has said; else it holds the view, the file of Docs' tab shown, whether the source shows and whether no tab is open (`empty`), how many seconds ago it was said (`age`), and, on the document's PDF, the page at the top of the view, each result and proof any of which is in view by its printed name with its file and lines (`seen`), and the selected words with what they stand in and their source (`selection`, as `selection` maps them); or, on a file's page or source, the selected words with the file, the lines they stand on and those lines (`passage`). Given `crop`, `crop` is a PNG in base64 of the selection's lines across the text block, or of the part of the top page in view, and None where there is neither.
    """
    build, told = session.build, session.told()
    out: dict[str, Any] = {"quilt": str(session.quilt), "document": build.document if build else None, "place": None}
    if told is None:
        return out
    place, age = told
    said: dict[str, Any] = {k: place[k] for k in ("view", "opened", "verbatim", "empty")} | {"age": round(age)}
    out["place"] = said
    if words := place.get("passage"):
        said["passage"] = passage(session, words)
    now = records.compiled(build.out, build.document) if build is not None else None
    top, bottom, sel = place["top"], place["bottom"] or place["top"], place["selection"]
    if place["view"] != "docs" or place["opened"] or place["verbatim"] or now is None or build is None or top is None:
        return out
    said["page"] = top["page"]
    view = ((top["page"], -top["y"]), (bottom["page"], -bottom["y"]))
    folder, seen = Path(build.document).parent.as_posix().removeprefix("."), []
    for i, r in enumerate(now.results):
        for key in (f"{i}", *(f"{i}/{k}" for k in range(len(r.proofs)))):
            u = now.unit(key)
            if u is None:
                continue
            at = r.report if u.proof is None else pdfmap.extent(now.report, u.file, u.begin, u.end)
            if at is None or at.start is None:
                continue
            end = at.stop or at.start
            if (at.start.page, -at.start.y) <= view[1] and (end.page, -end.y) >= view[0]:
                seen.append(
                    {"head": resolving.named(u), "file": resolving.shown(u.file, folder), "lines": [u.begin, u.end]}
                )
    said["seen"] = seen
    if sel is not None:
        status, got = selection(session, SELECTION, {"v": place["v"], **sel})
        said["selection"] = {"text": sel["text"], "head": got.get("head", ""), "quote": got.get("quote", "")}
        said["selection"] |= {"page": sel["page"]} if status == HTTPStatus.OK else {}
    pdf = session.pdf()
    if crop and pdf is not None:
        if sel is not None:
            block = now.report.block
            left, right = (block[1], block[1] + block[2]) if len(block) > 2 else (0.0, 1e4)
            page, box = sel["page"], (left - 12, sel["box"][1] - 24, right + 12, sel["box"][3] + 24)
        else:
            low = bottom["y"] if bottom["page"] == top["page"] else 0.0
            page, box = top["page"], (0.0, max(low, top["y"] - 560), 1e4, top["y"])
        png = here.crop(pdf[0], page, box)
        out["crop"] = base64.b64encode(png).decode() if png else None
    return out


def passage(session: Session, words: dict[str, Any]) -> dict[str, Any] | None:
    """Words selected on a file's page or source (`here.place`'s `passage`), with its lines as they stand, blank ones at either end left out; None where the file is not one `/api/source` serves.

    A last line of None, from the page's last block, is the file's; the lines are cut at `QUOTED` characters.
    """
    file = words["file"]
    opens = {f["path"]: f["opens"] for f in session.listing()}.get(file)
    if not (opens in ("markup", "source") or (opens == "document" and file.endswith(".tex"))):
        return None
    try:
        text = (session.quilt / file).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    first, last = words["lines"]
    first, last = max(1, first), min(len(text), last or len(text))
    while last > first and not text[last - 1].strip():
        last -= 1
    while first < last and not text[first - 1].strip():
        first += 1
    quote = "\n".join(text[first - 1 : last])[:QUOTED]
    return {"file": file, "text": words["text"], "lines": [first, last], "quote": quote}


def outlines(path: Path | None) -> dict[str, Any]:
    """What the viewer draws from TeX's report at `path`: the text block and each result TeX placed on the page, in PDF points from the page's lower left.

    `block` is the text block (`paper` the PDF page's height, `top` the block's distance from its top edge); a result's `start` is its head's baseline and `stop` where it ends; `provided`, each command the paper uses that loom's hooks defined because the paper left it undefined. A missing or unreadable report gives no results.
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
        "printed": printed(path, report) if path is not None else {},
        "provided": [c for c in report.provided if any(r.kind == c for r in report.references)],
    }


def printed(path: Path, report: texreport.Report) -> dict[str, dict[str, str]]:
    """What the PDF prints for a reference and a citation, so a statement shown from source reads as it prints: each label's number (`refs`, the `.aux` beside the report at `path`), each result's label by the head it prints (`heads`, for cleveref), and each citation key's label (`cites`, from the `.aux`'s `\\bibcite` or biblatex's `.bbl`, its alphabetic label or number)."""
    read = {
        s: path.with_suffix(s).read_text("utf-8", "replace") if path.with_suffix(s).is_file() else ""
        for s in (".aux", ".bbl")
    }
    refs = {m[1]: m[2] for m in re.finditer(r"\\newlabel\{([^{}@]+)\}\{\{([^{}]*)\}", read[".aux"])}
    cites = {m[1]: m[2] or m[3] for m in re.finditer(r"\\bibcite\{([^{}]+)\}\{(?:\{([^{}]*)\}|([^{}]*))", read[".aux"])}
    for m in re.finditer(r"\\entry\{([^{}]+)\}(.*?)\\endentry", read[".bbl"], re.S):
        alpha, number = (re.search(rf"\\field\{{{f}\}}\{{([^{{}}]*)\}}", m[2]) for f in ("labelalpha", "labelnumber"))
        extra = re.search(r"\\field\{extraalpha\}\{(\d+)\}", m[2])
        if alpha or number:
            cites[m[1]] = alpha[1] + (chr(96 + int(extra[1])) if extra else "") if alpha else number[1]  # type: ignore[index]
    heads = {key: r.printed for r in report.results for key in r.labels if r.printed}
    return {"refs": refs, "heads": heads, "cites": cites}


def say(outcome: Outcome) -> None:
    """Print a compile's outcome for the person running the server: its time, or TeX's error where it failed."""
    if outcome.ok:
        print(
            f"compiled in {outcome.seconds:.1f} s" + ("" if outcome.new_pdf else ", nothing changed"), file=sys.stderr
        )
        return
    where = f" ({outcome.file}, line {outcome.line})" if outcome.file and outcome.line else ""
    print(f"did not compile{where}:\n  " + outcome.message.replace("\n", "\n  "), file=sys.stderr)
