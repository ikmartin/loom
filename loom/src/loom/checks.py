"""The person's checks: "I checked this" of a result, pinned by hash to its statement, its proofs and every result it uses, and read as current, stale with what changed, or blocked by a gap.

A check is one line of `CHECKS`, appended under the door's lock and never rewritten; a newer check of a result supersedes the older, a check withdrawn is read no more (the one before it standing again), and so is a check found on no result once the person discards it, until they reopen it. It keeps the text of each part it pins (`texts`), so what changed since can be shown word by word and a check whose result is gone still says what it was. It pins each part on its own, as a hash of the part's text with its comments, `\\label`s, `\\todo`s and spacing left out, so that only a change to the mathematics stales it: the statement, the proofs together, and each result the statement and proofs name by a `\\ref` (`\\pageref`, cleveref's) or `\\uses`, followed through those results' statements, as v0.1's dependency closure followed them, each keyed by its own label, else the label that reached it. How a check stands is computed whenever it is read and never stored (P3): its result is the one carrying its label, else the one of its environment with its statement's hash, else its proofs', each standing once; a `\\todo` in the result or its proofs blocks it, and a label two results carry pins nothing. The person checks from the viewer's own page; no command records a check.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, records, resolve, texreport, texsource

#: The log of checks, quilt-relative.
CHECKS = Path(".loom") / "checks.jsonl"
#: The fields of its event `checked`, and of each event it takes; written down here alone. A check made before `texts` was kept lacks it.
FIELDS = ("id", "event", "time", "by", "document", "on", "statement", "proof", "uses", "texts")
EVENTS = {"checked": FIELDS, **{e: ("id", "event", "time", "by") for e in ("discarded", "reopened", "withdrawn")}}
#: The mentions by which a result uses another.
USES = ("ref", "xref", "pageref", "uses")
#: What `_Doc.holder` gives for a label two results carry.
CONFLICTED = -1
#: A control symbol, kept so that `\\%` starts no comment, or a comment.
_COMMENT = re.compile(r"\\.|%[^\n]*", re.S)
#: What is no mathematics: a `\\label` or a `\\todo`, with its options and one level of braces in its argument.
_ASIDE = re.compile(r"\\(?:label|todo)(?![A-Za-z@])\*?\s*(?:\[[^\]]*\]\s*)*\{(?:[^{}]|\{[^{}]*\})*\}")


@dataclass(frozen=True)
class Check:
    """A check of a result: `on` it as a record names its result, and the hashes it pins, `statement`, `proof` ('' where it had none) and `uses`, each used result by its key with the head it printed then and its statement's hash; `texts` the head it printed and the text of each part (`statement`, `proof`, `uses` by key), empty for a check made before they were kept."""

    id: str
    time: str
    by: str
    document: str
    on: records.On
    statement: str
    proof: str
    uses: dict[str, tuple[str, str]]
    texts: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Gap:
    """A `\\todo` in a result or in its proofs: its file, quilt-relative, its line and its words."""

    file: str
    line: int
    text: str

    def __str__(self) -> str:
        return f"\\todo at {self.file} line {self.line}"


@dataclass(frozen=True)
class Standing:
    """How a result's check stands now: `state` is `current`, `stale`, `blocked` (a gap stands, checked or not) or `none`; `changed` says what changed since the check, and `gaps` each `\\todo` that blocks one."""

    state: str
    check: Check | None = None
    changed: tuple[str, ...] = ()
    gaps: tuple[Gap, ...] = ()

    def said(self) -> str:
        """The standing in words, as `loom resolve` prints it and an agent repeats it: always the person's check, never anything verified."""
        made = f"the person's check of {day(self.check.time)}" if self.check else "the person's check"
        if self.gaps:
            blocked = "blocked by a gap, " if self.check else "none, and a gap blocks one, "
            return f"{made}: {blocked}" + "; ".join(map(str, self.gaps))
        if self.state == "stale":
            return f"{made}: stale, since " + "; ".join(self.changed)
        return f"{made}: current, nothing it pins has changed" if self.check else f"{made}: none"


def read(quilt: Path) -> tuple[list[Check], list[str]]:
    """The quilt's checks in the order they were made, and each line of the log that does not read.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    tuple of list of Check and list of str
        A line with an unknown field or a malformed id, an id made twice, a discard or withdrawal of no check and a reopening of no discarded one are problems; none is read as a check. A check discarded or withdrawn is left out.
    """
    out, _, problems = _replay(quilt)
    return out, problems


def discarded(quilt: Path) -> list[tuple[Check, str]]:
    """Each check discarded and not reopened, with when it was discarded.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    list of tuple of Check and str
    """
    return [(c, time) for c, event, time in _replay(quilt)[1].values() if event == "discarded"]


def _replay(quilt: Path) -> tuple[list[Check], dict[str, tuple[Check, str, str]], list[str]]:
    """The log replayed: the checks that stand, in the order they were made; each one discarded or withdrawn, with that event and its time, by id; and the problems."""
    out: dict[str, Check] = {}
    gone: dict[str, tuple[Check, str, str]] = {}
    made: dict[str, int] = {}
    problems: list[str] = []
    twice: set[str] = set()
    try:
        lines = (quilt / CHECKS).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for n, line in enumerate(lines, 1):
        try:
            e = json.loads(line)
            given = set(e) - {records.NAME} if isinstance(e, dict) else set()
            if not given or given | ({"texts"} if e["event"] == "checked" else set()) != set(
                EVENTS.get(e["event"], ())
            ):
                raise ValueError("an unknown event or field")
            if not re.fullmatch(r"c-[a-z2-7]{8}", e["id"]):
                raise ValueError(f"a malformed id {e['id']!r}")
            if e["event"] == "reopened":
                if e["id"] not in gone or gone[e["id"]][1] != "discarded":
                    raise ValueError(f"reopened {e['id']}, which is no discarded check")
                out[e["id"]] = gone.pop(e["id"])[0]
                continue
            if e["event"] != "checked":
                c = out.pop(e["id"], None)
                if c is None:
                    raise ValueError(f"{e['event']} {e['id']}, which is no check")
                gone[e["id"]] = (c, e["event"], e["time"])
                continue
            if e["id"] in out or e["id"] in twice:
                twice.add(e["id"])
                out.pop(e["id"], None)
                raise ValueError(f"{e['id']} made twice; neither is read")
            if set(e["on"]) != set(records.ON):
                raise ValueError("an unknown field in on")
            uses = {str(k): (str(v["head"]), str(v["hash"])) for k, v in e["uses"].items()}
            on = records.On(**e["on"])
            made[e["id"]] = n
            out[e["id"]] = Check(
                e["id"], e["time"], e["by"], e["document"], on, e["statement"], e["proof"], uses, e.get("texts") or {}
            )
        except (ValueError, KeyError, TypeError, AttributeError) as why:
            problems.append(f"{CHECKS.as_posix()} line {n}: {why}")
    return sorted(out.values(), key=lambda c: made[c.id]), gone, problems


def check(
    quilt: Path, document: str, at: records.Compiled, results: list[texsource.Result], i: int, *, by: str
) -> Check:
    """Record a check of a result as its source stands now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    at : records.Compiled
        The last good compile, whose version the check names.
    results : list of texsource.Result
        The document's results as its source stands now, read against `at.report`.
    i : int
        The result checked, its index among `results`.
    by : str
        Who checks it.

    Returns
    -------
    Check
        As appended to the log.

    Raises
    ------
    records.Refused
        `blocked` where a `\\todo` stands in the result or its proofs, naming each one's file and line; `conflicted` where it, or a result it uses, carries a label another result carries too.
    """
    doc = _Doc(quilt, document, results, at.report)
    r = results[i]
    if gaps := doc.gaps(i):
        raise records.Refused(
            "blocked", f"{_head(r)} cannot be checked while a \\todo stands in it: " + "; ".join(map(str, gaps))
        )
    statement, proof, uses, conflicted = doc.pins(i)
    if r.label and len(doc.carriers[r.label]) > 1:
        conflicted.insert(0, r.label)
    if conflicted:
        raise records.Refused(
            "conflicted", f"two results carry the label {conflicted[0]}; check {_head(r)} once one of them goes"
        )
    compiled = next((k for k, x in enumerate(at.results) if r.report is not None and x.report is r.report), -1)
    on = {"version": at.version, "statement": compiled, "env": r.env, "label": r.label}
    on |= {"fingerprint": r.fingerprint, "file": r.file}
    pinned = {key: {"head": head, "hash": h} for key, (head, h) in uses.items()}
    texts: dict[str, Any] = {"head": _head(r), "statement": r.text, "proof": doc.proof_text(i)}
    texts["uses"] = {key: results[k].text for key, k in doc.closure(i)[0].items()}
    with door.lock(quilt):
        made = door.draw("c", {c.id for c in read(quilt)[0]})
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"id": made, "event": "checked", "time": stamp, **records.signed(by), "document": document, "on": on}
        door.append(quilt / CHECKS, {**entry, "statement": statement, "proof": proof, "uses": pinned, "texts": texts})
    return next(c for c in read(quilt)[0] if c.id == made)


def standings(
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report
) -> tuple[dict[int, Standing], list[Check]]:
    """How each result's check stands now, computed afresh.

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
    tuple of dict of int to Standing, and list of Check
        Each result with a check or a gap, by its index among `results`, standing against the newest check found on it; then each check found on no result, its result gone, rewritten past finding, or bearing a label two results carry.
    """
    doc = _Doc(quilt, document, results, report)
    latest: dict[int, Check] = {}
    lost = []
    for c in read(quilt)[0]:
        if c.document == document:
            k = doc.find(c)
            if k is None:
                lost.append(c)
            else:
                latest[k] = c
    return {i: s for i in range(len(results)) if (s := doc.standing(i, latest.get(i))).state != "none"}, lost


def discard(
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report, id: str, *, by: str
) -> None:
    """Discard a check found on no result (`standings`' second list), so it is read no more.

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
    id : str
        The check.
    by : str
        Who discards it.

    Raises
    ------
    records.Refused
        `not-lost` where the check stands on a result, is discarded already, or there is none.
    """
    with door.lock(quilt):
        if id not in {c.id for c in standings(quilt, document, results, report)[1]}:
            gone = id in {c.id for c, _ in discarded(quilt)}
            stands = id in {c.id for c in read(quilt)[0]}
            why = "is discarded already" if gone else "stands on a result again" if stands else "is not one loom holds"
            raise records.Refused("not-lost", f"this check {why}; only a check whose result is gone is discarded")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / CHECKS, {"id": id, "event": "discarded", "time": stamp, **records.signed(by)})


def withdraw(quilt: Path, id: str, *, by: str) -> None:
    """Withdraw a check made by mistake: it is read no more, and the check of its result made before it, if any, stands again.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The check.
    by : str
        Who withdraws it.

    Raises
    ------
    records.Refused
        `no-such-record` where no check of that id is read.
    """
    with door.lock(quilt):
        if id not in {c.id for c in read(quilt)[0]}:
            raise records.Refused("no-such-record", "loom holds no such check to withdraw")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / CHECKS, {"id": id, "event": "withdrawn", "time": stamp, **records.signed(by)})


def reopen(quilt: Path, id: str, *, by: str) -> None:
    """Reopen a check the person discarded, so it is read again, found on its result or lost as before.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        The check.
    by : str
        Who reopens it.

    Raises
    ------
    records.Refused
        `not-now` where no discarded check has that id.
    """
    with door.lock(quilt):
        if id not in {c.id for c, _ in discarded(quilt)}:
            raise records.Refused("not-now", "this check is not discarded, so there is nothing to reopen")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / CHECKS, {"id": id, "event": "reopened", "time": stamp, **records.signed(by)})


def found(quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report) -> dict[str, int]:
    """The result each check of the document stands on, by its index among `results`, as `standings` finds it; a check on none is left out.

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
    quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report, i: int, c: Check
) -> list[dict[str, str | None]]:
    """Each part a check pinned that changed since it was made, with its text then and now.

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
        The checked result's index among `results`.
    c : Check
        Its check.

    Returns
    -------
    list of dict
        `part` (`statement`, `proof`, or the head of a result it uses), `was` (None where the check kept no text) and `now` ('' where it is gone or no longer used).
    """
    return _Doc(quilt, document, results, report).changes(i, c)


class _Doc:
    """A document's current results, each label's carriers, and the files they stand in, read once for what a check asks of them."""

    def __init__(self, quilt: Path, document: str, results: list[texsource.Result], report: texreport.Report) -> None:
        self.root, self.folder = (quilt / document).parent, Path(document).parent.as_posix().removeprefix(".")
        self.results, self.report = results, report
        self.texts: dict[str, str] = {}
        self.carriers: dict[str, list[int]] = {}
        for i, r in enumerate(results):
            for key in r.labels:
                self.carriers.setdefault(key, []).append(i)
        self.paired = {id(r.report): i for i, r in enumerate(results) if r.report is not None}

    def text(self, file: str) -> str:
        if file not in self.texts:
            with open(self.root / file, encoding="utf-8", errors="replace", newline="") as f:
                self.texts[file] = f.read()  # as `texsource` read it, so its offsets hold
        return self.texts[file]

    def proof_text(self, i: int) -> str:
        """Result `i`'s proofs together, as they stand in its files; '' for a result with none."""
        return "\n".join(self.text(p.file)[p.span[0] : p.span[1]] for p in self.results[i].proofs)

    def proof(self, i: int) -> str:
        """The hash of result `i`'s proofs together; '' for a result with none."""
        return _hash(self.proof_text(i)) if self.results[i].proofs else ""

    def holder(self, key: str) -> int | None:
        """The result a label names, or that holds the equation or item it names; CONFLICTED where two results carry it, None for none."""
        got = self.carriers.get(key, [])
        if got:
            return got[0] if len(got) == 1 else CONFLICTED
        target = self.report.target(key)
        return self.paired.get(id(target)) if target is not None else None

    def pins(self, i: int) -> tuple[str, str, dict[str, tuple[str, str]], list[str]]:
        """What a check of result `i` pins now, its uses by key with the head each prints and its hash, and each label two results carry that it reaches."""
        used, conflicted = self.closure(i)
        uses = {key: (_head(self.results[k]), _hash(self.results[k].text)) for key, k in used.items()}
        return _hash(self.results[i].text), self.proof(i), uses, conflicted

    def closure(self, i: int) -> tuple[dict[str, int], list[str]]:
        """The results result `i` uses, by key, and each label two results carry that it reaches.

        The results its statement and proofs name, then those their statements name, and so on, each by its own label, else the label that reached it.
        """
        used: dict[str, int] = {}
        conflicted: list[str] = []
        seen, queue = {i}, [i]
        while queue:
            j = queue.pop(0)
            r = self.results[j]
            for m in [*r.mentions, *(m for p in r.proofs for m in p.mentions)] if j == i else r.mentions:
                for key in m.keys if m.kind in USES else ():
                    k = self.holder(key)
                    if k == CONFLICTED:
                        conflicted.append(key)
                    elif k is not None and k not in seen:
                        seen.add(k)
                        queue.append(k)
                        used[self.results[k].label or key] = k
        return used, list(dict.fromkeys(conflicted))

    def changes(self, i: int, c: Check) -> list[dict[str, str | None]]:
        """Each part check `c` of result `i` pinned that changed since, as Review shows it: its name, its text as checked (None where the check kept none) and as it stands now ('' for gone)."""
        statement, proof, uses, _ = self.pins(i)
        used, kept = self.closure(i)[0], c.texts.get("uses", {})
        out: list[dict[str, str | None]] = []
        if statement != c.statement:
            out.append({"part": "statement", "was": c.texts.get("statement"), "now": self.results[i].text})
        if proof != c.proof:
            out.append({"part": "proof", "was": c.texts.get("proof"), "now": self.proof_text(i)})
        for key in [*c.uses, *(k for k in uses if k not in c.uses)]:
            if key in c.uses and key in uses and uses[key][1] == c.uses[key][1]:
                continue
            now = self.results[used[key]].text if key in used else ""
            head = uses[key][0] if key in uses else c.uses[key][0]
            out.append({"part": head, "was": kept.get(key, None if key in c.uses else ""), "now": now})
        return out

    def gaps(self, i: int) -> list[Gap]:
        """Each `\\todo` in result `i`'s statement and proofs, where it stands."""
        r = self.results[i]
        return [
            Gap(resolve.shown(file, self.folder), self.text(file).count("\n", 0, m.span[0]) + 1, m.text)
            for file, mentions in [(r.file, r.mentions), *((p.file, p.mentions) for p in r.proofs)]
            for m in mentions
            if m.kind == "todo"
        ]

    def find(self, c: Check) -> int | None:
        """The result `c` was made on: the one carrying its label, else the one of its environment whose statement, else whose proofs, hash as it pinned them; None where none or several do, or its label is carried twice."""
        if c.on.label and (got := self.carriers.get(c.on.label)):
            return got[0] if len(got) == 1 else None
        for pinned, now in ((c.statement, lambda k: _hash(self.results[k].text)), (c.proof, self.proof)):
            found = [k for k, r in enumerate(self.results) if pinned and r.env == c.on.env and now(k) == pinned]
            if len(found) == 1:
                return found[0]
        return None

    def standing(self, i: int, c: Check | None) -> Standing:
        """How result `i` stands against its check `c`: what changed in each part it pins, then what it uses now that it did not."""
        gaps = tuple(self.gaps(i))
        if c is None:
            return Standing("blocked" if gaps else "none", gaps=gaps)
        statement, proof, uses, conflicted = self.pins(i)
        changed = ["its statement changed"] if statement != c.statement else []
        changed += ["its proof changed"] if proof != c.proof else []
        for key, (head, h) in c.uses.items():
            if key in uses and uses[key][1] != h:
                changed.append(f"{uses[key][0]}, which it uses, changed")
            elif key not in uses and (k := self.holder(key)) != CONFLICTED:
                changed.append(f"{head}, which it used, is gone" if k is None else f"it no longer uses {head}")
        changed += [f"it now uses {head}" for key, (head, _) in uses.items() if key not in c.uses]
        changed += [f"two results carry the label {key}, which it uses" for key in conflicted]
        return Standing("blocked" if gaps else "stale" if changed else "current", c, tuple(changed), gaps)


def _hash(text: str) -> str:
    """Sixteen hex digits of the SHA-256 of a text's mathematics: its comments, labels and todos left out and its spacing collapsed, so a reflowed paragraph or an edited comment hashes the same."""
    words = " ".join(_ASIDE.sub("", _COMMENT.sub(lambda m: m[0] if m[0][0] == "\\" else "", text)).split())
    return hashlib.sha256(words.encode()).hexdigest()[:16]


def _head(r: texsource.Result) -> str:
    """What a result's head prints, `Lemma 2.3`; its environment for one no compile has numbered."""
    return r.report.printed if r.report is not None and r.report.printed else r.env
