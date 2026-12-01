"""Text-quote selectors: exact quote with prefix and suffix context, resolved inside a target's own text, never against file paths or line numbers."""

from __future__ import annotations

import html
import re
import unicodedata
from array import array
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain

from loom.records.printed import IGNORED_ARGS, IGNORED_CMDS, SYMBOLS
from loom.scan.memo import Memo
from loom.scan.tokenize import read_args

CONTEXT = 32


@dataclass(frozen=True)
class Selector:
    exact: str
    prefix: str = ""
    suffix: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"exact": self.exact, "prefix": self.prefix, "suffix": self.suffix}

    @classmethod
    def from_dict(cls, d: dict[str, str]) -> Selector:
        return cls(d.get("exact", ""), d.get("prefix", ""), d.get("suffix", ""))


_SPACES = re.compile(r"\s+")


def _norm_map(text: str) -> tuple[str, list[int]]:
    """Whitespace-normalised text with a map from each normalised index to the original index."""
    out: list[str] = []
    idx: list[int] = []
    at = 0
    for m in _SPACES.finditer(text):
        out += (text[at : m.start()], " ")
        idx += range(at, m.start() + 1)
        at = m.end()
    out.append(text[at:])
    idx += range(at, len(text))
    return "".join(out), idx


def find_quote(own_text: str, quote: str) -> list[tuple[int, int]]:
    """Every occurrence of `quote` in `own_text`, compared with whitespace normalised; returns original-offset spans.

    When the plain comparison finds nothing, both sides are compared as `project` reads them -- the source as the page prints it -- and then so read without whitespace or braces (`_find_bare`); the spans are still offsets into the source.
    """
    return list(_find(own_text, quote))


def find_written(own_text: str, quote: str) -> list[tuple[int, int]]:
    """Every occurrence of `quote` in `own_text` as written, whitespace compared normalised and never as the page prints it.

    How a suggested edit's recorded quote, the source's own words (`make_selector`), is found again (`records/edits.py`): read as the page prints it, `\\emph{term}` would stand wherever the plain word does, and an edit would go there. A reader's selection is found with `find_quote`.
    """
    return list(_find_written(own_text, quote))


@lru_cache(maxsize=4096)
def _find_written(own_text: str, quote: str) -> tuple[tuple[int, int], ...]:
    return tuple(_find_normalised(own_text, quote))


@lru_cache(maxsize=4096)
def _find(own_text: str, quote: str) -> tuple[tuple[int, int], ...]:
    """`find_quote`, remembered: every build places every annotation again, and a served quilt builds after each write."""
    return tuple(_find_normalised(own_text, quote) or _find_projected(own_text, quote) or _find_bare(own_text, quote))


#: Commands whose argument prints as their words: a footnote's words stand where its mark does, and amsart prints an author's address at the end.
_SIMPLE = ("emph", "textit", "textbf", "texttt", "textrm", "textsf", "textsc", "textup", "footnote", "address")
#: What TeX prints for the source's quotes and dashes, longest first: a reader's selection carries `Ehrhart’s` where the source has `Ehrhart's`.
_TYPOGRAPHY = {"---": "—", "--": "–", "``": "“", "''": "”", "`": "‘", "'": "’", '"': "”"}
_TYPOGRAPHY_FIRST = frozenset(t[0] for t in _TYPOGRAPHY)
_CONTROL = re.compile(r"\\([A-Za-z@]+\*?|.)", re.S)
#: A run of characters `project` prints as they are, one for one: none starts a command, a group, math, a tie, a comment, a quote or a dash, and none is a space.
_PLAIN = re.compile(r"[^\\{}~$%\s" + re.escape("".join(sorted(_TYPOGRAPHY_FIRST))) + r"]+")
#: TeX's accents as the combining marks they print: `\'e` and `\'{e}` read é, `\"u` ü, `\c c` ç, `\'\i` í.
_ACCENTS = {
    "'": "\u0301",
    "`": "\u0300",
    "^": "\u0302",
    '"': "\u0308",
    "~": "\u0303",
    "=": "\u0304",
    ".": "\u0307",
    "u": "\u0306",
    "v": "\u030c",
    "H": "\u030b",
    "c": "\u0327",
    "k": "\u0328",
    "r": "\u030a",
}
_ACCENT = re.compile(
    r"""\\(?:(['`^"~=.])|([uvHckr])(?![A-Za-z]))\s*(?:\{\s*(\\[ij](?![A-Za-z])|[A-Za-z])\s*\}|(\\[ij](?![A-Za-z])|[A-Za-z]))"""
)


def project(text: str) -> tuple[str, list[tuple[int, int]]]:
    """`text` as the page prints it, each character mapped to the source range it came from.

    Math delimiters as `$`/`$$`, the simple text macros and a footnote unwrapped, accents as the letters they print, the converter's symbols as printed (`\\S` as §), its ignored commands and their arguments as nothing (a group after an argument-less one reads as its words), a link as its words, a bibliography entry as its bracketed label, a comment as nothing, `~` and `\\\\` a space, quotes and dashes as printed, whitespace collapsed. Blind to math mode, so a formula reads with `’` for `'` too: compare only two texts read by this same function.
    """
    out: list[str] = []
    where: list[tuple[int, int]] = []
    dropped: list[bool] = []  # per open brace: whether it belongs to an unwrapped macro
    i, n = 0, len(text)

    def put(s: str, a: int, b: int) -> None:
        for ch in s:
            if ch.isspace():
                if out and out[-1] == " ":
                    where[-1] = (where[-1][0], b)
                    continue
                ch = " "
            out.append(ch)
            where.append((a, b))

    while i < n:
        if run := _PLAIN.match(text, i):
            j = run.end()
            out += text[i:j]
            where += zip(range(i, j), range(i + 1, j + 1), strict=True)
            i = j
            continue
        two = text[i : i + 2]
        if two in ("\\(", "\\)"):
            put("$", i, i + 2)
            i += 2
        elif two in ("\\[", "\\]", "$$"):
            put("$$", i, i + 2)
            i += 2
        elif text[i] == "\\" and (acc := _ACCENT.match(text, i)):
            base = (acc.group(3) or acc.group(4)).lstrip("\\")
            put(unicodedata.normalize("NFC", base + _ACCENTS[acc.group(1) or acc.group(2)]), i, acc.end())
            i = acc.end()
        elif text[i] == "\\" and (m := _simple_macro(text, i)):
            dropped.append(True)
            i = m
        elif text[i] == "\\" and (c := _CONTROL.match(text, i)):
            name = c.group(1)
            if name in SYMBOLS:
                put(html.unescape(SYMBOLS[name]), i, c.end())
                i = c.end()
            elif name == "\\":
                # a line break, `\\*[1ex]` too, is space between words
                end = read_args(text, c.end() + text.startswith("*", c.end()), "o")[2]
                put(" ", i, end)
                i = end
            elif name in ("href", "url") and text.startswith("{", c.end()):
                # a link prints its words: `\href{url}{words}`, or `\url{url}` its address as written
                values, spans, end = read_args(text, c.end(), "mm" if name == "href" else "m")
                if values[-1] is not None:
                    a = spans[-1][0]
                    if name == "url":
                        for k, ch in enumerate(values[-1]):
                            put(ch, a + k, a + k + 1)
                    else:
                        for ch, (x, y) in zip(*project(values[-1]), strict=True):
                            put(ch, a + x, a + y)
                i = end
            elif name == "bibitem":
                # an entry prints its label in brackets, never its key
                (label, _key), spans, i = read_args(text, c.end(), "om")
                if label is not None:
                    a = spans[0][0]
                    put("[", c.start(), a)
                    for ch, (x, y) in zip(*project(label), strict=True):
                        put(ch, a + x, a + y)
                    put("]", spans[0][1], spans[0][1] + 1)
            elif name in IGNORED_CMDS:
                spec = IGNORED_ARGS.get(name, "")
                i = read_args(text, c.end(), spec)[2] if spec else c.end()
                # a group after an argument-less layout command is no argument: `\noindent{Convention}` prints its words
                j = i
                while not spec and j < n and text[j] in " \t":
                    j += 1
                if not spec and text.startswith("{", j):
                    dropped.append(True)
                    i = j + 1
            else:
                put(c.group(0), i, c.end())
                i = c.end()
        elif text[i] == "{":
            dropped.append(False)
            put("{", i, i + 1)
            i += 1
        elif text[i] == "}":
            if not (dropped and dropped.pop()):
                put("}", i, i + 1)
            i += 1
        elif text[i] == "~":
            put(" ", i, i + 1)
            i += 1
        elif text[i] == "%":
            # a comment, its line end and the next line's indent print nothing
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
            while i < n and text[i] in " \t":
                i += 1
        elif text[i] in _TYPOGRAPHY_FIRST and (typo := next((t for t in _TYPOGRAPHY if text.startswith(t, i)), None)):
            put(_TYPOGRAPHY[typo], i, i + len(typo))
            i += len(typo)
        else:
            put(text[i], i, i + 1)
            i += 1
    return "".join(out), where


def _simple_macro(text: str, i: int) -> int | None:
    """If a simple text macro and its opening brace start at `i`, the offset just past the brace."""
    for name in _SIMPLE:
        head = "\\" + name + "{"
        if text.startswith(head, i):
            return i + len(head)
    return None


def _flat_projection(text: str) -> tuple[str, array[int]]:
    """`project(text)` with its ranges flattened, each character's start then end, so a text's is held in sixteen bytes a character."""
    printed, where = project(text)
    return printed, array("q", chain.from_iterable(where))


def _flat_norm_map(text: str) -> tuple[str, array[int]]:
    normalised, where = _norm_map(text)
    return normalised, array("q", where)


#: A key's text as printed and with whitespace normalised, while it is in use: the quotes on one block are looked for in one reading of it, not one each.
_projected: Memo[str, tuple[str, array[int]]] = Memo(_flat_projection)
_normalised: Memo[str, tuple[str, array[int]]] = Memo(_flat_norm_map)


def _find_projected(own_text: str, quote: str) -> list[tuple[int, int]]:
    pt, where = _projected(own_text)
    pq = project(quote)[0].strip()
    if not pq:
        return []
    out: list[tuple[int, int]] = []
    k = pt.find(pq)
    while k >= 0:
        out.append((where[2 * k], where[2 * (k + len(pq) - 1) + 1]))
        k = pt.find(pq, k + 1)
    return out


def _find_bare(own_text: str, quote: str) -> list[tuple[int, int]]:
    """`_find_projected` with braces and whitespace left out of both sides, then each displayed formula read as one place.

    A bare group `{...}` prints nothing, and a selection's spacing round a footnote or a formula is the page's, not the source's. Last, a display stands for any display, since a selection carries an `equation` as `$$\\tag{2.1}…$$`; and a display of the source's that the selection lacks, a diagram drawn as a picture, is passed over.
    """
    q = unicodedata.normalize("NFC", quote)
    bt, where = _bare(own_text)
    bq = _bare(q)[0]
    out: list[tuple[int, int]] = []
    k = bt.find(bq) if bq else -1
    while k >= 0:
        out.append((where[k][0], where[k + len(bq) - 1][1]))
        k = bt.find(bq, k + 1)
    if out:
        return out
    bt, where = _bare(own_text, displays=False)
    bq = _bare(q, displays=False)[0]
    if not bq.strip(_PLACE):
        return []
    pattern = re.compile((_PLACE + "?").join(re.escape(ch) for ch in bq))
    return [(where[m.start()][0], where[m.end() - 1][1]) for m in pattern.finditer(bt)]


#: A displayed formula as a source or a selection writes it; `\\[1ex]` is a line break, not a display.
_DISPLAY = re.compile(
    r"\$\$.*?\$\$|(?<!\\)\\\[.*?(?<!\\)\\\]|\\begin\s*\{(equation|align|alignat|gather|multline|flalign|eqnarray|displaymath)(\*?)\}.*?\\end\s*\{\1\2\}",
    re.S,
)
#: What `_bare` reads a display as when it does not read its formula.
_PLACE = "\x00"


def _bare(text: str, *, displays: bool = True) -> tuple[str, list[tuple[int, int]]]:
    """`text` as `project` reads it without whitespace or braces, each character with its source range; without `displays`, each displayed formula one `_PLACE`."""
    pt, where = project(text)
    cut = [] if displays else [m.span() for m in _DISPLAY.finditer(text)]
    starts = [a for a, _ in cut]
    chars: list[str] = []
    at: list[tuple[int, int]] = []
    placed = -1
    for ch, span in zip(pt, where, strict=True):
        if ch.isspace() or ch in "{}":
            continue
        k = bisect_right(starts, span[0]) - 1
        if k >= 0 and span[0] < cut[k][1]:
            if k != placed:
                placed = k
                chars.append(_PLACE)
                at.append(cut[k])
            continue
        chars.append(ch)
        at.append(span)
    return "".join(chars), at


def _find_normalised(own_text: str, quote: str) -> list[tuple[int, int]]:
    nt, nmap = _normalised(own_text)
    nq, _ = _norm_map(quote)
    nq = nq.strip()
    if not nq:
        return []
    out: list[tuple[int, int]] = []
    start = 0
    while True:
        k = nt.find(nq, start)
        if k < 0:
            break
        a = nmap[k]
        b = nmap[k + len(nq) - 1] + 1
        out.append((a, b))
        start = k + 1
    return out


def make_selector(own_text: str, quote: str) -> Selector:
    spans = find_quote(own_text, quote)
    if len(spans) != 1:
        raise ValueError("quote must occur exactly once")
    a, b = spans[0]
    return Selector(own_text[a:b], own_text[max(0, a - CONTEXT) : a], own_text[b : b + CONTEXT])


def _point(own_text: str, sel: Selector) -> tuple[int, int] | None:
    """Where a selector with no words stands: between its prefix and its suffix, else after its prefix or before its suffix where that stands once; None when neither does."""
    if sel.prefix or sel.suffix:
        both = own_text.find(sel.prefix + sel.suffix)
        if both >= 0 and own_text.find(sel.prefix + sel.suffix, both + 1) < 0:
            at = both + len(sel.prefix)
            return at, at
    for side, near in ((sel.prefix, True), (sel.suffix, False)):
        if side and own_text.count(side) == 1:
            k = own_text.find(side)
            at = k + len(side) if near else k
            return at, at
    return None


def _common_suffix_len(a: str, b: str) -> int:
    n = 0
    while n < len(a) and n < len(b) and a[-1 - n] == b[-1 - n]:
        n += 1
    return n


def _common_prefix_len(a: str, b: str) -> int:
    n = 0
    while n < len(a) and n < len(b) and a[n] == b[n]:
        n += 1
    return n


def resolve_selector(own_text: str, sel: Selector) -> tuple[int, int] | None:
    """The unique exact occurrence, else the one whose context matches best, else the whitespace-normalised match, else None (detached).

    A selector with no words is a point, where the words it was on were removed (`records/carry.py`): found by its prefix and suffix together, else by whichever stands once.
    """
    if not sel.exact:
        return _point(own_text, sel)
    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        k = own_text.find(sel.exact, start)
        if k < 0:
            break
        spans.append((k, k + len(sel.exact)))
        start = k + 1
    if not spans:
        spans = find_quote(own_text, sel.exact)
    if not spans:
        return None
    if len(spans) == 1:
        return spans[0]

    def score(span: tuple[int, int]) -> int:
        a, b = span
        return _common_suffix_len(own_text[max(0, a - CONTEXT) : a], sel.prefix) + _common_prefix_len(
            own_text[b : b + CONTEXT], sel.suffix
        )

    return max(spans, key=score)
