"""Find a result of a document by what an agent has in hand, and say what it uses and what uses it.

A query is what a result's head prints (`Lemma 3.2`, `Theorem A`, with or without its note and closing period), its number alone (`3.2`) or after the start of its name (`lem 3.2`, as the viewer's `⌘K` takes it), a label, a fingerprint (`texsource.Result.fingerprint`) or a file and a line in it (`draft.tex:120`). Numbers are the last good compile's, and a result written since has none. A result uses what its statement and its proofs mention: the results their `\\ref`, `\\uses`, `\\pageref` and cleveref's references point into, and the works their `\\cite` names.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path

from loom import texreport
from loom.texsource import Mention, Result

#: What a copied head may carry beyond its name and number: a note in parentheses, a closing period.
_DECOR = re.compile(r"\s*(\(.*\))?\.?$")
#: A file and a line in it, as grep gives them; the file relative to the quilt.
_PLACE = re.compile(r"(?P<file>.+):(?P<line>\d+)")
#: How each state reads.
_STATES = {
    "compiled": "compiled: as the last good compile read it",
    "changed": "changed since the last good compile, whose number it keeps",
    "unconfirmed": "unconfirmed: written since the last good compile, which has not numbered it",
}


def find(results: list[Result], report: texreport.Report, query: str, folder: str = "") -> list[Result]:
    """The results a query names.

    Parameters
    ----------
    results : list of Result
        The document's results, from `texsource.read`.
    report : texreport.Report
        The last good compile's report, which says what result an equation's or item's label sits in.
    query : str
        A printed head or number, a label, a fingerprint, or `FILE:LINE`.
    folder : str, default ''
        The document's folder in the quilt, from which a `FILE:LINE` names its file.

    Returns
    -------
    list of Result
        In reading order: none for a query that names nothing, several for one that names more than one.
    """
    query = query.strip()
    head = _DECOR.sub("", " ".join(query.replace("~", " ").split())).casefold()
    name, _, number = head.rpartition(" ")
    place = _PLACE.fullmatch(query)
    labelled = _holders(results, report)(query)
    out = []
    for r in results:
        printed = (r.report.printed.casefold(), r.number.casefold()) if r.report else ()
        short = bool(name and printed and printed[1] == number and printed[0].startswith(name))
        at = (
            place is not None
            and os.path.normpath(place["file"]) == shown(r.file, folder)
            and r.begin <= int(place["line"]) <= r.end
        )
        if (head and head in printed) or short or labelled is r or query == r.fingerprint or at:
            out.append(r)
    return out


def _holders(results: list[Result], report: texreport.Report) -> Callable[[str], Result | None]:
    """A function from a label to the result it names, or the result holding the equation or item it names as of the last good compile; None for neither."""
    own: dict[str, Result] = {}
    for r in results:
        for key in r.labels:
            own.setdefault(key, r)
    paired = {id(r.report): r for r in results if r.report is not None}

    def holder(key: str) -> Result | None:
        target = None if key in own else report.target(key)
        return own.get(key) or (paired.get(id(target)) if target is not None else None)

    return holder


def describe(
    result: Result, results: list[Result], report: texreport.Report, root: Path, folder: str = "", check: str = ""
) -> str:
    """What the command prints for one result.

    Parameters
    ----------
    result : Result
        The result found.
    results : list of Result
        Every result of the document, for what uses it.
    report : texreport.Report
        The last good compile's report.
    root : Path
        The document's folder, whose files give the result's source.
    folder : str, default ''
        That folder relative to the quilt, so files are named as the quilt has them.
    check : str, default ''
        How the person's check of it stands (`checks.Standing.said`); '' leaves it out.

    Returns
    -------
    str
        Its head, place, labels, proofs, state and check; its source; then what it uses, what it cites and what uses it.
    """
    holder, order = _holders(results, report), {id(r): i for i, r in enumerate(results)}
    lines = [f"{title(result)}, {shown(result.file, folder)} lines {result.begin}–{result.end}"]
    lines += [f"  label {key}" for key in result.labels]
    lines += [f"  proof {shown(p.file, folder)} lines {p.begin}–{p.end}" for p in result.proofs]
    lines += [f"  {_STATES[result.state]}", *([f"  {check}"] if check else []), ""]
    text = (root / result.file).read_text(encoding="utf-8", errors="replace").split("\n")
    lines += [*text[result.begin - 1 : result.end], ""]
    uses: dict[int, tuple[Result, set[str]]] = {}
    cites: dict[str, set[str]] = {}
    for where, m in _mentions(result):
        if m.kind == "cite":
            for key in m.keys:
                cites.setdefault(key, set()).add(where)
        for target in _targets(m, holder):
            if target is not result:
                uses.setdefault(id(target), (target, set()))[1].add(where)
    used: dict[int, tuple[Result, set[str]]] = {}
    for other in results:
        for where, m in _mentions(other):
            if other is not result and any(t is result for t in _targets(m, holder)):
                used.setdefault(id(other), (other, set()))[1].add(where)
    uses = dict(sorted(uses.items(), key=lambda item: order[item[0]]))
    lines += _group("Uses", "result", "the", [(title(r), w, r.label) for r, w in uses.values()])
    lines += _group("Cites", "work", "the", [("", w, key) for key, w in cites.items()])
    lines += _group("Used by", "result", "its", [(title(r), w, r.label) for r, w in used.values()])
    return "\n".join(lines)


def refusal(query: str, named: list[Result], document: str, folder: str = "", command: str = "loom resolve") -> str:
    """What a command that takes a query says when it names no result, or several.

    Parameters
    ----------
    query : str
        The query as asked.
    named : list of Result
        What `find` gave for it: none, or more than one.
    document : str
        The document's file in the quilt.
    folder : str, default ''
        The document's folder in the quilt.
    command : str, default 'loom resolve'
        The command asked, which each line for several names again.

    Returns
    -------
    str
        For none, what to ask with instead; for several, each with the command that names it alone, by its label or else its file and first line.
    """
    if not named:
        return f"{query!r} names no result of {document}: ask with a head the PDF prints, a label or FILE:LINE"
    asks = [(title(r), r.label or f"{shown(r.file, folder)}:{r.begin}") for r in named]
    wide = max(len(head) for head, _ in asks)
    return "\n".join(
        [f"{query!r} names {len(named)} results of {document}; ask again with one of these:"]
        + [f"  {head:<{wide}}  {command} {ask}" for head, ask in asks]
    )


def title(r: Result) -> str:
    """A result as its head prints it.

    Parameters
    ----------
    r : Result
        The result.

    Returns
    -------
    str
        `Lemma 3.5 (Existence of embedding data.)`; its environment for one no compile has reported.
    """
    if r.report is None or not r.report.printed:
        return r.env
    return r.report.printed + (f" ({r.report.note})" if r.report.note else "")


def _mentions(r: Result) -> Iterator[tuple[str, Mention]]:
    """Each mention of a result's statement and of its proofs, with where it stands: `statement` or `proof`."""
    yield from (("statement", m) for m in r.mentions)
    yield from (("proof", m) for p in r.proofs for m in p.mentions)


def _targets(m: Mention, holder: Callable[[str], Result | None]) -> list[Result]:
    """The results a reference or `\\uses` points into."""
    if m.kind not in ("ref", "xref", "pageref", "uses"):
        return []
    return [r for key in m.keys if (r := holder(key)) is not None]


def _group(heading: str, noun: str, whose: str, items: list[tuple[str, set[str], str]]) -> list[str]:
    """A heading with its count, then each item's columns aligned, an empty column left out: its name, where it is mentioned when not in the statement alone (`in the proof`, or `in its proof` for what uses the result), and its label or citation key, last since it may be long."""
    if not items:
        return [f"{heading} no {noun}."]
    said = {"proof": f"in {whose} proof", "proof statement": f"in {whose} statement and proof"}
    table = [(name, said.get(" ".join(sorted(where)), ""), key) for name, where, key in items]
    columns = [c for c in zip(*table, strict=True) if any(c)]
    widths = [max(map(len, c)) for c in columns]
    rows = [
        "  " + "  ".join(v.ljust(w) for v, w in zip(row, widths, strict=True)).rstrip()
        for row in zip(*columns, strict=True)
    ]
    return [f"{heading} {len(items)} {noun}{'s' if len(items) > 1 else ''}:", *rows]


def shown(file: str, folder: str) -> str:
    """A file of the document's folder as the quilt names it.

    Parameters
    ----------
    file : str
        The file, relative to the document's folder.
    folder : str
        The document's folder in the quilt, '' for its root.

    Returns
    -------
    str
        The file, quilt-relative.
    """
    return f"{folder}/{file}" if folder else file
