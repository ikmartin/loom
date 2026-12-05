"""The person's confirmation that the Lean statements a result's `\\lean` names say what its statement says, pinned by hash to the statement, every result it uses, each Lean statement and every declaration of the project those name, and read with Lean's latest verdict as the margin's glyph shows it.

A confirmation is one line of `CONFIRMATIONS`, appended under the door's lock and never rewritten, the person's name beside `by` where they have given it (`records.signed`); a newer one of a result supersedes the older, and one withdrawn is read no more, the one before it standing again. It pins each part on its own, so a change is named where it happened. On the paper's side, the statement and each result it uses, as a hash of its text with its comments, `\\label`s, `\\todo`s and spacing left out, so that only a change to the mathematics stales it: a result uses those its statement names by a `\\ref` (`\\pageref`, cleveref's) or `\\uses`, and those whose `\\lean` names a declaration its own Lean statements name (`formal.implied`), followed on through those results in turn. On Lean's side, each declaration its `\\lean` names and each of the project's own declarations their statements name, in turn (`means`), each by the hash Lean's latest check gave its own statement. Proofs are Lean's to check again, so neither the paper's proofs nor what a Lean proof uses is pinned. It keeps the text of each part (`texts`), so the card and Review can show what changed. How a result stands is computed whenever it is read and never stored (P3): its confirmation is the one on the result carrying its label, else on the one whose `\\lean` names the same declarations, else on the one of its environment with its statement's hash; a `\\todo` in its statement blocks it, and a label two results carry pins nothing. The person confirms from the viewer's own page; no command records a confirmation.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, formal, lean, records, resolve, texreport, texsource

#: The log of confirmations, quilt-relative.
CONFIRMATIONS = Path(".loom") / "confirmations.jsonl"
#: The fields of its event `confirmed`, and of the one event it takes; written down here alone.
FIELDS = ("id", "event", "time", "by", "document", "on", "statement", "uses", "lean", "meant", "texts")
EVENTS = {"confirmed": FIELDS, "withdrawn": ("id", "event", "time", "by")}
#: The mentions by which a statement uses another result.
USES = ("ref", "xref", "pageref", "uses")
#: What `_Doc.holder` gives for a label two results carry.
CONFLICTED = -1
#: Lean's kinds of declaration that state no proof, so Lean accepts them rather than their proof.
DEFINITIONS = ("def", "abbrev", "structure", "inductive", "opaque")
#: A control symbol, kept so that `\\%` starts no comment, or a comment.
_COMMENT = re.compile(r"\\.|%[^\n]*", re.S)
#: What is no mathematics: a `\\label` or a `\\todo`, with its options and one level of braces in its argument.
_ASIDE = re.compile(r"\\(?:label|todo)(?![A-Za-z@])\*?\s*(?:\[[^\]]*\]\s*)*\{(?:[^{}]|\{[^{}]*\})*\}")


@dataclass(frozen=True)
class Confirmation:
    """A confirmation of a result: `on` it as a record names its result, and the hashes it pins, `statement`, `uses` (each used result by its key, with the head it printed then and its statement's hash), `lean` (each declaration its `\\lean` names) and `meant` (each of the project's declarations those name), each declaration by name with its own statement's hash in Lean's check; `texts` the head it printed and the text of each part (`statement`, and `uses`, `lean` and `meant` by key); `name` the person's, where they had given it (`records.signed`)."""

    id: str
    time: str
    by: str
    document: str
    on: records.On
    statement: str
    uses: dict[str, tuple[str, str]]
    lean: dict[str, str]
    meant: dict[str, str]
    texts: dict[str, Any] = field(default_factory=dict)
    name: str = ""


@dataclass(frozen=True)
class Todo:
    """A `\\todo` in a result or in its proofs: its file, quilt-relative, its line and its words."""

    file: str
    line: int
    text: str

    def __str__(self) -> str:
        return f"\\todo at {self.file} line {self.line}"


@dataclass(frozen=True)
class Status:
    """How a result whose `\\lean` names its Lean stands: `state` is `unconfirmed`, `confirmed` (Lean not yet accepting every declaration on its standard axioms in a check of lean/ as it stands), `formalized` (Lean accepting them), `stale` or `blocked` (a `\\todo` in its statement, confirmed or not); `changed` says what changed since the confirmation, `todos` each `\\todo` that blocks one, and `waits` and `unready` why Confirm would be refused now, a refusal's code and words, '' where it would not."""

    state: str
    confirmation: Confirmation | None = None
    changed: tuple[str, ...] = ()
    todos: tuple[Todo, ...] = ()
    waits: str = ""
    unready: str = ""

    def said(self) -> str:
        """The status in words, as `loom resolve` prints it and an agent repeats it: the person's confirmation, never anything verified."""
        made = (
            f"the person's confirmation of {day(self.confirmation.time)}"
            if self.confirmation
            else "the person's confirmation"
        )
        return made + {
            "blocked": ": blocked by a \\todo in the statement, " + "; ".join(map(str, self.todos)),
            "stale": ": stale, since " + "; ".join(self.changed),
            "confirmed": ": current; Lean has not accepted every declaration on its standard axioms in a check of lean/ as it stands",
            "formalized": ": current, and Lean accepted every declaration on its standard axioms in a check of lean/ as it stands",
        }.get(self.state, ": none, so nothing says that its Lean states what it states")


def read(quilt: Path) -> tuple[list[Confirmation], list[str]]:
    """The quilt's confirmations in the order they were made, those withdrawn left out, and each line of the log that does not read.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    tuple of list of Confirmation and list of str
        A line with an unknown field or a malformed id, an id made twice and a withdrawal of no confirmation are problems; none is read as a confirmation.
    """
    out: dict[str, Confirmation] = {}
    problems: list[str] = []
    twice: set[str] = set()
    try:
        lines = (quilt / CONFIRMATIONS).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for n, line in enumerate(lines, 1):
        try:
            e = json.loads(line)
            if not isinstance(e, dict) or set(e) - {records.NAME} != set(EVENTS.get(e["event"], ())):
                raise ValueError("an unknown event or field")
            if not re.fullmatch(r"c-[a-z2-7]{8}", e["id"]):
                raise ValueError(f"a malformed id {e['id']!r}")
            if e["event"] == "withdrawn":
                if out.pop(e["id"], None) is None:
                    raise ValueError(f"withdrawn {e['id']}, which is no confirmation")
                continue
            if e["id"] in out or e["id"] in twice:
                twice.add(e["id"])
                out.pop(e["id"], None)
                raise ValueError(f"{e['id']} made twice; neither is read")
            if set(e["on"]) != set(records.ON):
                raise ValueError("an unknown field in on")
            uses = {str(k): (str(v["head"]), str(v["hash"])) for k, v in e["uses"].items()}
            pinned, meant = ({str(k): str(v) for k, v in e[f].items()} for f in ("lean", "meant"))
            on = records.On(**e["on"])
            out[e["id"]] = Confirmation(e["id"], e["time"], e["by"], e["document"], on, e["statement"], uses, pinned, meant, e["texts"], str(e.get(records.NAME, "")))  # fmt: skip
        except (ValueError, KeyError, TypeError, AttributeError) as why:
            problems.append(f"{CONFIRMATIONS.as_posix()} line {n}: {why}")
    return list(out.values()), problems


def confirm(
    quilt: Path, document: str, at: records.Compiled, results: list[texsource.Result], i: int, *, by: str
) -> Confirmation:
    """Record the person's confirmation that the Lean a result's `\\lean` names says what its statement says, as both stand now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    at : records.Compiled
        The last good compile, whose version the confirmation names.
    results : list of texsource.Result
        The document's results as its source stands now, read against `at.report`.
    i : int
        The result confirmed, its index among `results`.
    by : str
        Who confirms it.

    Returns
    -------
    Confirmation
        As appended to the log.

    Raises
    ------
    records.Refused
        `no-lean` where its statement names no Lean; `blocked` where a `\\todo` stands in its statement; `conflicted` where it, or a result it uses, carries a label another result carries too; `missing` where lean/ holds no declaration it names; `unread` where Lean's latest check has not read one as lean/ stands.
    """
    doc = _Doc(quilt, document, results, at.report)
    r = results[i]
    if not formal.declarations(r):
        raise records.Refused(
            "no-lean", f"{_head(r)} names no Lean declaration by \\lean, so there is nothing to confirm"
        )
    code, why = doc.unready(i)
    if why:
        raise records.Refused(code, why)
    statement, uses, pinned, meant, _ = doc.pins(i)
    compiled = next((k for k, x in enumerate(at.results) if r.report is not None and x.report is r.report), -1)
    on = {"version": at.version, "statement": compiled, "env": r.env, "label": r.label}
    on |= {"fingerprint": r.fingerprint, "file": r.file}
    texts: dict[str, Any] = {"head": _head(r), "statement": r.text}
    texts["uses"] = {key: results[k].text for key, k in doc.closure(i)[0].items()}
    texts["lean"] = {n: doc.written(n) for n in pinned}
    texts["meant"] = {u: doc.written(u) for u in meant}
    with door.lock(quilt):
        made = door.draw("c", {c.id for c in read(quilt)[0]})
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"id": made, "event": "confirmed", "time": stamp, **records.signed(by), "document": document, "on": on}
        entry |= {"statement": statement, "uses": {key: {"head": head, "hash": h} for key, (head, h) in uses.items()}}
        door.append(quilt / CONFIRMATIONS, {**entry, "lean": pinned, "meant": meant, "texts": texts})
    return next(c for c in read(quilt)[0] if c.id == made)


def statuses(
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report
) -> dict[int, Status]:
    """How each result whose `\\lean` names its Lean stands now, computed afresh.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now (`texsource.read`).
    report : texreport.Report
        The last good compile's report, which says what result an equation's label sits in.

    Returns
    -------
    dict of int to Status
        By the result's index among `results`, against the newest confirmation found on it.
    """
    return _Doc(quilt, document, results, report).statuses(document)


def shown(
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report
) -> dict[int, dict[str, Any]]:
    """Each result whose `\\lean` names its Lean, as the person reads it to confirm it, by its index among `results`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.

    Returns
    -------
    dict of int to dict
        Its `state` (`Status`); its confirmation's `id` and `time` (None for none); what `changed` since, in a sentence each, and each part that changed with its text then and now (`parts`, `changes`); each `\\todo` in its statement (`todos`, as file, line and text); why Confirm would be refused now (`waits`, the refusal's code, and `unready`, its words, '' for not); its statement's source (`statement`) and each result it uses with its `head` and source (`uses`); each declaration as `formal.shown` gives it (`lean`); and whether its Lean states a proof (`proof`), False where every declaration is a definition.
    """
    doc = _Doc(quilt, document, results, report)
    leans = formal.shown(quilt, results)
    out: dict[int, dict[str, Any]] = {}
    for i, s in doc.statuses(document).items():
        c = s.confirmation
        made: dict[str, Any] = {
            "state": s.state,
            "id": c.id if c else None,
            "time": c.time if c else None,
            "changed": list(s.changed),
        }
        made |= {"parts": doc.changes(i, c) if c and s.state == "stale" else [], "todos": [vars(t) for t in s.todos]}
        made |= {"waits": s.waits, "unready": s.unready, "statement": results[i].text, "lean": leans[i]}
        made["uses"] = [{"head": _head(results[k]), "text": results[k].text} for k in doc.closure(i)[0].values()]
        kinds = [doc.rows.get(n, {}).get("kind") for n in formal.declarations(results[i])]
        out[i] = {**made, "proof": not all(k in DEFINITIONS for k in kinds)}
    return out


def todos(quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report) -> dict[int, list[Todo]]:  # fmt: skip
    """Each `\\todo` in each result's statement and proofs, by the result's index; a result with none is left out.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.

    Returns
    -------
    dict of int to list of Todo
    """
    doc = _Doc(quilt, document, results, report)
    return {i: got for i in range(len(results)) if (got := doc.todos(i, proofs=True))}


def withdraw(quilt: Path, id: str, *, by: str) -> None:
    """Withdraw a confirmation made by mistake: it is read no more, and the one of its result made before it, if any, stands again.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The confirmation.
    by : str
        Who withdraws it.

    Raises
    ------
    records.Refused
        `no-such-record` where no confirmation of that id is read.
    """
    with door.lock(quilt):
        if id not in {c.id for c in read(quilt)[0]}:
            raise records.Refused("no-such-record", "loom holds no such confirmation to withdraw")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / CONFIRMATIONS, {"id": id, "event": "withdrawn", "time": stamp, **records.signed(by)})


def found(quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report) -> dict[str, int]:
    """The result each confirmation of the document stands on, by its index among `results`; one on none is left out.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.

    Returns
    -------
    dict of str to int
    """
    doc = _Doc(quilt, document, results, report)
    where = {c.id: doc.find(c) for c in read(quilt)[0] if c.document == document}
    return {cid: k for cid, k in where.items() if k is not None}


def day(time: str) -> str:
    """The person's own calendar day of a stored time, as YYYY-MM-DD; the time's first ten characters where it does not read as one."""
    try:
        return datetime.fromisoformat(time).astimezone().date().isoformat()
    except ValueError:
        return time[:10]


def changes(
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report, i: int, c: Confirmation
) -> list[dict[str, str]]:
    """Each part a confirmation pinned that changed since it was made, with its text then and now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.
    i : int
        The confirmed result's index among `results`.
    c : Confirmation
        Its confirmation.

    Returns
    -------
    list of dict
        `kind`: `statement`, `result` (one it uses), `lean` (a declaration its `\\lean` names) or `meant` (one of the project's declarations those name); `name`, the result's head or the declaration's name; `via`, the head of the result through which it uses that result, '' where it uses it itself; `was` and `now`, '' where it is gone or no longer used.
    """
    return _Doc(quilt, document, results, report).changes(i, c)


class _Doc:
    """A document's current results, each label's carriers, the files they stand in and Lean's latest verdicts, read once for what a confirmation asks of them."""

    def __init__(self, quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report) -> None:
        self.quilt, self.root = quilt, (quilt / document).parent
        self.folder = Path(document).parent.as_posix().removeprefix(".")
        self.results, self.report = results, report
        self.texts: dict[str, str] = {}
        self.carriers: dict[str, list[int]] = {}
        for i, r in enumerate(results):
            for key in r.labels:
                self.carriers.setdefault(key, []).append(i)
        self.paired = {id(r.report): i for i, r in enumerate(results) if r.report is not None}
        held = (quilt / lean.LEAN).is_dir()
        self.rows = {r["name"]: r for r in lean.latest(quilt)} if held else {}
        self.built = {r["name"]: r for r in lean.latest(quilt, built=True)} if held else {}
        self.known = formal.implied(results, self.built)

    def text(self, file: str) -> str:
        if file not in self.texts:
            with open(self.root / file, encoding="utf-8", errors="replace", newline="") as f:
                self.texts[file] = f.read()  # as `texsource` read it, so its offsets hold
        return self.texts[file]

    def written(self, name: str) -> str:
        """Declaration `name` as lean/ writes it now (`formal.written`), looked for first in the module Lean last found it in."""
        module = self.built.get(name, {}).get("module") or next((m["module"] for row in self.built.values() for u, m in row.get("means", {}).items() if u == name), "")  # fmt: skip
        return formal.written(self.quilt, name, module)

    def statuses(self, document: str) -> dict[int, Status]:
        """`statuses`: each result naming its Lean against the newest confirmation of `document` found on it."""
        latest: dict[int, Confirmation] = {}
        for c in read(self.quilt)[0]:
            if c.document == document and (k := self.find(c)) is not None:
                latest[k] = c
        return {i: self.status(i, latest.get(i)) for i, r in enumerate(self.results) if formal.declarations(r)}

    def holder(self, key: str) -> int | None:
        """The result a label names, or that holds the equation or item it names; CONFLICTED where two results carry it, None for none."""
        got = self.carriers.get(key, [])
        if got:
            return got[0] if len(got) == 1 else CONFLICTED
        target = self.report.target(key)
        return self.paired.get(id(target)) if target is not None else None

    def pins(self, i: int) -> tuple[str, dict[str, tuple[str, str]], dict[str, str], dict[str, str], list[str]]:
        """What a confirmation of result `i` pins now: its statement's hash; its uses by key, with the head each prints and its hash; each declaration its `\\lean` names, and each of the project's those name (`meant`), with its own statement's hash in Lean's latest check, '' where none gives one; and each label two results carry that it reaches."""
        used, conflicted, _ = self.closure(i)
        uses = {key: (_head(self.results[k]), _hash(self.results[k].text)) for key, k in used.items()}
        named = formal.declarations(self.results[i])
        pinned = {n: str(row.get("own", "")) if "statement" in (row := self.rows.get(n, {})) else "" for n in named}
        return _hash(self.results[i].text), uses, pinned, self.meant(i), conflicted

    def meant(self, i: int) -> dict[str, str]:
        """Each of the project's own declarations the statements of result `i`'s declarations name, with its own statement's hash: as the check that read the naming declaration gave it, or the declaration's own latest check where that is newer."""
        names = formal.declarations(self.results[i])
        out: dict[str, str] = {}
        for n in names:
            row = self.built.get(n, {})
            for u, m in row.get("means", {}).items():
                mine = self.built.get(u, {})
                if u not in names and u not in out:
                    out[u] = mine["own"] if mine.get("own") and mine["time"] > row["time"] else m["statement"]
        return out

    def closure(self, i: int) -> tuple[dict[str, int], list[str], dict[str, int]]:
        """The results result `i`'s statement uses, by key; each label two results carry that it reaches; and through which result it uses each (`i` itself where directly).

        Those its statement names, and those whose `\\lean` names a declaration its Lean names (`known`), then those theirs name, and so on, each by its own label, else the label or declaration that reached it.
        """
        used: dict[str, int] = {}
        via: dict[str, int] = {}
        conflicted: list[str] = []
        seen, queue = {i}, [i]
        while queue:
            j = queue.pop(0)
            reached = [(key, self.holder(key)) for m in self.results[j].mentions if m.kind in USES for key in m.keys]
            reached += [(formal.declarations(self.results[k])[0], k) for k in self.known.get(j, [])]
            for key, k in reached:
                if k == CONFLICTED:
                    conflicted.append(key)
                elif k is not None and k not in seen:
                    seen.add(k)
                    queue.append(k)
                    name = self.results[k].label or key
                    used[name], via[name] = k, j
        return used, list(dict.fromkeys(conflicted)), via

    def changes(self, i: int, c: Confirmation) -> list[dict[str, str]]:
        """`changes`: each part confirmation `c` of result `i` pinned that changed since, its text as confirmed and as it stands now."""
        statement, uses, pinned, meant, _ = self.pins(i)
        used, _, via = self.closure(i)
        kept = c.texts.get("uses", {})
        out: list[dict[str, str]] = []
        if statement != c.statement:
            out.append({"kind": "statement", "name": "", "via": "", "was": c.texts.get("statement", ""), "now": self.results[i].text})  # fmt: skip
        for key in [*c.uses, *(k for k in uses if k not in c.uses)]:
            if key in c.uses and key in uses and uses[key][1] == c.uses[key][1]:
                continue
            now = self.results[used[key]].text if key in used else ""
            head = uses[key][0] if key in uses else c.uses[key][0]
            out.append({"kind": "result", "name": head, "via": self.through(i, via.get(key, i)), "was": kept.get(key, ""), "now": now})  # fmt: skip
        for n in dict.fromkeys([*c.lean, *pinned]):
            if self.moved(n, pinned, c):
                now = self.written(n) if n in pinned else ""
                out.append({"kind": "lean", "name": n, "via": "", "was": c.texts.get("lean", {}).get(n, ""), "now": now})  # fmt: skip
        for u in self.remeant(meant, c):
            out.append({"kind": "meant", "name": u, "via": "", "was": c.texts.get("meant", {}).get(u, ""), "now": self.written(u)})  # fmt: skip
        return out

    def through(self, i: int, j: int) -> str:
        """The head of result `j`, through which result `i` uses another; '' where `j` is `i` itself."""
        return "" if j == i else _head(self.results[j])

    def moved(self, n: str, pinned: dict[str, str], c: Confirmation) -> str:
        """How declaration `n` moved since confirmation `c`: `dropped` from the `\\lean`, `new` there, `gone` from Lean's build, `changed` in Lean's latest check of it, or '' for none.

        A check that did not build it says nothing of its statement, so leaves it as confirmed.
        """
        if n not in pinned or n not in c.lean:
            return "dropped" if n not in pinned else "new"
        missing = self.rows.get(n, {}).get("verdict") == "missing"
        return "gone" if missing else "changed" if pinned[n] not in ("", c.lean[n]) else ""

    def remeant(self, meant: dict[str, str], c: Confirmation) -> list[str]:
        """Each of the project's declarations confirmation `c` pinned whose own statement Lean's latest check gives otherwise; one no longer named is a change to a statement that named it, said there."""
        return [u for u, h in c.meant.items() if meant.get(u) and meant[u] != h]

    def todos(self, i: int, proofs: bool = False) -> list[Todo]:
        """Each `\\todo` in result `i`'s statement, and with `proofs` in its proofs too, where it stands."""
        r = self.results[i]
        return [
            Todo(resolve.shown(file, self.folder), self.text(file).count("\n", 0, m.span[0]) + 1, m.text)
            for file, mentions in [(r.file, r.mentions), *(((p.file, p.mentions) for p in r.proofs) if proofs else ())]
            for m in mentions
            if m.kind == "todo"
        ]

    def find(self, c: Confirmation) -> int | None:
        """The result `c` was made on: the one carrying its label, else the one whose `\\lean` names what it pinned, else the one of its environment whose statement hashes as it pinned it; None where none or several do, or its label is carried twice."""
        if c.on.label and (got := self.carriers.get(c.on.label)):
            return got[0] if len(got) == 1 else None
        named = [k for k, r in enumerate(self.results) if set(formal.declarations(r)) == set(c.lean)]
        hashed = [k for k, r in enumerate(self.results) if r.env == c.on.env and _hash(r.text) == c.statement]
        return named[0] if len(named) == 1 else hashed[0] if len(hashed) == 1 else None

    def unready(self, i: int) -> tuple[str, str]:
        """Why result `i` cannot be confirmed now, as a refusal's code and words; ('', '') where it can.

        `blocked` by a `\\todo` in its statement; `conflicted` by a label two results carry; `missing` where lean/ holds no declaration it names, by Lean's latest check or, where none has read it, by lean/'s files; `unread` where Lean's latest check has not read one as lean/ stands.
        """
        r = self.results[i]
        if got := self.todos(i):
            return "blocked", f"{_head(r)} cannot be confirmed while a \\todo stands in its statement: " + "; ".join(map(str, got))  # fmt: skip
        conflicted = ([r.label] if r.label and len(self.carriers[r.label]) > 1 else []) + self.closure(i)[1]
        if conflicted:
            return (
                "conflicted",
                f"two results carry the label {conflicted[0]}; confirm {_head(r)} once one of them goes",
            )
        names = formal.declarations(r)
        if missing := [n for n in names if self.rows.get(n, {}).get("verdict", "missing") == "missing" and not self.written(n)]:  # fmt: skip
            return "missing", f"lean/ holds no {', '.join(missing)}; an agent writes it"
        unread = [n for n in names if not (row := self.rows.get(n)) or "statement" not in row or not row["current"]]
        if unread:
            return "unread", f"Lean has not read {', '.join(unread)} as lean/ stands now; ask an agent to run loom lean check, then confirm"  # fmt: skip
        return "", ""

    def status(self, i: int, c: Confirmation | None) -> Status:
        """How result `i` stands against its confirmation `c`: what changed in each part it pins, then what it uses now that it did not, and Lean's latest verdict on each declaration."""
        todos, (waits, unready) = tuple(self.todos(i)), self.unready(i)
        if c is None:
            return Status("blocked" if todos else "unconfirmed", todos=todos, waits=waits, unready=unready)
        statement, uses, pinned, meant, conflicted = self.pins(i)
        via = self.closure(i)[2]
        changed = ["its statement changed"] if statement != c.statement else []
        for key, (head, h) in c.uses.items():
            if key in uses and uses[key][1] != h:
                through = self.through(i, via.get(key, i))
                changed.append(f"{uses[key][0]}, which {through or 'it'} uses, changed")
            elif key not in uses and (k := self.holder(key)) != CONFLICTED:
                changed.append(f"{head}, which it used, is gone" if k is None else f"it no longer uses {head}")
        changed += [f"it now uses {head}" for key, (head, _) in uses.items() if key not in c.uses]
        changed += [f"two results carry the label {key}, which it uses" for key in conflicted]
        for n in dict.fromkeys([*c.lean, *pinned]):
            if how := self.moved(n, pinned, c):
                said = {"dropped": f"its \\lean no longer names {n}", "new": f"its \\lean now names {n}"}
                changed.append(said.get(how, f"Lean's {n} {'is gone' if how == 'gone' else 'changed'}"))
        changed += [f"Lean's {u}, which it uses, changed" for u in self.remeant(meant, c)]
        names = formal.declarations(self.results[i])
        accepted = all(self.rows.get(n, {}).get("verdict") == "accepted" and self.rows[n]["current"] for n in names)
        state = "blocked" if todos else "stale" if changed else "formalized" if accepted else "confirmed"
        return Status(state, c, tuple(changed), todos, waits, unready)


def _hash(text: str) -> str:
    """Sixteen hex digits of the SHA-256 of a text's mathematics: its comments, labels and todos left out and its spacing collapsed, so a reflowed paragraph or an edited comment hashes the same."""
    words = " ".join(_ASIDE.sub("", _COMMENT.sub(lambda m: m[0] if m[0][0] == "\\" else "", text)).split())
    return hashlib.sha256(words.encode()).hexdigest()[:16]


def _head(r: texsource.Result) -> str:
    """What a result's head prints, `Lemma 2.3`; its environment for one no compile has numbered."""
    return r.report.printed if r.report is not None and r.report.printed else r.env
