"""What waits for the person's decision, as Review lists it: one list, each document's items together in the order it prints what they stand on, those on nothing now last; and what the person decided lately, newest first, each to be taken back, with the runs agents closed.

An item is a pending suggestion; an open comment an agent has spoken in, filing it or replying, unless an agent is left to answer the person's reply in it, since a comment only the person has written in never waits for them, or one filed for agents (`records.Comment.agents`), which waits for an agent and says so (`agents`); a result whose `\\lean` names its Lean that the person has not confirmed, or whose confirmation went stale (a `confirmation`); a result with a `\\todo` in it (a `todo`); or a task the person asked of an agent, which stands in the list in place of the stale suggestion it names or the comment whose thread waits for an agent's answer, and beside a suggestion that waits for one, a library's task (`library.tasks`) last, on its work; or a PDF the scan of the person's folder proposes for a work (`pdf`, `library.pdfs`), just before the library's tasks; or a run the person filed from an HTML file of the quilt (`records.run`), after them, which once an agent closed it is listed with what was decided, with the agent's answer; or a work an agent proposed for the library (`work`, `library.proposals`), after the runs, one the person put off (`later`) after everything. Each carries what it stands on as the viewer shows it in place: its head (`resolve.named`), its source in the last good compile, the span of its words there, its file and lines, and where its head prints. A record on a removed statement keeps the environment and label it was filed on (`gone`). Digests to check would be a further kind.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

from loom import blocks, coauthors, confirmations, pdfmap, records, resolve, texsource
from loom.library import add, bib, pdfs, proposals, store, tasks

#: How far back the person's decisions are listed to be taken back.
RECENT = records.RECENT
#: Why Confirm waits where only an agent's act moves it: a declaration lean/ lacks, or Lean has not read as it stands (`confirmations.Status.waits`).
AGENTS = ("missing", "unread")
#: Where an item on nothing now stands.
_NOWHERE: dict[str, Any] = {"head": "", "text": "", "span": None, "file": "", "lines": None, "at": None}


def listed(quilt: Path, documents: dict[str, Path]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Everything that waits for the person on the quilt's documents and in its library, in one list, and what they decided within `RECENT`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    documents : dict of str to Path
        Each document, quilt-relative, with its build's last good output (`tex.Build.out`), and each Markdown or Org file with records (`records.filed_on_notes`); one with none gives no items (`unplaced`).

    Returns
    -------
    tuple of list of dict
        What waits: each item's `kind` (`suggestion`, `comment`, `confirmation`, `todo`, `task`, `pdf`), the `document` it stands on ('' for the library's), a record's `variant` by its id ('' for none) and its `thread` of replies, a comment whether it is for `agents` and its filer's name for itself (`called`), an agent's record its `client`, its `id` (a task's, else the record's or confirmation's; a todo's, or an unmade confirmation's after `lean:`, is its document, file and line), `state` (a record's spot, or `unconfirmed`, `stale`, `blocked`), where it stands (`head`, `text`, `span`, `file`, `lines`, `at`, the page and height of its head, and `place`, its offset there, a stale edit's where it stood) and what its kind says: a stale edit whether its new text is `made` already, an edit the one it `redoes` ('' for none) and that one as `revises` gives it, and the person's text its Keep wrote in place of the agent's (`edited`, None where it wrote the agent's), a confirmation what `confirmations.shown` gives the card (its `lean`, the results it `uses`, why Confirm waits, `unready`, and a stale one's `parts` that changed), one never made left out where only an agent's act moves it (`AGENTS`), a reply's task that it `asks` a `reply`, a run that it `asks` a `run`, with its `says` and `values`, its file its head, a library's task what it `asks` (`digest`, `stubs`) and of which `work`, by its entry's `key`, `title`, `author` and `year`, and a proposed PDF its `work` so named, its hash (`pdf`), the file it was `found` at inside the folder, the file's own `heading`, `pages` and arXiv `version`, how it matched (`how`, `what`), the other works its file matches (`also`) and how many other files match its work (`rivals`), and a proposed work its `head` (`proposals.head`), the `row` V059's panel would show of the entry the agents gave (`proposals.start`) and what to `lookup` it by, its uses (`usage`), which PDF it `gets` and from which file (`pdf_file`), the works it is `likely` to be, the one the library `held` it as by now, and the reason the person declined it before where it was proposed `again`. Then what was decided, newest first, each with `done` (`resolved`, `deleted`, `kept`, `discarded`, `confirmed`, a PDF set `aside`) and `decided`, when, a comment an agent resolved with its resolution (`closing`, as `records.Reply`), a run an agent closed (`done` or `declined`) with its answer (`closing` too), a confirmation named by its result's number now where it stands on one, a proposed work its `outcome` (`added`, `same`, `declined`) with its `work` or `reason`, and an added one whose work lacks the PDF it `gets` that it is `unkept`.
    """
    since = (datetime.now(UTC) - RECENT).isoformat(timespec="seconds")
    items: list[dict[str, Any]] = []
    decided: list[dict[str, Any]] = []
    for document, out in documents.items():
        for whole, part in zip((items, decided), _on(quilt, document, out, since), strict=True):
            whole += ({**i, "document": document} for i in part)
    library = [{**i, "document": ""} for i in _asked(quilt)]
    aside = [{**i, "document": ""} for i in _aside(quilt, since)]
    proposed, later, settled = _proposed(quilt, since)
    runs = [t for t in records.read(quilt).tasks.values() if t.kind == records.RUN]
    library += [_run(t) for t in runs if t.running]
    decided += [{**_run(t), "done": t.ended, "decided": t.answer.time, "closing": asdict(t.answer)} for t in runs if t.answer and t.answer.time >= since]  # fmt: skip
    return items + library + proposed + later, sorted(
        decided + aside + settled, key=lambda d: d["decided"], reverse=True
    )


def unplaced(
    quilt: Path, documents: dict[str, Path]
) -> tuple[dict[str, int], dict[str, int], dict[str, dict[str, int]]]:
    """How many comments and suggestions stand open on each document `listed` gives none of: those no compile on this machine has placed; and those on what is no document of the quilt now, its file deleted, moved or renamed. Then, for each of either, how many of those open are for `agents`, and how many comments an agent `resolved` there within `RECENT`, which Decided lists none of."""
    logs = records.read(quilt)
    every: list[records.Comment | records.Suggestion] = [*logs.comments.values(), *logs.suggestions.values()]
    filed = Counter(r.document for r in every if records.standing(r))
    fresh = {d: n for d, n in filed.items() if d in documents and records.compiled(documents[d], d) is None}
    gone = {d: n for d, n in filed.items() if d not in documents}
    ours = Counter(c.document for c in logs.comments.values() if records.standing(c) and c.agents)
    since = (datetime.now(UTC) - RECENT).isoformat(timespec="seconds")
    done = Counter(c.document for c in logs.comments.values() if closed(c) and c.decided >= since)
    out = {d for d in {*ours, *done} if d not in documents or records.compiled(documents[d], d) is None}
    return fresh, gone, {d: {"agents": ours[d], "resolved": done[d]} for d in sorted(out)}


def revises(logs: records.Records, s: records.Suggestion) -> dict[str, Any] | None:
    """The suggestion `s` was filed to replace, as its card shows it: its old and new text, why, and its thread; None for none.

    `/api/records` and `listed` both give it, so the person reads what a redo or a revision answered.
    """
    was = logs.suggestions.get(s.redoes)
    return None if was is None else {"id": was.id, "old": was.old, "new": was.new, "body": was.body, "thread": [asdict(x) for x in was.thread]}  # fmt: skip


def closed(c: records.Comment) -> bool:
    """Whether a comment stands closed by an agent's resolution."""
    return c.resolved and not c.deleted and c.closing is not None and c.closing.by != records.PERSON


def _on(quilt: Path, document: str, out: Path, since: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What waits on one document, in the order it prints, and what was decided on it since `since`; nothing before its first good compile."""
    now, spots = records.place(quilt, document, out)
    if now is None:
        return [], []
    logs = records.read(quilt)
    later = cache(lambda: records.current(quilt, document, out, now))
    folder = Path(document).parent.as_posix().removeprefix(".")

    def on(r: records.Comment | records.Suggestion) -> dict[str, Any]:
        spot = spots.get(r.id, records.Spot("removed"))
        u, span = now.unit(spot.statement), spot.span
        made: dict[str, Any] = (
            {"kind": "comment", "quote": r.quote, "body": r.body, "agents": r.agents, "called": r.called}
            if isinstance(r, records.Comment)
            else {}
        )
        if isinstance(r, records.Suggestion):
            made = {"kind": "suggestion", "old": r.old, "new": r.new, "body": r.body, "redoes": r.redoes}
            made |= {"revises": revises(logs, r)}
            made["edited"] = r.edited
            made["made"] = records.made(r, spot, now, later)
        place = span[0] if span else r.at if isinstance(r, records.Suggestion) else -1
        made |= {"id": r.id, "by": r.by, "client": r.client, "variant": r.variant, "time": r.time, "state": spot.state}
        if coauthors.current.get():
            made["author"] = r.name
            made["decidedBy"] = r.decided_by
        made["place"] = place
        made["thread"] = [asdict(x) for x in r.thread]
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

    def answer(r: records.Comment | records.Suggestion, t: records.Task) -> dict[str, Any]:
        return {**on(r), "record": r.id, "kind": "task", "id": t.id, "asks": "reply", "asked": t.time}

    for n in logs.comments.values():
        if n.document == document and (t := logs.answering(n.id)):
            items.append(answer(n, t))
        elif n.document == document and records.standing(n) and (records.spoken(n) or coauthors.current.get()):
            items.append(on(n))
        elif n.document == document and n.decided and n.decided >= since:
            why = {"closing": asdict(n.closing)} if closed(n) and n.closing else {}
            decided.append({**on(n), "done": "deleted" if n.deleted else "resolved", "decided": n.decided, **why})
    for s in logs.suggestions.values():
        task = logs.asked(s.id)
        if s.document == document and not task and (t := logs.answering(s.id)):
            items.append(answer(s, t))
        if s.document == document and s.pending:
            items.append(
                {**on(s), "record": s.id, **({"kind": "task", "id": task.id, "asked": task.time} if task else {})}
            )
        elif s.document == document and (s.kept or s.discarded) and s.decided >= since:
            decided.append({**on(s), "done": "kept" if s.kept else "discarded", "decided": s.decided})
    if blocks.holds(document):
        return sorted(items, key=_order), decided
    current = texsource.read(quilt / document, now.report, out / ".sources")

    def result(i: int, proofs: bool) -> dict[str, Any]:
        r = current[i]
        start = r.report.start if r.report is not None else None
        made: dict[str, Any] = {"result": r.report.id if r.report else None, "head": resolve.title(r), "text": r.text}
        made |= {
            "proofs": [p.text for p in r.proofs] if proofs else [],
            "span": None,
            "time": None,
            "changed": [],
            "place": -1,
        }
        at = {"page": start.page, "y": start.y} if start else None
        return {**made, "file": resolve.shown(r.file, folder), "lines": [r.begin, r.end], "at": at}

    for i, got in confirmations.todos(quilt, document, current, now.report).items():
        r = current[i]
        items.append({**result(i, True), "kind": "todo", "id": f"{document}#{r.file}:{r.begin}", "state": "blocked", "todos": [vars(t) for t in got]})  # fmt: skip
    for i, said in confirmations.shown(quilt, document, current, now.report).items():
        # one never made that waits on an agent, its Lean unwritten or unread, is the card's to say, not the person's to act on
        if said["state"] == "stale" or (said["state"] == "unconfirmed" and said["waits"] not in AGENTS):
            r, made = current[i], {k: said[k] for k in ("state", "time", "changed", "lean", "unready", "uses", "parts", "proof")}  # fmt: skip
            items.append({**result(i, False), **made, "kind": "confirmation", "id": said["id"] or f"lean:{document}#{r.file}:{r.begin}", "todos": []})  # fmt: skip
    found = confirmations.found(quilt, document, current, now.report)
    for c in confirmations.read(quilt)[0]:
        if c.document == document and c.by == "person" and c.time >= since:
            head = resolve.title(current[found[c.id]]) if c.id in found else c.texts.get("head", c.on.env)
            done = {"kind": "confirmation", "id": c.id, "state": "confirmed", "done": "confirmed", "decided": c.time}
            decided.append({**done, **_NOWHERE, "head": head, "text": c.texts.get("statement", ""), "place": -1})
    return sorted(items, key=_order), decided


def _asked(quilt: Path) -> list[dict[str, Any]]:
    """The PDFs the scan of the person's folder proposes, then the library's tasks still open, oldest first, each naming its work by its entry's fields, for a row to name it as the Library does."""
    lib, out = store.load(quilt), []
    for p in pdfs.proposals(quilt):
        found = {"found": p["inside"], **{k: p.get(k) for k in ("heading", "pages", "version")}, "how": p["how"], "what": p["what"], "also": [_work(lib, w) for w in p["also"]], "rivals": p["rivals"]}  # fmt: skip
        out.append({"kind": "pdf", "id": f"pdf:{p['work']}:{p['pdf'][7:23]}", "state": "proposed", "work": _work(lib, p["work"]), "pdf": p["pdf"], **found, **_NOWHERE, "place": -1})  # fmt: skip
    for t, state in tasks.standing(quilt):
        if state == "open":
            out.append({"kind": "task", "id": t.id, "state": "open", "asks": t.kind, "work": _work(lib, t.record), "by": t.by, "time": t.time, **_NOWHERE, "place": -1})  # fmt: skip
    return out


def _proposed(quilt: Path, since: str) -> tuple[list[dict[str, Any]], ...]:
    """The works agents proposed that wait, those put off `later` apart, and those decided since `since`, as Review's rows show them."""
    known, lib = proposals.read(quilt), store.load(quilt)
    shelf = add.Shelf(quilt)
    known_works = proposals.index(shelf)
    out: tuple[list[dict[str, Any]], ...] = ([], [], [])
    for p in known.values():
        said, base = p.outcome, {"kind": "work", "id": p.id, "document": "", **_NOWHERE, "head": proposals.head(p), "place": -1}  # fmt: skip
        if p.status == "decided" and said.get("time", "") >= since:
            out[2].append({**base, "state": said["outcome"], "done": said["outcome"], "decided": said["time"], "reason": said.get("reason", ""), "unkept": said["outcome"] == "added" and proposals.gets(p) in ("file", "arxiv") and (w := lib.nodes.get(said.get("work", ""))) is not None and not w.pdf, **({"work": _work(lib, said["work"])} if said.get("work") else {})})  # fmt: skip
        if p.status == "decided":
            continue
        entry, origin, named = proposals.start(p)
        row = next(iter(add.read(quilt, entry, origin=origin, shelf=shelf) if entry else []), {})
        uses = [{k: getattr(u, k) for k in ("time", "by", "client", "why", "checked", "where", "at", "file")} for u in p.uses]  # fmt: skip
        found = proposals.held(shelf, [u.entry for u in p.uses], proposals.pdf_of(p)[0])
        before = known.get(p.again)
        item = {**base, "state": "later" if said.get("outcome") == "later" else "waiting", "row": {k: row.get(k) for k in ("entry", "from", "key", "title", "authors", "year", "untitled")}, "usage": uses, "gets": proposals.gets(p), "pdf_file": proposals.pdf_of(p)[1], "likely": [_work(lib, w.id) for w in proposals.likely(shelf, p, known=known_works)], "held": found[0].id if found else "", "again": before.outcome.get("reason", "") if before else "", **({"lookup": list(named)} if named else {})}  # fmt: skip
        out[1 if item["state"] == "later" else 0].append(item)
    return out


def _run(t: records.Task) -> dict[str, Any]:
    """A run the person filed, as a row shows it: the HTML file that asked for it, and its words and values."""
    return {"kind": "task", "id": t.id, "document": "", "state": "open", "asks": t.kind, "by": t.by, "time": t.time, **_NOWHERE, "head": t.record, "says": t.says, "values": t.values, "place": -1}  # fmt: skip


def _aside(quilt: Path, since: str) -> list[dict[str, Any]]:
    """The PDFs Not this set aside since `since` and not taken back, as Decided lists them, each on its work."""
    lib = store.load(quilt)
    return [{"kind": "pdf", "id": f"pdf:{w}:{h[7:23]}", "state": "aside", "done": "aside", "decided": t, "work": _work(lib, w), "pdf": h, **_NOWHERE, "place": -1} for (w, h), t in pdfs.aside(quilt).items() if t >= since]  # fmt: skip


def _work(lib: store.Library, work: str) -> dict[str, str]:
    """A work as a row names it, by its entry's fields."""
    w = lib.nodes.get(work)
    e = (bib.read(w.body) or [bib.Entry("misc", "")])[0] if w is not None else bib.Entry("misc", "")
    return {"id": work, "key": e.key, "title": e.fields.get("title", ""), "author": e.fields.get("author", ""), "year": bib.year(e)}  # fmt: skip


def _order(item: dict[str, Any]) -> tuple[bool, int, float, int, int]:
    """The document's order: by page, then down it, then by line and along what an item stands on; one the PDF does not place after those it does, and one on nothing now last."""
    at, lines = item["at"], item["lines"]
    page, down = (at["page"], -at["y"]) if at else (1 << 30, 0.0)
    return lines is None, page, down, lines[0] if lines else 0, item["place"]
