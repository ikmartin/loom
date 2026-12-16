"""Whether two BibTeX entries are of one paper, by their titles and first authors where no identifier says, as the add panel (`add`) and a compile (`gather`) ask it.

Titles are compared whole, case, accents, braces, punctuation and text markup aside. Mathematics counts: a command by its name, a sign of a formula, and what a service prints of either (`α`, `≤`, `ℙ¹`) as the command or sign it stands for. A PDF's printed words are compared more loosely, by `pdfs.match`.
"""

from __future__ import annotations

import re
import unicodedata

from loom.library import bib, find, pdfs

#: Commands that set text or space it and name nothing, beside every `\\text…`.
MARKUP = frozenset("emph em it bf rm sf sc sl tt mathrm mathbf mathit mathnormal boldsymbol operatorname ensuremath mbox hbox protect left right big bigl bigr displaystyle limits nolimits quad qquad xspace relax dots ldots cdots uppercase lowercase".split())  # fmt: skip
#: TeX's accents and named letters, which `find.plain` reads.
LETTERS = frozenset("o O l L ss ae AE oe OE aa AA i j u v H c d b r t k".split())
#: Greek capitals TeX names, told from the small letters though case is set aside.
CAPITALS = frozenset("Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split())
#: Commands that print as another, or as a sign does.
SAME = {"le": "leq", "leqslant": "leq", "ge": "geq", "geqslant": "geq", "neq": "ne", "rightarrow": "to", "Bbb": "mathbb", "cal": "mathcal", "mathscr": "mathcal", "frak": "mathfrak", "lt": "<", "gt": ">", "ast": "*", "sp": "^", "sb": "_"}  # fmt: skip
SIGNS = {"<": "lt", ">": "gt", "=": "eq", "+": "plus", "/": "slash", "|": "bar", "*": "star", "^": "sup", "_": "sub"}
PRINTED = {"≤": "leq", "≥": "geq", "≠": "ne", "→": "to", "∞": "infty", "×": "times", "±": "pm", "ℓ": "ell", "−": "minus", "∗": "*"}  # fmt: skip
#: How Unicode's name for a character begins or goes on where it is a letter or figure set in a way that counts.
SET = {"DOUBLE-STRUCK": "mathbb", "SCRIPT": "mathcal", "FRAKTUR": "mathfrak", "BLACK-LETTER": "mathfrak", "SUPERSCRIPT": "^", "SUBSCRIPT": "_"}  # fmt: skip


def title(text: str) -> str:
    """A title's words as two are compared by them, mathematics as the module says."""
    text = re.sub(r"[^\x00-\x7f]", _printed, re.sub(r"\\?&", " and ", text))
    text = re.sub(r"\\([A-Za-z]+)", _command, text)
    text = re.sub(r"(?<!\\)\$+([^$]*)(?<!\\)\$|\\\((.*?)\\\)", _formula, text)
    text = re.sub(r"(?<![\\^_])(?<![\^_]\{)\*", "^*", text)  # C*-algebras are $C^*$-algebras
    return find.plain(re.sub(r"(?<!\\)[<>=+/|*^_]", lambda m: f" {SIGNS[m[0]]} ", text), commands=False)


def same(a: bib.Entry, b: bib.Entry, *, named: bool = False, followed: bool = False) -> bool:
    """Whether two entries have one title and first author, and neither a DOI nor an arXiv number that differs.

    An entry naming no author, or no title, says nothing against the first author; with `named`, both must name one. An initial agrees with the name it begins, and a given name one of them leaves out says nothing. With `followed`, the two are one entry of a `.bib` before and after an edit, where another DOI or number is a correction.
    """
    ids = bib.ids(b)
    if not followed and any(ids.get(k, v) != v for k, v in bib.ids(a).items()):
        return False
    one = title(a.fields.get("title", ""))
    if not one or one != title(b.fields.get("title", "")):
        return False
    (last, given), (other, theirs) = (_first(x.fields.get("author", "")) for x in (a, b))
    k = min(len(last), len(other))
    if not k:
        return not named
    pairs = zip(*([w for w in g if w not in {*last, *other}] for g in (given, theirs)), strict=False)
    return last[-k:] == other[-k:] and all(x.startswith(y) or y.startswith(x) for x, y in pairs)


def _first(authors: str) -> tuple[list[str], list[str]]:
    """The first author's surname and given names, as words, particles and `Jr.` left out of the given."""
    first = re.split(r"\s+and\s+", authors.strip(), maxsplit=1)[0]
    last, words = pdfs.words_of(pdfs.surname_of(first)), pdfs.words_of(first)
    given = words[len(last) :] if words[: len(last)] == last else words[: len(words) - len(last)]
    return last, [w for w in given if w not in pdfs.PARTICLES and w not in ("jr", "sr")]


def _command(m: re.Match[str]) -> str:
    name = SAME.get(m[1], m[1])
    if name in LETTERS or name in SIGNS:
        return m[0] if name in LETTERS else name
    if name in MARKUP or name.startswith("text"):
        return " "
    name = re.sub("^var(?=epsilon|theta|pi|rho|sigma|phi)", "", name)
    return f" cap{name} " if name in CAPITALS else f" {name} "


def _formula(m: re.Match[str]) -> str:
    """A formula with its primes, factorials and minuses as words, a hyphen that ends it, as in `$p-$adic`, left one."""
    said = re.sub(r"(?<!\\)-(?=\s*[\w\\({])", " minus ", m[1] or m[2] or "")
    return " " + re.sub(r"(?<!\\)['!]", lambda x: " prime " if x[0] == "'" else " factorial ", said) + " "


def _printed(m: re.Match[str]) -> str:
    """A character beyond ASCII as TeX's command or sign for it, where it stands for one."""
    if said := PRINTED.get(m[0]):
        return f" {said} "
    how = next((SET[w] for w in unicodedata.name(m[0], "").split() if w in SET), "")
    plain = unicodedata.normalize("NFKD", m[0])
    if greek := re.match(r"GREEK (SMALL|CAPITAL) LETTER (\w+)", unicodedata.name(plain[:1], "")):
        plain = f" {'cap' if greek[1] == 'CAPITAL' else ''}{greek[2].lower().replace('lamda', 'lambda')} "
    return f" {how} {plain}" if how else plain
