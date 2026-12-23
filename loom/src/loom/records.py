"""Comments and suggestions on a document, kept in logs loom owns, and where each stands in the last good compile.

Two logs in the quilt, one for each kind (`COMMENTS`, `SUGGESTIONS`): each line is one event, appended under the door's lock and never rewritten, and a record's state is the replay of its events (`read`). A record is filed on a unit of the last good compile (`Unit`): a result, named by that compile's version, its place among the results, its environment, label and fingerprint; one of its proofs, named as the result and which proof; or a paragraph of prose, named by its section, its place among that section's paragraphs and the fingerprint of its text. Each compile that makes a PDF carries every record from the compile before it to the new one through `anchoring.place` (`carry`), and keeps where each stands beside the sources it read (`PLACED`, in loom's cache, this machine's alone); a record it cannot carry, as one a co-author filed, is found by its label, else its fingerprint, and is otherwise on a removed statement. Keep writes a suggestion's new text, or the person's edit of it, which its event then carries (`EDITED`), into the person's file through `door`, only where its old text stands once at its place, and its event says what fingerprint the unit it changed had before and has after (`UNIT`), so a record on that unit finds it again with no carry, as after a cold cache. The person's other acts are events too (`act`): a comment resolved, deleted or reopened, a suggestion discarded or reopened, a task dropped; a comment deleted is taken back only within `RECENT`. A comment or a suggestion still open takes replies, each a `replied` event in its log, its thread the replay of them (`reply`); the person takes one of theirs back with a `withdrawn` event naming it by its own id (`REPLY`, `withdraw`), so that no merge moves it to another's; a line from before replies had ids names it by its place among the record's replies, and takes back no other writer's. A comment or a suggestion may carry a variant of the quilt's (`VARIANT`, `loom.variants`), which only tells marks apart. A third log holds what the person asks of an agent (`TASKS`): a `redo` names a stale suggestion, and the suggestion an agent files to replace it, naming it in `redoes`, closes the task and the stale one with it; a `reply` names a record in whose thread the person replied to an agent, and waits while their word is the thread's last (`Records.answering`), a suggestion's closed too by its revision, filed naming it in `redoes` as a redo is; a `run` holds what an HTML file of the quilt, its `record`, asked for in words and named values, filed by the person alone (`run`) and closed by an agent's answer (`close`).

A comment is for the person, or for agents (`FOR`, `Comment.agents`): an agent may file one for agents, and pass it to the person on a reply; once the person has written in its thread, or reopened it, it is theirs. An agent resolves one still for agents, or any on a document `[agents] deny` does not keep from it (`quiltfile.keeps`), the event then saying so (`OPEN`), saying why (`resolve_own`), judged under the lock against the logs and the settings as they stand then, and read by `by`, which no command lets an agent set; the name an agent gives itself (`AS`) decides nothing. Where two branches of a quilt are merged, the order of their lines never decides against the person: a resolution of an agent's that meets their reply, or a pass to them, on either side of it leaves the comment open and theirs, and stands in its thread as what that agent said.

A Markdown or Org note is a document too, with no compile: it is prose alone, headings and the blocks under them (`loom.blocks`), and each text it is found with stands for a compile (`seen`), so its records are filed, carried, kept and found again as a paper's are.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from loom import anchoring, blocks, coauthors, door, fence, person, quiltfile, resolve, texreport, texsource

#: The log of comments, quilt-relative.
COMMENTS = Path(".loom") / "comments.jsonl"
#: The log of suggestions, quilt-relative.
SUGGESTIONS = Path(".loom") / "suggestions.jsonl"
#: The log of what the person asks of an agent, quilt-relative.
TASKS = Path(".loom") / "tasks.jsonl"
#: Where each record stands in a compile, kept beside the sources that compile read.
PLACED = "placed.json"
#: How long a note's text stands, in seconds, before its records are carried on from it: an editor may be part-way through writing the file.
SETTLED = 1.0
#: How long the person's decisions are listed to be taken back, and a deleted comment can be.
RECENT = timedelta(days=7)
#: The fields of an event that changes a record and says nothing more.
_BARE = ("id", "event", "time", "by")
#: Every event each log takes, with the fields it always writes; those it may add are in `ADDS`.
EVENTS: dict[Path, dict[str, tuple[str, ...]]] = {
    COMMENTS: {
        "filed": ("id", "event", "time", "by", "document", "on", "quote", "span", "body"),
        "replied": ("id", "event", "time", "by", "body"),
        "withdrawn": ("id", "event", "time", "by", "reply"),
        "resolved": _BARE,
        "deleted": _BARE,
        "reopened": _BARE,
    },
    SUGGESTIONS: {
        "filed": ("id", "event", "time", "by", "document", "on", "old", "new", "at", "body"),
        "replied": ("id", "event", "time", "by", "body"),
        "withdrawn": ("id", "event", "time", "by", "reply"),
        "kept": ("id", "event", "time", "by", "act"),
        "undone": ("id", "event", "time", "by", "act"),
        "discarded": _BARE,
        "reopened": _BARE,
    },
    TASKS: {
        "asked": ("id", "event", "time", "by", "document", "kind", "record"),
        "dropped": _BARE,
        "done": (*_BARE, "body"),
        "declined": (*_BARE, "body"),
    },
}
#: A suggestion filed to redo another names that one here.
REDOES = "redoes"
#: The field a comment or a suggestion filed with a variant adds: the variant's id in `quilt.toml` (`loom.variants`).
VARIANT = "variant"
#: Who the person is in an event's `by`, whatever their name.
PERSON = "person"
#: Who a comment is for, on its filing, where an agent files it for agents (`AGENTS`), and on an agent's reply that passes it to the person (`PERSON`); without it, the person.
FOR, AGENTS = "for", "agents"
#: The name an agent gives itself on what it files, at most `CALLED` characters: its own word, shown as that and deciding nothing, since loom can't tell one agent from another.
AS, CALLED = "as", 40
#: The field a reply's own id stands in, on its `replied` event and on the `withdrawn` one that takes it back; and the form of that id.
REPLY, REPLY_ID = "reply", re.compile(r"r-[a-z2-7]{8}")
#: The field any event may add beside `by`: the person's name, where they have given one (`signed`).
NAME = "name"
#: The field an agent's `resolved` on a comment not for agents, or its `discarded` on a suggestion, adds where its document is one agents may write: true, by which the act stands in a replay that does not read the settings of its day.
OPEN = "open"
#: The field an agent's event may add beside `by`: its client, by the first variable of `CLIENTS` set where the command ran; none where nothing names it, as where loom's MCP server alone marked it.
CLIENT = "client"
#: Each agent's client by a variable it sets in its shells, as `cli.AGENT_MARKERS` lists them with `AI_AGENT`, which names none.
CLIENTS = {"CLAUDECODE": "Claude Code", "CLAUDE_CODE_ENTRYPOINT": "Claude Code", "CODEX_THREAD_ID": "Codex", "CODEX_SANDBOX": "Codex", "CURSOR_AGENT": "Cursor", "GEMINI_CLI": "Gemini CLI"}  # fmt: skip
#: The field a Keep that changed a result's statement or a paragraph adds: that unit's fingerprint before it and after.
UNIT = "unit"
#: The field a Keep adds where it wrote the person's own text in place of the agent's new text: that text.
EDITED = "new"
#: The kind of task an HTML file of the quilt asks for, and the fields its `asked` adds: its words, and its values by their names, all text.
RUN, SAYS, VALUES = "run", "says", "values"
#: The most characters of a run's words, of its file's path, of a value's name and of a value; and the most values.
LONGEST, MOST = {"words": 300, "file": 300, "name": 30, "value": 80}, 12
#: Characters that print as nothing though Python calls them printable, in which a page could hide words from the person who files them.
_UNSEEN = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]"
)
#: The fields an event may add to those `EVENTS` gives it, beside `NAME`; an agent's `resolved` says why in `body`.
ADDS: dict[tuple[Path, str], set[str]] = {
    (COMMENTS, "filed"): {VARIANT, FOR, AS},
    (COMMENTS, "replied"): {REPLY, FOR, AS},
    (COMMENTS, "resolved"): {"body", AS, OPEN},
    (SUGGESTIONS, "discarded"): {AS, OPEN},
    (SUGGESTIONS, "filed"): {VARIANT, REDOES},
    (SUGGESTIONS, "replied"): {REPLY, AS},
    (SUGGESTIONS, "kept"): {UNIT, EDITED},
    (TASKS, "asked"): {SAYS, VALUES},
}
#: What each event that changes a record sets on it; `reopened` sets `resolved` and `deleted` on a comment.
_SETS: dict[str, dict[str, Any]] = {
    "undone": {"kept": "", "edited": None},
    "resolved": {"resolved": True},
    "deleted": {"deleted": True},
    "discarded": {"discarded": True},
    "dropped": {"dropped": True},
    "reopened": {"discarded": False},
}
#: What a record's `on` holds: these on a result; with `proof`, which of its proofs; with `section` (its name, label and title, '' each before the first) and `paragraph` (its place among that section's paragraphs), a paragraph of prose, whose `statement` is its place among the compile's paragraphs; and with `alike`, where more units than one read alike, the place of each, its own first (`_places`).
ON = ("version", "statement", "env", "label", "fingerprint", "file")
ON_PROOF, ON_PROSE, ALIKE = ("proof",), ("section", "paragraph"), "alike"
#: A unit's place as `_places` names it: its section, and its place among that section's results or paragraphs.
Place = tuple[str | None, int]


class Refused(Exception):
    """A record loom will not file, keep or undo: `code` for the viewer, the message in the person's words; nothing was written."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class On:
    """The unit a record was filed on: the compile's `version`, its place among that compile's results or paragraphs, and what finds it again in another (`ON`); `since`, the fingerprints loom's own Keeps gave that unit after, read from their events (`UNIT`); `alike`, where others of that compile read as it does, the place of each, its own first."""

    version: str
    statement: int
    env: str
    label: str
    fingerprint: str
    file: str
    proof: int | None = None
    section: tuple[str, str, str] | None = None
    paragraph: int | None = None
    since: tuple[str, ...] = ()
    alike: tuple[Place, ...] = ()


@dataclass(frozen=True)
class Reply:
    """One reply in a record's flat thread: who, when, what it says, the person's name where they had given one, its own `id`, which a `withdrawn` event names, for one from before replies had ids its place among the record's replies, those withdrawn counted, and what an agent `called` itself; or a comment's resolution (`Comment.closing`), whose words are the reason an agent gave, in the thread once the comment is open in spite of it (`closed`)."""

    by: str
    time: str
    body: str
    name: str = ""
    id: str = ""
    called: str = ""
    closed: bool = False
    client: str = ""


@dataclass(frozen=True)
class Comment:
    """A comment: `quote` the words chosen, as source, at `span` of the statement's text; '' and None for the statement whole. `decided` is when the person resolved or deleted it, '' while open; nothing shows a deleted one but the decisions Review lists. `thread` its replies, oldest first; `to` whom it was filed for or passed to (`FOR`), `called` what the agent that filed it calls itself, `closing` the resolution it stands closed by, None for none, and `reopened` the person's last reopening, None for none."""

    id: str
    time: str
    by: str
    document: str
    on: On
    quote: str
    span: tuple[int, int] | None
    body: str
    resolved: bool = False
    deleted: bool = False
    decided: str = ""
    name: str = ""
    variant: str = ""
    thread: tuple[Reply, ...] = ()
    to: str = PERSON
    called: str = ""
    closing: Reply | None = None
    reopened: Reply | None = None
    client: str = ""
    decided_by: str = ""

    @property
    def agents(self) -> bool:
        """Whether it is for agents, who may resolve it: an agent filed it for them, none passed it to the person, they have not reopened it, and no reply in its thread is theirs. A reply the person took back counts for nothing, as elsewhere."""
        return self.to == AGENTS and self.by != PERSON and all(x.by != PERSON for x in self.thread)


@dataclass(frozen=True)
class Suggestion:
    """A suggestion: `old`, at character `at` of the statement's text, to become `new`; `kept` is the act of the Keep that stands, '' for none, and `edited` the person's text it wrote in place of `new`, None where it wrote `new`; `redoes` the suggestion it was filed to replace, and `redone` the one filed to replace it, '' for none; `decided` when the Keep or discard that stands was made, ''; `thread` its replies, oldest first."""

    id: str
    time: str
    by: str
    document: str
    on: On
    old: str
    new: str
    at: int
    body: str
    kept: str = ""
    edited: str | None = None
    discarded: bool = False
    redoes: str = ""
    redone: str = ""
    decided: str = ""
    name: str = ""
    variant: str = ""
    thread: tuple[Reply, ...] = ()
    client: str = ""
    decided_by: str = ""

    @property
    def pending(self) -> bool:
        """Whether it waits for the person: neither kept, discarded nor replaced."""
        return not (self.kept or self.discarded or self.redone)

    def made(self, text: str) -> bool:
        """Whether, stale, its new text already stands once in `text`, what it was filed on, near where its old text stood: the edit was made by hand, and nothing is left to redo."""
        at = text.find(self.new) if self.new.strip() and text.count(self.new) == 1 else -1
        return self.old not in text and at >= 0 and abs(at - self.at) <= 500


@dataclass(frozen=True)
class Task:
    """What the person asked of an agent: `kind` `redo`, to file the stale suggestion `record` again; `reply`, to answer the person's reply in the thread of comment or suggestion `record`; `digest` or `stubs`, of the library's work `record` (`library.tasks`); `run`, to do what the HTML file `record` asked for, `says` and `values` its own text, with an agent's `answer` once one `ended` it, `done` or `declined`."""

    id: str
    time: str
    by: str
    document: str
    kind: str
    record: str
    dropped: bool = False
    says: str = ""
    values: dict[str, str] = field(default_factory=dict)
    ended: str = ""
    answer: Reply | None = None

    @property
    def running(self) -> bool:
        """Whether it is a run no agent has closed and the person has not dropped."""
        return self.kind == RUN and not self.dropped and self.answer is None


@dataclass
class Records:
    """The logs replayed: comments, suggestions and tasks by id, and each line that does not read, or an id filed twice, as a problem."""

    comments: dict[str, Comment]
    suggestions: dict[str, Suggestion]
    problems: list[str]
    tasks: dict[str, Task] = field(default_factory=dict)
    #: Every reply filed, by its record and its own id, those withdrawn among them.
    replies: dict[str, dict[str, Reply]] = field(default_factory=dict)

    def asked(self, sid: str) -> Task | None:
        """The task still open to redo suggestion `sid`: not dropped, its suggestion still pending; None for none."""
        s = self.suggestions.get(sid)
        asking = (t for t in self.tasks.values() if t.kind == "redo" and t.record == sid and not t.dropped)
        return next(asking, None) if s and s.pending else None

    def answering(self, rid: str) -> Task | None:
        """The task asking an agent to answer the person in record `rid`'s thread, while it waits: the latest not dropped, the record open and the person's word the thread's last; None for none."""
        r = self.comments.get(rid) or self.suggestions.get(rid)
        if r is None or not standing(r) or last(r) != PERSON:
            return None
        return next((t for t in reversed(self.tasks.values()) if t.kind == "reply" and t.record == rid and not t.dropped), None)  # fmt: skip


def standing(r: Comment | Suggestion) -> bool:
    """Whether a record is open, to take replies: a comment neither resolved nor deleted, a suggestion pending."""
    return not (r.resolved or r.deleted) if isinstance(r, Comment) else r.pending


def spoken(r: Comment | Suggestion) -> bool:
    """Whether an agent has spoken in a record: filed it, or replied in its thread."""
    return r.by != PERSON or any(x.by != PERSON for x in r.thread)


def last(r: Comment | Suggestion) -> str:
    """Who has the last word in a record's thread: the last reply's `by`, else the record's; an agent's resolution the comment stands open in spite of answers no one."""
    return next((x.by for x in reversed(r.thread) if not x.closed), r.by)


@dataclass(frozen=True)
class Spot:
    """Where a record stands in one compile: `state` as `anchoring.Placement` names it, the key of its unit (`Compiled.unit`), and its span in that unit's text; `alike`, for one that lost its place, the places of the units that read as its own did in the last compile that had it, its own first (`On.alike`)."""

    state: str
    statement: str | None = None
    span: tuple[int, int] | None = None
    alike: tuple[Place, ...] = ()


@dataclass(frozen=True)
class Unit:
    """What a record stands on in one compile: a result (key `3`), one of its proofs (`3/0`) or a paragraph of prose (`p7`); its text, standing at `offset` of `file` (relative to the document's folder) on lines `begin` to `end`; the result, or the result a proof proves, and which proof; a paragraph's heading, None before the first."""

    key: str
    text: str
    file: str
    offset: int
    begin: int
    end: int
    result: texsource.Result | None = None
    proof: int | None = None
    heading: texsource.Heading | None = None


@dataclass(frozen=True)
class Compiled:
    """A compile that made a PDF: its results and prose as the sources it read have them, its report, and a digest of those sources naming the version."""

    results: list[texsource.Result]
    report: texreport.Report
    version: str
    prose: texsource.Prose = field(default_factory=lambda: texsource.Prose([], []))

    def unit(self, key: str | None) -> Unit | None:
        """The unit `key` names in this compile, None for none.

        Parameters
        ----------
        key : str or None
            `i` the i-th result, `i/k` its k-th proof, `pj` the j-th paragraph of prose.

        Returns
        -------
        Unit or None
        """
        head, _, k = (key or "").partition("/")
        if not head.lstrip("p").isdigit() or (k and not k.isdigit()):
            return None
        n = int(head.lstrip("p"))
        if head.startswith("p"):
            if n >= len(self.prose.paragraphs) or k:
                return None
            g = self.prose.paragraphs[n]
            h = self.prose.headings[g.section] if g.section >= 0 else None
            return Unit(head, g.text, g.file, g.span[0], g.begin, g.end, heading=h)
        if n >= len(self.results) or (k and int(k) >= len(self.results[n].proofs)):
            return None
        r = self.results[n]
        if not k:
            return Unit(head, r.text, r.file, r.span[0], r.begin, r.end, r)
        q = r.proofs[int(k)]
        return Unit(f"{n}/{k}", q.text, q.file, q.span[0], q.begin, q.end, r, int(k))


def read(quilt: Path) -> Records:
    """The quilt's comments, suggestions and tasks, each the replay of its events.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    Records
        A line that does not read (unknown event or field, malformed id, an event on no record) and an id filed twice are problems; neither changes a record, and an id filed twice is left out, a reply's aside, whose first line stands. A blank line is none, nor is a reply's line a merge repeated.
    """
    out = Records({}, {}, [])
    twice: set[str] = set()
    became: dict[str, set[str]] = {}
    lines_of: dict[tuple[str, str], Any] = {}  # each reply's line, by its record and its id
    for log, prefix in ((COMMENTS, "m"), (SUGGESTIONS, "s"), (TASKS, "t")):
        try:
            lines = door.lines(quilt / log)
        except FileNotFoundError:
            continue
        held: dict[str, Any] = out.comments if prefix == "m" else out.suggestions if prefix == "s" else out.tasks
        for n, line in enumerate(lines, 1):
            if not line.strip():
                continue
            where = f"{log.as_posix()} line {n}"
            try:
                e = json.loads(line)
                fields = EVENTS[log].get(str(e.get("event"))) if isinstance(e, dict) else None
                if fields is None or not set(fields) <= set(e) <= {*fields, NAME, CLIENT, *ADDS.get((log, e["event"]), ())}:  # fmt: skip
                    raise ValueError("an unknown event or field")
                if e.get(FOR, PERSON) != PERSON and (e[FOR] != AGENTS or e["event"] != "filed"):
                    raise ValueError(f"a comment for {e[FOR]!r}, where only its filing makes one for agents")
                if not re.fullmatch(prefix + r"-[a-z2-7]{8}", e["id"]):
                    raise ValueError(f"a malformed id {e['id']!r}")
                rid, event = e["id"], e["event"]
                if event in ("filed", "asked") and (rid in held or rid in twice):
                    twice.add(rid)
                    held.pop(rid, None)
                    raise ValueError(f"{rid} filed twice; neither is placed or kept")
                if log == TASKS:
                    datetime.fromisoformat(e["time"])
                if event == "asked":
                    if e["by"] != PERSON:
                        raise ValueError(f"a task asked by {e['by']!r}, where the person alone asks one")
                    if e["kind"] != RUN and {SAYS, VALUES} & set(e):
                        raise ValueError("an unknown event or field")
                    asked = (_asked(e["record"], e[SAYS], e[VALUES]), e[VALUES]) if e["kind"] == RUN else ("", {})
                    out.tasks[rid] = Task(rid, e["time"], e["by"], e["document"], e["kind"], e["record"], False, *asked)
                elif event == "filed":
                    if {*e["on"]} - {ALIKE} not in ({*ON}, {*ON, *ON_PROOF}, {*ON, *ON_PROSE}):
                        raise ValueError("an unknown field in on")
                    on = _on(e["on"])
                    if log == COMMENTS:
                        span = tuple(e["span"]) if e["span"] is not None else None
                        comment = Comment(rid, e["time"], e["by"], e["document"], on, e["quote"], span, e["body"])
                        name, variant, to, called, client = (str(e.get(k, "")) for k in (NAME, VARIANT, FOR, AS, CLIENT))  # fmt: skip
                        out.comments[rid] = replace(comment, name=name, variant=variant, to=to or PERSON, called=called, client=client)  # fmt: skip
                    else:
                        out.suggestions[rid] = Suggestion(
                            rid, e["time"], e["by"], e["document"], on, e["old"], e["new"], e["at"], e["body"]
                        )
                        redoes, name, variant, client = (str(e.get(k, "")) for k in (REDOES, NAME, VARIANT, CLIENT))
                        out.suggestions[rid] = replace(out.suggestions[rid], redoes=redoes, name=name, variant=variant, client=client)  # fmt: skip
                elif rid in held and event == "replied":
                    filed = out.replies.setdefault(rid, {})
                    if REPLY in e and not REPLY_ID.fullmatch(e[REPLY]):
                        raise ValueError(f"a malformed id {e[REPLY]!r}")
                    said = _said(e, str(e.get(REPLY, len(filed))))
                    if said.id in filed:
                        if lines_of[rid, said.id] == e:
                            continue
                        raise ValueError(f"reply {said.id} of {rid} filed twice; the first stands")
                    filed[said.id], lines_of[rid, said.id] = said, e
                    r, theirs = held[rid], FOR in e or e["by"] == PERSON
                    if log == COMMENTS and theirs and r.resolved and not r.deleted and r.closing.by != PERSON:
                        r = _opened(r)
                    held[rid] = replace(r, thread=(*r.thread, said), **({"to": PERSON} if FOR in e else {}))
                elif rid in held and event == "withdrawn":
                    back = out.replies.get(rid, {}).get(str(e[REPLY]))
                    if back is None:
                        raise ValueError(f"withdrawn reply {e[REPLY]!r} of {rid}, which stands in no thread")
                    if back.by != e["by"] or (back.name != e.get(NAME, "") and not REPLY_ID.fullmatch(back.id)):
                        raise ValueError(f"withdrawn reply {e[REPLY]!r} of {rid}, which is another's, so it stands")
                    held[rid] = replace(held[rid], thread=tuple(x for x in held[rid].thread if x.id != back.id))
                elif rid in held and event in ("done", "declined"):
                    if held[rid].kind != RUN:
                        raise ValueError(f"{event} on {rid}, which is no run")
                    if held[rid].answer is None:  # the first stands, where two copies of a quilt are merged
                        held[rid] = replace(held[rid], ended=event, answer=_said(e))
                elif rid in held:
                    if log == SUGGESTIONS and event == "discarded" and e["by"] != PERSON and e.get(OPEN) is not True:
                        raise ValueError(f"{rid} discarded by an agent with no word that its document is one agents may write")  # fmt: skip
                    if log == COMMENTS and event == "resolved" and e["by"] != PERSON:
                        if not held[rid].agents and e.get(OPEN) is not True:
                            held[rid] = (
                                _opened(replace(held[rid], closing=_said(e))) if standing(held[rid]) else held[rid]
                            )
                            continue
                        if held[rid].resolved and held[rid].closing.by == PERSON:
                            continue
                    if UNIT in e:
                        if not (
                            isinstance(e[UNIT], list) and len(e[UNIT]) == 2 and all(isinstance(f, str) for f in e[UNIT])
                        ):
                            raise ValueError("a unit that is not two fingerprints")
                        became.setdefault(e[UNIT][0], set()).add(e[UNIT][1])
                    if not isinstance(e.get(EDITED, ""), str):
                        raise ValueError("a kept text that is not text")
                    sets = {"kept": e.get("act"), "edited": e.get(EDITED)} if event == "kept" else dict(_SETS[event])
                    decided = {"decided": e["time"] if event in ("kept", "resolved", "deleted", "discarded") else ""}
                    decided["decided_by"] = str(e.get(NAME, "")) if decided["decided"] else ""
                    sets |= {"closing": _said(e)} if event == "resolved" else {}
                    if prefix + event == "mreopened":
                        held[rid] = _opened(held[rid], _said(e))
                        continue
                    held[rid] = replace(held[rid], **sets, **(decided if prefix != "t" else {}))
                elif rid not in twice:
                    raise ValueError(f"{event} on {rid}, which was never filed")
            except (ValueError, KeyError, TypeError, AttributeError) as why:
                out.problems.append(f"{where}: {why}")
    for s in list(out.suggestions.values()):
        if s.redoes in out.suggestions:
            out.suggestions[s.redoes] = replace(out.suggestions[s.redoes], redone=s.id)

    def since(on: On) -> On:
        """`on` with each fingerprint loom's Keeps gave its unit after it was filed, Keep after Keep."""
        found, queue = [on.fingerprint], [on.fingerprint]
        while queue:
            for f in sorted(became.get(queue.pop(), ())):
                if f not in found:
                    found.append(f)
                    queue.append(f)
        return replace(on, since=tuple(found[1:]))

    out.comments = {k: replace(n, on=since(n.on)) for k, n in out.comments.items()}
    out.suggestions = {k: replace(s, on=since(s.on)) for k, s in out.suggestions.items()}
    return out


def _opened(r: Comment, by: Reply | None = None) -> Comment:
    """A comment open again, by the person's reopening (`by`) or by a word of theirs that a merge put after an agent's resolution: that resolution in its thread, and, reopened once resolved, the person's from then on."""
    id = f"closed-{sum(x.closed for x in r.thread)}"
    end = (replace(r.closing, id=id, closed=True),) if r.closing is not None and r.closing.by != PERSON else ()
    to = PERSON if by is not None and r.resolved else r.to
    return replace(r, resolved=False, deleted=False, decided="", decided_by="", closing=None, thread=(*r.thread, *end), to=to, reopened=by or r.reopened)  # fmt: skip


def _said(e: dict[str, Any], id: str = "") -> Reply:
    """A `replied` event, or a `resolved` one, as what it says; `id` a reply's own."""
    return Reply(e["by"], e["time"], str(e.get("body", "")), str(e.get(NAME, "")), id, str(e.get(AS, "")), client=str(e.get(CLIENT, "")))  # fmt: skip


def compiled(out: Path, document: str) -> Compiled | None:
    """The compile kept in `out` (`tex.Build.out`, or a run about to replace it), or None where it holds no PDF's sources and report; a note's text kept there (`seen`), whose report is empty.

    Parameters
    ----------
    out : Path
        The folder holding the compile's report and the sources it read (`.sources`).
    document : str
        The document, quilt-relative.

    Returns
    -------
    Compiled or None
    """
    sources, report = out / ".sources", out / f"{Path(document).stem}.loom"
    try:
        rep = _NONE if blocks.holds(document) else texreport.read(report)
        digest = hashlib.sha256()
        for f in sorted(p for p in sources.rglob("*") if p.is_file()):
            digest.update(f.relative_to(sources).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
        main = sources / Path(document).name
        if blocks.holds(document):
            return Compiled([], rep, digest.hexdigest()[:16], blocks.prose(_text(main), main.name))
        results = texsource.read(main, rep, sources)
        prose = texsource.prose(main, rep, results)
    except (OSError, ValueError):
        return None
    return Compiled(results, rep, digest.hexdigest()[:16], prose)


#: What a note has for TeX's report.
_NONE = texreport.Report([], [], [], {})


def _text(path: Path) -> str:
    """A note as it stands, its line ends and byte-order mark kept, as `door` reads it."""
    return path.read_bytes().decode("utf-8", errors="replace")


def seen(quilt: Path, document: str) -> Path:
    """The folder that stands for a note's last good compile, as `tex.Build.out` does for a paper's: its text as it is now, and where each of its records stands in it, carried there from the text loom read before.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        A Markdown or Org file of the quilt, quilt-relative.

    Returns
    -------
    Path
        A folder of loom's cache, for `place`, `keep` and the rest; a later text has another, so this one stays as it is while it is read. Records are carried on from a text only once it has stood for `SETTLED`, or one was filed on it: half a file, or an empty one, as an editor may leave for a moment, loses none.

    Raises
    ------
    OSError
        Where there is no such file.
    """
    path = quilt / document
    data, saved = path.read_bytes(), path.stat().st_mtime
    key = hashlib.sha256(str(quilt.resolve() / document).encode()).hexdigest()[:12]
    root, print = fence.cache_dir() / "notes" / f"{path.stem}-{key}", hashlib.sha256(data).hexdigest()[:16]
    with door.lock(quilt):
        (root / "texts").mkdir(parents=True, exist_ok=True)
        kept = sorted((root / "texts").iterdir(), key=lambda f: int(f.name.partition("-")[0]))
        base = next((f for f in kept if f.name == _read(root / "base")), None)
        last = kept[-1] if kept else None
        if last is not None and last != base and not last.name.endswith(print):
            stood = saved - float(_read(last / "saved") or 0) >= SETTLED and _worded(last, document)
            base = _base(root, last) if stood or _filed(quilt, document, last) else base
        out = next((f for f in kept if f.name.endswith(print) and (f == base or _read(f / "from") == (base or root).name)), None)  # fmt: skip
        if out is None:
            out = root / "texts" / f"{time.time_ns()}-{print}"
            part = root / "part"
            shutil.rmtree(part, ignore_errors=True)
            (part / ".sources").mkdir(parents=True)
            (part / ".sources" / path.name).write_bytes(data)
            (part / "from").write_text((base or root).name, encoding="utf-8")
            (part / "saved").write_text(str(saved), encoding="utf-8")
            carry(quilt, document)(base, part)
            part.rename(out)
            for f in kept[:-3]:
                if f != base:
                    shutil.rmtree(f, ignore_errors=True)
        settled = time.time() - saved >= SETTLED and _worded(out, document)
        if out != base and (settled or _filed(quilt, document, out)):
            _base(root, out)
    return out


def filed_on_notes(quilt: Path) -> dict[str, Path]:
    """Each Markdown or Org file of the quilt that a record was filed on and that is still there, with the folder that stands for it (`seen`)."""
    logs = read(quilt)
    every: list[Comment | Suggestion] = [*logs.comments.values(), *logs.suggestions.values()]
    named = {r.document for r in every if blocks.holds(r.document)}
    here = [d for d in sorted(named) if (quilt / d).is_file() and (quilt / d).resolve().is_relative_to(quilt.resolve())]
    outs = {}
    for d in here:
        # an editor that replaces the file may leave none for a moment
        with contextlib.suppress(FileNotFoundError):
            outs[d] = seen(quilt, d)
    return outs


def _base(root: Path, out: Path) -> Path:
    """Have a note's records carried on from `out`, which it returns."""
    (root / "base.part").write_text(out.name, encoding="utf-8")
    (root / "base.part").replace(root / "base")
    return out


def _read(path: Path) -> str:
    """A small file of loom's cache, '' where there is none."""
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _worded(out: Path, document: str) -> bool:
    """Whether `out` holds a note with words in it, which an editor part-way through a save may not leave."""
    now = compiled(out, document)
    return now is not None and bool(now.prose.paragraphs)


def _filed(quilt: Path, document: str, out: Path) -> bool:
    """Whether a record was filed on the very text `out` holds."""
    now = compiled(out, document)
    return now is not None and any(r.on.version == now.version for r in _open(read(quilt), document))


def current(quilt: Path, document: str, out: Path, now: Compiled) -> Compiled:
    """The document as its source stands now, read against the last good compile, its version ''.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).
    now : Compiled
        The compile kept there (`compiled`).

    Returns
    -------
    Compiled
    """
    main, sources = quilt / document, out / ".sources"
    if blocks.holds(document):
        try:
            text = _text(main)
        except (
            FileNotFoundError
        ):  # an editor that replaces the file may leave none for a moment: the text last read stands
            text = _text(sources / main.name)
        return Compiled([], now.report, "", blocks.prose(text, main.name))
    results = texsource.read(main, now.report, sources)
    return Compiled(results, now.report, "", texsource.prose(main, now.report, results, sources))


def file_comment(
    quilt: Path,
    document: str,
    at: Compiled,
    unit: str,
    body: str,
    *,
    quote: str = "",
    span: tuple[int, int] | None = None,
    variant: str = "",
    by: str,
    to: str = PERSON,
    called: str = "",
) -> Comment:
    """File a comment on a result, a proof or a paragraph of the last good compile.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    at : Compiled
        The last good compile.
    unit : str
        What it is on, as `Compiled.unit` takes it.
    body : str
        What the comment says; '' for a highlight.
    quote : str, default ''
        The words chosen, as source; '' for the unit whole.
    span : tuple of int, optional
        Where `quote` stands in the unit's text; default its one place there.
    variant : str, default ''
        The id of one of the quilt's variants for comments; '' for none.
    by : str
        Who files it.
    to : str, default PERSON
        Whom it is for: `PERSON`, or `AGENTS` for one an agent files for agents, which an agent may resolve.
    called : str, default ''
        What an agent calls itself (`AS`).

    Returns
    -------
    Comment
        As appended to the log.

    Raises
    ------
    Refused
        Where it says nothing, the unit does not hold the quote where it says, or holds it more than once and no span says which, the quilt has no such variant for comments, or `called` is no name of one line within `CALLED` characters.
    """
    text = _unit(at, unit).text
    self_ = _called(called)
    _variant(quilt, "comment", variant)
    if not body.strip() and not quote.strip():
        raise Refused("says-nothing", "a comment with no words and no quote says nothing")
    if quote and span is None and text.count(quote) == 1:
        span = (text.index(quote), text.index(quote) + len(quote))
    if quote and (span is None or not 0 <= span[0] < span[1] <= len(text) or text[span[0] : span[1]] != quote):
        raise Refused(
            "not-there",
            f"the statement does not hold the quote once, or where its span says ({text.count(quote)} found)",
        )
    entry = {
        "quote": quote,
        "span": list(span) if quote and span else None,
        "body": body,
        **({VARIANT: variant} if variant else {}),
        **({FOR: AGENTS} if to == AGENTS else {}),
        **self_,
    }
    filed = _file(quilt, COMMENTS, "m", document, at, unit, by, entry)
    return read(quilt).comments[filed]


def file_suggestion(
    quilt: Path,
    document: str,
    at: Compiled,
    unit: str,
    old: str,
    new: str,
    *,
    offset: int | None = None,
    body: str = "",
    redoes: str = "",
    variant: str = "",
    by: str,
) -> Suggestion:
    """File a suggestion on a result, a proof or a paragraph of the last good compile: its exact old text, standing once there, to become `new`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    at : Compiled
        The last good compile.
    unit : str
        What it is on, as `Compiled.unit` takes it.
    old : str
        The text to replace, as source.
    new : str
        Its replacement.
    offset : int, optional
        Where `old` stands in the unit's text; default its one place there.
    body : str, default ''
        Why, in words.
    redoes : str, default ''
        The pending suggestion it replaces, which the person asked to redo (`ask`), or in whose thread their reply waits on an agent (`Records.answering`); filing it retires that one (`Suggestion.redone`), which closes the task.
    variant : str, default ''
        The id of one of the quilt's variants for suggestions; '' for none.
    by : str
        Who files it.

    Returns
    -------
    Suggestion
        As appended to the log.

    Raises
    ------
    Refused
        Where `old` is empty or `new` the same, the unit does not hold `old` exactly once, at `offset` where given, `redoes` is no pending suggestion of this document with a redo asked or a reply waiting (`no-such-record`, `not-now`, `another-document`, `no-task`), or the quilt has no such variant for suggestions.
    """
    text = _unit(at, unit).text
    _variant(quilt, "suggestion", variant)
    if not old or new == old:
        raise Refused("says-nothing", "a suggestion whose old text is empty or whose new text is the same says nothing")
    if text.count(old) != 1 or (offset is not None and text[offset : offset + len(old)] != old):
        raise Refused(
            "not-there", f"the old text stands {text.count(old)} times in the statement, not once at its place"
        )
    entry = {"old": old, "new": new, "at": text.index(old), "body": body, **({REDOES: redoes} if redoes else {})}
    entry |= {VARIANT: variant} if variant else {}
    with door.lock(quilt):
        logs = read(quilt)
        if redoes:
            _redoable(logs, redoes, document)
        filed = _file(quilt, SUGGESTIONS, "s", document, at, unit, by, entry)
    return read(quilt).suggestions[filed]


def _redoable(logs: Records, sid: str, document: str) -> None:
    """Refuse a suggestion filed to replace `sid` unless `sid` is pending on `document` and the person asked for it to be redone or waits on an agent's answer in its thread.

    Each refusal names what stands in the way, so an agent knows whether to reply instead, or to file afresh.
    """
    s = logs.suggestions.get(sid)
    if s is None:
        raise Refused("no-such-record", f"loom holds no suggestion {sid}")
    if not s.pending:
        state = "kept it" if s.kept else "discarded it" if s.discarded else f"has it redone as {s.redone}"
        raise Refused("not-now", f"{sid} is no longer pending: the person {state} already")
    if s.document != document:
        raise Refused("another-document", f"{sid} is on {s.document}, not {document}")
    if logs.asked(sid) is None and logs.answering(sid) is None:
        raise Refused("no-task", f"the person has not asked for {sid} to be redone, nor is their reply in its thread waiting on an agent; answer them with loom comment --reply {sid} instead")  # fmt: skip


def place(quilt: Path, document: str, out: Path) -> tuple[Compiled | None, dict[str, Spot]]:
    """Where each comment and each suggestion not kept stands in the last good compile.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).

    Returns
    -------
    tuple of Compiled or None, and dict of str to Spot
        The compile, None before one, and each record's spot by its id.
    """
    now = compiled(out, document)
    if now is None:
        return None, {}
    carried = _load(out / PLACED, now.version)
    return now, {r.id: _spot(r, now, carried) for r in _open(read(quilt), document)}


def found(quilt: Path, document: str, out: Path) -> tuple[Compiled | None, dict[str, Spot]]:
    """Where each comment and each suggestion stands in the document's source as it is now, carried there from the last good compile.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).

    Returns
    -------
    tuple of Compiled or None, and dict of str to Spot
        The source read against that compile (`current`), None before one, and each record's spot there by its id.

    See Also
    --------
    place : the same in the last good compile, as its PDF shows them.
    """
    now, spots = place(quilt, document, out)
    if now is None:
        return None, {}
    later = current(quilt, document, out, now)
    return later, _carry(_open(read(quilt), document), now, spots, later)


def carry(quilt: Path, document: str) -> Callable[[Path | None, Path], None]:
    """The hook a build calls with its last good output (None before one) and the run about to replace it: every record is carried from the one to the other, and where each stands is written beside the run's sources.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.

    Returns
    -------
    callable
        For `tex.Build`'s `carry`.
    """

    def hook(old: Path | None, new: Path) -> None:
        after = compiled(new, document)
        if after is None or not any((quilt / log).is_file() for log in EVENTS):
            return
        with door.lock(quilt):
            records = _open(read(quilt), document)
        before = compiled(old, document) if old is not None and records else None
        moved = _carry(records, before, _load(old / PLACED, before.version) if old and before else {}, after)
        spots = {k: {"state": s.state, "statement": s.statement, "span": s.span, ALIKE: s.alike} for k, s in moved.items()}  # fmt: skip
        (new / PLACED).write_text(json.dumps({"version": after.version, "records": spots}), encoding="utf-8")

    return hook


def keep(quilt: Path, document: str, out: Path, id: str, *, by: str, new: str | None = None) -> str:
    """Keep a suggestion: write its new text, or the person's edit of it, into the person's file in place of its old, where the old stands once at its place in the source as it is now; its event names the fingerprint of the result's statement or the paragraph it changed, before and after (`UNIT`), and the person's text where it differs from the agent's (`EDITED`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).
    id : str
        The suggestion.
    by : str
        Who keeps it.
    new : str, optional
        The person's text in place of the agent's new text; '' deletes the old text. Default the agent's.

    Returns
    -------
    str
        The Keep's act, in the door's journal.

    Raises
    ------
    Refused
        Where there is no such suggestion, it is kept, stale, on a label two results carry, or the door refuses.
    """
    with door.lock(quilt):
        s = _reconciled(quilt, by).suggestions.get(id)
        if s is None or s.document != document:
            raise Refused("no-such-record", f"loom holds no such suggestion on {document}")
        if s.kept:
            raise Refused("kept", "this edit is kept already")
        if not s.pending:
            raise Refused("closed", "this edit was discarded, or an agent redid it")
        now = compiled(out, document)
        if now is None:
            raise Refused("no-compile", f"no compile of {document} has made a PDF yet")
        spot = _spot(s, now, _load(out / PLACED, now.version))
        later = current(quilt, document, out, now)
        got = _carry([s], now, {s.id: spot}, later)[s.id] if spot.state == "placed" else spot
        u = later.unit(got.statement) if got.state == "placed" and got.span is not None else None
        if got.state == "ambiguous":
            raise Refused("ambiguous", "what it was filed on stands, or stood, more than once, so loom cannot tell which it was and it cannot be kept")  # fmt: skip
        if u is None or got.span is None:
            raise Refused("stale", "its old text no longer stands once at its place, so it cannot be kept")
        r = u.result
        if r is not None and r.label and sum(r.label in x.labels for x in later.results) > 1:
            raise Refused("conflicted", f"two results carry the label {r.label}; keep it once one of them goes")
        text = s.new if new is None else new
        try:
            act = door.keep(quilt, (Path(document).parent / u.file).as_posix(), u.offset + got.span[0], s.old, text, id)
        except door.Refused as no:
            raise Refused("refused", str(no)) from None
        a, b = got.span
        prints = (texsource.fingerprint(u.text), texsource.fingerprint(u.text[:a] + text + u.text[b:]))
        moved: dict[str, Any] = {UNIT: list(prints)} if u.proof is None and prints[0] != prints[1] else {}
        moved |= {EDITED: text} if text != s.new else {}
        door.append(quilt / SUGGESTIONS, {**_event(id, "kept", by, act), **moved})
        return act


def undo(quilt: Path, id: str, *, by: str) -> str:
    """Take a kept suggestion back out of the person's file, from the door's journal.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The suggestion.
    by : str
        Who undoes it.

    Returns
    -------
    str
        The undo's act, in the door's journal.

    Raises
    ------
    Refused
        Where there is no such suggestion, it is not kept, or the door refuses (`door.undo`).
    """
    with door.lock(quilt):
        s = _reconciled(quilt, by).suggestions.get(id)
        if s is None:
            raise Refused("no-such-record", "loom holds no such suggestion")
        if not s.kept:
            raise Refused("not-kept", "this edit is not kept, so nothing is left to undo")
        try:
            act = door.undo(quilt, s.kept)
        except door.Refused as no:
            raise Refused("refused", str(no)) from None
        door.append(quilt / SUGGESTIONS, _event(id, "undone", by, act))
        return act


def act(quilt: Path, id: str, event: str, *, by: str) -> None:
    """Record one of the person's acts on a record as an event in its log; the person's file is never touched.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The comment, suggestion or task.
    event : str
        `resolved` or `deleted` for an open comment, `reopened` for one resolved, or deleted within `RECENT`; `discarded` for a pending suggestion, `reopened` for a discarded one; `dropped` for an open task.
    by : str
        Who acts.

    Raises
    ------
    Refused
        `no-such-record` where there is none; `not-now` where the record does not stand so that the act applies.
    """
    with door.lock(quilt):
        logs = read(quilt)
        r: Comment | Suggestion | Task | None = logs.comments.get(id) or logs.suggestions.get(id) or logs.tasks.get(id)
        if r is None:
            raise Refused("no-such-record", "loom holds no such comment, suggestion or task")
        open_ = isinstance(r, Comment) and not (r.resolved or r.deleted)
        recent = isinstance(r, Comment) and r.decided >= (datetime.now(UTC) - RECENT).isoformat(timespec="seconds")
        applies = {
            "resolved": open_,
            "deleted": open_,
            "reopened": (isinstance(r, Comment) and (r.resolved or (r.deleted and recent)))
            or (isinstance(r, Suggestion) and r.discarded),
            "discarded": isinstance(r, Suggestion) and r.pending,
            "dropped": isinstance(r, Task)
            and (
                logs.asked(r.record) is r
                if r.kind == "redo"
                else logs.answering(r.record) is r
                if r.kind == "reply"
                else not r.dropped and r.answer is None
            ),
        }
        if not applies.get(event):
            raise Refused("not-now", _not_now(r, logs, event))
        log = COMMENTS if isinstance(r, Comment) else SUGGESTIONS if isinstance(r, Suggestion) else TASKS
        door.append(quilt / log, _event(id, event, by))


def resolve_own(quilt: Path, id: str, why: str, *, by: str, called: str = "") -> None:
    """Resolve, as an agent, a comment for agents (`Comment.agents`) or one on a document agents may write (`quiltfile.keeps`), saying why; the person resolves any comment by `act`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The comment.
    why : str
        What was done about it, or why nothing need be, which the person reads in Review under Decided.
    by : str
        Who resolves it, an agent.
    called : str, default ''
        What the agent calls itself (`AS`).

    Raises
    ------
    Refused
        `says-nothing` with no reason; `no-such-record`; `not-now` where it is resolved or deleted already; `not-yours` where it is not for agents and its document is kept from them, as the logs and the settings stand once the lock is held, so that a reply of the person's logged first wins.
    """
    if not why.strip():
        raise Refused("says-nothing", "a resolution says why: the person reads it under Decided")
    self_ = _called(called)
    with door.lock(quilt):
        logs = read(quilt)
        r = logs.comments.get(id)
        if r is None:
            edit = id in logs.suggestions
            raise Refused("no-such-record", f"{id} is a suggestion, which the person keeps or discards" if edit else "loom holds no such comment")  # fmt: skip
        if not standing(r):
            raise Refused("not-now", _not_now(r, logs, "resolved"))
        kept = None if r.agents else quiltfile.keeps(quilt, quilt / r.document)
        if not r.agents and kept is not None:
            whose = "the person filed it" if r.by == PERSON else "the person has written in its thread" if any(x.by == PERSON for x in r.thread) else "the person reopened it" if r.reopened else "it is for the person"  # fmt: skip
            raise Refused("not-yours", f"{id} is the person's to resolve, since {whose} and {r.document} is kept from agents by {kept}")  # fmt: skip
        door.append(quilt / COMMENTS, {**_event(id, "resolved", by), "body": why, **({} if r.agents else {OPEN: True}), **self_})  # fmt: skip


def discard_own(quilt: Path, id: str, why: str, *, by: str, called: str = "") -> None:
    """Discard, as an agent, a pending suggestion on a document agents may write (`quiltfile.keeps`), saying why in its thread; Keep and Undo stay the person's, and the person reopens a discarded one by `act`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The suggestion.
    why : str
        Why it is dropped, filed as a reply in its thread before the discard, which the person reads on its card and under Decided.
    by : str
        Who discards it, an agent.
    called : str, default ''
        What the agent calls itself (`AS`).

    Raises
    ------
    Refused
        `says-nothing` with no reason; `no-such-record`; `not-now` where it is kept, discarded or redone already; `not-yours` where its document is kept from agents, as the settings stand once the lock is held.
    """
    if not why.strip():
        raise Refused("says-nothing", "a discard says why: the person reads it in the suggestion's thread")
    self_ = _called(called)
    with door.lock(quilt):
        logs = read(quilt)
        s = logs.suggestions.get(id)
        if s is None:
            raise Refused("no-such-record", f"{id} is a comment, which an agent resolves, not discards" if id in logs.comments else "loom holds no such suggestion")  # fmt: skip
        if not s.pending:
            raise Refused("not-now", _not_now(s, logs, "discarded"))
        if (kept := quiltfile.keeps(quilt, quilt / s.document)) is not None:
            raise Refused("not-yours", f"{id} is the person's to discard, since {s.document} is kept from agents by {kept}")  # fmt: skip
        reply(quilt, id, why, by=by, called=called)
        door.append(quilt / SUGGESTIONS, {**_event(id, "discarded", by), OPEN: True, **self_})


def _called(name: str) -> dict[str, str]:
    """What an agent calls itself as an event's field, nothing for ''; refused where it is no one line of printing characters within `CALLED`."""
    name = name.strip()
    if len(name) > CALLED or not name.isprintable():
        raise Refused("bad-name", f"a name is one line of at most {CALLED} characters")
    return {AS: name} if name else {}


def reply(
    quilt: Path, id: str, body: str, *, by: str, to: str = "", called: str = "", reopen: bool = False, key: str = ""
) -> str:
    """Reply in the flat thread of comment or suggestion `id`, while it is open; the person's reply in a thread an agent has spoken in asks an agent to answer it, a task of kind `reply` in `TASKS`, unless one waits already.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The comment or the suggestion.
    body : str
        What the reply says.
    by : str
        Who replies.
    to : str, default ''
        `PERSON` to pass a comment to the person with this reply, so that it is theirs whatever becomes of their own replies.
    called : str, default ''
        What an agent calls itself (`AS`).
    reopen : bool, default False
        Whether to reopen a resolved comment first, as the person who was writing while an agent resolved it does.
    key : str, default ''
        The reply's own id (`REPLY_ID`), the same each time one reply is sent again, so that it is filed once; '' draws one.

    Returns
    -------
    str
        The task's id, '' where none was asked; of a reply filed already, that of the task waiting on it.

    Raises
    ------
    Refused
        `says-nothing` for a reply with no words; `bad-name`; `no-such-record`; `not-now` where the record is resolved, deleted, kept, discarded or redone, or the reply was filed and taken back.
    ValueError
        Where `key` is no reply's id.
    """
    if key and not REPLY_ID.fullmatch(key):
        raise ValueError(f"a malformed id {key!r}")
    if not body.strip():
        raise Refused("says-nothing", "a reply with no words says nothing")
    self_ = _called(called)
    with door.lock(quilt):
        logs = read(quilt)
        r: Comment | Suggestion | None = logs.comments.get(id) or logs.suggestions.get(id)
        if r is None:
            raise Refused("no-such-record", "loom holds no such comment or suggestion")
        filed = logs.replies.get(id, {})
        if key in filed:
            if not any(x.id == key for x in r.thread):
                raise Refused("not-now", "this reply was sent and taken back already")
            return task.id if (task := logs.answering(id)) else ""
        if reopen and isinstance(r, Comment) and r.resolved and not r.deleted:
            door.append(quilt / COMMENTS, _event(id, "reopened", by))
            r = read(quilt).comments[id]
        if not standing(r):
            kind, state = ("comment", "resolved" if r.resolved else "deleted") if isinstance(r, Comment) else ("suggestion", "kept" if r.kept else "discarded" if r.discarded else "redone")  # fmt: skip
            raise Refused("not-now", f"this {kind} is {state}, so no one would read a reply")
        passes = {FOR: PERSON} if to == PERSON and isinstance(r, Comment) else {}
        door.append(quilt / (COMMENTS if isinstance(r, Comment) else SUGGESTIONS), {**_event(id, "replied", by), "body": body, REPLY: key or door.draw("r", filed), **passes, **self_})  # fmt: skip
        if by != PERSON or not spoken(r) or logs.answering(id) is not None:
            return ""
        made = door.draw("t", logs.tasks)
        door.append(quilt / TASKS, {**_event(made, "asked", by), "document": r.document, "kind": "reply", "record": id})
        return made


def withdraw(quilt: Path, id: str, key: str, *, by: str) -> None:
    """Take back reply `key` of record `id`'s thread, a `withdrawn` event; the task it asked of an agent, where no reply of theirs is left waiting for an answer, is dropped with it. One taken back already stays so, and nothing is written.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The comment or the suggestion.
    key : str
        The reply's own id (`Reply.id`).
    by : str
        Who takes it back, who must have written it.

    Raises
    ------
    Refused
        `no-such-record` where the record holds no reply of that id, or it is not `by`'s.
    """
    with door.lock(quilt):
        logs = read(quilt)
        r: Comment | Suggestion | None = logs.comments.get(id) or logs.suggestions.get(id)
        filed = logs.replies.get(id, {}).get(key) if REPLY_ID.fullmatch(key) else None
        if (
            r is None
            or filed is None
            or filed.by != by
            or (
                by == PERSON
                and coauthors.current.get()
                and (filed.name != person.name() if filed.name else bool(coauthors.scope()))
            )
        ):
            raise Refused("no-such-record", "this thread holds no such reply of yours")
        if not any(x.id == key for x in r.thread):
            return
        task = logs.answering(id)
        door.append(quilt / (COMMENTS if isinstance(r, Comment) else SUGGESTIONS), {**_event(id, "withdrawn", by), REPLY: key})  # fmt: skip
        if task is not None and read(quilt).answering(id) is None:
            door.append(quilt / TASKS, _event(task.id, "dropped", by))


def _not_now(r: Comment | Suggestion | Task, logs: Records, event: str) -> str:
    """Why an act does not apply to `r` as it stands, in the person's words, naming no id."""
    if isinstance(r, Comment) and r.deleted:
        return (
            "this comment was deleted over seven days ago, so it stays deleted"
            if event == "reopened"
            else "this comment is deleted already"
        )
    if isinstance(r, Comment):
        return "this comment is resolved already" if r.resolved else "this comment is open already"
    s = logs.suggestions.get(r.record) if isinstance(r, Task) else r
    if s is not None and s.redone:
        return "an agent already redid this edit"
    if isinstance(r, Task) and r.dropped:
        return "this task was dropped already"
    if isinstance(r, Task) and r.ended:
        return f"an agent {'did' if r.ended == 'done' else 'declined'} this run already"
    if s is not None and (s.kept or s.discarded):
        return "this edit is kept already" if s.kept else "this edit is discarded already"
    return "this edit waits for you already" if isinstance(r, Suggestion) else "this task is closed"


def ask(quilt: Path, document: str, out: Path, id: str, *, by: str) -> str:
    """Ask an agent to redo a stale suggestion: a task in `TASKS`, closed by the suggestion an agent files to replace it, or dropped by the person.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).
    id : str
        The suggestion, stale in the last good compile.
    by : str
        Who asks.

    Returns
    -------
    str
        The task's id.

    Raises
    ------
    Refused
        Where there is no such pending suggestion, an open task asks for it already, it is not stale, or its new text already stands (`made`).
    """
    with door.lock(quilt):
        logs = read(quilt)
        s = logs.suggestions.get(id)
        if s is None or s.document != document or not s.pending:
            raise Refused("no-such-record", f"loom holds no such edit waiting on {document}")
        if logs.asked(id) is not None:
            raise Refused("asked", "an agent is asked to redo this edit already")
        now, spots = place(quilt, document, out)
        spot = spots.get(id, Spot("removed"))
        if spot.state != "stale":
            raise Refused("not-stale", "only a stale suggestion is redone; this one stands where it can be kept")
        if now is not None and made(s, spot, now, cache(lambda: current(quilt, document, out, now))):
            raise Refused("made", "its new text already stands in the source, so nothing is left to redo")
        task = door.draw("t", logs.tasks)
        door.append(quilt / TASKS, {**_event(task, "asked", by), "document": document, "kind": "redo", "record": id})
        return task


def run(quilt: Path, file: str, says: str, values: dict[str, str], *, by: str) -> str:
    """File what an HTML file of the quilt asked for as a task of kind `run`, the person having read it whole; no command files one.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    file : str
        The HTML file, quilt-relative.
    says : str
        What it asks for, in its own words.
    values : dict of str to str
        Each value it names, as text.
    by : str
        Who files it.

    Returns
    -------
    str
        The task's id.

    Raises
    ------
    Refused
        `bad-run` where it says nothing, or a text, the file's path among them, is longer than `LONGEST` or holds what does not show, or there are more values than `MOST`.
    """
    try:
        _asked(file, says, values)
    except ValueError as no:
        raise Refused("bad-run", str(no)) from None
    with door.lock(quilt):
        made = door.draw("t", read(quilt).tasks)
        door.append(quilt / TASKS, {**_event(made, "asked", by), "document": "", "kind": RUN, "record": file, SAYS: says, VALUES: values})  # fmt: skip
        return made


def _asked(file: Any, says: Any, values: Any) -> str:
    """A run's words, where they, its file's path and its values are what one may hold; ValueError, saying what is wrong, where they are not."""
    if not isinstance(values, dict) or len(values) > MOST:
        raise ValueError(f"a run names at most {MOST} values")
    for what, text in (
        ("file", file),
        ("words", says),
        *(("name", k) for k in values),
        *(("value", v) for v in values.values()),
    ):
        if not isinstance(text, str) or len(text) > LONGEST[what] or (what != "value" and not text.strip()):
            raise ValueError(f"a run's {what} {'are' if what == 'words' else 'is'} text of at most {LONGEST[what]} characters")  # fmt: skip
        if not text.isprintable() or _UNSEEN.search(text):
            raise ValueError("a run's file, words, names and values are each one line of characters that show")
    return str(says)


def close(quilt: Path, id: str, event: str, says: str, *, by: str) -> None:
    """Close, as an agent, a run the person filed, saying what came of it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The task.
    event : str
        `done` or `declined`.
    says : str
        What came of it, or why it was not done, which the person reads in Review under Decided.
    by : str
        Who closes it, an agent.

    Raises
    ------
    Refused
        `says-nothing` with no words; `no-such-record`; `not-a-run`, where what the task asks for closes it; `not-now` where the person dropped it or an agent closed it, as the log stands once the lock is held.
    """
    if not says.strip():
        raise Refused("says-nothing", "an answer says what came of the run: the person reads it under Decided")
    with door.lock(quilt):
        logs = read(quilt)
        t = logs.tasks.get(id)
        if t is None:
            raise Refused("no-such-record", f"loom holds no task {id}")
        if t.kind != RUN:
            raise Refused("not-a-run", f"{id} is no run, and only what it asks for closes it")
        if not t.running:
            raise Refused("not-now", "the person dropped this run" if t.dropped else _not_now(t, logs, event))
        door.append(quilt / TASKS, {**_event(id, event, by), "body": says})


def _file(
    quilt: Path, log: Path, prefix: str, document: str, at: Compiled, unit: str, by: str, fields: dict[str, Any]
) -> str:
    """Append a `filed` event under the lock, its id drawn from what the logs hold; `on` names the unit as `ON` says (`names`)."""
    on = names(at, unit)
    with door.lock(quilt):
        records = read(quilt)
        rid = door.draw(prefix, {*records.comments, *records.suggestions})
        door.append(quilt / log, {**_event(rid, "filed", by), "document": document, "on": on, **fields})
    return rid


def names(at: Compiled, unit: str) -> dict[str, Any]:
    """What names the unit `unit` of `at` so that a later compile finds it again, as a record keeps it under `on` (`On`)."""
    u = _unit(at, unit)
    if u.result is not None:
        r, i = u.result, int(unit.partition("/")[0])
        on: dict[str, Any] = {"version": at.version, "statement": i, "env": r.env, "label": r.label}
        on |= {"fingerprint": r.fingerprint, "file": u.file, **({"proof": u.proof} if u.proof is not None else {})}
    else:
        j, h = int(unit[1:]), u.heading
        g = at.prose.paragraphs[j]
        on = {"version": at.version, "statement": j, "env": "prose", "label": "", "fingerprint": g.fingerprint}
        on |= {"file": g.file, "section": [h.name, h.label, h.title] if h else ["", "", ""]}
        on["paragraph"] = sum(x.section == g.section for x in at.prose.paragraphs[:j])
    own = unit.partition("/")[0]
    others = [k for k in _alike(u.result is None, on["env"], {on["fingerprint"]}, at) if k != own]
    return {**on, **({ALIKE: _places(at, [own, *others])} if others else {})}


def _on(named: dict[str, Any]) -> On:
    """What `names` gave, as a log or the viewer gives it back."""
    section, alike = named.get("section"), named.get(ALIKE, ())
    return On(**{**named, "section": tuple(section) if section else None, ALIKE: tuple((s, n) for s, n in alike)})


def chosen(at: Compiled, unit: str, span: tuple[int, int] | None) -> dict[str, Any]:
    """What names words chosen in `at`, the span `span` of the unit `unit` or the whole of it for None, so that `again` finds them in a later compile."""
    print = texsource.fingerprint(_unit(at, unit).text)
    return {"on": names(at, unit), "print": print, "quote": _unit(at, unit).text[slice(*span or (0, 0))], "span": span}


def again(at: Compiled, was: dict[str, Any]) -> tuple[str, tuple[int, int] | None]:
    """The unit of `at` that words chosen in an earlier compile stand in (`chosen`), and their span in its text, None for the unit whole.

    Raises
    ------
    Refused
        Where that unit is gone or could be one of several, no longer holds the words once as they were, or, chosen whole, reads otherwise than it did.
    """
    quote, on = str(was["quote"]), replace(_on(was["on"]), since=())
    u = at.unit(_found(on, at, on.alike))
    if u is None:
        raise Refused("moved", "a save since you chose these words changed or removed the passage they stood in")
    same = texsource.fingerprint(u.text) == was["print"]
    if same and (not quote or u.text[slice(*was["span"])] == quote):
        return u.key, (int(was["span"][0]), int(was["span"][1])) if quote else None
    if not quote or u.text.count(quote) != 1:
        raise Refused("moved", f"a save since you chose these words changed them in {resolve.named(u)}")
    return u.key, (u.text.index(quote), u.text.index(quote) + len(quote))


def made(s: Suggestion, spot: Spot, now: Compiled, later: Callable[[], Compiled]) -> bool:
    """Whether a suggestion still pending and stale at `spot` of the last good compile `now` has its new text standing in the source as it is now (`current`, which `later` gives), so nothing is left to redo (`Suggestion.made`)."""
    if not s.pending or spot.state != "stale":
        return False
    u = later().unit(_carry([s], now, {s.id: spot}, later())[s.id].statement)
    return u is not None and s.made(u.text)


def _event(rid: str, event: str, by: str, act: str | None = None) -> dict[str, Any]:
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    return {"id": rid, "event": event, "time": stamp, **signed(by), **({"act": act} if act is not None else {})}


def signed(by: str) -> dict[str, str]:
    """An event's `by`, and beside it the person's name where `by` is the person and they have given one, or an agent's client (`CLIENT`).

    Every event the person files or acts by carries their name, read from their own settings at that moment (`person.name`); an agent's its client where a variable names it.
    """
    name = person.name() if by == PERSON else ""
    client = "" if by == PERSON else next((c for m, c in CLIENTS.items() if os.environ.get(m)), "")
    return {"by": by, **({NAME: name} if name else {}), **({CLIENT: client} if client else {})}


def _variant(quilt: Path, kind: str, variant: str) -> None:
    """Refuse `variant` where it is no id of the quilt's variants for `kind`; '' is none, and always allowed."""
    there = quiltfile.read(quilt).settings["variants"]
    if variant and there.get(variant, {}).get("kind") != kind:
        named = ", ".join(v["name"] for v in there.values() if v["kind"] == kind) or "none"
        raise Refused(
            "no-such-variant", f"this quilt has no variant {variant} for {kind}s; its variants for them: {named}"
        )


def _unit(at: Compiled, key: str) -> Unit:
    if (u := at.unit(key)) is None:
        raise Refused("no-such-result", "the last good compile has no such result, proof or paragraph")
    return u


def _open(records: Records, document: str) -> list[Comment | Suggestion]:
    """The document's records, each carried from compile to compile whatever its state, so a reopened comment and an undone Keep stand where they stood."""
    return [
        *(n for n in records.comments.values() if n.document == document),
        *(s for s in records.suggestions.values() if s.document == document),
    ]


def _reconciled(quilt: Path, by: str) -> Records:
    """The logs, once each Keep and undo the journal holds as done has its event there; one cut short between the two has its event now. The caller holds the lock."""
    door.settle(quilt)
    records = read(quilt)
    for act in door.acts(quilt):
        s = records.suggestions.get(act.record)
        if s is None or act.state != "done":
            continue
        if act.kind == "keep" and not act.undone and s.kept != act.act:
            edited = {EDITED: act.new} if act.new.replace("\r\n", "\n") != s.new.replace("\r\n", "\n") else {}
            door.append(quilt / SUGGESTIONS, {**_event(s.id, "kept", by, act.act), **edited})
        elif act.kind == "undo" and s.kept == act.undoes:
            door.append(quilt / SUGGESTIONS, _event(s.id, "undone", by, act.act))
        else:
            continue
        records = read(quilt)
    return records


def _carry(
    records: list[Comment | Suggestion], before: Compiled | None, carried: dict[str, Spot], after: Compiled
) -> dict[str, Spot]:
    """Each record moved from `before` to `after` through `anchoring.place`; one placed in no earlier compile, or that this one loses, is found in `after` on its own (`_spot`), by the places of the units that read as its own did in `before`, or in the last compile that had it."""
    moved: dict[str, Spot] = {}
    if before is not None:
        notes, edits, whole = [], [], set()
        for r in records:
            spot = _spot(r, before, carried)
            if (key := spot.statement) is None:
                continue
            if isinstance(r, Comment):
                notes.append(anchoring.Comment(r.id, key, r.quote, spot.span))
            elif spot.state == "placed" and spot.span is not None:
                edits.append(anchoring.Edit(r.id, key, r.old, r.new, spot.span[0]))
            else:  # a stale suggestion keeps to its statement, beside which it is listed
                notes.append(anchoring.Comment(r.id, key))
                whole.add(r.id)
        for rid, p in anchoring.place(_layers(before), _layers(after), notes, edits).items():
            moved[rid] = Spot("stale" if rid in whole and p.statement is not None else p.state, p.statement, p.span)
    spots = {}
    for r in records:
        stood: tuple[Place, ...] = ()
        if before is not None and moved.get(r.id, Spot("removed")).state in ("removed", "stale", "ambiguous"):
            was = _spot(r, before, carried)
            stood = was.alike
            if own := (was.statement or "").partition("/")[0]:
                alike = _alike(r.on.section is not None, r.on.env, {r.on.fingerprint, *r.on.since}, before)
                stood = _places(before, [own, *(k for k in alike if k != own)])
        spots[r.id] = _spot(r, after, moved, stood)
    return spots


def _layers(c: Compiled) -> anchoring.Version:
    """A compile as `anchoring.place` follows it, keyed as `Compiled.unit` names its units, in one reading order: its results, each one's proofs, and its prose, a section `s<k>` by its title alone, so that no edit of its paragraphs loses it."""
    segments, heads, paragraphs = c.prose.segments, c.prose.headings, c.prose.paragraphs
    block = anchoring.BLOCK if any(blocks.holds(g.file) for g in paragraphs[:1]) else "prose"

    def where(file: str, at: int) -> tuple[int, int]:
        return next((k for k, (f, a, b) in enumerate(segments) if f == file and a <= at <= b), len(segments)), at

    made = sorted(
        [
            *((where(r.file, r.span[0]), str(i), r.env, r.text, r.label, "") for i, r in enumerate(c.results)),
            *(
                (where(q.file, q.span[0]), f"{i}/{k}", "proof", q.text, "", "")
                for i, r in enumerate(c.results)
                for k, q in enumerate(r.proofs)
            ),
            *((where(h.file, h.span[0]), f"s{k}", h.name, h.title, h.label, "") for k, h in enumerate(heads)),
            *(
                (where(g.file, g.span[0]), f"p{j}", block, g.text, "", f"s{g.section}" if g.section >= 0 else "")
                for j, g in enumerate(paragraphs)
            ),
        ]
    )
    at = {
        key: anchoring.Statement(key, env, text, n, label, section)
        for n, (_, key, env, text, label, section) in enumerate(made)
    }
    proofs = {str(i): [at[f"{i}/{k}"] for k in range(len(r.proofs))] for i, r in enumerate(c.results)}
    prose = [s for s in at.values() if s.key[0] in "sp"]
    return anchoring.Version([at[str(i)] for i in range(len(c.results))], proofs, prose)


def _spot(r: Comment | Suggestion, now: Compiled, carried: dict[str, Spot], stood: tuple[Place, ...] = ()) -> Spot:
    """Where `r` stands in `now`: as carried there, else as filed there, else found by its label or fingerprint (`_found`), given where the units that read as its own did `stood` (default as it was carried, else as filed); a carried record removed, ambiguous or stale takes what those find where they place it."""
    spot = carried.get(r.id)
    if spot is not None and spot.state not in ("removed", "stale", "ambiguous"):
        return spot
    stood = stood or (spot.alike if spot else ()) or r.on.alike
    own = _own(r, now, stood)
    if spot is None or own.state == "placed" or (own.state != "removed" and spot.statement is None):
        return own if own.statement else replace(own, alike=stood)
    u = now.unit(spot.statement) if isinstance(r, Suggestion) and spot.state == "stale" else None
    return (
        _stands(r, spot.statement, u.text)
        if isinstance(r, Suggestion) and u is not None
        else replace(spot, alike=stood)
    )


def _stands(s: Suggestion, key: str | None, text: str) -> Spot:
    """A suggestion on the unit `key` of text `text`: placed where its old text stands there once, as Keep would take it, else stale."""
    if text.count(s.old) != 1:
        return Spot("stale", key)
    at = text.index(s.old)
    return Spot("placed", key, (at, at + len(s.old)))


def _own(r: Comment | Suggestion, now: Compiled, stood: tuple[Place, ...]) -> Spot:
    """Where `r` stands in `now` by what it holds alone: its unit where it was filed on `now`, else as `_found` finds it; a comment's words where its unit's text is as filed, else by its quote; a suggestion where its old text stands once in that unit (`_stands`), which no cache is needed to find."""
    key = _found(r.on, now, stood)
    u = now.unit(key)
    if u is None:
        return Spot(key if key == "ambiguous" else "removed")
    same = r.on.version == now.version or texsource.fingerprint(u.text) == r.on.fingerprint
    if isinstance(r, Suggestion):
        return _stands(r, key, u.text)
    if not r.quote:
        return Spot("whole", key)
    if same and r.span is not None:
        return Spot("placed", key, r.span)
    span = anchoring.place_quote(r.quote, u.text, near=r.span[0] if r.span else None)
    return Spot("placed" if span else "whole", key, span)


def _alike(prose: bool, env: str, prints: Collection[str], c: Compiled) -> list[str]:
    """The keys of the paragraphs of `c`, or of its results of environment `env`, whose fingerprint is one of `prints`."""
    if prose:
        return [f"p{j}" for j, g in enumerate(c.prose.paragraphs) if g.fingerprint in prints]
    return [str(i) for i, x in enumerate(c.results) if x.env == env and x.fingerprint in prints]


def _places(c: Compiled, keys: Iterable[str]) -> tuple[Place, ...]:
    """Where in `c` each of these results and paragraphs stands: its section, by its label, else its name and title, '' before the first and None where another is called so too; and its place among that section's results, or its paragraphs."""
    version, named, at = _layers(c), Counter[str](), dict[str, tuple[str, int]]()
    section, n = "", Counter[bool]()
    for s in sorted([*version.results, *version.prose], key=lambda s: s.position):
        if s.key[0] == "s":
            section, n = s.label or f"{s.env} {s.text}", Counter()
            named[section] += 1
        else:
            at[s.key] = section, n[s.key[0] == "p"]
            n[s.key[0] == "p"] += 1
    return tuple((None if named[at[k][0]] > 1 else at[k][0], at[k][1]) for k in keys)


def _found(on: On, now: Compiled, stood: tuple[Place, ...]) -> str:
    """The key in `now` of the unit `on` names, `removed` or `ambiguous`: by its place where it was filed on `now`; a result by the one bearing its label, else the one of its environment with its fingerprint or one a Keep gave it since, and a proof as that result's at its index; a paragraph by its section, found by its label, else its name and title, then the one paragraph there with such a fingerprint; a note's block that is not there, by its fingerprint alone, long enough and once in the note. Where units beside it read as it did, at the places `stood`, its own first, its fingerprint finds it only while such units stand at those places and no other: else one left or came, and which it is cannot be told, which is `ambiguous`."""
    proof = "" if on.proof is None else f"/{on.proof}"
    if on.version == now.version:
        return f"p{on.statement}" if on.section is not None else f"{on.statement}{proof}"
    alike = _alike(on.section is not None, on.env, {on.fingerprint, *on.since}, now)
    labelled = [str(k) for k, x in enumerate(now.results) if on.label and on.label in x.labels]
    if len(stood) > 1 and not labelled:
        places = _places(now, alike)
        same = Counter(places) == Counter(stood) and all(section is not None for section, _ in stood)
        return alike[places.index(stood[0])] + proof if same else "ambiguous"
    if on.section is not None:
        paragraphs = now.prose.paragraphs
        moved = [
            k for k in alike if blocks.holds(on.file) and len(paragraphs[int(k[1:])].text.split()) >= anchoring.SHORT
        ]
        elsewhere = moved[0] if len(moved) == 1 else "ambiguous" if moved else "removed"
        name, label, title = on.section
        heads = list(enumerate(now.prose.headings))
        found = (
            [-1]
            if not name
            else [k for k, h in heads if (h.label == label if label else (h.name, h.title) == (name, title))]
        )
        if len(found) != 1:
            return "ambiguous" if found else elsewhere
        there = [j for j, g in enumerate(paragraphs) if g.section == found[0]]
        here = [f"p{j}" for j in there if f"p{j}" in alike]
        return here[0] if len(here) == 1 else "ambiguous" if here else elsewhere
    units = labelled or alike
    if len(units) != 1 or now.results[int(units[0])].env != on.env:
        return "ambiguous" if units else "removed"
    return units[0] + proof


def _load(path: Path, version: str) -> dict[str, Spot]:
    """The spots kept at `path` where they are of `version`; none otherwise."""
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        if kept["version"] != version:
            return {}
        return {
            k: Spot(
                v["state"],
                v["statement"],
                tuple(v["span"]) if v["span"] is not None else None,
                tuple((s, n) for s, n in v.get(ALIKE, ())),
            )
            for k, v in kept["records"].items()
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}
