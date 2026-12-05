"""Between a compiled PDF and its source: a selection on the page mapped to the LaTeX it came from, and a span of a result's LaTeX found again among the page's words.

Each page's words and their boxes are read with pypdfium2 (`pages`). Both directions compare tokens: words, numbers and symbols as a PDF's text carries them, a control sequence as the glyph it prints (`\\to` as →) or as nothing (`\\mathcal`, a brace, the key of a label, reference or citation), so mathematics matches where its glyphs read as its source and is passed over where they do not. A selection is aligned against the source of the result it stands in, or of the proof or paragraph of prose SyncTeX's line stands in, by a local alignment, a word it begins or ends inside matched as part of a token and taken whole, a tie between equal runs broken by that line and then by where each prints, and grown to whole formulas and references (`pick`); a span is drawn on the words its tokens align with and every glyph between them (`boxes`), within its result's extent or the lines SyncTeX sets its proof's or paragraph's on (`extent`). Nothing here reads mathematics from the PDF's text: what is kept is always the source.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from loom import texreport, texsource

#: A source or page token: a control sequence, a control symbol, a word, a number, or one symbol.
_TOKEN = re.compile(r"\\[A-Za-z@]+|\\.|[^\W\d_]+|\d+|[^\s\w{}$&^_~\\]")
#: Control sequences by the glyph a PDF's text carries for them.
_SYMBOLS = {
    "to": "→", "rightarrow": "→", "mapsto": "↦", "times": "×", "subseteq": "⊆", "subset": "⊂", "cap": "∩", "cup": "∪",
    "otimes": "⊗", "oplus": "⊕", "infty": "∞", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "in": "∈", "circ": "◦",
    "cdot": "·", "cong": "∼", "simeq": "≃", "sim": "∼", "partial": "∂", "neq": "≠", "ne": "≠", "pm": "±", "vee": "∨",
    "wedge": "∧", "bullet": "•", "ell": "ℓ", "varepsilon": "ε", "epsilon": "ε", "varphi": "ϕ", "phi": "φ",
}  # fmt: skip
for _g in "alpha beta gamma delta zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split():
    _SYMBOLS[_g] = unicodedata.lookup(
        f"GREEK {'CAPITAL' if _g[0].isupper() else 'SMALL'} LETTER {_g.upper()}".replace("LAMBDA", "LAMDA")
    )
#: Quotes and dashes, as both sides are compared.
_PLAIN = str.maketrans({"“": "'", "”": "'", "‘": "'", "’": "'", "`": "'", "′": "'", "–": "-", "—": "-", "∗": "*"})
#: A word broken at a line's end, its two parts joined: pdfium's mark for the hyphen (\\x02), a soft hyphen, or a hyphen between letters.
_HYPHEN = re.compile(r"[\x02\xad]\s*|(?<=[^\W\d_])-[ \t]*\r?\n\s*(?=[^\W\d_])")
#: A displayed formula, whole.
DISPLAY = re.compile(
    r"\\\[.*?\\\]|\$\$.*?\$\$|\\begin\{(equation|align|gather|multline|flalign|alignat|eqnarray|displaymath)(\*?)\}.*?\\end\{\1\2\}",
    re.S,
)
#: An inline formula.
_INLINE = re.compile(r"\\\(.*?\\\)|(?<!\\)\$[^$]+\$", re.S)
#: A reference or citation, whole, with its options.
_COMMAND = re.compile(r"\\(?:ref|eqref|cref|Cref|autoref|pageref|cite[a-zA-Z]*)\*?(?:\[[^\]]*\])*\{[^}]*\}")
#: The argument of a command that prints none of it: a label's key, a reference's, a citation's, an environment's name.
_KEYS = re.compile(
    r"\\(?:label|ref|eqref|cref|Cref|autoref|pageref|cite[a-zA-Z]*|begin|end|uses|lean)\*?(?:\[[^\]]*\])*(\{[^}]*\})"
)
#: Points a result reaches above its head's baseline and below where it ends, room for a line's ascent and descent.
ABOVE, BELOW = 14.0, 6.0
#: Points beside the text block a word may stand and still be in the block.
SIDE = 20.0
#: What part of a word scores against the token it is part of, a little under a whole token's 2.
PART = 1.9
#: A word, as `_TOKEN` reads one.
_WORD = re.compile(r"[^\W\d_]+")

#: A paper's macros, as `markup.macros` gives them for MathJax: by name, a body, or a body and its number of arguments.
Macros = Mapping[str, str | list[str | int]]

#: pdfium is not safe to enter from two threads at once.
PDFIUM = threading.Lock()


@dataclass(frozen=True)
class Word:
    """A word on a page: its text, and its box in PDF points from the page's lower left (left, bottom, right, top)."""

    text: str
    box: tuple[float, float, float, float]


@dataclass(frozen=True)
class Picked:
    """Where a selection came from: its unit, as `records.Compiled.unit` names it (`3` the fourth result, `3/0` its first proof, `p7` the eighth paragraph of prose), the span of the unit's text it maps to (None for the unit whole), and whether a displayed formula was taken whole."""

    statement: str
    span: tuple[int, int] | None
    display: bool = False


def pages(pdf: bytes) -> list[list[Word]]:
    """Each page's words, in the order the PDF draws them.

    Parameters
    ----------
    pdf : bytes
        The PDF.

    Returns
    -------
    list of list of Word
        Page `n` at index `n - 1`; a word is a run of characters between spaces and line breaks, its box the union of theirs; no pages for a PDF pdfium cannot read.
    """
    out: list[list[Word]] = []
    with PDFIUM:
        try:
            doc = pdfium.PdfDocument(pdf)
        except pdfium.PdfiumError:
            return []
        try:
            for page in doc:
                text = page.get_textpage()
                words: list[Word] = []
                run: list[tuple[str, tuple[float, float, float, float]]] = []
                n = text.count_chars()
                for i in range(n + 1):
                    c = chr(raw.FPDFText_GetUnicode(text.raw, i)) if i < n else " "
                    if not c.isspace() and c != "\x00":
                        run.append((c, text.get_charbox(i, loose=True)))
                        continue
                    if run:
                        boxes = [b for _, b in run]
                        box = (
                            min(b[0] for b in boxes),
                            min(b[1] for b in boxes),
                            max(b[2] for b in boxes),
                            max(b[3] for b in boxes),
                        )
                        words.append(Word("".join(ch for ch, _ in run), box))
                        run = []
                out.append(words)
        finally:
            doc.close()
    return out


def region(r: texreport.Result, block: tuple[float, ...], words: list[list[Word]]) -> list[tuple[int, int]]:
    """The words a result's extent holds, as (page, index on that page) in reading order: from just above its head's baseline to just below its end, across the text block, every page between whole."""
    if r.start is None or len(block) < 5:
        return []
    paper, left, width, top_margin = block[:4]
    out: list[tuple[int, int]] = []
    for page in range(r.start.page, _last(r) + 1):
        if not 0 < page <= len(words):
            continue
        for i, w in enumerate(words[page - 1]):
            middle = (w.box[1] + w.box[3]) / 2
            if (
                left - SIDE <= w.box[0]
                and w.box[2] <= left + width + SIDE
                and _inside(r, page, middle, paper - top_margin)
            ):
                out.append((page, i))
    return out


def extent(report: texreport.Report, file: str, begin: int, end: int) -> texreport.Result | None:
    """Where a proof or a paragraph of prose prints, as `region` takes a result's extent: from the highest baseline SyncTeX sets any of its lines on to the lowest.

    Parameters
    ----------
    report : texreport.Report
        The compile's report.
    file : str
        Its file, relative to the document's folder.
    begin, end : int
        Its first and last line.

    Returns
    -------
    texreport.Result or None
        Its `start` and `stop`; None where SyncTeX sets none of its lines.
    """
    got = report.extent(file, begin, end)
    return texreport.Result(0, 0, "", file, begin, end, start=got[0], stop=got[1]) if got else None


def pick(
    results: Sequence[texsource.Result],
    report: texreport.Report,
    page: int,
    x: float,
    y: float,
    text: str,
    macros: Macros | None = None,
    prose: Sequence[texsource.Paragraph] = (),
    words: list[list[Word]] | None = None,
) -> Picked | None:
    """Where a selection on the PDF came from in the source.

    Parameters
    ----------
    results : sequence of texsource.Result
        The results of the compile that made the PDF, read from the sources it read.
    report : texreport.Report
        That compile's report.
    page : int
        The selection's page, counted from 1.
    x, y : float
        A point in the selection, PDF points from the page's lower left: which result holds it, and SyncTeX's line for it.
    text : str
        The selected text as the page's text layer gives it.
    macros : dict, optional
        The paper's own macros (`markup.macros`), each without arguments read as what it prints.
    prose : sequence of texsource.Paragraph, default ()
        The paragraphs of the same compile (`texsource.prose`).
    words : list of list of Word, optional
        The PDF's words (`pages`), which tell apart equal runs on one line of source by where each prints.

    Returns
    -------
    Picked or None
        The innermost result holding the point, else the proof or paragraph whose lines hold SyncTeX's line for it, and the span of its text the selection maps to: the best run of its tokens holding at least half of the selection's tokens that its text holds anywhere, a word the selection begins or ends inside held by the token it is part of and taken whole, nearest SyncTeX's line where several are equal and then printed nearest the point, grown to whole formulas and references, to a whole display it touches and over a citation its brackets show it took; failing a run, the display SyncTeX's line stands in, else the one citation or reference on that line, else the unit whole. None where nothing holds the point.
    """
    paper = report.block[0] if report.block else 0.0
    top = paper - report.block[3] if len(report.block) >= 5 else paper
    hits = [
        (k, r)
        for k, r in enumerate(results)
        if r.report is not None and r.report.start is not None and _inside(r.report, page, y, top)
    ]
    near = report.line_at(page, x, y)
    if hits:
        k, res = max(hits, key=lambda h: h[1].report.id if h[1].report else 0)  # the innermost begins last
        named = f"{res.report.name} {res.report.number}." if res.report else ""
        key, source, file, begin, head = str(k), res.text, res.file, res.begin, named
    elif near is not None and (found := _beside(results, prose, *near)):
        key, source, file, begin, head = found
    else:
        return None
    clean = re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * len(m[0]), source)
    target = tokens(clean, macros)
    line = near[1] if near is not None and texreport.same_file(near[0], file) else None

    def line_of(offset: int) -> int:
        return begin + source.count("\n", 0, offset)

    query = printed(text)
    heads = printed(head)
    cut = next((n for n in range(min(len(heads), len(query) - 1), 0, -1) if query[:n] == heads[-n:]), 0)
    query = query[cut:]  # the head TeX printed, which the source does not hold
    known = {t for t, _, _ in target if t} | {
        "!"
    }  # a token no run can hold, a citation's label or a macro's glyph, asks nothing
    said = [w[0] for w in _TOKEN.finditer(_HYPHEN.sub("", text))]
    begun, ended = (said[0] if not cut else "", said[-1]) if said else ("", "")
    begun, ended = (w if _WORD.fullmatch(w) else "" for w in (begun, ended))  # words the selection may cut
    runs = align(query, target, begun, ended)
    if runs:
        held = {t for t, _, _ in target[runs[0][0] : runs[0][1] + 1] if t}
        (w0, g0), (w1, g1) = _edge(begun), _edge(ended)
        n = len(query)
        cuts = {*range(g0)} if any(w0 in h if g0 == n else h.endswith(w0) for h in held if w0) else set()
        cuts |= {*range(n - g1, n)} if any(h.startswith(w1) for h in held if w1) else set()
        # a word the selection cut, which the run holds as part of a token, asks no more
        asked = [q for k, q in enumerate(query) if q in known and k not in cuts]
        if 2 * sum(q in held or (q == "!" and "→" in held) for q in asked) >= len(asked):
            far = {r: abs(line_of(target[r[0]][1]) - line) if line is not None else 0 for r in runs}
            tied = [r for r in runs if far[r] == min(far.values())]
            at = res.report if hits else extent(report, file, begin, line_of(len(source)))
            if len(tied) > 1 and words is not None and at is not None:  # on one line of source: where each prints
                inside = region(at, report.block, words)
                lined = _paired(clean, words, inside, macros)
                spots = {r: _drawn((target[r[0]][1], target[r[1]][2]), words, inside, lined) for r in tied}
                tied.sort(key=lambda r: min((_away(q, page, x, y) for q in spots[r]), default=float("inf")))
            first, last = tied[0]
            a, b = target[first][1], target[last][2]
            for m in _COMMAND.finditer(clean):  # a citation the selection's brackets show it took, beside the run
                if m[0].startswith("\\cite") and (
                    (query[-1:] == ["]"] or query[-2:-1] == ["]"])
                    and not clean[b : m.start()].strip(" ~\n")
                    or query[:1] == ["["]
                    and not clean[m.end() : a].strip(" ~\n")
                ):
                    a, b = min(a, m.start()), max(b, m.end())
            return Picked(key, *_grow(clean, a, b))
    if line is not None:
        for m in DISPLAY.finditer(clean):
            if line_of(m.start()) <= line <= line_of(m.end()):
                return Picked(key, (m.start(), m.end()), True)
        there = [m for m in _COMMAND.finditer(clean) if line_of(m.start()) == line]
        if len(there) == 1:
            return Picked(key, there[0].span())
    return Picked(key, None)


def boxes(
    text: str,
    span: tuple[int, int],
    words: list[list[Word]],
    held: Sequence[tuple[int, int]],
    macros: Macros | None = None,
) -> list[tuple[int, float, float, float, float]]:
    """Where a span of a result's text prints, as boxes on its pages: one for each line its words stand on.

    Parameters
    ----------
    text : str
        The result's text, as the compile that made the PDF read it.
    span : tuple of int
        The span of `text` to find.
    words : list of list of Word
        The PDF's words (`pages`).
    held : sequence of (int, int)
        The words the result's extent holds (`region`).
    macros : dict, optional
        The paper's own macros (`markup.macros`), each without arguments read as what it prints.

    Returns
    -------
    list of (int, float, float, float, float)
        Page, left, bottom, right and top in PDF points, one box for each line the words stand on, sub- and superscripts with their line: the words from the first the span's tokens align with to the last, or, where none of them align, the words between the aligned tokens either side, those words themselves where nothing stands between; none where no token either side aligns.
    """
    return _drawn(span, words, held, _paired(text, words, held, macros))


#: A unit's tokens that print, the page's tokens in its extent each with the index in `held` of its word, and the pairs of the two that align.
_Paired = tuple[list[tuple[str | None, int, int]], list[tuple[str, int]], list[tuple[int, int]]]


def _paired(text: str, words: list[list[Word]], held: Sequence[tuple[int, int]], macros: Macros | None) -> _Paired:
    """A unit's text aligned with the words of its extent, as `boxes` draws a span on them; made once where `pick` draws several."""
    source = [t for t in tokens(text, macros) if t[0] is not None]
    page_tokens = [(tok, n) for n, (p, i) in enumerate(held) for tok in printed(words[p - 1][i].text)]
    matcher = SequenceMatcher(None, [t for t, _, _ in source], [t for t, _ in page_tokens], autojunk=False)
    return source, page_tokens, [(a + d, b + d) for a, b, size in matcher.get_matching_blocks() for d in range(size)]


def _drawn(
    span: tuple[int, int], words: list[list[Word]], held: Sequence[tuple[int, int]], paired: _Paired
) -> list[tuple[int, float, float, float, float]]:
    """`boxes` for one span, given its unit's alignment (`_paired`)."""
    source, page_tokens, pairs = paired
    a, b = span
    inside = [page_tokens[j][1] for i, j in pairs if a <= source[i][1] and source[i][2] <= b]
    if inside:
        first, last = min(inside), max(inside)
    else:
        before = [page_tokens[j][1] for i, j in pairs if source[i][2] <= a]
        after = [page_tokens[j][1] for i, j in pairs if source[i][1] >= b]
        if not before or not after:
            return []
        first, last = max(before) + 1, min(after) - 1
        if last < first:  # the words either side touch, or one word holds both: they are where it prints
            first, last = max(before), min(after)
    out: list[tuple[int, float, float, float, float]] = []
    for p, i in held[first : last + 1]:
        left, bottom, right, top = words[p - 1][i].box
        q = out[-1] if out else None
        # the same line as the box before: a sub- or superscript, or a word after it, whose middle stands within that box's height
        if q is not None and q[0] == p and left >= q[1] and q[2] <= (bottom + top) / 2 <= q[4]:
            out[-1] = (p, q[1], min(q[2], bottom), max(q[3], right), max(q[4], top))
        else:
            out.append((p, left, bottom, right, top))
    return out


def tokens(text: str, macros: Macros | None = None) -> list[tuple[str | None, int, int]]:
    """A source's tokens with their offsets, each as a PDF's text would carry it: None for one that prints nothing of its own, as the keys of labels, references and citations and the names of environments; a paper's macro without arguments as the tokens its body prints, each at the macro's place."""
    quiet = [m.span(1) for m in _KEYS.finditer(text)]
    out: list[tuple[str | None, int, int]] = []
    for m in _TOKEN.finditer(text):
        if any(a <= m.start() < b for a, b in quiet):
            out.append((None, m.start(), m.end()))
        elif macros and isinstance(body := macros.get(m[0][1:]), str) and m[0][1:] not in _SYMBOLS:
            out += [(t, m.start(), m.end()) for t in printed(body)] or [(None, m.start(), m.end())]
        else:
            out += [(_norm(m[0][i:j]), m.start() + i, m.start() + j) for i, j in _pieces(m[0])]
    return out


def printed(text: str) -> list[str]:
    """The tokens of text as a PDF carries it, each as `tokens` gives a source's."""
    text = _HYPHEN.sub("", text)
    return [t for m in _TOKEN.finditer(text) for i, j in _pieces(m[0]) if (t := _norm(m[0][i:j]))]


def align(
    query: Sequence[str], target: Sequence[tuple[str | None, int, int]], first: str = "", last: str = ""
) -> list[tuple[int, int]]:
    """Every best-scoring run of `target` for `query`, as the indices of its first and last tokens; several where the words recur.

    A local alignment (Smith-Waterman) in which a token that prints nothing is passed for free, and an arrow a font carries as `!` matches `→`. `first` and `last`, the words `query` begins and ends with as the page prints them, may be parts of words, a selection begun or ended inside one: the tokens each gives match together as the end of a token (`first`), its start (`last`), or, the query being one word, any part of it, scoring a little under a whole token, so a word that stands whole is preferred.
    """
    m = len(query)
    if not m or not target:
        return []
    (w0, g0), (w1, g1) = _edge(first), _edge(last)
    prev, prev_start = [0.0] * (m + 1), [-1] * (m + 1)
    best, ends = 0.0, list[tuple[int, int]]()
    for j, (t, _, _) in enumerate(target):
        if t is None:
            continue
        cur, cur_start = [0.0] * (m + 1), [-1] * (m + 1)
        for i in range(1, m + 1):
            hit = query[i - 1] == t or (query[i - 1] == "!" and t == "→")
            diag, up, left = prev[i - 1] + (2 if hit else -1), cur[i - 1] - 1, prev[i] - 1
            part, start = -1.0, j  # the first word's tokens as this token's end or part, the last's as its start
            if w0 and i == g0 and (w0 in t if g0 == m else t.endswith(w0)):
                part = PART
            elif w1 and i == m > g1 and t.startswith(w1):
                part, start = prev[m - g1] + PART, prev_start[m - g1] if prev[m - g1] > 0 else j
            v = cur[i] = max(0, diag, up, left, part)
            if v == 0:
                continue
            if v == part:
                cur_start[i], hit = start, True
            elif v == diag:
                cur_start[i] = prev_start[i - 1] if prev_start[i - 1] >= 0 else j
            elif v == left:
                cur_start[i] = prev_start[i]
            else:
                cur_start[i] = cur_start[i - 1] if cur_start[i - 1] >= 0 else j
            if hit and v >= best:
                if v > best:
                    best, ends = v, []
                ends.append((cur_start[i], j))
        prev, prev_start = cur, cur_start
    return sorted(set(ends))


def _edge(word: str) -> tuple[str, int]:
    """A word a selection may begin or end inside, as tokens compare, and how many of `printed`'s tokens it gives; ('', 0) for none."""
    return (_norm(word) or "", len(printed(word))) if word else ("", 0)


def _pieces(tok: str) -> list[tuple[int, int]]:
    """A token cut as both sides are compared, since a formula's glyphs run together on the page (`X^T` prints `XT`, `\\alpha_t` prints `αt`): a word of one or two letters into its letters, a longer one before each capital that follows a letter and where Greek meets another script."""
    if tok.startswith("\\"):
        return [(0, len(tok))]
    greek = [unicodedata.name(c, "").startswith("GREEK") for c in tok]
    cuts = [
        0,
        *(i for i in range(1, len(tok)) if (tok[i].isupper() and tok[i - 1].isalpha()) or greek[i] != greek[i - 1]),
        len(tok),
    ]
    out = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        out += [(a, b)] if b - a > 2 else [(i, i + 1) for i in range(a, b)]
    return out


def _norm(tok: str) -> str | None:
    """A token as a PDF's text carries it; None for one that prints nothing of its own."""
    if tok.startswith("\\"):
        return _SYMBOLS.get(tok[1:]) if tok[1:2].isalpha() else (tok[1] if tok[1] in "%&$#_{}" else None)
    bare = "".join(c for c in unicodedata.normalize("NFKD", tok) if not unicodedata.combining(c))
    return unicodedata.normalize("NFKC", bare).lower().translate(_PLAIN) or None


def _away(box: tuple[int, float, float, float, float], page: int, x: float, y: float) -> float:
    """How far a point on `page` stands from a box `boxes` gives; infinite on another page."""
    p, left, bottom, right, top = box
    return float("inf") if p != page else max(left - x, 0.0, x - right) + max(bottom - y, 0.0, y - top)


def _beside(
    results: Sequence[texsource.Result], prose: Sequence[texsource.Paragraph], file: str, line: int
) -> tuple[str, str, str, int, str] | None:
    """The proof, else the paragraph, whose lines hold SyncTeX's `line` of `file`: its key, text, file, first line and the head TeX prints before it."""
    for i, r in enumerate(results):
        for j, q in enumerate(r.proofs):
            if texreport.same_file(file, q.file) and q.begin <= line <= q.end:
                return f"{i}/{j}", q.text, q.file, q.begin, "Proof."
    for j, g in enumerate(prose):
        if texreport.same_file(file, g.file) and g.begin <= line <= g.end:
            return f"p{j}", g.text, g.file, g.begin, ""
    return None


def _grow(text: str, start: int, end: int) -> tuple[tuple[int, int], bool]:
    """`[start, end)` widened to every display it touches and to each formula and reference it cuts; and whether a display was taken."""
    took = False
    for rx, display in ((DISPLAY, True), (_INLINE, False), (_COMMAND, False)):
        for m in rx.finditer(text):
            a, b = m.span()
            if a < end and b > start and (display or not (a >= start and b <= end)):
                start, end, took = min(start, a), max(end, b), took or display
    return (start, end), took


def _last(r: texreport.Result) -> int:
    """The page a result ends on: its end's, unless that comes before its head, as a mark in a float can."""
    s, e = r.start, r.stop
    assert s is not None
    return e.page if e is not None and (e.page > s.page or (e.page == s.page and e.y < s.y)) else s.page


def _inside(r: texreport.Result, page: int, y: float, block_top: float) -> bool:
    """Whether a point at height `y` on `page` is in a result's extent."""
    s, e = r.start, r.stop
    assert s is not None
    last = _last(r)
    if not s.page <= page <= last:
        return False
    top = s.y + ABOVE if page == s.page else block_top + ABOVE
    end = e if e is not None and last == e.page and (e.page > s.page or e.y < s.y) else s
    bottom = end.y - BELOW if page == last else float("-inf")
    return bottom <= y <= top
