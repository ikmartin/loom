"""The server for one quilt: it compiles each document a viewer has open on each save of a file it reads, one at a time, and serves the viewer, each document's last good PDF and how its compile stands.

The viewer reads these. `/api/state` says which quilt this is (`here.key`), which run of the server answers (`run`), so that a page knows loom was started again, for each document a viewer has open whether its compile is running, how the last one ended (TeX's own message where it failed), the version of its PDF and that of its review copy (`review`, raised when a file it reads or the suggestions change), and why it is `gone` where it is a document no longer; and the version of the quilt's list of files, that of its markup (`pages`, raised when a `.md`, `.org`, `.tex` or `.sty` file changes), that of its records (`records`, raised when a log of `LOGS` changes, whoever wrote it), that of the library (`library`, raised when a log of `LIBRARY` does), how often each text file and image it served was saved since (`texts`), and that of the person's own settings (`settings`, raised when their file changes, whoever wrote it); given `?since=N` it answers once the state is newer than version N, or after `WAIT` seconds, so the viewer hears of a change as it happens, and with `viewer`, `open` and `shown` it says which documents that viewer has in tabs and on screen (`Session.attend`). A route about one document takes it as `document`, in the query or the body, and refuses a request naming none or what is no document of the quilt (`Session.named`); the routes of comments, suggestions and a new note take a Markdown or Org file for one too (`Session.filed`). `/api/pdf` is the last good PDF and `/api/report` its results as TeX placed them (`outlines`); given `?v=N` either answers 409 once version N is no longer the last, so a PDF and a report fetched apart are always of one compile. `/api/place?page=P&y=Y` is the `.tex` file and line SyncTeX gives for that height of the last good PDF, and `/api/place?file=F&line=L` the page and height it sets that line at. `/api/files` lists the quilt's files and how each opens, and under `folders` those holding none of them (`loom.files`, and under `open_on` the file `quilt.toml` has the quilt open on, with why no tab shows it where none does), `/api/file?path=P` is a PDF or an image it lists, served sandboxed, and a POST to `/api/open` with `{"path": P}` opens a file it lists outside loom, a text file in the person's editor (`[files] editor`, `loom.editor`, set like the new-note command only through loom's dialog outside the browser) and any other in its own application, answering 204, or 4xx with `{"error": code}`. `/api/page?path=P` is a Markdown or Org file it lists, rendered (`loom.markup.Page`), with a POST to `/api/box` to check or uncheck a checkbox of it (`boxed`), `/api/source?path=P` such a file, or a `.tex` one, as it stands, its digest in its `X-Loom-Digest` header, or any other text file, the beginning alone of a long one, whose whole size in bytes `X-Loom-Whole` then gives (`files.beginning`), or 415 for one that is not text, `/api/unshown?in=F`, with an `in` for each folder, those directly in it that are not text, and `/api/macros` the quilt's macros for MathJax, with `?document=D` that document's own with them (`Session.macros`). `/api/records` gives the document's comments and suggestions, where each stands on the last good PDF and where its words print there, and, for each result whose `\\lean` names its Lean, that Lean beside its statement with Lean's verdict and how the person's confirmation of it stands (`shown`); a POST to `/api/selection` says where a selection on that PDF came from in the source (`selection`), to `/api/comments` or `/api/suggestions` files one on a result, a proof or a paragraph of the PDF it names, to `/api/keep` or `/api/undo` keeps a suggestion or takes it back out, to `/api/confirm` records the person's confirmation that a result's Lean states what it states, to `/api/redo` asks an agent to redo a stale suggestion, to `/api/run` files what an HTML file it lists asked for as a task for one, to `/api/reply` replies in a record's thread and to `/api/unreply` takes a reply back, and to one of `ACTS` resolves, deletes or reopens a comment, discards or reopens a suggestion, withdraws a confirmation, or drops a task (`record`). `/api/waiting` is everything that waits for the person on every document, in one list, with the version of each document's PDF it was read against and what that PDF prints for a reference and a citation, and how many records stand on each document no compile here has placed (`loom.waiting`), compiling nothing. `/api/settings` is the person's own settings, where they are kept and what of that file loom passed over, and a POST to it with `{table: {key: value}}` writes those (`loom.person`), answering the same, or 409 with why. The file tree lists LaTeX's files and the agents' config files as those settings say. `/api/widget?path=P` is an HTML file it lists, running alone in a page that frames it, `state` the `?…#…` it is given; `widgets` in `/api/state` says where the second listener serves such files, whether they may reach the internet, and what was saved under each one open and which sites it was kept from (`loom.widgets`). `/api/quilt` is the quilt's own settings, in `quilt.toml`, its variants a list (`shared`), and a POST to it writes those (`loom.quiltfile`), the ticked clients' permission files with them, and the orientation, modes and Codex's lines in `AGENTS.md` where loom placed them, for each client ticked and taken back for one unticked (`loom.modes.orient`), with every line loom wrote in a role's file for another choice taken back (`loom.roles`); a POST to `/api/role` switches a role; a POST to `/api/deny` with `{"path": P, "folder": F}` lets agents write the listed P or keeps them out of it, as a click on its mark in the file tree does, and `/api/files` says which files and folders agents may not write (`denied`). `/api/tabs` is what the viewer last kept of its tabs for this quilt, None before it has, with `lands` where the quilt has a file to open on, so that a page opened afresh waits for `/api/files` rather than show the tab last in front, and a POST to it keeps them (`kept`). A POST to `/api/modes` places loom's modes in the quilt as skills, sparing those the person edited, and answers what was done with each (`loom.modes.place`). A POST to `/api/review` compiles a document's review copy, with `edits`, the person's text by suggestion where they are editing one, and answers with its PDF, what became of each pending suggestion and where each applied one prints in its `X-Loom-Review` header (`loom.review`). A POST to `/api/here` says where the person is reading (`here.place`), held in memory alone, and `/api/here` reads it against the last good compile (`looking`) for a command or the viewer's own page, never for another site's. `/api/notes` is the person's notes, the quilt's Markdown and Org files, each with what it links to (`loom.notes`), and a rendered page's links to results resolve by the labels of the quilt's documents, the one a viewer has open settling a label several hold (`page`), as `/api/holders?label=L`, each document holding L with what it prints there, lets an HTML file's links do; a POST to `/api/note` makes a new note on a result or a paragraph, running the person's command or writing it in the notes folder, and to `/api/label` files the person's suggestion giving a result a label (`noted`), the label loom proposes read from it first (`proposal`); the new-note command, sent to `/api/settings`, is set only once the person chooses Set in loom's dialog outside the browser (`saved`). `/api/library` and the paths under it are the library's, for the Library view (`loom.library.api`), a POST to its `DROP` or `READ_PDF` taking a PDF's bytes as its body, read only within its `LARGEST`, and each good compile makes the library's references and stubs (`loom.library.gather`). Everything else is the built viewer, with its `index.html` for any path it does not hold, every file of it served with the viewer's content policy (`_policy`), under which script runs only from the viewer's own files: no inline script, event handler or `javascript:` URL, whatever a rendered page holds. A build that holds no policy, or no `index.html`, is answered at every path with a page, without script, that says to build the viewer.
"""

from __future__ import annotations

import base64
import contextlib
import functools
import html
import itertools
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from socketserver import ThreadingUnixStreamServer
from typing import Any, TypeVar
from urllib.parse import parse_qs, unquote, urlsplit

from loom import (
    allow,
    blocks,
    checkpoints,
    coauthors,
    confirmations,
    documents,
    door,
    editor,
    fence,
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
    roles,
    texreport,
    texsource,
    waiting,
    widgets,
)
from loom import resolve as resolving
from loom.library import api as library
from loom.library import confirm as library_confirm
from loom.library import find, gather, store
from loom.tex import TEXS, Build, Outcome

#: The port `loom serve` listens on unless told otherwise; apart from v0.1's.
DEFAULT_PORT = 8930
#: Seconds a request for a newer state waits before it is answered with the same one.
WAIT = 25.0
#: Seconds after a viewer was last heard from that its documents still count as open, longer than `WAIT`, so a page reloaded or slow to ask again closes nothing.
LAPSE = 40.0
#: Seconds after a viewer's page went that its documents still count as open to a compile, so a reload closes none.
GRACE = 3.0
#: Seconds between two looks at the open documents' folders for a save.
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
    "/api/run",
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
    store.PROPOSALS,
)
#: Those among them that the library's answers are read from: its own, its confirmations, the Lean checks these rest on, the tasks, and the works agents propose.
LIBRARY = {store.LOG, library_confirm.LOG, lean.LOG, records.TASKS, store.PROPOSALS}
#: The POST that maps a selection on the PDF to its source, writing nothing.
SELECTION = "/api/selection"
#: The most characters of a file's lines `loom here` gives for words selected on its page or source.
QUOTED = 8000
#: What the viewer kept of its tabs, read and written, and the most bytes of it.
TABS, TABS_SIZE = "/api/tabs", 1 << 18
#: How many compiles in a row one document's new numbers may set off, each for those of the one before, until a save: two documents that print each other's settle in one or two, and a pair that never would stops.
ROUNDS = 3
#: The looks in a row at which an open document is missing, or begins no document, before loom says so: an editor may replace a file by taking it away first.
MISSED = 3
#: The POST that compiles the review copy and answers with its PDF (`loom.review`).
REVIEW = "/api/review"
#: Who files and keeps through the viewer; their name goes beside it (`records.signed`).
PERSON = records.PERSON
#: The person's own settings, read and written.
SETTINGS = "/api/settings"
#: The quilt's settings in `quilt.toml`, read and written, the toggle of where agents may not write from the file tree, and a role's start with the orientation.
QUILT, DENY, ROLE = "/api/quilt", "/api/deny", "/api/role"
#: The person's notes, read; a new note made; a label suggested for a result a note cannot link to yet.
NOTES, NOTE, LABEL = "/api/notes", "/api/note", "/api/label"
#: Which documents hold a label, for a link to it from a page that has no rendering of loom's, as an HTML file is.
HOLDERS = "/api/holders"
#: A listed HTML file running alone, for a browser tab of its own (`widgets.shell`).
WIDGET = "/api/widget"
#: The files in the folders named that are of no kind loom shows, which the file tree asks of the folders it has open, so that the list of files waits on reading none.
UNSHOWN = "/api/unshown"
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
#: How a file opens (`files.opens`) whose source is served.
READ = ("markup", "source", "document", "part")
#: The files whose saves the viewer hears of as a new version of the quilt's pages; any other it hears of once it was served (`Session.follow`).
PAGES = (*markup.MARKUP, ".tex", ".sty")
#: The built viewer in a checkout of loom, where v0.2 runs from.
VIEWER = Path(__file__).resolve().parents[3] / "viewer" / "build"


class Unnamed(Exception):
    """A request about one document that names none, or names what is no document of the quilt, and the status and code it is answered with."""

    def __init__(self, status: HTTPStatus, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code = status, code


T = TypeVar("T")


def _moved(was: dict[str, tuple[int, int]], now: dict[str, tuple[int, int]]) -> tuple[set[str], set[str]]:
    """The files changed, added or gone between two looks at a folder (`Build.files`), and those of them added."""
    return {f for f in {*was, *now} if was.get(f) != now.get(f)}, now.keys() - was.keys()


def _stamp(path: Path) -> tuple[int, int] | None:
    """The time and size of the file at `path`, None where there is none."""
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class Doc:
    """One document as its session holds it: its build, its last good PDF and how its compile stands.

    The PDF and what is read from it are held in memory while the document is open; of a closed one only the PDF's version, which a PDF another run of loom made since replaces.
    """

    def __init__(self, build: Build, number: Callable[[], int]) -> None:
        self.build = build
        self.last: Outcome | None = None
        self.compiling = self.halted = self.open = False
        self.known: int | None = 0  # the PDF's version after this server's last compile, None for no PDF; 0 before one
        self.wanted = 0  # its place in the queue, 0 for none
        self.engine = ""
        # the numbers of other documents as its last compile began (`Build.numbers`), and how many compiles, each for the numbers of the one before, led to it (`Session._reread`)
        self.given: dict[str, str] = {}
        self.rounds = 0
        self.reviewed = 1
        self.seen: dict[str, tuple[int, int]] = {}
        # its folder's files as its last compile began, until the next look compares them
        self.began: dict[str, tuple[int, int]] | None = None
        self.reviewing = threading.Lock()
        self._number = number
        self._lock, self._reading = threading.RLock(), threading.Lock()
        self._version = 0
        self._stamp: tuple[int, int] | None = None
        self._pdf: bytes | None = None
        self._report: dict[str, Any] | None = None
        self._read: tuple[int, list[list[pdfmap.Word]], pdfmap.Macros] | None = None

    def version(self) -> int | None:
        """The version of the last good PDF, None before one is made: a new one once another PDF, this server's or another run's, stands in its place, and what was held of the last is let go."""
        with self._lock:
            if (stamp := self._at()) is not None and stamp != self._stamp:
                self._stamp, self._version = stamp, self._number()
                self._pdf = self._report = self._read = None
            return self._version or None  # between two compiles' folders, the last's

    def _at(self) -> tuple[int, int] | None:
        """The time and size of the last good PDF; None where none stands, as while a compile's folder replaces the last."""
        try:
            st = self.build.pdf.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def steady(self, read: Callable[[], T]) -> tuple[T, int] | None:
        """What `read` reads of the last good compile's folder, with the version of the PDF it is all of, read again where a compile replaced the folder meanwhile; None before a PDF is made."""
        for _ in range(100):
            if (v := self.version()) is None:
                return None
            before = self._at()
            with contextlib.suppress(OSError):
                got = read()
                if before is not None and self._at() == before == self._stamp:
                    return got, v
            time.sleep(0.01)
        return None

    def pdf(self) -> tuple[bytes, int] | None:
        """The last good PDF and its version, or None before one is made."""
        with self._lock:
            if (v := self.version()) is not None and self._pdf is not None:
                return self._pdf, v
        got = self.steady(self.build.pdf.read_bytes)
        with self._lock:
            if got is not None and self.open and got[1] == self._version:
                self._pdf = got[0]
        return got

    def report(self) -> tuple[dict[str, Any], int] | None:
        """The results of the last good PDF as the viewer draws them (`outlines`) and the PDF's version, or None before one is made."""
        with self._lock:
            if (v := self.version()) is not None and self._report is not None:
                return self._report, v
        got = self.steady(lambda: outlines(self.build.report))
        with self._lock:
            if got is not None and self.open and got[1] == self._version:
                self._report = got[0]
        return got

    def compiled(self) -> tuple[records.Compiled | None, int | None]:
        """The last good compile as the records read it, and the version of its PDF."""
        got = self.steady(lambda: records.compiled(self.build.out, self.build.document))
        return got or (None, None)

    def page(self, macros: Callable[[], pdfmap.Macros]) -> tuple[int, list[list[pdfmap.Word]], pdfmap.Macros] | None:
        """The last good PDF's version, its words on each page (`pdfmap.pages`) and the quilt's `macros`, read once for each PDF; None before one is made."""
        with self._reading:
            if (got := self.pdf()) is None:
                return None
            if self._read is None or self._read[0] != got[1]:
                self._read = (got[1], pdfmap.pages(got[0]), macros())
            return self._read

    def release(self) -> None:
        """Let go of what a closed document need not hold."""
        with self._lock:
            if not self.open:
                self._pdf = self._report = self._read = None

    def state(self) -> dict[str, Any]:
        """How the document stands, as `/api/state` says it."""
        last = self.last
        return {
            "compiling": self.compiling or self.wanted > 0,
            "pdf": self.version(),
            "review": self.reviewed,
            "gone": None,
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


class Note:
    """A Markdown or Org file as its records are filed on it, what `Doc` is to a document: `build` names it and where its text as it stands is kept (`records.seen`), and that text's version stands for a PDF's."""

    @dataclass(frozen=True)
    class Text:
        quilt: Path
        document: str
        out: Path

    def __init__(self, quilt: Path, document: str) -> None:
        self.build = self.Text(quilt, document, records.seen(quilt, document))

    def compiled(self) -> tuple[records.Compiled | None, str | None]:
        """The file as the records read it, and its version."""
        now = records.compiled(self.build.out, self.build.document)
        return now, now.version if now else None

    def digest(self) -> str:
        """The digest of the text read, by which the viewer knows the page it drew is of that text (`markup.Page`)."""
        return door.digest((self.build.out / ".sources" / Path(self.build.document).name).read_bytes())


@dataclass(frozen=True)
class Viewer:
    """What one viewer has open: its documents in tabs, the one on screen in the pane in use (`shown`), the file in a second pane, a document or another (`beside`), when it said so by its own clock, when it was last heard from by this one's, whether its page has gone (`left`), and where the person was last reading in it (`here.place`) and when it said that."""

    open: tuple[str, ...] = ()
    shown: tuple[str, ...] = ()
    beside: tuple[str, ...] = ()
    said: int = 0
    heard: float = 0.0
    left: bool = False
    place: dict[str, Any] | None = None
    placed: float = 0.0


class Session:
    """The quilt's documents, the compiles of those a viewer has open, and what the viewers are told.

    A document is compiled when a viewer opens it (`attend`) and after a save of a file it reads, seen by a look at its folder every `poll` seconds, and where the numbers it prints of another document changed (`_reread`); one nobody has open is not looked at, but for one whose numbers an open one prints, compiled where it never was. One compile runs at a time, that of a document on screen first, for which another's is stopped and asked again; one asked for while it runs runs once after it, however often it was asked; a save during it of a file it was the first to read asks for one more once it ends; one a command is making is waited for (`tex.LOCK`), and one a command made of an open document is taken as this server's own. After a compile in which loom's hooks supplied `\\lean` or `\\uses` to a paper that uses them undefined, loom offers it their definitions (`formal.offer`). Each change a viewer is told of raises `version`: a document's, a file or folder added to the quilt, removed or renamed, seen every `look` seconds, a markup file saved, a record written, a setting changed, which the session follows (`settle`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    poll : float, default POLL
        Seconds between two looks at the open documents' folders.
    look : float, default LOOK
        Seconds between two looks at the quilt's files.
    told : callable, optional
        Called with a document and each of its compiles' outcomes as it ends, from the thread that ran it.
    make : callable, optional
        Makes a document's build; default one in loom's cache that carries the records (`records.carry`).
    """

    def __init__(
        self,
        quilt: Path,
        *,
        poll: float = POLL,
        look: float = LOOK,
        told: Callable[[str, Outcome], None] = lambda d, o: None,
        make: Callable[[str], Build] | None = None,
    ) -> None:
        self.quilt = quilt.resolve()
        #: This run of the server, told from every other.
        self.run = secrets.token_hex(4)
        #: Why Claude Code's permission file lags `quilt.toml`, as `quiltfile.claude` last said it; '' where it does not.
        self.lags = ""
        self.poll = poll
        self.look = look
        self._make = make or (lambda d: Build(self.quilt, d, carry=records.carry(self.quilt, d)))
        self._files_version = 1
        self._pages_version = 1
        self._records_version = 1
        self._library_version = 1
        self._settings_version = 1
        self._served: dict[str, tuple[int, int] | None] = {}  # the files whose saves are followed (`follow`)
        self._texts: dict[str, int] = {}  # how often each was saved since
        self._told = told
        self._cond = threading.Condition()
        self._version = 0
        self._pdfs, self._asks = (
            itertools.count(1),
            itertools.count(1),
        )  # one count for every document's PDFs, so no two share a version
        self._docs: dict[str, Doc] = {}
        self._viewers: dict[str, Viewer] = {}
        self._missed: dict[str, int] = {}
        self._running: Doc | None = None
        self._following = threading.Lock()
        self._owed: list[Doc] = []  # compiled since what follows a compile was last done (`_follows`)
        self._stopped = False
        self.widgets = widgets.Loads(self.quilt, self._changed)
        self._threads: list[threading.Thread] = []

    def tell(self, viewer: str, place: dict[str, Any]) -> None:
        """Hold where the person is reading in a viewer, as it posts it (`here.place`): in memory alone, forgotten when the server stops, though it counts only while the viewer is heard from."""
        with self._cond:
            now = time.monotonic()
            self._viewers[viewer] = replace(self._viewers.get(viewer, Viewer()), place=place, placed=now, heard=now, left=False)  # fmt: skip

    def leave(self, viewer: str) -> None:
        """Say a viewer's page has gone: nothing in it is the person's any more, and its documents close in `GRACE` seconds, unless a page reloaded opens them again."""
        with self._cond:
            if (held := self._viewers.get(viewer)) is not None:
                self._viewers[viewer] = replace(held, left=True, heard=time.monotonic() - LAPSE + GRACE)

    def reading(self) -> tuple[Viewer | None, list[str]]:
        """The viewer the person last moved in of those whose pages are there, None before one has said where; and the documents open in any of them, in the order opened."""
        with self._cond:
            now = time.monotonic()
            there = [
                v
                for key, v in self._viewers.items()
                if not v.left
                and now - v.heard < LAPSE
                and (not coauthors.current.get() or key.partition(":")[0] == coauthors.scope())
            ]
            last = max((v for v in there if v.place is not None), key=lambda v: v.placed, default=None)
            return last, list(dict.fromkeys(d for v in there for d in v.open))

    def start(self) -> None:
        """Where loom has placed the orientation, bring every file it placed and nobody edited up to date with this loom and `quilt.toml` (an edited one gets its `.new`), placing a just-ticked client's and taking back an unticked one's; bring the clients' permission files into line, then watch the quilt and compile what a viewer opens."""
        if modes.placed(self.quilt):  # a quilt loom placed nothing in gets nothing, its lock among it
            with door.lock(self.quilt):
                modes.orient(self.quilt)
        self.lags = quiltfile.held(self.quilt)
        for work in (self._watch, self._work):
            t = threading.Thread(target=work, name=f"loom-{work.__name__.strip('_')}", daemon=True)
            self._threads.append(t)
            t.start()

    def stop(self) -> None:
        """Take no more saves, end the compile under way and wait for the threads."""
        with self._cond:
            self._stopped, running = True, self._running
            self._cond.notify_all()
        if running is not None:
            running.build.stop()
        for t in self._threads:
            t.join(timeout=10)

    def doc(self, document: str) -> Doc | None:
        """A document of the quilt, open or not; None for what is no document of it (`documents.holds`)."""
        if not documents.holds(self.quilt, document):
            return None
        with self._cond:
            if document not in self._docs:
                self._docs[document] = Doc(self._make(document), lambda: next(self._pdfs))
            return self._docs[document]

    def named(self, document: Any) -> Doc:
        """The document a request names; `Unnamed` where it names none, or what is no document of the quilt."""
        if not isinstance(document, str) or not document:
            raise Unnamed(HTTPStatus.BAD_REQUEST, "no-document", "the request names no document")
        if (doc := self.doc(document)) is None:
            raise Unnamed(HTTPStatus.NOT_FOUND, "not-a-document", f"{document} is no document of this quilt")
        return doc

    def filed(self, document: Any) -> Doc | Note:
        """What a record is filed on: the document a request names, or the Markdown or Org file; `Unnamed` where it is neither."""
        if isinstance(document, str) and blocks.holds(document):
            if {f["path"]: f["opens"] for f in self.listing()}.get(document) == "markup":
                with contextlib.suppress(OSError):
                    return Note(self.quilt, document)
            raise Unnamed(HTTPStatus.NOT_FOUND, "no-such-file", f"{document} is no file of this quilt")
        return self.named(document)

    def attend(
        self, viewer: str, opened: Sequence[str], shown: Sequence[str], said: int, beside: Sequence[str] = ()
    ) -> None:
        """Hold what a viewer has open: compile each document it opened, and let go of each no viewer has open now.

        Parameters
        ----------
        viewer : str
            The viewer, by a name it made for itself.
        opened : sequence of str
            The documents in its tabs.
        shown : sequence of str
            The one of them on screen, in the pane in use where two stand side by side.
        said : int
            When it said so, by its own clock: one older than what is held only says the viewer is there.
        beside : sequence of str, default ()
            The file on screen in the other pane, a document or another.
        """
        with self._cond:
            held = self._viewers.get(viewer)
            if held is not None and held.said > said:
                self._viewers[viewer] = replace(held, heard=time.monotonic())
                return
            self._viewers[viewer] = replace(held or Viewer(), open=tuple(opened), shown=tuple(shown), beside=tuple(beside), said=said, heard=time.monotonic(), left=False)  # fmt: skip
        self._follow()

    def heard(self, viewer: str) -> None:
        """Say a viewer is still there."""
        with self._cond:
            if (held := self._viewers.get(viewer)) is not None and not held.left:
                self._viewers[viewer] = replace(held, heard=time.monotonic())

    def opened(self) -> list[str]:
        """What the viewers have open as documents, in the order they opened them, whether or not each is one still."""
        with self._cond:
            now = time.monotonic()
            return list(dict.fromkeys(d for v in self._viewers.values() if now - v.heard < LAPSE for d in v.open))

    def _follow(self) -> None:
        """Open and close documents as the viewers now have them, one caller at a time, so that a document opened is asked for once."""
        with self._following:
            names = self.opened()
            for name in names:
                doc = self.doc(name)
                if doc is not None and not doc.open:
                    doc.open, doc.seen = True, doc.build.files()
                    self.want(name)
            for name, doc in list(self._docs.items()):
                if doc.open and name not in names:
                    doc.open, doc.wanted = False, 0
                    doc.release()
                    self._halt(doc)
                    self._changed()
            with self._cond:
                if set(self._missed) != set(names):
                    self._missed = {n: self._missed.get(n, 0 if self.doc(n) else MISSED) for n in names}
                    self._changed()
            self._prefer()

    def _changed(self) -> None:
        with self._cond:
            self._version += 1
            self._cond.notify_all()

    def _halt(self, doc: Doc) -> None:
        """Stop a document's compile where it is the one running; how it ended then says nothing of the document."""
        with self._cond:
            if self._running is not doc:
                return
            doc.halted = True
        doc.build.stop()

    def _prefer(self) -> None:
        """Stop the running compile of a document not on screen where one on screen waits; it is asked for again."""
        with self._cond:
            running, waits = self._running, self._next()
            shown = {d for v in self._viewers.values() for d in v.shown + v.beside}
        if running is not None and waits is not None and waits.build.document in shown:
            if running.build.document not in shown:
                self._halt(running)

    def _next(self) -> Doc | None:
        """The document to compile next: one on screen before any other, then the one asked for first."""
        shown = {d for v in self._viewers.values() for d in v.shown + v.beside}
        waits = [d for name, d in self._docs.items() if d.wanted and self._missed.get(name, 0) < MISSED]
        return min(waits, key=lambda d: (d.build.document not in shown, d.wanted), default=None)

    def settle(self) -> None:
        """Follow `quilt.toml` as it now stands: compile each open document whose engine it changes, and keep the clients' permission files to match where the quilt has them."""
        self.lags = quiltfile.held(self.quilt)
        for name, doc in list(self._docs.items()):
            if doc.open and doc.engine != quiltfile.engine(self.quilt, name):
                self.want(name)

    def want(self, document: str, rounds: int = 0) -> None:
        """Ask for a document's compile: now, or after those before it; `rounds` as `Doc` holds it, 0 but where another's numbers ask."""
        with self._cond:
            doc = self._docs[document]
            doc.wanted, doc.rounds = doc.wanted or next(self._asks), rounds
            self._changed()
        self._prefer()

    def state(self, since: int | None = None, wait: float = WAIT) -> dict[str, Any]:
        """How the quilt and its open documents stand, as `/api/state` says it; given `since`, once the version is newer than it, or after `wait` seconds."""
        with self._cond:
            if since is not None:
                self._cond.wait_for(lambda: self._version > since or self._stopped, wait)
            docs = {}
            for name in self.opened():
                doc = self._docs.get(name)
                docs[name] = doc.state() if doc else {"compiling": False, "pdf": None, "review": 0, "last": None}
                docs[name]["gone"] = None
                if self._missed.get(name, 0) >= MISSED:
                    why = "not-document" if (self.quilt / name).is_file() else "missing"
                    docs[name] |= {"gone": why, "compiling": False}
            return {
                "version": self._version,
                "quilt": here.key(self.quilt),
                "run": self.run,
                "docs": docs,
                "files": self._files_version,
                "pages": self._pages_version,
                "records": self._records_version,
                "library": self._library_version,
                "settings": self._settings_version,
                "texts": dict(self._texts),
                "widgets": {"internet": widgets.internet(), "loads": self.widgets.state()},
            }

    def page(self, doc: Doc) -> tuple[int, list[list[pdfmap.Word]], pdfmap.Macros] | None:
        """A document's `Doc.page`, read with its macros (`macros`)."""
        return doc.page(lambda: self.macros(doc))

    def macros(self, doc: Doc | None = None) -> dict[str, str | list[str | int]]:
        """The quilt's macros, and a document's own with them where one is given (`markup.macros`)."""
        listed = [f["path"] for f in self.listing()]
        return markup.macros(self.quilt, listed, *((doc.build.document, doc.build.inputs()) if doc else ()))

    def review(self, doc: Doc, edits: dict[str, str] | None = None) -> tuple[review.Review, int]:
        """A document's review copy compiled now (`review.build`), with the person's `edits` of suggestions' new texts, one at a time, and the version of the source and suggestions it stands for, `review` in its state; one they changed under while it compiled has no PDF."""
        with doc.reviewing:
            basis = doc.reviewed
            made = review.build(doc.build, edits=edits)
        if doc.reviewed != basis:
            made = review.Review(None, failed="the source or the suggestions changed while it compiled; ask again")
        return made, basis

    def listing(self, found: files.Found | None = None) -> list[files.Listed]:
        """The quilt's files as `/api/files` lists them (`files.listing`), LaTeX's own and the agents' config files as the person's settings say."""
        hide = person.read().settings["files"]
        names = (found or files.walk(self.quilt)).files
        docs = {d: documents.reads(self.quilt, d) for d in documents.listed(self.quilt, names)}
        return files.listing(names, docs, aux=not hide["hide_aux"], agents=not hide["hide_agent_config"])

    def follow(self, rel: str) -> None:
        """Have the viewer hear of each save of `rel` from now on, called before it is read to be served."""
        self._served.setdefault(rel, _stamp(self.quilt / rel))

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
        """Each log of `LOGS` by its time and size, None where there is none; a change to the suggestions' outdates the review copies, and to any the records."""
        return [_stamp(self.quilt / log) for log in LOGS]

    def _saves(self) -> None:
        """Look once at each open document: say so where it is one no longer, or is one again, and compile it where a file it reads was saved."""
        self._follow()
        looked: dict[
            PurePosixPath, dict[str, tuple[int, int]]
        ] = {}  # each folder once, however many documents it holds
        for name in self.opened():
            doc, missed = self.doc(name), self._missed.get(name, 0)
            if doc is None:
                self._missed[name] = missed + 1
                if missed + 1 == MISSED:
                    self._changed()
                continue
            self._missed[name] = 0
            if not (doc.compiling or doc.wanted) and doc.version() != doc.known:  # a command compiled it
                self.want(name)
            folder = PurePosixPath(name).parent
            now = looked[folder] = looked[folder] if folder in looked else doc.build.files()
            changed, added = _moved(doc.seen, now)
            with self._cond:
                began, doc.began, doc.seen = doc.began, None, now
            if began is not None:  # a save seen during the compile, again now that what it read is known
                again = _moved(began, now)
                changed, added = changed | again[0], added | again[1]
            if missed >= MISSED or (changed and self._concerns(doc, changed, added)):
                doc.reviewed += 1  # the review copy the viewer shows may no longer stand for the source
                self.want(name)
            if doc.given:
                self._reread(doc)

    def _reread(self, doc: Doc) -> None:
        """Compile an open document again where the numbers it prints of others are no longer those its last compile was given, once none of those others waits or compiles.

        One of them with no good compile here is compiled first, open or not, and again only once its files change. Two documents whose numbers keep changing each other's stop `ROUNDS` compiles after the save that set them off.
        """
        given = doc.given
        others = {rel: o for rel in given if (o := self.doc(rel)) is not None}
        for rel, o in others.items():
            untried = o.last is None or o.build.files() != o.began
            if not (o.open or o.wanted or o.compiling) and o.version() is None and untried:
                self.want(rel)
        if any(d.wanted or d.compiling for d in (doc, *others.values())):
            return
        if (now := doc.build.numbers()) != given:
            led = (o.rounds for rel, o in others.items() if now.get(rel) != given[rel] and o.version() == o.known)
            if (rounds := max(led, default=0) + 1) <= ROUNDS:
                doc.reviewed += 1
                self.want(doc.build.document, rounds)

    def _concerns(self, doc: Doc, changed: set[str], added: set[str]) -> bool:
        """Whether files saved in a document's folder may change what it prints: one its last good compile read, one its source names, or one TeX reads `added` there; before a good compile and after a failed one, whose reads are not known whole, any but another document."""
        name = doc.build.document
        base, reads = PurePosixPath(name).parent, documents.reads(self.quilt, name)
        seen = {(base / f).as_posix() for f in changed}
        inputs = doc.build.inputs() | reads
        if seen & inputs:
            return True
        unsure = not doc.build.inputs() or (doc.last is not None and not doc.last.ok)
        fresh = {(base / f).as_posix() for f in added if f.endswith(TEXS)}
        return any(not documents.holds(self.quilt, f) for f in (seen if unsure else fresh))

    def _watch(self) -> None:
        # what the state follows first: the look at the quilt asks git, and a change made meanwhile is still a change
        logged, mine = self._logged(), (person.stamp(), quiltfile.stamp(self.quilt))
        listed = files.walk(self.quilt)
        pages, looked = self._pages(listed.files), time.monotonic()
        while True:
            with self._cond:
                if self._cond.wait_for(lambda: self._stopped, self.poll):
                    return
            self._saves()
            self.widgets.look()
            told, said = self._logged(), (person.stamp(), quiltfile.stamp(self.quilt))
            if told != logged or said != mine:
                with self._cond:
                    for doc in self._docs.values():
                        doc.reviewed += told[1] != logged[1]
                    self._records_version += told != logged
                    self._library_version += any(
                        a != b for log, a, b in zip(LOGS, told, logged, strict=True) if log in LIBRARY
                    )
                    self._settings_version += said != mine
                    self._changed()
                logged, mine, moved = told, said, said[1] != mine[1]
                if moved:
                    self.settle()
            if time.monotonic() - looked >= self.look:
                looked, walked = time.monotonic(), files.walk(self.quilt, listed.ignored)
                if walked != listed:
                    walked = files.walk(self.quilt)
                saved, moved = self._pages(walked.files), walked[:2] != listed[:2]
                texts = {rel: _stamp(self.quilt / rel) for rel in list(self._served)}
                again = [rel for rel, now in texts.items() if self._served[rel] != now]
                self._served.update(texts)
                if moved:  # Codex's profile names the files a glob of the deny hits
                    self.lags = quiltfile.held(self.quilt)
                if moved or again or saved != pages:
                    with self._cond:
                        self._texts |= {rel: self._texts.get(rel, 0) + 1 for rel in again}
                        self._files_version += moved
                        self._pages_version += saved != pages
                        self._changed()
                listed, pages = walked, saved

    def _work(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._stopped or self._owed or self._next() is not None)
                if self._stopped:
                    return
                if (doc := self._next()) is not None:
                    doc.wanted, doc.compiling, doc.halted, self._running = 0, True, False, doc
                    doc.began = None
                    self._changed()
            if doc is None:
                self._owed = self._follows(self._owed)
                continue
            build = doc.build
            doc.engine, began = quiltfile.engine(self.quilt, build.document), build.files()
            doc.given = build.numbers()
            try:
                foreign = doc.known != 0 and doc.version() != doc.known
                outcome = build.compile(anew=False) if foreign else build.compile()
            except OSError as exc:
                outcome = Outcome(False, 0.0, f"loom could not compile: {exc}")
            with self._cond:
                self._running, doc.compiling, doc.known = None, False, doc.version()
                if spent := doc.halted and not outcome.ok:  # stopped for another, or closed
                    doc.wanted = doc.wanted or (next(self._asks) if doc.open else 0)
                else:
                    doc.last = outcome
                doc.began = None if doc.wanted or spent else began
                self._changed()
            if not spent:
                self._told(build.document, outcome)
            if outcome.ok and doc not in self._owed:
                self._owed.append(doc)

    def _follows(self, owed: Sequence[Doc]) -> list[Doc]:
        """What follows the compiles of `owed`, once their PDFs are the viewer's: a paper that uses `\\lean` or `\\uses` undefined is offered their definitions, and the library takes the documents' references and stubs. Each writes a log of `LOGS`, by which the viewer hears of it. Gives what it leaves owed, all the library's where a compile is wanted meanwhile."""
        for doc in owed:
            with contextlib.suppress(OSError, ValueError, records.Refused):
                formal.offer(self.quilt, doc.build.document, doc.build.out)
        with contextlib.suppress(OSError, ValueError, records.Refused):
            outs = documents.compiled(self.quilt)
            with self._cond:
                if self._next() is not None:
                    return list(owed)
            gather.gather(self.quilt, outs)
        return []


def _origin(value: str, *, public: bool = False) -> str:
    """One browser origin safe to put in a policy and a page. HTTP is for a local parent alone."""
    match = re.fullmatch(r"(https?)://([a-z0-9-]+(?:\.[a-z0-9-]+)*)(?::([1-9][0-9]{0,4}))?", value)
    if match:
        scheme, name, port = match.groups()
        if (scheme == "https" or (not public and name in ("localhost", "127.0.0.1"))) and int(port or 0) <= 65535:
            default = "443" if scheme == "https" else "80"
            return f"{scheme}://{name}" + (f":{port}" if port and port != default else "")
    raise ValueError("expected one HTTPS origin without a path" + ("" if public else " or a loopback HTTP origin"))


def listen(
    session: Session,
    viewer: Path,
    port: int,
    host: str = "127.0.0.1",
    launch: Callable[[list[str]], None] = files.launch,
    *,
    research_parent: str | None = None,
    public_origin: str | None = None,
    restart: threading.Event | None = None,
) -> ThreadingHTTPServer:
    """An HTTP server for `session` and the built viewer in `viewer`, bound to `host` and `port` (0 for any free one), not yet serving; `launch` starts the command that opens a file outside loom (`files.open_command`).

    It answers only requests addressed to itself by name, so a web page that rebinds a name of its own to this machine reads nothing, and none a browser marks as another page's (`Sec-Fetch-Site`), another site's or a widget's, but for a person following a link to the viewer; and it takes a POST only where the browser says it came from its own page (`Origin`, and `Sec-Fetch-Site: same-origin`, which a browser sets itself and no page's script can), so another site cannot open a file or write, and a command that does not forge both headers, as none of loom's does, files nothing as the person and neither keeps nor undoes.

    Where the caller supplies `restart`, the viewer may ask the caller to run again. Only a request naming this run, with no other POST in progress, sets the event and stops the listener. A stand-alone listener without a command to restart never offers it.

    Only the initial viewer request for /?research=1 in an iframe may come from another site, with the page's policy requiring `research_parent` for every ancestor. A private HTTPS proxy for `public_origin` must authenticate the person and preserve Host. Neither option grants an API origin to the parent.

    The quilt's HTML files run at a second listener (`loom.widgets`), which starts and closes with this server and is the one origin the viewer's policy lets it frame.
    """
    viewer = viewer.resolve()
    if research_parent is not None:
        research_parent = _origin(research_parent)
    team = coauthors.configured()
    secure_parent = _origin(team.parent, public=True) if team and team.parent else None
    if team:
        if public_origin:
            raise ValueError("Use either the private Tailscale socket or a public origin.")
        public_origin = team.origin
    if public_origin is not None:
        public_origin = _origin(public_origin, public=True)
        if research_parent == public_origin or secure_parent == public_origin:
            raise ValueError("the viewer and its parent need separate origins")
    origins: dict[str, str] = {}
    remote = urlsplit(public_origin).netloc if public_origin else None

    history = os.environ.get("LOOM_HISTORY_SOCKET")
    updates = os.environ.get("LOOM_UPDATE_SOCKET")
    revision = Path(os.environ["LOOM_RELEASE_FILE"]).read_text().strip() if updates else ""
    posting = threading.Lock()
    active = 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            """What the base class refuses by itself, framed by nobody as the rest is: a page of another loom's, open since this port was its widgets', could write into a bare one."""
            self._send(HTTPStatus(code), b"", "text/plain", {"Content-Security-Policy": _NOTHING})

        def do_GET(self) -> None:
            self._said(self._get)

        def do_POST(self) -> None:
            nonlocal active
            with posting:
                if restart is not None and restart.is_set():
                    return self._refuse(HTTPStatus.SERVICE_UNAVAILABLE, "restarting")
                active += 1
            try:
                with checkpoints.writing():
                    self._said(self._post)
            finally:
                with posting:
                    active -= 1

        def _said(self, answer: Callable[[], None]) -> None:
            """Answer, or say why not where a request about a document names none of the quilt's."""
            member = None
            if team is not None:
                if isinstance(self.server, ThreadingUnixStreamServer):
                    # Serve rewrites Host to localhost for Unix targets. This socket is bound to exactly one configured HTTPS origin.
                    logins = self.headers.get_all("Tailscale-User-Login", [])
                    member = team.members.get(logins[0]) if len(logins) == 1 else None
                    if member is None:
                        return self._refuse(HTTPStatus.FORBIDDEN, "unknown-author")
                    del self.headers["Host"]
                    self.headers["Host"] = str(remote)
                else:
                    if self.headers.get("Host") == remote or self.headers.get_all("Tailscale-User-Login"):
                        return self._refuse(HTTPStatus.FORBIDDEN, "wrong-listener")
                    member = team.owner
            token = coauthors.current.set(member)
            try:
                answer()
            except Unnamed as no:
                self._send(no.status, json.dumps({"error": no.code, "message": str(no)}).encode(), "application/json")

            finally:
                coauthors.current.reset(token)

        def _get(self) -> None:
            if self.headers.get("Host") not in origins:
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
            url = urlsplit(self.path)
            many = parse_qs(url.query)
            query = {k: v[0] for k, v in many.items()}
            # the person's own tab, or a command, which sends neither header; never another site's page
            origin, site = self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site", "none")
            host = str(self.headers["Host"])
            own = site in ("same-origin", "none") and origin in (None, origins[host])
            framed = self.headers.get("Sec-Fetch-Dest") == "iframe"
            allowed_parent = secure_parent if team and host == remote else research_parent
            parent = allowed_parent if framed and url.path == "/" and many.get("research") == ["1"] else None
            followed = self.headers.get("Sec-Fetch-Dest") == "document" and not url.path.startswith("/api/")
            if not own and not followed and not parent:
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain", {"Content-Security-Policy": _NOTHING})
            if url.path == "/api/state":
                who, since, at = query.get("viewer", "")[:64], query.get("since", ""), query.get("said", "")
                who = coauthors.viewer(who)
                if who and site == "same-origin":  # a browser's own word, so no other page has loom compile
                    session.attend(who, many.get("open", []), many.get("shown", []), int(at) if at.isdigit() else 0, many.get("beside", []))  # fmt: skip
                body = session.state(int(since) if since.isdigit() else None)
                member = coauthors.current.get()
                if member:
                    body["account"] = asdict(member)
                    body["quilt"] = coauthors.tab_key(body["quilt"])
                if history and (host != remote or (member and member.owner)):
                    body["history"] = True
                if updates and not coauthors.scope() and (host != remote or (member and member.owner)):
                    body["release"] = revision
                if restart is not None and not coauthors.scope():
                    body["restartable"] = True
                if host == remote:
                    body.pop("widgets", None)
                else:
                    body["widgets"]["at"] = beside.under(host).removesuffix("/")
                session.heard(who)
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path in ("/api/pdf", "/api/report"):
                doc = session.named(query.get("document"))
                got = doc.pdf() if url.path == "/api/pdf" else doc.report()
                if got is None:
                    return self._send(HTTPStatus.NOT_FOUND, b"no PDF yet", "text/plain")
                if query.get("v", str(got[1])) != str(got[1]):
                    return self._send(HTTPStatus.CONFLICT, b"a newer PDF replaced it", "text/plain")
                if isinstance(got[0], bytes):
                    return self._send(HTTPStatus.OK, got[0], "application/pdf", {"X-Loom-Pdf": str(got[1])})
                return self._send(HTTPStatus.OK, json.dumps(got[0]).encode(), "application/json")
            if url.path == "/api/records":
                on, v = session.filed(query.get("document")), query.get("v", "")
                if isinstance(on, Note):
                    return self._send(HTTPStatus.OK, json.dumps(shown(session, on)).encode(), "application/json")
                doc = on
                now = doc.version()
                if v and now is not None and v != str(now):
                    return self._send(HTTPStatus.CONFLICT, b"a newer PDF replaced it", "text/plain")
                body = shown(session, doc)
                if v and doc.version() != now:  # a compile replaced what they were read against
                    return self._send(HTTPStatus.CONFLICT, b"a newer PDF replaced it", "text/plain")
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == TABS:
                tabs = kept(session.quilt)
                if isinstance(tabs, dict) and quiltfile.read(session.quilt).settings["viewer"]["open_on"].strip():
                    tabs["lands"] = True
                return self._send(HTTPStatus.OK, json.dumps(tabs).encode(), "application/json")
            if url.path == SETTINGS:
                return self._send(HTTPStatus.OK, json.dumps(mine(person.read())).encode(), "application/json")
            if url.path == QUILT:
                return self._send(HTTPStatus.OK, json.dumps(shared(session)).encode(), "application/json")
            if url.path == NOTES:
                found = notes.index(session.quilt, [f["path"] for f in session.listing()])
                body = {"folder": notes.folder(session.quilt), "notes": [vars(n) for n in found]}
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == "/api/waiting":
                return self._send(HTTPStatus.OK, json.dumps(waits(session)).encode(), "application/json")
            if url.path == HOLDERS:
                docs = [f["path"] for f in session.listing() if f["opens"] == "document"]
                by = documents.held(session.quilt, docs).get(query.get("label", ""), {})
                return self._send(HTTPStatus.OK, json.dumps(list(by.items())).encode(), "application/json")
            if url.path == LABEL:
                status, said = proposal(session, query)
                return self._send(status, json.dumps(said).encode(), "application/json")
            if url.path == "/api/macros":
                whose = session.named(query["document"]) if "document" in query else None
                return self._send(HTTPStatus.OK, json.dumps(session.macros(whose)).encode(), "application/json")
            if url.path in ("/api/files", "/api/file", "/api/page", "/api/source", UNSHOWN):
                listed = {f["path"]: f["opens"] for f in session.listing()} if url.path != "/api/files" else {}
                if url.path == "/api/page" and listed.get(query.get("path", "")) == "markup":
                    rendered = page(session, query["path"], listed, many.get("open", []))
                    if rendered is not None:
                        return self._send(HTTPStatus.OK, json.dumps(rendered).encode(), "application/json")
                if url.path == UNSHOWN:
                    plain = files.unshown(session.quilt, listed, many.get("in", []))
                    return self._send(HTTPStatus.OK, json.dumps(plain).encode(), "application/json")
                return self._quilt(url.path, query.get("path", ""), listed)
            if url.path == "/api/place":
                place = placed(session.named(query.get("document")), query)
                if place is None:
                    return self._send(HTTPStatus.NOT_FOUND, b"SyncTeX does not say", "text/plain")
                return self._send(HTTPStatus.OK, json.dumps(place).encode(), "application/json")
            if url.path == "/api/here":
                body = looking(session, crop=query.get("crop") == "1")
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            if url.path == WIDGET and host != remote:
                rel, state = query.get("path", ""), query.get("state", "")
                if {f["path"]: f["opens"] for f in session.listing()}.get(rel) != "widget":
                    return self._send(HTTPStatus.NOT_FOUND, b"no such file in the quilt", "text/plain")
                src = beside.url(host, "tab", rel) + (state if state[:1] in ("?", "#") else "")
                alone, held = widgets.shell(PurePosixPath(rel).name, src, beside.under(host))
                return self._send(HTTPStatus.OK, alone, "text/html; charset=utf-8", held)
            if url.path == library.PREFIX or url.path.startswith(library.PREFIX + "/"):
                return self._send(*library.get(session, url.path, query))
            if url.path.startswith("/api/"):
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            policy = _policy(viewer, parent)
            if policy is None:
                return self._send(
                    HTTPStatus.OK, _UNBUILT.encode(), "text/html; charset=utf-8", {"Content-Security-Policy": _NOTHING}
                )
            file = (viewer / unquote(url.path).lstrip("/")).resolve()
            if not file.is_file() or not file.is_relative_to(viewer):
                file = viewer / "index.html"
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            frames = "'none'" if parent or host == remote else beside.under(host)
            served = file.read_bytes()
            if file == viewer / "index.html":
                served = dressed(served, frames)
                if parent:
                    served = served.replace(b"<html", f'<html data-loom-parent="{parent}"'.encode(), 1)
            self._send(HTTPStatus.OK, served, kind, {"Content-Security-Policy": f"{policy}; frame-src {frames}"})

        def _post(self) -> None:
            if (
                self.headers.get("Host") not in origins
                or self.headers.get("Origin") != origins[self.headers["Host"]]
                or self.headers.get("Sec-Fetch-Site") != "same-origin"
            ):
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain")
            path = urlsplit(self.path).path
            if (
                path
                not in (
                    "/api/open",
                    "/api/modes",
                    "/api/restart",
                    "/api/history",
                    "/api/updates",
                    "/api/here",
                    SELECTION,
                    REVIEW,
                    SETTINGS,
                    QUILT,
                    DENY,
                    ROLE,
                    NOTE,
                    LABEL,
                    BOX,
                    TABS,
                )
                and path not in RECORDS
                and not path.startswith(library.PREFIX + "/")
            ):
                return self._send(HTTPStatus.NOT_FOUND, b"", "text/plain")
            size = int(self.headers.get("Content-Length") or 0)
            if coauthors.scope() and path not in (*RECORDS, SELECTION, TABS, REVIEW, SETTINGS, "/api/here", BOX, LABEL):
                return self._refuse(HTTPStatus.FORBIDDEN, "owner-only")
            if path == "/api/updates":
                if not updates or (self.headers.get("Host") == remote and not team):
                    return self._refuse(HTTPStatus.NOT_FOUND, "no-updates")
                if not 0 < size <= 512:
                    return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
            if path == "/api/history":
                if not history or (self.headers.get("Host") == remote and not team):
                    return self._refuse(HTTPStatus.NOT_FOUND, "no-history")
                if not 0 < size <= 4096:
                    return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
            if path in (library.DROP, library.READ_PDF):
                if size > library.LARGEST:
                    return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too-large")
                query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
                dropped = {"work": query.get("work", ""), "replace": query.get("replace") == "1", "data": self.rfile.read(size)}  # fmt: skip
                status, answer = library.post(session, path, dropped)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path.startswith(library.PREFIX + "/") and size > library.TEXT:
                return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too-large")
            try:
                asked = json.loads(self.rfile.read(size))
                rel = asked["path"] if path == "/api/open" else None
            except (ValueError, KeyError, TypeError):
                asked = rel = None
            if not isinstance(asked, dict) or (path == "/api/open" and not isinstance(rel, str)):
                return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
            if path == "/api/updates" and updates:
                result = checkpoints.ask(updates, session.quilt, asked, updates=True)
                return self._send(HTTPStatus.OK, json.dumps(result).encode(), "application/json")
            if path == "/api/history" and history:
                result = checkpoints.ask(history, session.quilt, asked)
                return self._send(HTTPStatus.OK, json.dumps(result).encode(), "application/json")
            if path == "/api/restart":
                if restart is None:
                    return self._refuse(HTTPStatus.NOT_FOUND, "no-restart")
                with posting:
                    if asked != {"run": session.run} or active != 1:
                        return self._refuse(HTTPStatus.CONFLICT, "busy-or-stale")
                    restart.set()
                self._send(HTTPStatus.ACCEPTED, b"", "text/plain")
                server.shutdown()
                return
            if path.startswith(library.PREFIX + "/"):
                status, answer = library.post(session, path, asked)
                return self._send(status, json.dumps(answer).encode(), "application/json")
            if path in RECORDS or path in (SELECTION, QUILT, DENY, ROLE):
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
                if team and ("author" in asked or (coauthors.scope() and set(asked) - {"appearance", "reader"})):
                    return self._refuse(HTTPStatus.FORBIDDEN, "owner-only")
                try:
                    return self._send(HTTPStatus.OK, json.dumps(mine(saved(asked))).encode(), "application/json")
                except (person.Refused, notes.Refused) as no:
                    code = no.code if isinstance(no, notes.Refused) else "refused"
                    body = json.dumps({"error": code, "message": str(no)}).encode()
                    return self._send(HTTPStatus.CONFLICT, body, "application/json")
            if path == "/api/here":
                who = coauthors.viewer(str(asked.get("viewer") or "")[:64])
                if asked.get("gone"):
                    session.leave(who)
                    return self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")
                try:
                    session.tell(who, here.place(asked))
                except (ValueError, KeyError, TypeError):
                    return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
                return self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")
            if path == "/api/modes":
                body = json.dumps({"modes": modes.place(session.quilt)}).encode()
                return self._send(HTTPStatus.OK, body, "application/json")
            if path == REVIEW:
                edits = asked.get("edits") or {}
                if not isinstance(edits, dict) or not all(isinstance(v, str) for v in edits.values()):
                    return self._refuse(HTTPStatus.BAD_REQUEST, "bad-request")
                return self._review(session.named(asked.get("document")), edits)
            if path == TABS:
                if asked.get("quilt") != coauthors.tab_key(
                    here.key(session.quilt)
                ):  # a page another quilt's server left open
                    return self._refuse(HTTPStatus.CONFLICT, "another-quilt")
                if not keep(session.quilt, asked.get("tabs")):
                    return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too-large")
                return self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")
            try:
                launch(
                    files.open_command(
                        session.quilt,
                        str(rel),
                        {f["path"]: f["opens"] for f in session.listing()},
                        editor=editor.command(),
                    )
                )
            except files.Refused as no:
                return self._refuse(HTTPStatus.NOT_FOUND if no.code == "no-such-file" else HTTPStatus.CONFLICT, no.code)
            except OSError:
                return self._refuse(HTTPStatus.INTERNAL_SERVER_ERROR, "did-not-start")
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain")

        def _quilt(self, path: str, rel: str, listed: dict[str, str]) -> None:
            """What the quilt's files answer: their list, a PDF or an image, a source."""
            if path == "/api/files":
                listing = session.listing(found := files.walk(session.quilt))
                if self.headers["Host"] == remote:
                    listing = [f for f in listing if f["opens"] != "widget"]
                paths = [f["path"] for f in listing]
                folders = files.bare(found, paths)
                denied = quiltfile.marks(session.quilt, paths, [d["path"] for d in folders])
                landing = files.landing(
                    session.quilt, quiltfile.read(session.quilt).settings["viewer"]["open_on"], listing
                )
                body: Any = {
                    "quilt": session.quilt.name,
                    "files": listing,
                    "folders": folders,
                    "denied": denied,
                    "open_on": landing,
                }
                return self._send(HTTPStatus.OK, json.dumps(body).encode(), "application/json")
            suffix, opens = Path(rel).suffix.lower(), listed.get(rel, "none")
            try:
                if path == "/api/file" and rel in listed and suffix in (".pdf", *allow.IMAGES):
                    if opens == "image":
                        session.follow(rel)
                    kind = mimetypes.guess_type(rel)[0] or "application/octet-stream"
                    return self._send(HTTPStatus.OK, (session.quilt / rel).read_bytes(), kind, SANDBOXED)
                if path == "/api/source" and opens == "text":
                    session.follow(rel)
                    got = files.beginning(session.quilt / rel)
                    if got is None:
                        return self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, b"not text", "text/plain")
                    whole = {"X-Loom-Whole": str(got[1])} if got[1] else {}
                    return self._send(HTTPStatus.OK, got[0].encode(), "text/plain; charset=utf-8", whole)
                if path == "/api/source" and opens in READ:
                    raw = (session.quilt / rel).read_bytes()
                    return self._send(
                        HTTPStatus.OK, raw, "text/plain; charset=utf-8", {"X-Loom-Digest": door.digest(raw)}
                    )
            except OSError:
                pass
            self._send(HTTPStatus.NOT_FOUND, b"no such file in the quilt", "text/plain")

        def _review(self, doc: Doc, edits: dict[str, str]) -> None:
            """The review copy's PDF, with the person's `edits`, what became of each pending suggestion in `X-Loom-Review`; 409 with why where no compile made one."""
            made, basis = session.review(doc, edits)
            if made.pdf is None:
                body = json.dumps({"error": "no-review", "message": made.failed}).encode()
                return self._send(HTTPStatus.CONFLICT, body, "application/json")
            left = [{"id": k, "why": why, "message": said} for k, (why, said) in made.left.items()]
            said = json.dumps(
                {
                    "basis": basis,
                    "red": made.red,
                    "unmarked": made.unmarked,
                    "left": left,
                    "at": made.at,
                    "spans": made.spans,
                }
            )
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
            try:
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # the page let the request go, as it does each time it says what it has open
                self.close_connection = True

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        beside: widgets.Listener | None = None
        trusted: ThreadingUnixStreamServer | None = None

        def server_close(self) -> None:
            super().server_close()
            if self.trusted and team:
                self.trusted.shutdown()
                self.trusted.server_close()
                team.socket.unlink(missing_ok=True)
            if self.beside:  # none yet where the port was busy, which closes this before it is made
                self.beside.shutdown()
                self.beside.server_close()

    server = Server((host, port), Handler)
    for name in ("127.0.0.1", "localhost", "[::1]"):
        address = f"{name}:{server.server_port}"
        origins[address] = f"http://{address}"
    if research_parent in origins.values() or remote in origins:
        server.server_close()
        raise ValueError("the viewer, proxy and parent need separate addresses")
    if remote and public_origin:
        origins[remote] = public_origin
    viewers = [f"http://{name}:{server.server_port}" for name in ("127.0.0.1", "localhost")]
    beside = widgets.listen(session.quilt, lambda: [f["path"] for f in session.listing()], session.widgets, server.server_port + 1, viewers)  # fmt: skip
    server.beside = beside
    threading.Thread(target=beside.serve_forever, name="loom-widgets", daemon=True).start()
    if team:
        if team.socket.is_socket():
            team.socket.unlink()
        server.trusted = ThreadingUnixStreamServer(str(team.socket), Handler)
        server.trusted.daemon_threads = True
        team.socket.chmod(0o600)
        threading.Thread(target=server.trusted.serve_forever, name="loom-tailscale", daemon=True).start()
    return server


def _policy(viewer: Path, parent: str | None = None) -> str | None:
    """The content policy every file of the built viewer is served with, read from its `index.html` at each request, so a rebuild takes effect on a reload; None where the build holds none.

    SvelteKit wrote it there with its bootstrap's hash; `frame-ancestors 'none'`, which a page's own policy cannot carry, is added, except for the Research page, which only the configured parent may frame. A build without one, or without an `index.html`, is no build: the caller answers with the page that says to build it, never a blank one.
    """
    try:
        found = _POLICY.search((viewer / "index.html").read_text(encoding="utf-8"))
    except OSError:
        return None
    ancestors = parent or "'none'"
    return html.unescape(found[1]) + f"; frame-ancestors {ancestors}" if found else None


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


def shown(session: Session, doc: Doc | Note) -> dict[str, Any]:
    """A document's comments neither resolved nor deleted, and its suggestions neither discarded nor replaced, as `/api/records` gives them: each with its fields, the variant it carries among them by its id ('' for none), its `thread` of replies and the task waiting for an agent to answer the person's last (`answering`, None for none), a comment whether it is for `agents` (`records.Comment.agents`) and what the agent that filed it calls itself (`called`), an agent's record its `client`, its state, a suggestion the person's text its Keep wrote in place of the agent's (`edited`, None where it wrote the agent's), the open task asking an agent to redo it (`task`, None for none), the one it replaced (`revises`, `waiting.revises`) and, stale, whether its new text already stands (`made`), the result it stands on, or whose proof it stands on, by its id in `/api/report` (None for prose), its span in its unit's text and the words standing there now (`now`), where its unit begins on the PDF (`at`, its page and height), and where its words print there (`boxes`, each [page, left, bottom, right, top] in PDF points; none for a record on its unit whole, or one whose words were not found on the page); each result whose `\\lean` names its Lean, by its id, with that Lean and the person's confirmation as they stand (`confirmations.shown`); each comment an agent resolved, by its id, with that resolution (`closed`), so that a card the person is writing on can say so; each library node an id in their words names, by its head (`nodes`, `find.named_in`); and each log line that did not read. On a Markdown or Org file nothing prints: each record has instead the characters of the file its block and its words stand at (`block`, `place`, None for a record on no block now), and `digest` says of which text."""
    build = doc.build
    now, spots = records.place(build.quilt, build.document, build.out)
    later = functools.cache(lambda: records.current(build.quilt, build.document, build.out, now))  # type: ignore[arg-type]
    logs = records.read(build.quilt)
    page = session.page(doc) if isinstance(doc, Doc) else None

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
        stands = {"state": spot.state, "result": result, "span": span, "now": said, "at": at, "boxes": boxes}
        if isinstance(doc, Note) and u is not None:
            stands["block"] = [u.offset, u.offset + len(u.text)]
            stands["place"] = [u.offset + x for x in spot.span] if spot.span else None
        return stands

    def talk(r: records.Comment | records.Suggestion) -> dict[str, Any]:
        t = logs.answering(r.id)
        return {"thread": [asdict(x) for x in r.thread], "answering": t.id if t else None}

    comments = [
        {
            "id": n.id,
            "by": n.by,
            "name": n.name,
            "called": n.called,
            "client": n.client,
            "agents": n.agents,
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
            said: dict[str, Any] = {
                "id": s.id,
                "by": s.by,
                "name": s.name,
                "client": s.client,
                "variant": s.variant,
                "time": s.time,
            }
            said |= {"old": s.old}
            said |= {"new": s.new, "edited": s.edited, "body": s.body}
            made = now is not None and s.id in spots and records.made(s, spots[s.id], now, later)
            task = t.id if (t := logs.asked(s.id)) else None
            revises = waiting.revises(logs, s)
            suggestions.append({**said, **talk(s), **where(s.id, bool(s.kept)), "task": task, "made": made, "revises": revises})  # fmt: skip
    confirmed: list[dict[str, Any]] = []
    if now is not None and isinstance(doc, Doc):
        current = texsource.read(build.quilt / build.document, now.report, build.out / ".sources")
        for i, said in confirmations.shown(build.quilt, build.document, current, now.report).items():
            if (reported := current[i].report) is not None:
                confirmed.append({"result": reported.id, **said})
    closed = {c.id: asdict(c.closing) for c in logs.comments.values() if c.document == build.document and waiting.closed(c) and c.closing}  # fmt: skip
    all_ = {
        "comments": comments,
        "closed": closed,
        "suggestions": suggestions,
        "confirmations": confirmed,
        "problems": logs.problems,
    }
    all_["nodes"] = find.named_in(build.quilt, json.dumps(all_))
    return {**all_, "digest": doc.digest()} if isinstance(doc, Note) else all_


def mine(read: person.Read) -> dict[str, Any]:
    """The person's settings as `/api/settings` gives them: where they are kept, each setting, and what of the file loom passed over, each with the table it concerns ('' for the file whole)."""
    problems = [{"table": table, "said": said} for table, said in read.problems]
    settings = read.settings
    if member := coauthors.current.get():
        settings = {**settings, "author": {"name": member.name}}
    return {"where": person.shown(), "settings": settings, "problems": problems}


def shared(session: Session) -> dict[str, Any]:
    """The quilt's settings as `/api/quilt` gives them: where they are kept, each setting, the variants as a list each with its id, and what of the file loom passed over, each document whose own `% !TEX program` line names an engine with that engine (`programs`), what agents never write, why a client's permission file lags, '' where none does, and who gets loom's orientation: whether the quilt holds it (`placed`), the files the choice does not reach (`modes.unreached`) and the quilt's roles (`roles.listed`)."""
    read = quiltfile.read(session.quilt)
    named = {d: quiltfile.program(session.quilt, d) for d in documents.listed(session.quilt)}
    return {
        "where": quiltfile.FILE,
        "settings": {**read.settings, "variants": [{"id": k, **v} for k, v in read.settings["variants"].items()]},
        "problems": [{"table": table, "said": said} for table, said in read.problems],
        "programs": {d: engine for d, engine in named.items() if engine},
        "always": list(quiltfile.ALWAYS),
        "lags": session.lags,
        "placed": modes.placed(session.quilt),
        "unreached": modes.unreached(session.quilt),
        "roles": roles.listed(session.quilt),
    }


def quilted(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `/api/quilt`, `{table: {key: value}}` written into `quilt.toml`, or to `/api/deny`, where agents may not write toggled for `asked["path"]`, a listed file or a folder of the tree (`asked["folder"]`), or to `/api/role`, the role's file `asked["path"]`, whose digest is `asked["digest"]`, set to start with loom's orientation or not (`asked["on"]`, `roles.tick`); the status and `shared`'s answer, the file tree's marks with it, or `{"error": code, "message": why}`."""
    found = files.walk(session.quilt)
    listed = [f["path"] for f in session.listing(found)]
    bare = [d["path"] for d in files.bare(found, listed)]
    try:
        if path == QUILT:
            agents: dict[str, Any] = asked["agents"] if isinstance(asked.get("agents"), dict) else {}
            chosen = "orientation" in agents
            if chosen:
                roles.ready(session.quilt)
            _, session.lags = quiltfile.save(session.quilt, asked)
            with door.lock(
                session.quilt
            ):  # the orientation lists the variants and the deny, and is placed as the quilt has it, for the clients ticked
                if agents or "variants" in asked:
                    modes.orient(session.quilt)
                if chosen:
                    roles.back(session.quilt)
        elif path == ROLE:
            rel, was, on = asked.get("path"), asked.get("digest"), asked.get("on")
            if not isinstance(rel, str) or not isinstance(was, str) or type(on) is not bool:
                return HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": "the request lacks a field or holds one of the wrong kind"}  # fmt: skip
            roles.tick(session.quilt, rel, was, on)
        else:
            rel, folder = asked.get("path"), asked.get("folder") is True
            shown = rel in listed if not folder else rel in bare or any(f.startswith(f"{rel}/") for f in listed)
            if not isinstance(rel, str) or not shown:
                return HTTPStatus.NOT_FOUND, {"error": "no-such-file", "message": f"{rel} is not listed"}
            _, session.lags = quiltfile.toggle(session.quilt, rel, folder, listed, bare)
            with door.lock(session.quilt):  # Codex's block in AGENTS.md names the deny
                modes.orient(session.quilt)
    except (person.Refused, door.Refused) as no:
        return HTTPStatus.CONFLICT, {"error": "refused", "message": str(no)}
    return HTTPStatus.OK, {**shared(session), "denied": quiltfile.marks(session.quilt, listed, bare)}


def saved(asked: dict[str, Any]) -> person.Read:
    """A POST to `SETTINGS`: the new-note command and the editor command set through loom's dialog outside the browser (`notes.set_command`, `editor.set_command`), the rest written as they are (`person.save`)."""
    said = person.read()
    if isinstance(asked.get("notes"), dict) and "command" in asked["notes"]:
        said = notes.set_command(str(asked["notes"]["command"]))
        asked = {k: v for k, v in asked.items() if k != "notes"}
    if isinstance(asked.get("files"), dict) and "editor" in asked["files"]:
        said = editor.set_command(str(asked["files"]["editor"]))
        rest = {k: v for k, v in asked["files"].items() if k != "editor"}
        asked = {**{k: v for k, v in asked.items() if k != "files"}, **({"files": rest} if rest else {})}
    return person.save(asked) if asked else said


def proposal(session: Session, query: dict[str, str]) -> tuple[HTTPStatus, dict[str, Any]]:
    """`LABEL` read: the label the result `query["result"]` of the PDF version `query["v"]` of `query["document"]` has, else the one a pending suggestion gives it (`notes.waiting`), else the one loom proposes (`notes.proposed`); 404 for none, 409 once a newer PDF replaced it."""
    doc = session.named(query.get("document"))
    now, v = doc.compiled()
    if now is None or query.get("v") != str(v):
        return HTTPStatus.CONFLICT, {"error": "stale-pdf"}
    r = next((r for r in now.results if r.report is not None and str(r.report.id) == query.get("result")), None)
    if r is None or r.report is None:
        return HTTPStatus.NOT_FOUND, {"error": "no-such-result"}
    return HTTPStatus.OK, {"label": r.label or _proposed(doc, now, r)}


def _aimed(doc: Doc | Note, asked: dict[str, Any]) -> tuple[records.Compiled, str, tuple[int, int] | None]:
    """The last good compile, the unit of it a request is on and the span of the words chosen there: as `asked` names it in the PDF version `asked["v"]`, a result `asked["result"]` (its id in `/api/report`), its proof `asked["proof"]` or a paragraph `asked["paragraph"]`, where that version is the last, a Markdown or Org file's text standing for one; else as what was chosen on the version since replaced is found again (`asked["chosen"]`, which `/api/selection` gave, `records.again`)."""
    now, v = doc.compiled()
    if now is not None and asked.get("v") == v:
        i = next((k for k, r in enumerate(now.results) if r.report is not None and r.report.id == asked.get("result")), -1)  # fmt: skip
        unit = f"{i}" if asked.get("proof") is None else f"{i}/{int(asked['proof'])}"
        if asked.get("paragraph") is not None:
            unit = f"p{int(asked['paragraph'])}"
        a, b = asked.get("span") or (0, 0)
        return now, unit, (int(a), int(b)) if asked.get("span") else None
    if now is None or not asked.get("chosen"):
        raise records.Refused("stale-pdf", "a newer PDF replaced the one this was asked on")
    return now, *records.again(now, asked["chosen"])


def _proposed(doc: Doc, now: records.Compiled, r: texsource.Result) -> str:
    """The label for a result without one: a pending suggestion's, else one loom proposes from its name as it prints, else its words."""
    assert r.report is not None
    taken = {*now.report.labels, *(x for s in now.results for x in s.labels)}
    found = notes.waiting(doc.build.quilt, doc.build.document, r.fingerprint)
    return found or notes.proposed(r.env, notes.named(r.report.note, _cites(doc)), r.text, taken)


def _cites(doc: Doc) -> dict[str, str]:
    """What a document's last good PDF prints for each citation key."""
    report = doc.report()
    return report[0].get("printed", {}).get("cites", {}) if report else {}


def noted(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to `NOTE`, a new note on the result `asked["result"]` (an id in `/api/report` of the PDF version `asked["v"]` of `asked["document"]`) or on paragraph `asked["paragraph"]`, given its quoted source and title, linking back by the result's label or the paragraph's section's, or to the Markdown or Org file it is on (`notes.run`); or to `LABEL`, a suggestion of the person's giving that result `asked["label"]` (`notes.label_edit`). A note on a result without a label links to the one a pending suggestion gives it, else to `asked["label"]` or the one `_proposed` gives, filed as that suggestion in the same act, so the link reaches it once the person keeps it; a label refused is refused before any note is written. A title not given is the result's own name as it prints, else its label, else the paragraph's section's title. The status and the answer: how the note was made (`how`, and `path` or what the command `said`), its `link`, '' for none, and the label it `suggested`, '' for none; the suggestion's `id`; or `{"error": code, "message": why}`."""
    doc = (session.named if path == LABEL else session.filed)(asked.get("document"))
    build = doc.build
    try:
        now, unit, _ = _aimed(doc, asked)
        i = unit.partition("/")[0]  # the result, for words in its proof
        u = now.unit(i)
        if u is None:
            return HTTPStatus.NOT_FOUND, {"error": "no-such-result", "message": "the last good compile has no such result"}  # fmt: skip
        if isinstance(doc, Note):
            title = str(asked.get("title") or "").strip() or (u.heading.title if u.heading else Path(build.document).stem)  # fmt: skip
            req = notes.request(build.quilt, "", str(asked.get("quote") or ""), title, build.document)
            done = notes.run(build.quilt, req, [f["path"] for f in session.listing()])
            return HTTPStatus.OK, {"how": done.how, "path": done.path, "said": done.said, "link": req.link, "suggested": ""}  # fmt: skip
        if path == LABEL:
            if u.result is None:
                raise records.Refused("no-such-result", "a label is given to a result")
            taken, given = (
                {*now.report.labels, *(x for r in now.results for x in r.labels)},
                str(asked["label"]).strip(),
            )
            old, new = notes.label_edit(u.result.text, given, taken)
            why = f"A label, {given}, so that your notes can link to this result."
            got = records.file_suggestion(build.quilt, build.document, now, i, old, new, body=why, by=PERSON)
            return HTTPStatus.CREATED, {"id": got.id}
        r, suggested, edit = u.result, "", None
        label = r.label if r is not None else u.heading.label if u.heading is not None else ""
        if r is not None and r.report is not None and not label:
            label = suggested = notes.waiting(build.quilt, build.document, r.fingerprint)
            if not label:  # the label the card shows, else loom's, checked before any note is written
                label = suggested = str(asked.get("label") or "").strip() or _proposed(doc, now, r)
                taken = {*now.report.labels, *(x for s in now.results for x in s.labels)}
                edit = notes.label_edit(r.text, label, taken)
        name = notes.named(r.report.note, _cites(doc)) if r is not None and r.report is not None else ""
        title = str(asked.get("title") or "").strip() or name or label or (u.heading.title if u.heading else "")
        req = notes.request(build.quilt, label, str(asked.get("quote") or ""), title)
        done = notes.run(build.quilt, req, [f["path"] for f in session.listing()])
        if edit is not None:
            why = f"A label, {suggested}, so that your notes can link to this result."
            records.file_suggestion(build.quilt, build.document, now, i, *edit, body=why, by=PERSON)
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


def dressed(page: bytes, widgets_at: str) -> bytes:
    """The viewer's `index.html` in the person's colours from its first paint: their theme, and their dark pages under the dark theme, as attributes on `<html>`, with the colour scheme the browser paints before any stylesheet; no script could set them sooner under the content policy. The policy the page itself holds lets it frame `widgets_at`, as its header does.

    The values are `person.CHOICES`'s, so nothing the file holds reaches the page unchecked.
    """
    look = person.read().settings["appearance"]
    theme, dark = look["theme"], look["theme"] == "dark" and look["dark_pages"]
    said = (f' data-theme="{theme}"' if theme != "auto" else "") + (' data-pages="dark"' if dark else "")
    scheme = f'<meta name="color-scheme" content="{"light dark" if theme == "auto" else theme}">'
    page = re.sub(rb"<html\b", b"<html" + said.encode(), page, count=1)
    page = _POLICY.sub(lambda m: m[0][:-1] + f'; frame-src {widgets_at}"', page.decode(), count=1).encode()
    return re.sub(rb"<head>", b"<head>" + scheme.encode(), page, count=1)


def record(session: Session, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST to one of `RECORDS`, as the person: a comment or suggestion filed on the result `asked["result"]` (an id in `/api/report` of the PDF version `asked["v"]` of `asked["document"]`), on its proof `asked["proof"]` where given, or on paragraph `asked["paragraph"]` of that PDF's prose; or that result's Lean confirmed as both stand, unless it changed since that PDF; or a suggestion `asked["id"]` kept, as the person edited it where `asked["new"]` gives their text, or undone, or asked of an agent to redo (`/api/redo`), kept and asked in the document named; a reply `asked["body"]` in the thread of the record `asked["id"]` (`/api/reply`), a resolved comment reopened in the same act where `asked["reopen"]`, filed once under its own id `asked["reply"]`, which the page makes and sends again with each try, and answered with the reply as filed and the task it asked of an agent (`task`, None for none), or the reply `asked["reply"]` taken back (`/api/unreply`); or the run the listed HTML file `asked["file"]` asked for, in its words `asked["says"]` and its `asked["values"]`, filed as a task for an agent (`/api/run`); or one of `ACTS` on the record, task or confirmation `asked["id"]`; the status and the answer, `{"error": code, "message": why}` where refused."""
    quilt = session.quilt
    try:
        if path == "/api/undo":
            return HTTPStatus.OK, {"act": records.undo(quilt, str(asked["id"]), by=PERSON)}
        if path == "/api/reply":
            key, rid = str(asked.get("reply") or door.draw("r", set())), str(asked["id"])
            task = records.reply(quilt, rid, str(asked["body"]), by=PERSON, reopen=asked.get("reopen") is True, key=key)
            return HTTPStatus.CREATED, {"task": task or None, "reply": asdict(records.read(quilt).replies[rid][key])}
        if path == "/api/unreply":
            records.withdraw(quilt, str(asked["id"]), str(asked["reply"]), by=PERSON)
            return HTTPStatus.OK, {}
        if path == "/api/withdraw":
            confirmations.withdraw(quilt, str(asked["id"]), by=PERSON)
            return HTTPStatus.OK, {}
        if path == "/api/run":
            if {f["path"]: f["opens"] for f in session.listing()}.get(str(asked["file"])) != "widget":
                raise records.Refused("no-such-file", f"the quilt lists no HTML file {asked['file']}")
            return HTTPStatus.CREATED, {"id": records.run(quilt, asked["file"], asked["says"], asked["values"], by=PERSON)}  # fmt: skip
        if path in ACTS:
            records.act(quilt, str(asked["id"]), ACTS[path], by=PERSON)
            return HTTPStatus.OK, {}
        doc = (session.named if path == "/api/confirm" else session.filed)(asked.get("document"))
        build = doc.build
        if path == "/api/keep":
            if not isinstance(new := asked.get("new"), str | None):
                raise TypeError("an edited text that is not text")
            return HTTPStatus.OK, {"act": records.keep(quilt, build.document, build.out, str(asked["id"]), by=PERSON, new=new)}  # fmt: skip
        if path == "/api/redo":
            return HTTPStatus.CREATED, {"id": records.ask(quilt, build.document, build.out, str(asked["id"]), by=PERSON)}  # fmt: skip
        if path == "/api/confirm" and isinstance(doc, Note):
            raise records.Refused("no-such-result", "a Markdown or Org file holds no result")
        if path == "/api/confirm":
            now, v = doc.compiled()
            if now is None or asked.get("v") != v:
                raise records.Refused("stale-pdf", "a newer PDF replaced the one this was asked on")
            current = texsource.read(build.quilt / build.document, now.report, build.out / ".sources")
            i = next((k for k, r in enumerate(current) if r.report is not None and r.report.id == asked["result"]), -1)
            if i < 0:
                raise records.Refused("no-such-result", "the last good compile has no such result")
            if current[i].state == "changed":
                raise records.Refused("changed", "it has changed since the PDF you see; confirm it once that save compiles")  # fmt: skip
            made = confirmations.confirm(build.quilt, build.document, now, current, i, by=PERSON)
            return HTTPStatus.CREATED, {"id": made.id}
        now, unit, span = _aimed(doc, asked)
        if path == "/api/comments":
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
                offset=span[0] if span else None,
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
    """A POST to `SELECTION`: where a selection on PDF version `asked["v"]` of `asked["document"]` came from (`pdfmap.pick`), given its page, a point in it (`x`, `y`, PDF points) and its text; the result's id in `/api/report`, with the index of its proof where the words are in one (`proof`), or the paragraph of prose (`paragraph`), all None where the words are in none of them; what the words stand in as the filing box heads it (`head`); the span of its text and the source there (`quote`, '' for the unit whole), whether a display was taken whole, and what finds the same words again in a later compile (`chosen`, `records.chosen`). Of words on a Markdown or Org file's page or source, `chose` says it."""
    doc = session.filed(asked.get("document"))
    if isinstance(doc, Note):
        return chose(doc, asked)
    try:
        page, x, y, text = int(asked["page"]), float(asked["x"]), float(asked["y"]), str(asked["text"])
    except (KeyError, TypeError, ValueError):
        return HTTPStatus.BAD_REQUEST, {
            "error": "bad-request",
            "message": "the request lacks a field or holds one of the wrong kind",
        }
    read, (found, v) = session.page(doc), doc.compiled()
    if read is None or found is None or not asked.get("v") == read[0] == v:
        return HTTPStatus.CONFLICT, {
            "error": "stale-pdf",
            "message": "a newer PDF replaced the one this was selected on",
        }
    got = pdfmap.pick(found.results, found.report, page, x, y, text, read[2], found.prose.paragraphs, read[1])
    if got is None or found.unit(got.statement) is None:
        nothing = {"result": None, "proof": None, "paragraph": None, "head": ""}
        return HTTPStatus.OK, {**nothing, "span": None, "quote": "", "display": False}
    key, span = str(got.statement), got.span
    u = found.unit(key)
    assert u is not None, key
    return HTTPStatus.OK, {
        "result": u.result.report.id if u.result is not None and u.result.report is not None else None,
        "proof": u.proof,
        "paragraph": int(key[1:]) if key.startswith("p") else None,
        "head": resolving.named(u),
        "span": list(span) if span else None,
        "quote": u.text[span[0] : span[1]] if span else "",
        "display": got.display,
        "chosen": records.chosen(found, key, span),
    }


#: Words of a Markdown or Org file that are one display, whole.
DISPLAY = re.compile(r"\$\$.*\$\$|\\\[.*\\\]|\\begin\{.*\}", re.S)


def chose(doc: Note, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """What words selected on a Markdown or Org file stand in, given the characters of the file they are written as (`asked["at"]`, which the page itself says, `loom.places`) in the text of digest `asked["digest"]`: as `selection` answers, with that text's version (`v`), each formula the words take part of taken whole; given `asked["chosen"]`, an answer's own, where in that text the words chosen then stand now (`at`). Refused where the file was saved since, no one block holds the words, or those chosen are found no more."""
    now, v = doc.compiled()
    if now is None or asked.get("digest") != doc.digest():
        return HTTPStatus.CONFLICT, {"error": "changed", "message": "the file was saved since this page was drawn"}
    if asked.get("chosen"):
        try:
            key, span = records.again(now, asked["chosen"])
        except records.Refused as no:
            return HTTPStatus.CONFLICT, {"error": no.code, "message": str(no)}
        g = now.prose.paragraphs[int(key[1:])]
        a, b = span or (0, len(g.text))
        return HTTPStatus.OK, {"at": [g.span[0] + a, g.span[0] + b]}
    try:
        a, b = (int(x) for x in asked["at"])
    except (KeyError, TypeError, ValueError):
        return HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": "the request says no place"}
    held = [(j, g) for j, g in enumerate(now.prose.paragraphs) if g.span[0] < b and a < g.span[1]]
    if len(held) != 1:
        why = ("across", "the words cross two paragraphs") if held else ("no-place", "nothing is written there")
        return HTTPStatus.CONFLICT, {"error": why[0], "message": why[1]}
    j, g = held[0]
    a, b = blocks.whole(g.text, g.file, max(a - g.span[0], 0), min(b - g.span[0], len(g.text)))
    while a < b and g.text[a].isspace():
        a += 1
    while a < b and g.text[b - 1].isspace():
        b -= 1
    if a == b:
        return HTTPStatus.CONFLICT, {"error": "no-place", "message": "nothing is written there"}
    u = now.unit(f"p{j}")
    assert u is not None
    said = {"result": None, "proof": None, "paragraph": j, "head": resolving.named(u), "span": [a, b]}
    return HTTPStatus.OK, {**said, "quote": g.text[a:b], "display": DISPLAY.fullmatch(g.text[a:b]) is not None, "chosen": records.chosen(now, u.key, (a, b)), "v": v}  # fmt: skip


def looking(session: Session, crop: bool = False) -> dict[str, Any]:
    """`/api/here`: where the person is reading, as the viewer they last moved in said (`Session.reading`), read against the last good compile of the document on screen.

    `document` is the one in the tab that viewer's Docs shows, in the pane last used where two stand side by side, or, in another view, last showed, None where that tab holds another file or there is none, `beside` the file on screen in the other pane, a document or another, None for none, and `open` every document the viewers have open. `place` is None before a viewer has said; else it holds the view, the file of Docs' tab shown, None for no tab open, whether the source shows, how many seconds ago it was said (`age`), and, on the document's PDF, the page at the top of the view, each result and proof any of which is in view by its printed name with its file and lines (`seen`), and the selected words with what they stand in and their source (`selection`, as `selection` maps them); or, on a file's page or source, the selected words with the file, the lines they stand on and those lines (`passage`). Given `crop`, `crop` is a PNG in base64 of the selection's lines across the text block, or of the part of the top page in view, and None where there is neither.
    """
    viewer, opened = session.reading()
    doc = session.doc(viewer.shown[0]) if viewer is not None and viewer.shown else None
    out: dict[str, Any] = {"quilt": str(session.quilt), "document": doc.build.document if doc else None, "place": None}
    out["beside"] = viewer.beside[0] if viewer is not None and viewer.beside else None
    out["open"] = [d for d in opened if documents.holds(session.quilt, d)]
    if viewer is None or viewer.place is None:
        return out
    place = viewer.place
    front = viewer.shown[0] if viewer.shown else None
    if place["opened"] != front and (front or documents.holds(session.quilt, str(place["opened"]))):
        place = here.place({"view": place["view"], "opened": front})  # a tab opened, shown or closed since it was said
    age = time.monotonic() - viewer.placed
    said: dict[str, Any] = {k: place[k] for k in ("view", "opened", "verbatim")} | {"age": round(age)}
    out["place"] = said
    if words := place.get("passage"):
        said["passage"] = passage(session, words)
    now = records.compiled(doc.build.out, doc.build.document) if doc is not None else None
    top, bottom, sel = place["top"], place["bottom"] or place["top"], place["selection"]
    if place["view"] != "docs" or place["verbatim"] or now is None or doc is None or top is None:
        return out
    said["page"] = top["page"]
    view = ((top["page"], -top["y"]), (bottom["page"], -bottom["y"]))
    folder, seen = Path(doc.build.document).parent.as_posix().removeprefix("."), []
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
        status, got = selection(session, SELECTION, {"document": doc.build.document, "v": place["v"], **sel})
        said["selection"] = {"text": sel["text"], "head": got.get("head", ""), "quote": got.get("quote", "")}
        said["selection"] |= {"page": sel["page"]} if status == HTTPStatus.OK else {}
    pdf = doc.pdf()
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
    if opens not in (*READ, "text"):
        return None
    try:
        if opens == "text":
            text = (files.beginning(session.quilt / file) or ("", None))[0].split("\n")
        else:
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


def waits(session: Session) -> dict[str, Any]:
    """`/api/waiting`: what waits on every document and in the library, what was decided lately (`waiting.listed`), and, for each document an item is on, its PDF's version and what that PDF prints (`printed`); and how many records stand on each document no compile here has placed (`unplaced`), and on each that is no document of the quilt now (`gone`), and, of either, how many open comments are for agents and how many an agent resolved lately (`unlisted`); and each library node an id in the items names, by its head (`nodes`)."""
    outs = {d: session.named(d).build.out for d in documents.listed(session.quilt)}
    outs |= records.filed_on_notes(session.quilt)
    items, decided = waiting.listed(session.quilt, outs)
    pdfs: dict[str, dict[str, Any]] = {}
    for name in {i["document"] for i in (*items, *decided) if not blocks.holds(i["document"])} - {""}:
        if (got := session.named(name).report()) is not None:
            pdfs[name] = {"v": got[1], "printed": got[0].get("printed", {})}
    fresh, gone, unlisted = waiting.unplaced(session.quilt, outs)
    nodes = find.named_in(session.quilt, json.dumps([items, decided]))
    return {"pdfs": pdfs, "items": items, "decided": decided, "nodes": nodes, "unplaced": fresh, "gone": gone, "unlisted": unlisted}  # fmt: skip


def page(session: Session, rel: str, listed: dict[str, str], opened: Sequence[str]) -> dict[str, Any] | None:
    """`/api/page`: the listed markup file `rel` rendered (`markup.render`), each link to a label showing the head printed by the document meant, the one of `opened` that holds it where several do (`documents.settled`), or the head they all print; and, for each label linked, every document that holds it with the head it prints there (`labels`). None where the file cannot be read."""
    held, heads = documents.held(session.quilt, [d for d, opens in listed.items() if opens == "document"]), {}
    for label, by in held.items():
        meant, said = documents.settled(by, opened, None), set(by.values())
        heads[label] = by[meant] if meant else said.pop() if len(said) == 1 else ""
    try:
        rendered = vars(markup.render(session.quilt, rel, listed, heads))
    except OSError:
        return None
    linked = {html.unescape(x) for x in re.findall(r'data-label="([^"]*)"', rendered["html"] or "")}
    return {**rendered, "labels": {x: list(held[x].items()) for x in sorted(linked & held.keys())}}


def placed(doc: Doc, query: dict[str, str]) -> dict[str, Any] | None:
    """`/api/place`: given `page` and `y`, the `.tex` file, quilt-relative, and line SyncTeX gives at that height of the document's last good PDF; given `file` and `line`, the page and height it sets that line at. None where SyncTeX does not say."""
    build = doc.build
    try:
        report = texreport.read(build.report)
        stage, base = Path(os.path.realpath(build.stage)), Path(build.document).parent
        if "file" in query:
            at = report.place_of(str(stage / Path(query["file"]).relative_to(base)), int(query["line"]))
            return {"page": at[0], "y": round(at[1], 2)} if at else None
        n, y = int(query["page"]), float(query["y"])
        found = report.line_at(n, (report.block[1] if len(report.block) > 1 else 0) + 1, y)
        if found is None:
            return None
        real = Path(os.path.realpath(build.report.parent / found[0]))
        return {"file": (base / real.relative_to(stage)).as_posix(), "line": found[1]}
    except (OSError, ValueError, KeyError):
        return None


def kept(quilt: Path) -> Any:
    """What the viewer last kept of its tabs for this quilt (`keep`), as it said it; None before it has."""
    try:
        return json.loads(
            (fence.cache_dir() / "tabs" / f"{coauthors.tab_key(here.key(quilt))}.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None


def keep(quilt: Path, tabs: Any) -> bool:
    """Keep the viewer's tabs for this quilt in loom's cache, so that they follow the quilt whatever port serves it; False where they are more than `TABS_SIZE`."""
    said = json.dumps(tabs)
    if len(said) > TABS_SIZE:
        return False
    path = fence.cache_dir() / "tabs" / f"{coauthors.tab_key(here.key(quilt))}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(f".{threading.get_ident()}")
    part.write_text(said, encoding="utf-8")
    part.replace(path)
    return True


def outlines(path: Path | None) -> dict[str, Any]:
    """What the viewer draws from TeX's report at `path`: the text block and each result TeX placed on the page, in PDF points from the page's lower left.

    `block` is the text block (`paper` the PDF page's height, `top` the block's distance from its top edge); a result's `start` is its head's baseline and `stop` where it ends; `labels`, each place whose labels name no result, as ⌘K and a link find it: its `labels`, what a reference `printed`, its `number`, the title of its heading (`note`), and where (`start`), above it as far as shows what it stands on, a float most; `provided`, each command the paper uses that loom's hooks defined because the paper left it undefined. A missing or unreadable report gives no results.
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
    spots: dict[texreport.Spot, list[str]] = {}
    for key, s in report.spots.items():
        spots.setdefault(s, []).append(key)
    return {
        "block": dict(zip(("paper", "left", "width", "top", "height"), report.block, strict=False)),
        "results": results,
        "labels": [
            {
                "labels": keys,
                "printed": s.printed,
                "number": s.number,
                "note": s.title if s.title != s.printed else "",
                "start": {**vars(s.place), "y": min(report.block[0], s.place.y + (240 if s.floats else 40))},
            }
            for s, keys in spots.items()
            if s.place is not None
        ],
        "printed": printed(path, report) if path is not None else {},
        "provided": [c for c in report.provided if any(r.kind == c for r in report.references)],
    }


def printed(path: Path, report: texreport.Report) -> dict[str, dict[str, Any]]:
    """What the PDF prints for a reference and a citation, so a statement shown from source reads as it prints: each label's number (`refs`, the `.aux` beside the report at `path`), each label by what a reference to it prints, a result's by its head (`heads`, for cleveref and a record's words), each citation key's label (`cites`, from the `.aux`'s `\\bibcite` or biblatex's `.bbl`, its alphabetic label or number), and where each label stands on the PDF (`at`, its page and height)."""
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
    heads = {key: s.printed for key, s in report.spots.items() if s.printed}
    heads |= {key: r.printed for r in report.results for key in r.labels if r.printed}
    at = {key: s.place for key, s in report.spots.items() if s.place}
    at |= {key: r.start for r in report.results for key in r.labels if r.start}
    places = {k: {"page": p.page, "y": round(p.y, 2)} for k, p in at.items()}
    return {"refs": refs, "heads": heads, "cites": cites, "at": places}


def say(document: str, outcome: Outcome) -> None:
    """Print a document's compile's outcome for the person running the server: its time, or TeX's error where it failed."""
    if outcome.ok:
        took = f"in {outcome.seconds:.1f} s" + ("" if outcome.new_pdf else ", nothing changed")
        print(f"{document}: compiled {'by another loom' if outcome.by_another else took}", file=sys.stderr)
        return
    where = f" ({outcome.file}, line {outcome.line})" if outcome.file and outcome.line else ""
    print(f"{document}: did not compile{where}:\n  " + outcome.message.replace("\n", "\n  "), file=sys.stderr)
