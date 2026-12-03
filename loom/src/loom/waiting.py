"""What waits for the person's decision, as Review lists it: one list, in the order the paper prints what each item stands on, items on nothing now last; and what the person decided lately, newest first, each to be taken back.

An item is a pending suggestion; an open note, an agent's or the person's own; a check gone stale, or found on no result (`lost`); a result a `\\todo` blocks (a `gap`); or a task the person asked of an agent, which stands in the list in place of the stale suggestion it names. Each carries what it stands on as the viewer shows it in place: its head (`resolve.named`), its source in the last good compile, the span of its words there, its file and lines, and where its head prints. A record on a removed statement keeps the environment and label it was filed on (`gone`); a lost check, the head and text it pinned. Formalizations and digests to check would be further kinds.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from loom import checks, pdfmap, records, resolve, texsource

#: How far back the person's decisions are listed to be taken back.
RECENT = timedelta(days=7)
#: Where an item on nothing now stands.
_NOWHERE: dict[str, Any] = {"head": "", "text": "", "span": None, "file": "", "lines": None, "at": None}


def listed(quilt: Path, document: str, out: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Everything that waits for the person on the document, in one list, and what they decided within `RECENT`.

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
    tuple of list of dict
        What waits: each item's `kind` (`suggestion`, `note`, `check`, `gap`, `task`), its `id` (a task's, else the record's or check's; a gap's is its file and line), `state` (a record's spot, or `stale`, `lost`, `blocked`), where it stands (`head`, `text`, `span`, `file`, `lines`, `at`, the page and height of its head, and `place`, its offset there, a stale edit's where it stood) and what its kind says: a stale edit whether its new text is `made` already, an edit the one it `redoes` ('' for none), a stale check the `parts` that changed. Then what was decided, newest first, each with `done` (`resolved`, `kept`, `discarded`, `checked`) and `decided`, when, a check named by its result's number now where it stands on one, and a lost check discarded as it was. Both empty before the first good compile.
    """
    now, spots = records.place(quilt, document, out)
    if now is None:
        return [], []
    logs = records.read(quilt)
    folder = Path(document).parent.as_posix().removeprefix(".")
    since = (datetime.now(UTC) - RECENT).isoformat(timespec="seconds")

    def on(r: records.Note | records.Suggestion) -> dict[str, Any]:
        spot = spots.get(r.id, records.Spot("removed"))
        u, span = now.unit(spot.statement), spot.span
        made: dict[str, Any] = {"kind": "note", "quote": r.quote, "body": r.body} if isinstance(r, records.Note) else {}
        if isinstance(r, records.Suggestion):
            made = {"kind": "suggestion", "old": r.old, "new": r.new, "body": r.body, "redoes": r.redoes}
            made["made"] = r.pending and spot.state == "stale" and u is not None and r.made(u.text)
        place = span[0] if span else r.at if isinstance(r, records.Suggestion) else -1
        made |= {"id": r.id, "by": r.by, "time": r.time, "state": spot.state, "place": place}
        if u is None:
            return {**made, **_NOWHERE, "gone": {"env": r.on.env, "label": r.on.label}}
        res = u.result
        extent = (
            res.report if res is not None and u.proof is None else pdfmap.extent(now.report, u.file, u.begin, u.end)
        )
        at = {"page": extent.start.page, "y": extent.start.y} if extent and extent.start else None
        where = {"file": resolve.shown(u.file, folder), "lines": [u.begin, u.end], "at": at, "text": u.text}
        return {**made, "head": resolve.named(u), "span": span, **where, "now": u.text[slice(*span or (0, 0))]}

    items: list[dict[str, Any]] = []
    decided: list[dict[str, Any]] = []
    for n in logs.notes.values():
        if n.document == document and not n.resolved:
            items.append(on(n))
        elif n.document == document and n.decided >= since:
            decided.append({**on(n), "done": "resolved", "decided": n.decided})
    for s in logs.suggestions.values():
        task = logs.asked(s.id)
        if s.document == document and s.pending:
            items.append(
                {**on(s), "record": s.id, **({"kind": "task", "id": task.id, "asked": task.time} if task else {})}
            )
        elif s.document == document and (s.kept or s.discarded) and s.decided >= since:
            decided.append({**on(s), "done": "kept" if s.kept else "discarded", "decided": s.decided})
    current = texsource.read(quilt / document, now.report, out / ".sources")
    standing, lost = checks.standings(quilt, document, current, now.report)
    for i, st in standing.items():
        r = current[i]
        if st.state not in ("stale", "blocked"):
            continue
        start = r.report.start if r.report is not None else None
        stale = st.state == "stale" and st.check is not None
        item: dict[str, Any] = {"kind": "check" if stale else "gap", "state": st.state, "place": -1, "span": None}
        item |= {
            "id": st.check.id if stale and st.check else f"{r.file}:{r.begin}",
            "result": r.report.id if r.report else None,
        }
        item |= {
            "head": resolve.title(r),
            "text": r.text,
            "proofs": [p.text for p in r.proofs],
            "gaps": [vars(g) for g in st.gaps],
        }
        item |= {
            "file": resolve.shown(r.file, folder),
            "lines": [r.begin, r.end],
            "time": st.check.time if st.check else None,
        }
        item |= {"at": {"page": start.page, "y": start.y} if start else None, "changed": list(st.changed)}
        if stale and st.check:
            item["parts"] = checks.changes(quilt, document, current, now.report, i, st.check)
        items.append(item)
    for c in lost:
        kept = {
            "head": c.texts.get("head", ""),
            "text": c.texts.get("statement", ""),
            "proofs": [c.texts.get("proof", "")],
        }
        gone = {"gone": {"env": c.on.env, "label": c.on.label}}
        items.append(
            {"kind": "check", "id": c.id, "state": "lost", "time": c.time, **_NOWHERE, **kept, **gone, "place": -1}
        )
    found = checks.found(quilt, document, current, now.report)
    for c in checks.read(quilt)[0]:
        if c.document == document and c.by == "person" and c.time >= since:
            head = resolve.title(current[found[c.id]]) if c.id in found else c.texts.get("head", c.on.env)
            done = {"kind": "check", "id": c.id, "state": "checked", "done": "checked", "decided": c.time, "place": -1}
            decided.append({**done, **_NOWHERE, "head": head, "text": c.texts.get("statement", "")})
    for c, time in checks.discarded(quilt):
        if c.document == document and time >= since:
            done = {"kind": "check", "id": c.id, "state": "lost", "done": "discarded", "decided": time, "place": -1}
            decided.append(
                {**done, **_NOWHERE, "head": c.texts.get("head", c.on.env), "text": c.texts.get("statement", "")}
            )
    return sorted(items, key=_order), sorted(decided, key=lambda d: d["decided"], reverse=True)


def _order(item: dict[str, Any]) -> tuple[bool, int, float, int, int]:
    """The paper's order: by page, then down it, then by line and along what an item stands on; one the PDF does not place after those it does, and one on nothing now last."""
    at, lines = item["at"], item["lines"]
    page, down = (at["page"], -at["y"]) if at else (1 << 30, 0.0)
    return lines is None, page, down, lines[0] if lines else 0, item["place"]
