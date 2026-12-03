"""What waits for the person's decision, as Review lists it: one list, in the order the paper prints what each item stands on, items on nothing now last.

An item is a pending suggestion; an open note, an agent's or the person's own; a check gone stale, or found on no result (`lost`); a result a `\\todo` blocks (a `gap`); or a task the person asked of an agent, which stands in the list in place of the stale suggestion it names. Each carries what it stands on as the viewer shows it in place: its head (`resolve.named`), its source in the last good compile, the span of its words there, its file and lines, and where its head prints. A record on a removed statement keeps the environment and label it was filed on (`gone`). Formalizations and digests to check would be further kinds.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from loom import checks, pdfmap, records, resolve, texsource

#: Where an item on nothing now stands.
_NOWHERE: dict[str, Any] = {"head": "", "text": "", "span": None, "file": "", "lines": None, "at": None}


def listed(quilt: Path, document: str, out: Path) -> list[dict[str, Any]]:
    """Everything that waits for the person on the document, in one list.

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
    list of dict
        Each item's `kind` (`suggestion`, `note`, `check`, `gap`, `task`), its `id` (a task's, else the record's or check's; a gap's is its file and line), `state` (a record's spot, or `stale`, `lost`, `blocked`), and where it stands: `head`, `text`, `span`, `file`, `lines`, `at` (page and height of its head); then what its kind says. Empty before the first good compile.
    """
    now, spots = records.place(quilt, document, out)
    if now is None:
        return []
    logs = records.read(quilt)
    folder = Path(document).parent.as_posix().removeprefix(".")

    def on(key: str | None, span: tuple[int, int] | None, gone: records.On) -> dict[str, Any]:
        u = now.unit(key)
        if u is None:
            return {**_NOWHERE, "gone": {"env": gone.env, "label": gone.label}}
        r = u.result
        extent = r.report if r is not None and u.proof is None else pdfmap.extent(now.report, u.file, u.begin, u.end)
        at = {"page": extent.start.page, "y": extent.start.y} if extent and extent.start else None
        where = {"file": resolve.shown(u.file, folder), "lines": [u.begin, u.end], "at": at}
        return {"head": resolve.named(u), "text": u.text, "span": span, **where, "now": u.text[slice(*span or (0, 0))]}

    items: list[dict[str, Any]] = []
    for n in logs.notes.values():
        if n.document == document and not n.resolved:
            spot = spots.get(n.id, records.Spot("removed"))
            made = {"kind": "note", "id": n.id, "by": n.by, "time": n.time, "state": spot.state}
            items.append({**made, "quote": n.quote, "body": n.body, **on(spot.statement, spot.span, n.on)})
    for s in logs.suggestions.values():
        if s.document == document and s.pending:
            spot, task = spots.get(s.id, records.Spot("removed")), logs.asked(s.id)
            made = {"kind": "task", "id": task.id, "asked": task.time} if task else {"kind": "suggestion", "id": s.id}
            made |= {"record": s.id, "by": s.by, "time": s.time, "state": spot.state}
            items.append({**made, "old": s.old, "new": s.new, "body": s.body, **on(spot.statement, spot.span, s.on)})
    current = texsource.read(quilt / document, now.report, out / ".sources")
    standing, lost = checks.standings(quilt, document, current, now.report)
    for i, st in standing.items():
        r = current[i]
        if st.state not in ("stale", "blocked"):
            continue
        start = r.report.start if r.report is not None else None
        items.append(
            {
                "kind": "check" if st.state == "stale" else "gap",
                "id": st.check.id if st.state == "stale" and st.check else f"{r.file}:{r.begin}",
                "state": st.state,
                "time": st.check.time if st.check else None,
                "result": r.report.id if r.report is not None else None,
                "head": resolve.title(r),
                "text": r.text,
                "span": None,
                "proofs": [p.text for p in r.proofs],
                "file": resolve.shown(r.file, folder),
                "lines": [r.begin, r.end],
                "at": {"page": start.page, "y": start.y} if start else None,
                "changed": list(st.changed),
                "gaps": [vars(g) for g in st.gaps],
            }
        )
    for c in lost:
        gone = {"gone": {"env": c.on.env, "label": c.on.label}}
        items.append({"kind": "check", "id": c.id, "state": "lost", "time": c.time, **_NOWHERE, **gone})
    return sorted(items, key=_order)


def _order(item: dict[str, Any]) -> tuple[bool, int, float, int, int]:
    """The paper's order: by page, then down it, then by line and along what an item stands on; one the PDF does not place after those it does, and one on nothing now last."""
    at, span, lines = item["at"], item["span"], item["lines"]
    page, down = (at["page"], -at["y"]) if at else (1 << 30, 0.0)
    return lines is None, page, down, lines[0] if lines else 0, span[0] if span else -1
