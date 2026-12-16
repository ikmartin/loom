"""Find a result of a document by what an agent has in hand, and say what it uses and what uses it.

A query is what a result's head prints (`Lemma 3.2`, `Theorem A`, with or without its note and closing period), its number alone (`3.2`) or after the start of its name (`lem 3.2`, as the viewer's `⌘K` takes it), a label, a fingerprint (`texsource.Result.fingerprint`) or a file and a line in it (`draft.tex:120`), in the result or its proof. Where it names no result, it may name a section (`find_prose`) by its label, its number (`Section 3.1`) or its title, or a paragraph of prose by a line in it. Numbers are the last good compile's, and a result written since has none. A result uses what its statement and its proofs mention: the results their `\\ref`, `\\uses`, `\\pageref` and cleveref's references point into, and the works their `\\cite` names.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from loom import blocks, texreport, texsource
from loom.texsource import Heading, Mention, Paragraph, Prose, Result

if TYPE_CHECKING:
    from loom.records import Unit

#: What a copied head may carry beyond its name and number: a note in parentheses, a closing period.
_DECOR = re.compile(r"\s*(\(.*\))?\.?$")
#: A file and a line in it, as grep gives them; the file relative to the quilt.
_PLACE = re.compile(r"(?P<file>.+):(?P<line>\d+)")
#: A section asked for by its number: `Section 3.1`, `subsection 3.1`, `§3.1`, `sec. 3.1`.
_SECTION = re.compile(r"(?:§|(?:sub)*sec(?:tion)?\.?)\s*(?P<number>\S+?)\.?", re.I)
#: Sectioning commands, outermost first: a section holds the headings after it down to the next of its rank or an outer one.
RANKS = ("part", "chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph")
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
    labelled = holders(results, report)(query)
    out = []
    for r in results:
        printed = (r.report.printed.casefold(), r.number.casefold()) if r.report else ()
        short = bool(name and printed and printed[1] == number and printed[0].startswith(name))
        at = place is not None and any(
            os.path.normpath(place["file"]) == shown(f, folder) and a <= int(place["line"]) <= b
            for f, a, b in [(r.file, r.begin, r.end), *((p.file, p.begin, p.end) for p in r.proofs)]
        )
        if (head and head in printed) or short or labelled is r or query == r.fingerprint or at:
            out.append(r)
    return out


def find_prose(prose: Prose, query: str, folder: str = "") -> list[Heading | Paragraph]:
    """The headings, or the paragraph, a query names where it names no result.

    Parameters
    ----------
    prose : texsource.Prose
        The document's prose, from `texsource.prose`.
    query : str
        A heading's label, its number after its name or `§` (`Section 3.1`), its number alone or its title; or `FILE:LINE`, a heading's line or a line of a paragraph.
    folder : str, default ''
        The document's folder in the quilt, from which a `FILE:LINE` names its file.

    Returns
    -------
    list of Heading or Paragraph
        In reading order; none for a query that names nothing.
    """
    query = query.strip()
    if place := _PLACE.fullmatch(query):
        file, line = os.path.normpath(place["file"]), int(place["line"])
        return [
            *(h for h in prose.headings if shown(h.file, folder) == file and h.line == line),
            *(g for g in prose.paragraphs if shown(g.file, folder) == file and g.begin <= line <= g.end),
        ]
    m = _SECTION.fullmatch(query)
    number, title = m["number"] if m else query.rstrip("."), " ".join(query.strip("\"'“”").split()).casefold()
    return [h for h in prose.headings if query == h.label or number == h.number != "" or title == h.title.casefold()]


def within(prose: Prose, k: int) -> list[int]:
    """The paragraphs a heading holds, its own and those under the headings inside it, by their indices in `prose.paragraphs`.

    Parameters
    ----------
    prose : texsource.Prose
        The document's prose.
    k : int
        The heading's index in `prose.headings`.

    Returns
    -------
    list of int
    """
    heads, rank = prose.headings, _rank(prose.headings[k].name)
    end = next((j for j in range(k + 1, len(heads)) if _rank(heads[j].name) <= rank), len(heads))
    return [j for j, g in enumerate(prose.paragraphs) if k <= g.section < end]


def describe_prose(found: Heading | Paragraph, prose: Prose, root: Path, folder: str = "") -> str:
    """What `loom resolve` prints for a section or a paragraph of prose.

    Parameters
    ----------
    found : Heading or Paragraph
        What the query named (`find_prose`).
    prose : texsource.Prose
        The document's prose.
    root : Path
        The document's folder, whose files give a paragraph's source.
    folder : str, default ''
        That folder relative to the quilt.

    Returns
    -------
    str
        A heading's name, number, title, place, label and the lines of the prose it holds; a paragraph's section, lines and source.
    """
    say = "Quote its words to loom comment or loom suggest, naming {}."
    if isinstance(found, Heading):
        k = prose.headings.index(found)
        held = [prose.paragraphs[j] for j in within(prose, k)]
        lines = [f"{section(found)}, {shown(found.file, folder)} line {found.line}"]
        lines += [f"  label {found.label}"] if found.label else []
        note = blocks.holds(found.file)
        lines += [f"  {'' if note else 'prose: '}{len(held)} paragraph{'s' if len(held) != 1 else ''}{'' if note else ' outside its results and proofs'}"]  # fmt: skip
        lines += [f"    {shown(g.file, folder)} lines {g.begin}–{g.end}" for g in held]
        if note:
            return "\n".join([*lines, say.format(f"it by its title or id with --document {shown(found.file, folder)}, or by a FILE:LINE")])  # fmt: skip
        return "\n".join([*lines, say.format("the section by its label, number or title, or a FILE:LINE in its prose")])
    h = prose.headings[found.section] if found.section >= 0 else None
    if texsource.preamble(found.text):
        head = "The preamble"
    elif blocks.holds(found.file):
        head = _under(h, found.begin, found.end) if h else f"a paragraph of the top of {found.file}"
        head = head[0].upper() + head[1:]
    else:
        head = f"A paragraph of {section(h) if h else 'the front matter'}"
    text = (root / found.file).read_text(encoding="utf-8", errors="replace").split("\n")
    lines = [
        f"{head}, {shown(found.file, folder)} lines {found.begin}–{found.end}",
        "",
        *text[found.begin - 1 : found.end],
    ]
    return "\n".join([*lines, "", say.format("a FILE:LINE in it")])


def holders(results: list[Result], report: texreport.Report) -> Callable[[str], Result | None]:
    """A function from a label to the result it names, or the result holding the equation or item it names as of the last good compile.

    Parameters
    ----------
    results : list of Result
        The document's results.
    report : texreport.Report
        The last good compile's report.

    Returns
    -------
    callable
        From a label to its result; None for neither.
    """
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
    result: Result,
    results: list[Result],
    report: texreport.Report,
    root: Path,
    folder: str = "",
    confirmation: str = "",
    lean: Sequence[str] = (),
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
    confirmation : str, default ''
        The person's confirmation of its Lean (`confirmations.Status.said`); '' leaves it out.
    lean : sequence of str, default ()
        How the Lean its `\\lean` names stands, a line each, under the confirmation.

    Returns
    -------
    str
        Its head, place, labels, proofs, state, confirmation and Lean; its source; then what it uses, what it cites and what uses it.
    """
    holder, order = holders(results, report), {id(r): i for i, r in enumerate(results)}
    lines = [f"{title(result)}, {shown(result.file, folder)} lines {result.begin}–{result.end}"]
    lines += [f"  label {key}" for key in result.labels]
    lines += [f"  proof {shown(p.file, folder)} lines {p.begin}–{p.end}" for p in result.proofs]
    lines += [
        f"  {_STATES[result.state]}",
        *([f"  {confirmation}"] if confirmation else []),
        *(f"  {x}" for x in lean),
        "",
    ]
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
        The document's file in the quilt, or the names of several, for a query that names nothing in any.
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
        if command == "loom resolve":  # which alone finds the person's notes too
            return f"{query!r} names no result or section of {document} and none of the person's notes: ask with a head the PDF prints, a label, a section's number or title, or FILE:LINE, or for a note with its id, its exact title or its path"
        return f"{query!r} names no result or section of {document}: ask with a head the PDF prints, a label, a section's number or title, or FILE:LINE"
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


def named(u: Unit) -> str:
    """What a comment or a suggestion stands on, as the viewer and the agent's commands name it.

    Parameters
    ----------
    u : records.Unit
        A result, one of its proofs or a paragraph of prose.

    Returns
    -------
    str
        `Lemma 3.2`, `the proof of Lemma 3.2` (`proof 2 of Lemma 3.2` where it has several), `Subsection 3.1 (Euler classes)`, `the section "Notation"` for one unnumbered, `the front matter` for prose before the first heading, `a paragraph under "Walks"`, `the heading "Walks"` for its own line or `the top of notes.md` in a Markdown or Org note, or `the preamble`.
    """
    r = u.result
    if r is not None and u.proof is not None:
        return f"the proof of {title(r)}" if len(r.proofs) == 1 else f"proof {u.proof + 1} of {title(r)}"
    if r is not None:
        return title(r)
    if u.heading is None and blocks.holds(u.file):
        return f"the top of {Path(u.file).name}"
    if u.heading is None:
        return "the preamble" if texsource.preamble(u.text) else "the front matter"
    return _under(u.heading, u.begin, u.end) if blocks.holds(u.file) else section(u.heading)


def section(h: Heading) -> str:
    """A heading as the agent's commands name it.

    Parameters
    ----------
    h : texsource.Heading
        The heading.

    Returns
    -------
    str
        Its name, number and title, `Subsection 3.1 (Euler classes)`; `the section "Notation"` for one unnumbered.
    """
    return f"{h.name.capitalize()} {h.number} ({h.title})" if h.number else f'the {h.name} "{h.title}"'


def _under(h: Heading, begin: int, end: int) -> str:
    """A block of a Markdown or Org note, on lines `begin` to `end`, by the heading `h` before it: the heading itself, or a paragraph under it."""
    return section(h) if begin <= h.line <= end else f'a paragraph under "{h.title}"'


def _rank(name: str) -> int:
    """How deep a sectioning command stands, outermost 0; a class's own heading deepest."""
    return RANKS.index(name) if name in RANKS else len(RANKS)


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
