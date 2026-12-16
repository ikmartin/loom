"""What TeX reports about a document's structure, from a compile run with loom's hooks.

The hooks (`HOOKS`, TeX shipped beside this module) are loaded before `\\documentclass` and never written into the paper; they change nothing on the page under pdfTeX and LuaTeX. Each compile then writes `<jobname>.loom`, which `read` turns into a `Report`: every result as TeX sees it (environment, the name and number its head prints, labels, file, lines, page and position), every sectioning command TeX ran with the number it printed, every label that names no result, with what a reference to it prints and where it stands, and every `\\ref`, `\\cite`, `\\uses`, `\\lean` and `\\todo` with its place and target. Which environments are results is learnt from their declaration or their first use, never by parsing the preamble.
"""

from __future__ import annotations

import gzip
import os
import re
import unicodedata
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

#: The hooks: `pdflatex -jobname=MAIN '<pretex()>\\input{MAIN}'` writes `MAIN.loom`.
HOOKS = Path(__file__).with_name("texreport.tex")

#: PDF points in a scaled point.
SP = 72 / 72.27 / 65536

#: An unnumbered result whose name writes out its number, perhaps then a note in parentheses: `Lemma 4 (Petersson trace formula)`, `Theorem A`.
_WRITTEN = re.compile(
    r"(?P<name>[A-Z][^\W\d_]*(?:[ -][A-Z][^\W\d_]*)*) (?P<number>(?:[A-Z]|[A-Z]?\d+[a-z]?)(?:[.\-]\d+[a-z]?)*'*)(?: \((?P<note>.*)\))?"
)
#: What a label of a counter is called where the document names it no other way; an item of any other list is an `Item`.
_KINDS = dict.fromkeys(("section", "subsection", "subsubsection"), "Section") | dict.fromkeys(("paragraph", "subparagraph"), "Paragraph")  # fmt: skip
_KINDS |= {c: c.capitalize() for c in ("part", "chapter", "figure", "table", "footnote", "algorithm", "listing", "step", "case", "claim")}  # fmt: skip
#: The sectioning commands `\\@startsection` runs, and the floats.
_RUN = ("section", "subsection", "subsubsection", "paragraph", "subparagraph")
_FLOATS = ("figure", "table", "algorithm", "listing")
#: A word before a number, as an item's printed label (`Step 4.`) or a `\\ref` that prints one has it, and no roman numeral.
_WORD = re.compile(r"\b(?!(?i:[ivxlcdm]+) )[^\W\d_]{2,}(?= )")
_MATH = re.compile(r"\$([^$]*)\$|\\\((.*?)\\\)")
_COUNTED = re.compile(r"\\(?:arabic|alph|Alph|roman|Roman)\s*\{[^{}]*\}")
#: What TeX sets for the characters a title writes otherwise; a formula's are its own.
_SET = {"---": "—", "--": "–", "``": "“", "''": "”", "`": "‘", "'": "’", "\\&": "&", "\\%": "%", "\\#": "#", "\\_": "_"}
_SETS = re.compile(r"\\\(.*?\\\)|" + "|".join(map(re.escape, _SET)))
#: What a title holds that its words do not: a label, a note, and what hyperref puts in the bookmark in place of its first argument.
_DROPPED = re.compile(
    r"\\(?:label|footnote|thanks)\s*\{[^{}]*\}|\\texorpdfstring\s*\{((?:[^{}]|\{[^{}]*\})*)\}\s*\{(?:[^{}]|\{[^{}]*\})*\}"
)
_CITED = re.compile(r"\\[A-Za-z]*cite[a-z]*\*?\s*(?:\[[^\]]*\]\s*)*\{([^{}]*)\}")
_REF = re.compile(r"\\(?:ref|eqref)\*?\s*\{([^{}]*)\}")
_RECORD = re.compile(r"([xgk$])(\d+),(\d+):(-?\d+),(-?\d+)")
#: TeX's accents, as the combining marks Unicode gives them: a name an 8-bit file or babel spells Th\'eor\`eme prints Théorème.
_ACCENT = re.compile(r"""\\([`'^"~=.]|[cuvHk](?![A-Za-z]))\s*(\{\s*)?(\\i(?![A-Za-z])|[A-Za-z])(?(2)\s*\})""")
_MARK = dict(
    zip("`'^~=u.\"Hvck", "\u0300\u0301\u0302\u0303\u0304\u0306\u0307\u0308\u030b\u030c\u0327\u0328", strict=True)
)


def pretex(hooks: Path = HOOKS) -> str:
    """The TeX that loads the hooks ahead of a document; the compile must name its job, or it is named after the hooks.

    Parameters
    ----------
    hooks : Path, default HOOKS
        The hooks file.

    Returns
    -------
    str
        `\\input{"<hooks>"}`, quoted so a path with spaces loads.
    """
    return '\\input{"' + str(hooks) + '"}'


@dataclass(frozen=True)
class Place:
    """A point on the PDF: its page counted from 1, then PDF points from the page's lower left."""

    page: int
    x: float
    y: float


@dataclass
class Result:
    """A statement as TeX sees it.

    `env` is the environment TeX ran (a wrapper's inner one, `namedtheorem` for `named`); `name`, `number` and `note` are what its head prints, a number an unnumbered name writes out (`Lemma 4`) read as its number. `begin` and `end` are lines of `file`; `start` and `stop` where it starts and ends on the page. `labels` are the labels naming it, never those of an equation or item inside it.
    """

    id: int
    parent: int
    env: str
    file: str
    begin: int
    end: int | None = None
    name: str = ""
    number: str = ""
    note: str = ""
    labels: list[str] = field(default_factory=list)
    start: Place | None = None
    stop: Place | None = None
    own: str | None = None  # the \@currentlabel its labels take; None until its head is set

    @property
    def printed(self) -> str:
        """What its head prints before any note: `Lemma 3.2`, `Remark`."""
        return f"{self.name} {self.number}".strip()


@dataclass(frozen=True)
class Spot:
    """Where a label that names no result stands, None before TeX placed it, and what a reference to it prints: `Section 3.1`, `(2.3)`, `Step 4`, an unnumbered heading's title, '' for nothing; with its `number` alone, the `title` of the heading it stands under, and whether a float holds it. A formula is in `\\(…\\)`."""

    printed: str
    number: str
    title: str
    floats: bool
    place: Place | None


@dataclass(frozen=True)
class Label:
    """A `\\label`: the statement it sits in (None outside every statement), and the value TeX gives it ('' in a display, whose number comes later)."""

    key: str
    value: str
    result: int | None
    file: str
    line: int


@dataclass(frozen=True)
class Reference:
    """A `\\ref` (`pageref`, `xref` for cleveref's and hyperref's own), `\\cite`, `\\uses`, `\\lean` or `\\todo` where it stands.

    `keys` are the labels, citation keys or Lean names it names (none for a `\\todo`, whose words are `text`); a citation's `text` is its last note as written, its locator (`Lemma~2.1` of `\\cite[Lemma~2.1]{key}`), '' for none. `result` is the statement it sits in. `printed` is what a `\\ref` printed in this run, None where unknown.
    """

    kind: str
    keys: tuple[str, ...]
    result: int | None
    file: str
    line: int
    text: str = ""
    printed: str | None = None


@dataclass
class Section:
    """A sectioning command as TeX ran it, `\\@startsection` called: its name (`section`, `subsection`, '' for a class's own heading such as a contents list), file and the line it stands on, its title as written, and the number it printed, '' for one unnumbered."""

    name: str
    file: str
    line: int
    number: str = ""
    title: str = ""


@dataclass
class Report:
    """One compile's report. Positions are PDF points; `block` is the PDF page's height and the text block, as (page height, left, width, top, height). `spots` are its labels that name no result, as LaTeX from 2023-06 reports them; `provided` names `lean` and `uses` where the paper left them undefined and the hooks defined them as no-ops."""

    environments: list[str]
    results: list[Result]
    references: list[Reference]
    labels: dict[str, Label]
    block: tuple[float, ...] = ()
    synctex: Path | None = None
    sections: list[Section] = field(default_factory=list)
    provided: list[str] = field(default_factory=list)
    spots: dict[str, Spot] = field(default_factory=dict)

    def target(self, key: str) -> Result | None:
        """The result a label points into.

        Parameters
        ----------
        key : str
            A label, as `\\ref` or `\\uses` names it.

        Returns
        -------
        Result or None
            The result the label sits in: the one it names, or the one holding the equation or item it names; None for a label outside every result or none at all.
        """
        label = self.labels.get(key)
        return next((r for r in self.results if label is not None and r.id == label.result), None)

    @property
    def stale(self) -> list[Reference]:
        """The `\\ref`s that printed another value than their label now has.

        Returns
        -------
        list of Reference
            Each lags one run, since a run prints what the run before it wrote; a compile that leaves any wants one more. A reference to a display's label, whose number TeX sets after the hooks see it, is never judged.
        """
        out = []
        for ref in self.references:
            label = self.labels.get(ref.keys[0]) if ref.kind == "ref" and ref.keys else None
            if label is not None and label.value and ref.printed != label.value:
                out.append(ref)
        return out

    def line_at(self, page: int, x: float, y: float) -> tuple[str, int] | None:
        """The source line SyncTeX gives for a point on the page, which breaks ties between repeated words and finds prose near its source.

        Parameters
        ----------
        page : int
            The PDF page, counted from 1.
        x, y : float
            PDF points from the page's lower left, as in `Place`.

        Returns
        -------
        tuple of (str, int) or None
            The file and line of the words on the baseline nearest the point, the last of them starting at or before it; the file relative to the report's folder where it sits inside it. None without the compile's `.synctex(.gz)`.
        """
        inputs, pages = self._synctex
        nodes = pages.get(page)
        if not nodes or not self.block:
            return None
        top = self.block[0] - y
        base = min(nodes, key=lambda n: abs(n[0] - top - 3))[0]  # a point on a line sits a little above its baseline
        line = [n for n in nodes if n[0] == base]
        before = [n for n in line if n[1] <= x + 0.5]
        _, _, tag, number = max(before, key=lambda n: n[1]) if before else min(line, key=lambda n: n[1])
        return inputs.get(tag, ""), number

    def place_of(self, file: str, line: int) -> tuple[int, float] | None:
        """Where SyncTeX sets line `line` of `file`, or the nearest line before it that it sets: its first page and baseline, the baseline in PDF points from the page's lower left; `file` is a path as TeX read it, compared resolved. None without the compile's `.synctex(.gz)` or any line of `file` up to `line`."""
        inputs, pages = self._synctex
        tags = {
            t
            for t, f in inputs.items()
            if os.path.realpath(self.synctex.parent / f if self.synctex else f) == os.path.realpath(file)
        }
        best: tuple[int, int, float] | None = None
        for page in sorted(pages):
            for base, _, tag, number in pages[page]:
                if tag in tags and number <= line and (best is None or number > best[0]):
                    best = (number, page, base)
        return (best[1], self.block[0] - best[2]) if best and self.block else None

    def extent(self, file: str, begin: int, end: int) -> tuple[Place, Place] | None:
        """Where SyncTeX sets lines `begin` to `end` of `file`, which finds a proof or a paragraph of prose on the page.

        Parameters
        ----------
        file : str
            The file, relative to the document's folder, as `line_at` names it.
        begin, end : int
            Its first and last line.

        Returns
        -------
        tuple of Place, or None
            The highest baseline any of those lines is set on and the lowest, in reading order; None without the compile's `.synctex(.gz)` or where none of them is set.
        """
        inputs, pages = self._synctex
        tags = {t for t, f in inputs.items() if same_file(f, file)}
        set_at = [
            (page, base)
            for page, nodes in pages.items()
            for base, _, tag, line in nodes
            if tag in tags and begin <= line <= end
        ]
        if not set_at or not self.block:
            return None
        (p, a), (q, b) = min(set_at), max(set_at)
        return Place(p, 0.0, self.block[0] - a), Place(q, 0.0, self.block[0] - b)

    @cached_property
    def _synctex(self) -> tuple[dict[int, str], dict[int, list[tuple[float, float, int, int]]]]:
        """SyncTeX's inputs by tag, and each page's words, glue, kerns and formulas as (baseline from the top, left, tag, line)."""
        inputs: dict[int, str] = {}
        pages: dict[int, list[tuple[float, float, int, int]]] = {}
        if self.synctex is None or not self.synctex.exists():
            return inputs, pages
        raw = self.synctex.read_bytes()
        text = (gzip.decompress(raw) if self.synctex.suffix == ".gz" else raw).decode("utf-8", "replace")
        unit, magnification, page = 1, 1000, 0
        root = self.synctex.parent
        for line in text.splitlines():
            if line.startswith("Input:"):
                tag, _, path = line[6:].partition(":")
                rel = os.path.relpath(os.path.normpath(path), root)
                inputs[int(tag)] = path if rel.startswith("..") else rel
            elif line.startswith("Unit:"):
                unit = int(line[5:])
            elif line.startswith("Magnification:"):
                magnification = int(line[14:])
            elif line.startswith("{"):
                page = int(line[1:])
            elif (m := _RECORD.match(line)) and page:
                scale = SP * unit * magnification / 1000
                pages.setdefault(page, []).append((int(m[5]) * scale, int(m[4]) * scale, int(m[2]), int(m[3])))
        return inputs, pages


def read(path: Path) -> Report:
    """Read a compile's report.

    Parameters
    ----------
    path : Path
        The `<jobname>.loom` the hooks wrote; its `.synctex.gz` or `.synctex` beside it, when there is one, answers `Report.line_at`.

    Returns
    -------
    Report
        Results in the order they begin, references in the order they stand.
    """
    envs: list[str] = []
    results: dict[str, Result] = {}
    hidden: set[str] = set()  # statements whose head never prints its number
    refs: list[Reference] = []
    seen: set[tuple[object, ...]] = set()
    labels: dict[str, Label] = {}
    sections: dict[str, Section] = {}
    block: tuple[float, ...] = ()
    provided: list[str] = []
    marks: dict[str, list[str]] = {}  # each label's last, as `\\ref` prints the last of two
    places: dict[str, Place] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        kind, _, rest = raw.partition("|")
        if kind == "env":
            envs.append(rest)
        elif kind == "provided":
            provided.append(rest)
        elif kind == "page":
            block = tuple(int(v) * SP for v in rest.split("|")[:5])
        elif kind == "section":
            n, file, line, name = rest.split("|", 3)
            sections[n] = Section(name, file, int(line))
        elif kind == "secnum" and (s := sections.get(rest.partition("|")[0])) is not None:
            s.number = _plain(rest.partition("|")[2], {})
        elif kind == "title" and (s := sections.get(rest.partition("|")[0])) is not None:
            s.title = rest.partition("|")[2]
        elif kind == "mark":
            n, counter, key, *said = rest.split("|", 5)
            marks[key] = [n, next(reversed(sections), ""), counter, *said]
        elif kind == "at":
            key, page, x, y = rest.rsplit("|", 3)
            places[key] = Place(int(page), int(x) * SP, int(y) * SP)
        elif kind == "begin":
            id_, parent, file, line, env = rest.split("|", 4)
            results[id_] = Result(int(id_), int(parent), env, file, int(line))
        elif kind == "pos":
            end, id_, page, x, y = rest.split("|")
            if (r := results.get(id_)) is not None:
                where = Place(int(page), int(x) * SP, int(y) * SP)
                r.start, r.stop = (r.start or where, r.stop) if end == "b" else (r.start, where)
        elif kind in ("label", "ref", "pageref", "xref", "cite", "uses", "lean", "todo"):
            id_, file, line, tail = rest.split("|", 3)
            at = int(id_) or None
            key, _, value = tail.partition("|") if kind in ("label", "ref", "pageref") else (tail, "", "")
            if kind == "label":
                labels.setdefault(key, Label(key, value, at, file, int(line)))
                continue
            # the hooks write a scanned command's last note after its argument: its keys hold no `|`, a todo's text may
            key, _, note = key.rpartition("|") if kind == "todo" else key.partition("|") if kind not in ("ref", "pageref") else (key, "", "")  # fmt: skip
            keys = () if kind == "todo" else tuple(k.strip() for k in key.split(",") if k.strip())
            text, printed = (key, None) if kind == "todo" else (note, value if kind in ("ref", "pageref") else None)
            # once a line: TeX sets some text twice (amsmath's align measures first) and some citations make another (\autocite)
            if (kind, keys, at, file, line, text) not in seen:
                seen.add((kind, keys, at, file, line, text))
                refs.append(Reference(kind, keys, at, file, int(line), text, printed))
        elif (r := results.get(rest.partition("|")[0])) is not None:
            tail = rest.partition("|")[2]
            if kind == "head" and r.own is None:
                shown, _, r.own = tail.partition("|")
                if shown == "0":
                    hidden.add(str(r.id))
            elif kind in ("number", "name", "note") and not getattr(r, kind):
                setattr(r, kind, "" if kind == "number" and str(r.id) in hidden else tail)
            elif kind == "end":
                r.end = int(tail)
    for label in labels.values():
        owner = results.get(str(label.result))
        item = label.key in marks and marks[label.key][4]
        if owner is not None and label.value and label.value == owner.own and not item:
            owner.labels.append(label.key)
    for r in results.values():
        r.number, r.name = _plain(r.number, labels), _plain(r.name, labels)
        written = None if r.number else _WRITTEN.fullmatch(r.name)
        if written:
            r.name, r.number = written["name"], written["number"]
            r.note = r.note or (written["note"] or "")
    for s in sections.values():
        s.title = _SETS.sub(lambda m: _SET.get(m[0], m[0]), _worded(s.title, labels))
    named = {key for r in results.values() for key in r.labels}
    spots = {k: _spot(said, labels, sections, places.get(k), k) for k, said in marks.items() if k not in named}
    synctex = next((p for p in (path.with_suffix(".synctex.gz"), path.with_suffix(".synctex")) if p.exists()), None)
    return Report(envs, list(results.values()), refs, labels, block, synctex, list(sections.values()), provided, spots)


def _spot(
    said: list[str], labels: dict[str, Label], sections: dict[str, Section], place: Place | None, key: str
) -> Spot:
    """What label `key` is, by its `mark` record: the unnumbered heading over it, the heading last run, and its counter, kind, item and number. An item is called what its own label or the one round it prints before its number."""
    n, last, counter, name, item, value = said
    number, kind = _worded(value, labels), _plain(name, labels).replace("[]", "")
    if counter in ("equation", "parentequation") or (number and key in labels and not labels[key].value):
        return Spot(f"({number})" if number else "", number, "", False, place)
    if n in sections:
        return Spot(sections[n].title, "", sections[n].title, False, place)
    head = sections.get(last)
    own = head is not None and (head.name, head.number) == (counter, number)
    if not kind and (own or not head or counter not in _RUN):  # amsart's footnote steps no counter LaTeX tells
        kind = _KINDS.get(counter, "Item" if item else "")
    word = _WORD.search(_plain(_COUNTED.sub("0", item), labels))
    kind = word[0] if word else kind[:1].upper() + kind[1:]
    printed = number if _WORD.match(number) else f"{kind} {number}".strip()
    return Spot(printed, number, head.title if own and head else "", counter in _FLOATS, place)


def same_file(near: str, file: str) -> bool:
    """Whether a file SyncTeX or TeX names is `file`, relative to the document's folder: the same path, or a path in the stage ending in it.

    Parameters
    ----------
    near : str
        The file as SyncTeX or the report names it.
    file : str
        The file, relative to the document's folder.

    Returns
    -------
    bool
    """
    near, file = os.path.normpath(near), os.path.normpath(file)
    return near == file or near.endswith(os.sep + file)


def _worded(tex: str, labels: dict[str, Label]) -> str:
    """A title or a number as it prints (`_plain`), each formula in it kept, in `\\(…\\)`."""
    tex = _DROPPED.sub(lambda m: m[1] or "", tex)
    kept = [m[1] or m[2] for m in _MATH.finditer(tex)]
    said = _plain(_MATH.sub("\0", tex), labels).split("\0")
    return said[0] + "".join(f"\\({m.strip()}\\){t}" for m, t in zip(kept, said[1:], strict=True))


def _plain(tex: str, labels: dict[str, Label]) -> str:
    """A head's name or number as it prints: a citation as its keys in brackets, a `\\ref` as its label's value, an accent on its letter, fonts and braces dropped, ties as spaces."""
    tex = _CITED.sub(lambda m: "[" + m[1] + "]", tex)
    tex = _REF.sub(lambda m: labels[m[1]].value if m[1] in labels else "??", tex)
    tex = re.sub(r"\\protect\s*", "", tex)
    tex = _ACCENT.sub(lambda m: m[3].replace("\\i", "i") + _MARK[m[1]], tex)  # before ties, since \~ is an accent
    tex = re.sub(r"\\no(?:break|nbreaking)space\s*(?:\{\})?|~|\\[ ,;:]", " ", tex)
    tex = re.sub(r"\\[A-Za-z@]+\s*|[{}]", "", tex)
    return unicodedata.normalize("NFC", " ".join(tex.split()))
