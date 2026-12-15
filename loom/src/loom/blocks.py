"""A Markdown or Org note as the records read it: its headings, and the blocks of words under each, which a comment or a suggestion is filed on as on a paper's paragraph (`loom.records`).

A block is a run of lines between blank ones, under the heading before it; a heading's own line is a block too, so its words can be commented on. What its format holds together is one block whatever blank lines it has: a fenced or indented code block, a display, raw HTML, Org's verbatim blocks, a drawer, a front matter. An Org heading's `:ID:` stands where a paper's label does. Offsets are characters of the file as it stands, its line ends and byte-order mark its own, as `loom.door` writes by them.
"""

from __future__ import annotations

import functools
import io
import re
import string
from itertools import accumulate
from pathlib import PurePosixPath

from loom.anchoring import HEADING
from loom.texsource import Heading, Paragraph, Prose

#: The files that render to a page, on which comments and suggestions are filed.
MARKUP = frozenset({".md", ".markdown", ".org"})

_STARS = re.compile(r"\*+[ \t]+(?:(?:TODO|DONE)[ \t]+)?(?:\[#\w\][ \t]+)?(?P<title>.*?)(?:[ \t]+:[\w@#%:]+:)?\s*$")
_ID = re.compile(r"\s*:ID:\s*(\S+)\s*$", re.I)
_DRAWER = re.compile(r"\s*:[\w-]+:\s*$")
_BEGIN = re.compile(r"\s*#\+begin_(src|example|export|comment|verse)\b", re.I)
_ENV = re.compile(r"\s*\\begin\{([^{}]+)\}")


def holds(rel: str) -> bool:
    """Whether the file `rel` is a Markdown or Org note."""
    return PurePosixPath(rel).suffix.lower() in MARKUP


def lines(text: str, rel: str) -> list[str]:
    """`text`'s lines with their ends, counted as a page's `data-line` counts them: Org's as `str.splitlines`, Markdown's at line breaks alone."""
    return text.splitlines(keepends=True) if rel.lower().endswith(".org") else list(io.StringIO(text, newline=""))


def starts(text: str, rel: str) -> list[int]:
    """Where each line of a note begins, in characters of `text`, the file as it stands; the first after a byte-order mark; then where the text ends."""
    at = [0, *accumulate(map(len, lines(text, rel)))]
    return [text.startswith("\ufeff"), *at[1:]] if text else [0]


@functools.lru_cache(maxsize=64)
def prose(text: str, rel: str) -> Prose:
    """A note's headings and blocks, as `texsource.prose` gives a paper's.

    Parameters
    ----------
    text : str
        The file's text as it stands (`door` reads it so).
    rel : str
        The file, by the name its units carry.

    Returns
    -------
    Prose
        Each heading of the note's top level, its `name` `anchoring.HEADING` and its `label` an Org heading's `:ID:`; each block under its heading, or under none before the first; and the whole file as its one segment.
    """
    rows, at = lines(text, rel), starts(text, rel)
    heads, whole = (_org if rel.lower().endswith(".org") else _markdown)(text, rows)
    headings = [Heading(HEADING, rel, (at[a], at[b]), a + 1, title, label) for a, b, title, label in heads]
    cuts = {a: b for a, b, *_ in heads}
    held = {a: b for a, b, _ in whole}
    alone = {a for a, _, cut in whole if cut}
    out: list[Paragraph] = []
    section, n, begun = -1, 0, None

    def close(end: int) -> None:
        nonlocal begun
        if begun is not None:
            a, b = at[begun], at[end]
            a, b = a + len(text[a:b]) - len(text[a:b].lstrip()), a + len(text[a:b].rstrip())
            if a < b:
                out.append(Paragraph(rel, (a, b), begun + 1, end, text[a:b], section))
        begun = None

    while n < len(rows):
        if n in cuts or n in alone:
            close(n)
            section += n in cuts
            begun, end = n, cuts.get(n) or held[n]
            close(end)
            n = end
        elif not rows[n].lstrip("\ufeff").strip(string.whitespace):
            close(n)
            n += 1
        else:
            begun = n if begun is None else begun
            n = max(n + 1, held.get(n, 0))
    close(n)
    return Prose(headings, out, [(rel, 0, len(text))])


#: Code, in which a dollar is a dollar, and a formula, as each format writes them inside a block.
_MATH = r"(?P<math>\$\$.+?\$\$|\\\[.+?\\\]|\\\(.+?\\\)|\\begin\{(?P<env>\w+\*?)\}.+?\\end\{(?P=env)\}|(?<![\\$\w])\$(?=[^\s$])[^$]*?(?<=[^\s\\])\$(?![\w$]))"
_INLINE = {
    "md": re.compile(r"(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)|" + _MATH, re.S),
    "org": re.compile(r"(?<![\w=~])(?P<mark>[=~])\S(?:[^\n]*?\S)?(?P=mark)(?![\w=~])|" + _MATH, re.S),
}
_CODE = re.compile(r"\s*(?:```|~~~|#\+begin_(?:src|example|export|comment)\b)", re.I)


def whole(text: str, rel: str, a: int, b: int) -> tuple[int, int]:
    """The words `a` to `b` of a block's `text`, grown to take whole each formula they take part of."""
    for m in _INLINE["org" if rel.lower().endswith(".org") else "md"].finditer(text) if not _CODE.match(text) else ():
        if m["math"] and m.start() < b and a < m.end():
            a, b = min(a, m.start()), max(b, m.end())
    return a, b


def _markdown(text: str, rows: list[str]) -> tuple[list[tuple[int, int, str, str]], list[tuple[int, int, bool]]]:
    """The lines (from, to) of each top-level heading, with its title, and of each block CommonMark holds together, with whether it stands alone, as a front matter does."""
    from loom.markup import parser

    md = parser()
    md.core.ruler.disable(["inline", "text_join"])
    tokens = md.parse(io.StringIO(text.removeprefix("\ufeff"), newline=None).read())
    heads, whole = [], []
    for t, inner in zip(tokens, [*tokens[1:], None], strict=False):
        if t.map and t.type == "heading_open" and t.level == 0 and inner is not None:
            heads.append((t.map[0], t.map[1], " ".join(inner.content.split()), ""))
        elif t.map and (t.type in ("fence", "code_block", "html_block", "front_matter", "amsmath") or t.type.startswith("math_block")):  # fmt: skip
            end = t.map[0] + t.content.count("\n") + 1 if t.type == "amsmath" else t.map[1]  # whose map is one short
            while end - 1 > t.map[0] and not rows[end - 1].strip():
                end -= 1
            whole.append((t.map[0], end, t.type == "front_matter"))
    return heads, whole


def _org(text: str, rows: list[str]) -> tuple[list[tuple[int, int, str, str]], list[tuple[int, int, bool]]]:
    """The line of each heading, with its title and the `:ID:` of its own drawer, and the lines of each verbatim block, LaTeX environment and drawer, a drawer standing alone."""
    heads: list[tuple[int, int, str, str]] = []
    whole: list[tuple[int, int, bool]] = []
    n = 0
    while n < len(rows):
        if m := _STARS.match(rows[n]):
            heads.append((n, n + 1, " ".join(m["title"].split()), ""))
        closer = ""
        if m := _BEGIN.match(rows[n]):
            closer = rf"\s*#\+end_{m[1]}\b"
        elif m := _ENV.match(rows[n]):
            closer = rf".*\\end\{{{re.escape(m[1])}\}}"
        elif _DRAWER.match(rows[n]) and rows[n].strip().upper() != ":END:":
            closer = r"\s*:END:\s*$"
        end = None
        for j in range(n if closer else len(rows), len(rows)):
            if _STARS.match(rows[j]):  # a heading ends whatever is open
                break
            if re.match(closer, rows[j], re.I):
                end = j
                break
        if end is None:
            n += 1
            continue
        drawer = closer.endswith(r":\s*$")
        whole.append((n, end + 1, drawer))
        if drawer and heads and heads[-1][1] == n and (ids := [m[1] for r in rows[n:end] if (m := _ID.match(r))]):
            heads[-1] = (*heads[-1][:3], ids[0].lower())
        n = end + 1
    return heads, whole
