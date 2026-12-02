"""Notes and suggested edits on a document, kept in logs loom owns, and where each stands in the last good compile.

Two logs in the quilt, one for each kind (`NOTES`, `SUGGESTIONS`): each line is one event, appended under the door's lock and never rewritten, and a record's state is the replay of its events (`read`). A record is filed on a result of the last good compile, named by that compile's version, its place among the results, its environment, label and fingerprint. Each compile that makes a PDF carries every record from the compile before it to the new one through `anchoring.follow` (`carry`), and keeps where each stands beside the sources it read (`PLACED`, in loom's cache, this machine's alone); a record it cannot carry, as one a co-author filed, is found by its label, else its fingerprint, and is otherwise on a removed statement. Keep writes a suggestion into the person's file through `door`, only where its old text stands once at its place.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import anchoring, door, texreport, texsource

#: The log of notes, quilt-relative.
NOTES = Path(".loom") / "notes.jsonl"
#: The log of suggested edits, quilt-relative.
SUGGESTIONS = Path(".loom") / "suggestions.jsonl"
#: Where each record stands in a compile, kept beside the sources that compile read.
PLACED = "placed.json"
#: Every event each log takes, with the fields it writes; written down here alone.
EVENTS: dict[Path, dict[str, tuple[str, ...]]] = {
    NOTES: {"filed": ("id", "event", "time", "by", "document", "on", "quote", "span", "body")},
    SUGGESTIONS: {
        "filed": ("id", "event", "time", "by", "document", "on", "old", "new", "at", "body"),
        "kept": ("id", "event", "time", "by", "act"),
        "undone": ("id", "event", "time", "by", "act"),
    },
}
#: What a record's `on` holds.
ON = ("version", "statement", "env", "label", "fingerprint", "file")


class Refused(Exception):
    """A record loom will not file, keep or undo: `code` for the viewer, the message in the person's words; nothing was written."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class On:
    """The result a record was filed on: the compile's `version`, its place among that compile's results, and what finds it again in another."""

    version: str
    statement: int
    env: str
    label: str
    fingerprint: str
    file: str


@dataclass(frozen=True)
class Note:
    """A note: `quote` the words chosen, as source, at `span` of the statement's text; '' and None for the statement whole."""

    id: str
    time: str
    by: str
    document: str
    on: On
    quote: str
    span: tuple[int, int] | None
    body: str


@dataclass(frozen=True)
class Suggestion:
    """A suggested edit: `old`, at character `at` of the statement's text, to become `new`; `kept` is the act of the Keep that stands, '' for none."""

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


@dataclass
class Records:
    """The logs replayed: notes and suggestions by id, and each line that does not read, or an id filed twice, as a problem."""

    notes: dict[str, Note]
    suggestions: dict[str, Suggestion]
    problems: list[str]


@dataclass(frozen=True)
class Spot:
    """Where a record stands in one compile: `state` as `anchoring.Placement` names it, the index of its result, and its span in that result's text."""

    state: str
    statement: int | None = None
    span: tuple[int, int] | None = None


@dataclass(frozen=True)
class Compiled:
    """A compile that made a PDF: its results as the sources it read have them, its report, and a digest of those sources naming the version."""

    results: list[texsource.Result]
    report: texreport.Report
    version: str


def read(quilt: Path) -> Records:
    """The quilt's notes and suggestions, each the replay of its events.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    Records
        A line that does not read (unknown event or field, malformed id, an event on no record) and an id filed twice are problems; neither changes a record, and an id filed twice is left out.
    """
    out = Records({}, {}, [])
    twice: set[str] = set()
    for log, prefix in ((NOTES, "n"), (SUGGESTIONS, "s")):
        try:
            lines = (quilt / log).read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            continue
        for n, line in enumerate(lines, 1):
            where = f"{log.as_posix()} line {n}"
            try:
                e = json.loads(line)
                fields = EVENTS[log].get(str(e.get("event"))) if isinstance(e, dict) else None
                if fields is None or set(e) != set(fields):
                    raise ValueError("an unknown event or field")
                if not re.fullmatch(prefix + r"-[a-z2-7]{8}", e["id"]):
                    raise ValueError(f"a malformed id {e['id']!r}")
                rid, event = e["id"], e["event"]
                if event == "filed" and (rid in out.notes or rid in out.suggestions or rid in twice):
                    twice.add(rid)
                    out.notes.pop(rid, None)
                    out.suggestions.pop(rid, None)
                    raise ValueError(f"{rid} filed twice; neither is placed or kept")
                if event == "filed":
                    if set(e["on"]) != set(ON):
                        raise ValueError("an unknown field in on")
                    on = On(**e["on"])
                    if log == NOTES:
                        span = tuple(e["span"]) if e["span"] is not None else None
                        out.notes[rid] = Note(rid, e["time"], e["by"], e["document"], on, e["quote"], span, e["body"])
                    else:
                        out.suggestions[rid] = Suggestion(
                            rid, e["time"], e["by"], e["document"], on, e["old"], e["new"], e["at"], e["body"]
                        )
                elif rid in out.suggestions:
                    out.suggestions[rid] = replace(out.suggestions[rid], kept=e["act"] if event == "kept" else "")
                elif rid not in twice:
                    raise ValueError(f"{event} on {rid}, which was never filed")
            except (ValueError, KeyError, TypeError, AttributeError) as why:
                out.problems.append(f"{where}: {why}")
    return out


def compiled(out: Path, document: str) -> Compiled | None:
    """The compile kept in `out` (`tex.Build.out`, or a run about to replace it), or None where it holds no PDF's sources and report.

    Parameters
    ----------
    out : Path
        The folder holding the compile's report and the sources it read (`.sources`).
    document : str
        The main document, quilt-relative.

    Returns
    -------
    Compiled or None
    """
    sources, report = out / ".sources", out / f"{Path(document).stem}.loom"
    try:
        rep = texreport.read(report)
        digest = hashlib.sha256()
        for f in sorted(p for p in sources.rglob("*") if p.is_file()):
            digest.update(f.relative_to(sources).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
        results = texsource.read(sources / Path(document).name, rep, sources)
    except (OSError, ValueError):
        return None
    return Compiled(results, rep, digest.hexdigest()[:16])


def file_note(
    quilt: Path,
    document: str,
    at: Compiled,
    statement: int,
    body: str,
    *,
    quote: str = "",
    span: tuple[int, int] | None = None,
    by: str,
) -> Note:
    """File a note on a result of the last good compile.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    at : Compiled
        The last good compile.
    statement : int
        The result's index among `at.results`.
    body : str
        What the note says; '' for a highlight.
    quote : str, default ''
        The words chosen, as source; '' for the statement whole.
    span : tuple of int, optional
        Where `quote` stands in the result's text; default its one place there.
    by : str
        Who files it.

    Returns
    -------
    Note
        As appended to the log.

    Raises
    ------
    Refused
        Where it says nothing, or the result does not hold the quote where it says, or holds it more than once and no span says which.
    """
    text = _result(at, statement).text
    if not body.strip() and not quote.strip():
        raise Refused("says-nothing", "a note with no words and no quote says nothing")
    if quote and span is None and text.count(quote) == 1:
        span = (text.index(quote), text.index(quote) + len(quote))
    if quote and (span is None or not 0 <= span[0] < span[1] <= len(text) or text[span[0] : span[1]] != quote):
        raise Refused(
            "not-there",
            f"the statement does not hold the quote once, or where its span says ({text.count(quote)} found)",
        )
    entry = {"quote": quote, "span": list(span) if quote and span else None, "body": body}
    filed = _file(quilt, NOTES, "n", document, at, statement, by, entry)
    return read(quilt).notes[filed]


def file_suggestion(
    quilt: Path,
    document: str,
    at: Compiled,
    statement: int,
    old: str,
    new: str,
    *,
    offset: int | None = None,
    body: str = "",
    by: str,
) -> Suggestion:
    """File a suggested edit on a result of the last good compile: its exact old text, standing once in the result, to become `new`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    at : Compiled
        The last good compile.
    statement : int
        The result's index among `at.results`.
    old : str
        The text to replace, as source.
    new : str
        Its replacement.
    offset : int, optional
        Where `old` stands in the result's text; default its one place there.
    body : str, default ''
        Why, in words.
    by : str
        Who files it.

    Returns
    -------
    Suggestion
        As appended to the log.

    Raises
    ------
    Refused
        Where `old` is empty or `new` the same, or the result does not hold `old` exactly once, at `offset` where given.
    """
    text = _result(at, statement).text
    if not old or new == old:
        raise Refused("says-nothing", "a suggestion whose old text is empty or whose new text is the same says nothing")
    if text.count(old) != 1 or (offset is not None and text[offset : offset + len(old)] != old):
        raise Refused(
            "not-there", f"the old text stands {text.count(old)} times in the statement, not once at its place"
        )
    entry = {"old": old, "new": new, "at": text.index(old), "body": body}
    filed = _file(quilt, SUGGESTIONS, "s", document, at, statement, by, entry)
    return read(quilt).suggestions[filed]


def place(quilt: Path, document: str, out: Path) -> tuple[Compiled | None, dict[str, Spot]]:
    """Where each note and each suggestion not kept stands in the last good compile.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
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


def carry(quilt: Path, document: str) -> Callable[[Path | None, Path], None]:
    """The hook a build calls with its last good output (None before one) and the run about to replace it: every record is carried from the one to the other, and where each stands is written beside the run's sources.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.

    Returns
    -------
    callable
        For `tex.Build`'s `carry`.
    """

    def hook(old: Path | None, new: Path) -> None:
        after = compiled(new, document)
        if after is None or not any((quilt / log).is_file() for log in EVENTS):
            return
        before = compiled(old, document) if old is not None else None
        with door.lock(quilt):
            records = _open(read(quilt), document)
        moved = _carry(records, before, _load(old / PLACED, before.version) if old and before else {}, after)
        spots = {k: {"state": s.state, "statement": s.statement, "span": s.span} for k, s in moved.items()}
        (new / PLACED).write_text(json.dumps({"version": after.version, "records": spots}), encoding="utf-8")

    return hook


def keep(quilt: Path, document: str, out: Path, id: str, *, by: str) -> str:
    """Keep a suggestion: write its new text into the person's file in place of its old, where the old stands once at its place in the source as it is now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).
    id : str
        The suggestion.
    by : str
        Who keeps it.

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
            raise Refused("no-such-record", f"there is no suggestion {id} on {document}")
        if s.kept:
            raise Refused("kept", f"the suggestion {id} is kept already")
        now = compiled(out, document)
        if now is None:
            raise Refused("no-compile", f"no compile of {document} has made a PDF yet")
        spot = _spot(s, now, _load(out / PLACED, now.version))
        current = texsource.read(quilt / document, now.report, out / ".sources")
        got = None
        if spot.state == "placed" and spot.statement is not None and spot.span is not None:
            edit = anchoring.Edit(id, str(spot.statement), s.old, s.new, spot.span[0])
            got = anchoring.follow(texsource.statements(now.results), texsource.statements(current), edits=[edit])[id]
        if got is None or got.state != "placed" or got.statement is None or got.span is None:
            raise Refused("stale", "its old text no longer stands once at its place, so it cannot be kept")
        r = current[int(got.statement)]
        if r.label and sum(r.label in x.labels for x in current) > 1:
            raise Refused("conflicted", f"two results carry the label {r.label}; keep it once one of them goes")
        try:
            act = door.keep(
                quilt, (Path(document).parent / r.file).as_posix(), r.span[0] + got.span[0], s.old, s.new, id
            )
        except door.Refused as no:
            raise Refused("refused", str(no)) from None
        door.append(quilt / SUGGESTIONS, _event(id, "kept", by, act))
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
            raise Refused("no-such-record", f"there is no suggestion {id}")
        if not s.kept:
            raise Refused("not-kept", f"the suggestion {id} is not kept")
        try:
            act = door.undo(quilt, s.kept)
        except door.Refused as no:
            raise Refused("refused", str(no)) from None
        door.append(quilt / SUGGESTIONS, _event(id, "undone", by, act))
        return act


def _file(
    quilt: Path, log: Path, prefix: str, document: str, at: Compiled, i: int, by: str, fields: dict[str, Any]
) -> str:
    """Append a `filed` event under the lock, its id drawn from what the logs hold."""
    r = at.results[i]
    on = {
        "version": at.version,
        "statement": i,
        "env": r.env,
        "label": r.label,
        "fingerprint": r.fingerprint,
        "file": r.file,
    }
    with door.lock(quilt):
        records = read(quilt)
        rid = door.draw(prefix, {*records.notes, *records.suggestions})
        door.append(quilt / log, {**_event(rid, "filed", by), "document": document, "on": on, **fields})
    return rid


def _event(rid: str, event: str, by: str, act: str | None = None) -> dict[str, Any]:
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    return {"id": rid, "event": event, "time": stamp, "by": by, **({"act": act} if act is not None else {})}


def _result(at: Compiled, i: int) -> texsource.Result:
    if not 0 <= i < len(at.results):
        raise Refused("no-such-result", "the last good compile has no such result")
    return at.results[i]


def _open(records: Records, document: str) -> list[Note | Suggestion]:
    """The document's records that stand on its page: every note, and each suggestion not kept."""
    return [
        *(n for n in records.notes.values() if n.document == document),
        *(s for s in records.suggestions.values() if s.document == document and not s.kept),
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
            door.append(quilt / SUGGESTIONS, _event(s.id, "kept", by, act.act))
        elif act.kind == "undo" and s.kept == act.undoes:
            door.append(quilt / SUGGESTIONS, _event(s.id, "undone", by, act.act))
        else:
            continue
        records = read(quilt)
    return records


def _carry(
    records: list[Note | Suggestion], before: Compiled | None, carried: dict[str, Spot], after: Compiled
) -> dict[str, Spot]:
    """Each record moved from `before` to `after` through `anchoring.follow`; one placed in no earlier compile is found in `after` on its own (`_spot`)."""
    moved: dict[str, Spot] = {}
    if before is not None:
        notes, edits, whole = [], [], set()
        for r in records:
            spot = _spot(r, before, carried)
            if spot.statement is None:
                continue
            key = str(spot.statement)
            if isinstance(r, Note):
                notes.append(anchoring.Note(r.id, key, r.quote, spot.span))
            elif spot.state == "placed" and spot.span is not None:
                edits.append(anchoring.Edit(r.id, key, r.old, r.new, spot.span[0]))
            else:  # a stale suggestion keeps to its statement, beside which it is listed
                notes.append(anchoring.Note(r.id, key))
                whole.add(r.id)
        before_, after_ = texsource.statements(before.results), texsource.statements(after.results)
        for rid, p in anchoring.follow(before_, after_, notes, edits).items():
            state = "stale" if rid in whole and p.statement is not None else p.state
            moved[rid] = Spot(state, int(p.statement) if p.statement is not None else None, p.span)
    return {r.id: _spot(r, after, moved) for r in records}


def _spot(r: Note | Suggestion, now: Compiled, carried: dict[str, Spot]) -> Spot:
    """Where `r` stands in `now`: as carried there, else as filed there, else found by its label or fingerprint; a carried record removed or stale takes what those find where they place it."""
    spot = carried.get(r.id)
    if spot is not None and spot.state not in ("removed", "stale"):
        return spot
    own = _own(r, now)
    if spot is None or own.state == "placed" or (own.state == "whole" and spot.state == "removed"):
        return own
    return spot


def _own(r: Note | Suggestion, now: Compiled) -> Spot:
    """Where `r` stands in `now` by what it holds alone: its place where it was filed on `now`, else the one result bearing its label, else the one of its environment with its fingerprint."""
    results = now.results
    if r.on.version == now.version and 0 <= r.on.statement < len(results):
        i: int | str = r.on.statement
    else:
        labelled = [k for k, x in enumerate(results) if r.on.label and r.on.label in x.labels]
        printed = [k for k, x in enumerate(results) if x.env == r.on.env and x.fingerprint == r.on.fingerprint]
        found = labelled if labelled else printed
        i = found[0] if len(found) == 1 and results[found[0]].env == r.on.env else "ambiguous" if found else "removed"
    if isinstance(i, str):
        return Spot(i)
    text = results[i].text
    if isinstance(r, Suggestion):
        same = results[i].fingerprint == r.on.fingerprint and text.count(r.old) == 1
        return (
            Spot("placed", i, (r.at, r.at + len(r.old)))
            if same and text[r.at :].startswith(r.old)
            else Spot("stale", i)
        )
    if not r.quote:
        return Spot("whole", i)
    if results[i].fingerprint == r.on.fingerprint and r.span is not None:
        return Spot("placed", i, r.span)
    span = anchoring.place_quote(r.quote, text, near=r.span[0] if r.span else None)
    return Spot("placed" if span else "whole", i, span)


def _load(path: Path, version: str) -> dict[str, Spot]:
    """The spots kept at `path` where they are of `version`; none otherwise."""
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        if kept["version"] != version:
            return {}
        return {
            k: Spot(v["state"], v["statement"], tuple(v["span"]) if v["span"] is not None else None)
            for k, v in kept["records"].items()
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}
