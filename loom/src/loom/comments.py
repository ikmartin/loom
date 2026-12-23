"""The open comments of a quilt as text, for `loom comments`: those an agent may resolve (filed for agents, or on a document `[agents] deny` does not name), or the person's alone, each with its id, where it stands in the source as it is now, the words it stands on, what it says and its replies; and its suggestions, for `loom suggestions`.

A comment whose place is not known is listed like any other and says so: its document no document of the quilt now, or not compiled here, or what it stood on gone. An empty list so means that none is open, names the quilt and the document it was asked of, and is never given where a line of the log did not read.
"""

from __future__ import annotations

from pathlib import Path

from loom import documents, quiltfile, records, resolve
from loom.confirmations import day
from loom.records import PERSON, Comment, Compiled, Spot, Suggestion
from loom.tex import Build
from loom.texsource import Heading


def listed(quilt: Path, agents: bool, document: str | None = None) -> str:
    """What `loom comments` prints.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    agents : bool
        Whether to list those an agent may resolve (`records.resolve_own`), else the rest, the person's alone.
    document : str, optional
        One document, quilt-relative. Default: every one.

    Returns
    -------
    str
        How many are open, then each, by document and down it, those with no place last; then how an agent answers one, and each line of the log that did not read. One line where none is open.
    """
    logs = records.read(quilt)
    free = {d: quiltfile.keeps(quilt, quilt / d) is None for d in {c.document for c in logs.comments.values()}}
    every = [c for c in logs.comments.values() if records.standing(c) and (c.agents or free[c.document]) == agents]
    mine = [c for c in every if document in (None, c.document)]
    whose = "for agents to settle" if agents else "for the person alone"
    on = f" on {document}" if document is not None else ""
    lost = [p for p in logs.problems if p.startswith(records.COMMENTS.as_posix())]
    unread = f"{len(lost)} line{'s' if len(lost) > 1 else ''} of {records.COMMENTS.as_posix()} did not read, so a comment may be missing here:\n" + "\n".join(f"  {p}" for p in lost)  # fmt: skip
    if not mine and lost:
        return f"What is open, {whose}{on}, is not all known in {quilt}. {unread}"
    if not mine:
        rest = f" {len(every)} on its other documents." if every else ""
        return f"No open comment is {whose}{on} in {quilt}.{rest}"
    outs = {d: Build(quilt, d).out for d in documents.listed(quilt)} | records.filed_on_notes(quilt)
    said = []
    for d in sorted({c.document for c in mine}):
        now, spots = records.found(quilt, d, outs[d]) if d in outs else (None, {})
        here = [(_order(now, spots.get(c.id)), c) for c in mine if c.document == d]
        said += [one(c, now, spots.get(c.id), d in outs) for _, c in sorted(here, key=lambda x: x[0])]
    n = len(mine)
    head = f"{n} open comment{'s' if n > 1 else ''} {whose}{on}:"
    foot = (
        "Once its finding no longer holds, fixed in a file you may edit or shown to be wrong: loom comment --resolve ID --says 'what was done'. For the person to judge: loom comment --reply ID --for person --says 'why'."
        if agents
        else "Only the person resolves these, each on a document agents may not write; loom comment --reply ID --says '…' answers one in its thread."
    )
    return "\n\n".join([head, *said, foot, *([unread] if lost else [])])


def suggested(quilt: Path, document: str | None = None, query: str = "") -> str:
    """What `loom suggestions` prints.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str, optional
        One document, quilt-relative. Default: every one.
    query : str, default ''
        What in `document` they stand on, as `resolve.find` and `resolve.find_prose` take it; '' for the whole document.

    Returns
    -------
    str
        How many, then each, by document and down it, with its state, then as `one` gives it; and each line of the log that did not read.

    Raises
    ------
    LookupError
        Where `query` names nothing in `document` as it stands.
    """
    logs = records.read(quilt)
    mine = [s for s in logs.suggestions.values() if document in (None, s.document)]
    outs = {d: Build(quilt, d).out for d in documents.listed(quilt)} | records.filed_on_notes(quilt)
    said = []
    for d in sorted({s.document for s in mine} | ({d for d in [document] if d and query})):
        now, spots = records.found(quilt, d, outs[d]) if d in outs else (None, {})
        here = [s for s in mine if s.document == d]
        if query:
            if not (keys := _named(now, query, d)):
                raise LookupError(f"{query!r} names nothing in {d} as it stands")
            here = [s for s in here if (t := spots.get(s.id)) is not None and t.statement in keys]
        for _, s in sorted(((_order(now, spots.get(s.id)), s) for s in here), key=lambda x: x[0]):
            first, *rest = one(s, now, spots.get(s.id), d in outs).split("\n")
            said.append("\n".join([first, f"  {_state(s, spots.get(s.id))}", *rest]))
    on = f" on {query!r} of {document}" if query else f" on {document}" if document else ""
    lost = [f"  {p}" for p in logs.problems if p.startswith(records.SUGGESTIONS.as_posix())]
    head = f"{len(said)} suggestion{'' if len(said) == 1 else 's'} filed{on}" + (":" if said else ".")
    return "\n\n".join([head, *said, *(["Lines of the log that did not read:\n" + "\n".join(lost)] if lost else [])])


def _named(now: Compiled | None, query: str, document: str) -> set[str]:
    """The keys of the units `query` names in `now` (`Compiled.unit`): a result and its proofs, a section's paragraphs, or one paragraph."""
    if now is None:
        return set()
    folder = Path(document).parent.as_posix().removeprefix(".")
    keys = set()
    for r in resolve.find(now.results, now.report, query, folder):
        i = now.results.index(r)
        keys |= {str(i), *(f"{i}/{k}" for k in range(len(r.proofs)))}
    for f in [] if keys else resolve.find_prose(now.prose, query, folder):
        held = resolve.within(now.prose, now.prose.headings.index(f)) if isinstance(f, Heading) else [now.prose.paragraphs.index(f)]  # fmt: skip
        keys |= {f"p{j}" for j in held}
    return keys


def _state(s: Suggestion, spot: Spot | None) -> str:
    """A suggestion's state as `loom suggestions` says it: decided, else whether its old text stands as Keep needs it."""
    if s.kept or s.discarded or s.redone:
        if s.kept:
            return "kept by the person, with their edit" if s.edited is not None else "kept by the person"
        return "discarded by the person" if s.discarded else f"redone as {s.redone}"
    stands = {
        "placed": "its old text standing once, as Keep needs",
        "stale": "stale: its old text no longer stands once",
    }
    return f"waiting for the person, {stands.get(spot.state if spot else '', 'its place lost')}"


def _order(now: Compiled | None, spot: Spot | None) -> tuple[bool, int, int, int]:
    """Where a comment comes in its document, in reading order across the files it reads; one with no place last."""
    u = now.unit(spot.statement) if now is not None and spot is not None else None
    if now is None or spot is None or u is None:
        return True, 0, 0, 0
    segments = now.prose.segments
    k = next((k for k, (f, a, b) in enumerate(segments) if f == u.file and a <= u.offset <= b), len(segments))
    return False, k, u.offset, spot.span[0] if spot.span else -1


def one(c: Comment | Suggestion, now: Compiled | None, spot: Spot | None, there: bool) -> str:
    """One comment, or one suggestion, its old words in place of a quote: its id and place, the words it stands on, what it says, its thread, and who reopened it. `now` and `spot` are of `records.found`, `there` whether its document is one of the quilt's."""
    edit = isinstance(c, Suggestion)
    chosen = c.old if isinstance(c, Suggestion) else c.quote
    u = now.unit(spot.statement) if now is not None and spot is not None else None
    was = "a paragraph" if c.on.env == "prose" else f"a {c.on.env}{f' ({c.on.label})' if c.on.label else ''}"
    quote = _block("filed on the words", chosen) if chosen else []
    if u is not None and spot is not None:
        folder = Path(c.document).parent.as_posix().removeprefix(".")
        file = resolve.shown(u.file, folder)
        of = "" if file == c.document else f", in {c.document}"
        head = f"{resolve.named(u)}, {file} lines {u.begin}–{u.end}{of}"
        whole = "paragraph" if u.result is None else "proof" if u.proof is not None else "result"
        if spot.span is not None:
            words = u.text[slice(*spot.span)]
            lines = _block("on the words", words) + (quote if words != chosen else [])
        elif chosen:
            lines = [f"  its words are no longer there{'' if edit else f', so it stands on the whole {whole}'}", *quote]
        else:
            lines = [f"  on the whole {whole}"]
    elif not there:
        head, lines = f"{c.document}, which is no document of the quilt now", quote
    elif now is None:
        head, lines = f"{was} of {c.document}, which is not compiled here, so its place is not known", quote
    else:
        why = "may be any of several alike now" if spot is not None and spot.state == "ambiguous" else "is gone"
        head, lines = f"{c.document}: it has lost its place, as what it stood on, {was}, {why}", quote
    lines += _block("to become", c.new or "(nothing)") if isinstance(c, Suggestion) else []
    lines += _block("kept as the person edited it", c.edited or "(nothing)") if isinstance(c, Suggestion) and c.edited is not None else []  # fmt: skip
    called, empty = ("", "(no reason given)") if isinstance(c, Suggestion) else (c.called, "(no words, a highlight)")
    lines += _block(f"{_who(c.by, c.name, called, c.client)}, {day(c.time)}", c.body or empty)
    for r in c.thread:
        lines += _block(
            f"{_who(r.by, r.name, r.called, r.client)} {'resolved it' if r.closed else 'replied'}, {day(r.time)}",
            r.body,
        )
    if isinstance(c, Comment) and c.reopened is not None:
        lines += _block(f"reopened by {_who(c.reopened.by, c.reopened.name, '')}, {day(c.reopened.time)}", "")
    return "\n".join([f"{c.id}  {head}", *lines])


def _who(by: str, name: str, called: str, client: str = "") -> str:
    """Who wrote something: the person, by their name where they gave one; an agent, by its client where known and what it calls itself."""
    if by == PERSON:
        return name or "the person"
    agent = f"an agent ({client})" if client else "an agent"
    return f"{agent} calling itself {called!r}" if called else agent


def _block(head: str, text: str) -> list[str]:
    """`head`, then `text` under it, indented, as many lines as it has; `head` alone for no text."""
    body = text.strip("\n").splitlines()
    return [f"  {head}{':' if body else ''}", *(f"    {line}".rstrip() for line in body)]
