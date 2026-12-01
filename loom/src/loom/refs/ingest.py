"""What a document states of itself: the identifier it prints as its own on its first page, the title, authors and year a reference manager's file name gives it, and the title and authors its first page prints.

An identifier is a document's own only when it is set apart where a document prints its own, or is arXiv's stamp; one anywhere else may be one it cites. The intake asks whether a document is a work the library has only by such an identifier, never by its title or byline.
"""

from __future__ import annotations

import html
import re

_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
_ARXIV = re.compile(r"arXiv[:\s]\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)", re.I)
#: arXiv's stamp in a preprint's margin, as the text layer prints it: the id, its category in brackets, the date.
_ARXIV_STAMP = re.compile(
    r"^arXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)\s+\[[A-Za-z.-]+\]\s+\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}$"
)
#: The words that label an identifier set on a line of its own: `doi:`, a doi.org link, `arXiv:`.
_ID_LABEL = re.compile(r"https?://(?:dx\.)?doi\.org/|\bdoi\b\s*:?|\barxiv\b\s*:?", re.I)
#: How many lines at the head and at the foot of page one a document prints its own identifier among.
EDGE_LINES = 10
#: The most words a line at the head or foot may hold beside an identifier for it to be the document's own: a journal's reference fits, a sentence of an abstract citing another paper does not.
EDGE_WORDS = 10
#: A word of prose beside an identifier, which no journal's reference holds: lower case and longer than a short connective ("of", "the", "and"): "a question raised in arXiv:…".
_PROSE = re.compile(r"^[a-z][a-z'’-]{3,}[.,;:]?$")
#: A line that begins by naming the work a document answers: an identifier after "Erratum to", "Comment on", "Reply to" and the like is that work's, which the document cites. Only at the line's start, and never "Review of" or "Supplement to", which begin journals' names ("Review of Economic Studies", "Supplement to the Annals of Statistics") and a journal's line carries the paper's own DOI.
_ANSWERS = re.compile(
    r"^\W*(?:errat(?:um|a)|corrigend(?:um|a)|addend(?:um|a)|comments?|commentary|repl(?:y|ies)|response|rejoinder"
    r"|retraction|correction|discussion)\s+(?:to|on|of|for)\b",
    re.I,
)


#: A reference manager's file name: `Author and Author - 2019 - The Real Title`, `Author et al. - 2019 - Title`, `Author - Title`.
_MANAGER_NAME = re.compile(r"^(.{1,80}?)\s-\s(?:((?:1[5-9]|20)\d\d)\s-\s)?(.+)$")
_ET_AL = re.compile(r",?\s*\bet\.?\s*al\.?$")
#: The small words a surname may hold uncapitalised: `van der Berg`, `de Prado`.
_PARTICLES = {"van", "von", "der", "den", "de", "da", "di", "du", "del", "della", "la", "le", "dos", "das", "y"}
#: What separates authors in a file name or on a line of names, and the marks that tie a printed name to a footnote or an affiliation.
_BETWEEN_NAMES = re.compile(r"\s+and\s+|\s*&\s*|\s*[,;·]\s*")
_NAME_MARKS = re.compile(r"[*†‡§¶∗⋆\d]+")
#: A word that says a line is an affiliation, an address or a heading rather than names.
_NOT_NAMES = re.compile(
    r"\b(?:university|universit[äé]t|department|dept|institute|school|college|laboratory|faculty|centre|center"
    r"|abstract|introduction|contents|chapter|lecture|notes|email|e-mail)\b",
    re.I,
)


def _a_name(piece: str, fewest: int, most: int) -> bool:
    """Whether `piece` reads as one person's name of `fewest` to `most` words: each capitalised, an initial or a particle, no digit, and one capitalised word of two letters or more."""
    parts = piece.split()
    if not fewest <= len(parts) <= most or _NOT_NAMES.search(piece) or re.search(r"[\d@]", piece):
        return False
    if not all(w[0].isupper() or w.lower() in _PARTICLES for w in parts):
        return False
    return any(len(w.strip(".")) >= 2 and w[0].isupper() for w in parts)


def _clean(text: str) -> str:
    """Words as an entry's field holds them: no braces or backslashes, which BibTeX reads as its own, whitespace made single spaces."""
    return " ".join(re.sub(r"[{}\\]", "", text).split())


def filename_fields(stem: str) -> dict[str, str]:
    """The `title`, `author` and `year` a reference manager's file name gives a document; {} for a name of no such shape.

    Zotero, Mendeley and most reference managers name a file `Author and Author - 2019 - The Real Title`. The part before the first ` - ` is the authors where it reads as names (`_a_name`); one that does not, with no year after it, means the name is of no such shape. One author part of several words and no separator (`Casella Berger`, `George Casella`) is kept as written, braced, since a file name does not say whether it is one name or several surnames.
    """
    m = _MANAGER_NAME.match(stem.strip())
    if not m:
        return {}
    who, when = m.group(1).strip(), m.group(2) or ""
    pieces = [_clean(p) for p in _BETWEEN_NAMES.split(_ET_AL.sub("", who)) if p.strip()]
    names = pieces if pieces and all(_a_name(p, 1, 4) for p in pieces) else []
    if not names and not when:
        return {}
    out = {"title": _clean(m.group(3))}
    if names:
        if len(names) == 1 and " " in names[0]:
            names = ["{" + names[0] + "}"]
        out["author"] = " and ".join([*names, *(["others"] if _ET_AL.search(who) else [])])
    if when:
        out["year"] = when
    return out


def filename_title(stem: str) -> str:
    """The title a reference manager's file name gives a document (`filename_fields`); the whole stem for a name of no such shape."""
    return filename_fields(stem).get("title") or stem.strip()


_LINE = re.compile(
    r'<line\s+xMin="([-\d.]+)"\s+yMin="([-\d.]+)"\s+xMax="([-\d.]+)"\s+yMax="([-\d.]+)"\s*>(.*?)</line>', re.S
)
_WORD = re.compile(
    r'<word\s+xMin="[-\d.]+"\s+yMin="([-\d.]+)"\s+xMax="[-\d.]+"\s+yMax="([-\d.]+)"\s*>(.*?)</word>', re.S
)
_PAGE_SIZE = re.compile(r'<page\s+width="([\d.]+)"\s+height="([\d.]+)"')
#: How much larger than the page's usual line a title is set, at least; how far down the page, and among how many of its first lines, a title starts.
TITLE_SCALE = 1.2
TITLE_ZONE = 0.6
TITLE_AMONG = 4
#: How many lines under a title are read for its authors.
NAME_LINES = 3
#: A line that only labels the page: "Page 1", "Page 3 of 12", "Page iv".
_PAGE_LABEL = re.compile(r"^page\s+(?:\d+|[ivxlc]+)(?:\s*(?:of|/)\s*\d+)?$", re.I)


def _names(text: str) -> list[str]:
    """The names a printed line of authors holds, footnote marks and a leading "by" dropped; [] for a line that is not only names."""
    said = _NAME_MARKS.sub(" ", re.sub(r"^\s*by\s+", "", text, flags=re.I))
    pieces = [_clean(p) for p in _BETWEEN_NAMES.split(said) if p.strip()]
    return pieces if pieces and all(_a_name(p, 2, 5) for p in pieces) else []


def _lines(bbox_xml: str) -> list[tuple[float, float, float, str]]:
    """A page's lines of words as (top, left, size, text), top to bottom, from its `pdftotext -bbox-layout` output.

    A line's size is its words' median height, so a formula's tall brackets do not make it large; a line taller than it is wide is a word turned on its side (arXiv's stamp in the margin) and is left out.
    """
    every: list[tuple[float, float, float, str]] = []
    for m in _LINE.finditer(bbox_xml):
        x0, y0, x1, y1 = (float(m.group(i)) for i in range(1, 5))
        words = _WORD.findall(m.group(5))
        if words and x1 - x0 >= y1 - y0:
            heights = sorted(float(b) - float(a) for a, b, _ in words)
            every.append((y0, x0, heights[len(heights) // 2], " ".join(html.unescape(w) for *_, w in words).strip()))
    every.sort(key=lambda x: (round(x[0]), x[1]))
    return every


def _letters(text: str) -> str:
    """A line's letters alone, lower case: what a running head keeps from page to page while its numbers change."""
    return "".join(c for c in text.lower() if c.isalpha())


def printed_fields(bbox_xml: str, second: str = "") -> dict[str, str]:
    """The `title` and `author` a document's first page prints; {} when nothing there reads as a title.

    Parameters
    ----------
    bbox_xml : str
        The first page's `pdftotext -bbox-layout` output.
    second : str, default ''
        The second page's, which a running head recurs on; '' for a document of one page.

    Returns
    -------
    dict of str to str
        `title`, and `author` where names stand under it; {} when no line reads as a title, so the file's name stands.

    Notes
    -----
    A line that only labels the page (`_PAGE_LABEL`: "Page 1") or recurs at the same height on the second page with the same letters (a journal's running head, a preprint's stamp) is passed over, and the next line is a candidate in its place. Only the remaining first `TITLE_AMONG` lines of words in the page's top `TITLE_ZONE` are read for a title. Where one of them below the first is only names (`_names`), the title is the run of lines just above it at their largest size, so a running head above a title is left out; else the title is the run of lines at the largest size, which must be `TITLE_SCALE` times the page's usual line or more, so a page set in one size with no names under a heading names nothing. The authors are the names on the `NAME_LINES` lines under the title, read until a line that is not names (an affiliation, a date, the abstract). A line on its side (`_lines`) or mostly of symbols is never a title.
    """
    every = _lines(bbox_xml)
    again = [(y, _letters(text)) for y, _, _, text in _lines(second)]

    def running(line: tuple[float, float, float, str]) -> bool:
        y, _, h, text = line
        return bool(_PAGE_LABEL.match(text)) or any(abs(y - y2) <= h / 2 and _letters(text) == t for y2, t in again)

    # the lines of words a title may be: not a page number or label, not mathematics, not a running head
    lines = [
        x
        for x in every
        if (n := sum(c.isalpha() for c in x[3])) >= 2 and n >= 0.6 * len("".join(x[3].split())) and not running(x)
    ]
    if len(lines) < 2:
        return {}
    size = _PAGE_SIZE.search(bbox_xml)
    depth = float(size.group(2)) if size else max(y + h for y, _, h, _ in lines)
    usual = sorted(h for _, _, h, _ in lines)[(len(lines) - 1) // 2]
    top = [i for i, x in enumerate(lines[:TITLE_AMONG]) if x[0] < depth * TITLE_ZONE]
    named = next((i for i in top if i > 0 and _names(lines[i][3])), None)
    if named is not None:
        big = max(lines[i][2] for i in range(named))
        first = last = max(i for i in range(named) if lines[i][2] >= big * 0.9)
        while first > 0 and lines[first - 1][2] >= big * 0.9:
            first -= 1
    else:
        big = max((lines[i][2] for i in top), default=0.0)
        if big < usual * TITLE_SCALE:
            return {}
        first = last = next(i for i in top if lines[i][2] >= big * 0.9)
        while (
            last + 1 < len(lines) and lines[last + 1][2] >= big * 0.85 and lines[last + 1][0] - lines[last][0] < 2 * big
        ):
            last += 1
    title = _clean(" ".join(x[3] for x in lines[first : last + 1])).rstrip("*†‡∗⋆ ")
    if not title or len(title) > 300:
        return {}
    names: list[str] = []
    for *_, text in [x for x in every if round(x[0]) > round(lines[last][0])][:NAME_LINES]:
        if not (found := _names(text)):
            break
        names += found
    return {"title": title, **({"author": " and ".join(names)} if names else {})}


def identifiers_in(text: str) -> tuple[set[str], set[str]]:
    """(DOIs, arXiv ids) appearing in some text, lowercased for comparison."""
    dois = {m.group(0).rstrip(".,;)").lower() for m in _DOI.finditer(text)}
    arxivs = {m.group(1).lower() for m in _ARXIV.finditer(text)}
    return dois, arxivs


def own_identifiers(first_page: str) -> tuple[set[str], set[str], set[str]]:
    """(DOIs, arXiv ids, arXiv ids stamped in the margin) a document states as its own, lowercased.

    Own means arXiv's stamp anywhere on page one, or an identifier set apart at its head or foot: on one of its first or last `EDGE_LINES` lines, beside at most `EDGE_WORDS` other words and no word of prose, and the one identifier of its kind there. An identifier anywhere else may be one the document cites, or the original an erratum or a reply answers: a note citing Perelman's arXiv id was once announced as Perelman's paper, and one whose abstract opened on "a question raised in arXiv:…" took that paper's identity. A survey listing several at its foot states none of them as its own, and a line naming what the document answers (`_ANSWERS`: "Erratum to doi:…") states the answered work's.
    """
    lines = [" ".join(x.split()) for x in first_page.splitlines() if x.strip()]
    stamped = {m.group(1).lower() for x in lines if (m := _ARXIV_STAMP.match(x))}
    dois: set[str] = set()
    arxivs: set[str] = set()
    for x in [*lines[:EDGE_LINES], *lines[EDGE_LINES:][-EDGE_LINES:]]:
        if _ARXIV_STAMP.match(x) or _ANSWERS.search(x):
            continue
        found = identifiers_in(x)
        rest = _ID_LABEL.sub(" ", _ARXIV.sub(" ", _DOI.sub(" ", x))).split()
        if (found[0] or found[1]) and len(rest) <= EDGE_WORDS and not any(_PROSE.match(w) for w in rest):
            dois |= found[0]
            arxivs |= found[1]
    return (
        (dois if len(dois) == 1 else set()),
        (arxivs if len({re.sub(r"v\d+$", "", a) for a in arxivs}) == 1 else set()),
        stamped,
    )
