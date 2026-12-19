"""The library's lookups, read from its files whenever asked: a node by what an agent has in hand, a node with its neighbours, a search, and what a draft rests on.

A query names a node by its id; a work by its citekey; a result of a work by the citekey and its number, its printed head (`Man12 Definition 2.30`, `Man12 Def. 2.30`, `Man12 2.30`) or the work's own label for it (`Man12 kresch`), or as a citation writes it (`\\cite[Definition 2.30]{Man12}`); or a result by its label or head alone where one work alone has it.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from loom import texreport
from loom.library import gather, node, store
from loom.library.node import Node

#: TeX's named letters, and the letters of their own a search spells in ASCII.
_NAMED = {"o": "ø", "O": "ø", "l": "ł", "L": "ł", "aa": "å", "AA": "å", "i": "i", "j": "j"}
_LETTERS = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ħ": "h", "ı": "i", "ŧ": "t", "ð": "d", "æ": "ae", "œ": "oe", "þ": "th"})  # fmt: skip
_CITE = re.compile(
    r"\\[A-Za-z]*cite[a-z]*\*?\s*(?:\[(?P<pre>[^\]]*)\]\s*)?(?:\[(?P<note>[^\]]*)\]\s*)?\{(?P<key>[^{},]+)\}"
)


def head(n: Node, lib: store.Library) -> str:
    """How a node is named to a person: `Lemma 2.1 of Man12`, `the proof of …`, `Man12` for a work, `the macros of Man12`."""
    if n.kind == node.REFERENCE:
        return store.entry_key(n.body) or n.id
    whose = lib.nodes.get(node.parent(n.id) or "")
    if n.kind in (node.MACROS, node.PROOF):
        return f"{'the macros' if n.kind == node.MACROS else 'a proof'} of {head(whose, lib)}" if whose else n.id
    work = lib.nodes.get(n.source)
    named = " ".join(x for x in (n.taxon.replace("-", " ").capitalize(), n.number) if x)
    return f"{named} of {head(work, lib)}" if work else named


def named_in(quilt: Path, text: str) -> dict[str, str]:
    """Each library node an id in `text` names, as a lookup takes it: `Man12 Lemma 2.1`, a work by its key, a proof or macros by `head`.

    Reads only those nodes' files and their works', so a record's words cost no load of the library; an id no file holds is left out.
    """
    lib = store.Library({}, {}, [])

    def read(i: str) -> Node | None:
        path = quilt / store.NODES / f"{i}{node.SUFFIX}"
        if i and i not in lib.nodes and node.kind(i) and path.is_file():
            with contextlib.suppress(OSError, node.Unreadable):
                lib.nodes[i] = node.parse(path.read_bytes(), path.name)
        return lib.nodes.get(i)

    out = {}
    found = re.findall(rf"(?<![A-Za-z0-9]){re.escape(store.prefix(quilt))}-[0-9A-Z]{{4}}(?:-[0-9A-Za-z]+)?", text)
    for i in set(found):
        if (n := read(i)) is None:
            continue
        whose = read(node.parent(i) or "")
        work = read(n.source or (whose.source if whose else ""))
        key, named = store.entry_key(work.body) if work else "", head(n, lib)
        out[i] = f"{key} {named.removesuffix(f' of {key}')}" if n.kind == node.STATEMENT and key else named
    return out


def resolve(lib: store.Library, query: str) -> list[Node]:
    """The nodes a query names, as the module says; several where it names more than one, none where it names none.

    Parameters
    ----------
    lib : store.Library
        The library as it stands.
    query : str
        What the agent has in hand.

    Returns
    -------
    list of Node
        In their ids' order.
    """
    query = " ".join(query.replace("~", " ").split())
    if query in lib.nodes:
        return [lib.nodes[query]]
    if m := _CITE.fullmatch(query):
        query = f"{m['key']} {m['note'] if m['note'] is not None else m['pre'] or ''}".strip()
    key, _, rest = query.partition(" ")
    work = lib.reference(key)
    if work is not None and not rest:
        return [work]
    pool = [n for n in lib.nodes.values() if n.kind == node.STATEMENT and (work is None or n.source == work.id)]
    what = rest if work is not None else query
    located = gather.located(what)
    number = what.rstrip(".")
    out = [
        n
        for n in pool
        if (n.label and n.label == what)
        or ((n.taxon, n.number) in located and len(located) == 1)
        or (work is not None and n.number and n.number == number)
    ]
    return sorted(out, key=lambda n: n.id)


def neighbours(lib: store.Library, n: Node) -> dict[str, list[Node]]:
    """What a node uses and mentions, what uses and mentions it, its proofs, and, for a work, its statements."""
    near = {k: [lib.nodes[i] for i in getattr(n, k) if i in lib.nodes] for k in ("uses", "mentions")}
    near["used by"] = sorted((x for x in lib.nodes.values() if n.id in x.uses), key=lambda x: x.id)
    near["mentioned by"] = sorted((x for x in lib.nodes.values() if n.id in x.mentions), key=lambda x: x.id)
    near["proofs"] = sorted((x for x in lib.nodes.values() if node.parent(x.id) == n.id and x.kind == node.PROOF), key=lambda x: x.id)  # fmt: skip
    near["results"] = order(lib, n.id) if n.kind == node.REFERENCE else []
    return near


def order(lib: store.Library, work: str) -> list[Node]:
    """A work's statements in the paper's order: by their numbers read naturally, then by page."""

    def key(n: Node) -> tuple[list[tuple[int, str]], int]:
        parts = [(0, f"{int(p):09d}") if p.isdigit() else (1, p) for p in re.split(r"[.\-]", n.number)]
        return parts if n.number else [(2, "")], int(n.pages.split("-")[0]) if n.pages[:1].isdigit() else 0

    return sorted((n for n in lib.of(work) if n.kind == node.STATEMENT), key=key)


@dataclass(frozen=True)
class Hit:
    """A search's hit: the statement, where the words matched (`name`, `text`, `proof` or `work`), and the words around the first in its text."""

    node: Node
    where: str
    around: str = ""


def search(lib: store.Library, words: str, *, work: str = "", taxon: str = "", proofs: bool = False) -> list[Hit]:
    """The statements, stubs among them, every word of `words` matches, ignoring case and accents, among their name (`lemma 3.2`), title, work and text, and their proofs' texts where `proofs`; the last word may start a longer one.

    Parameters
    ----------
    lib : store.Library
        The library as it stands.
    words : str
        The words.
    work : str, default ''
        A work's citekey or id, to look in it alone.
    taxon : str, default ''
        A taxon, to look at those alone.
    proofs : bool, default False
        Whether a proof's words find its statement.

    Returns
    -------
    list of Hit
        Hits on the name first, then the rest in the paper's order.
    """
    asked = plain(words).split()
    ref = lib.reference(work) or lib.nodes.get(work)
    out: list[Hit] = []
    for n in sorted(lib.nodes.values(), key=lambda x: x.id):
        if n.kind != node.STATEMENT or (work and (ref is None or n.source != ref.id)) or (taxon and n.taxon != taxon):
            continue
        source = lib.nodes.get(n.source)
        fields = {
            "name": plain(f"{n.taxon} {n.number} {n.title}"),
            "text": plain(n.body),
            "work": plain(source.body if source else ""),
            "proof": plain(" ".join(x.body for x in neighbours(lib, n)["proofs"])) if proofs else "",
        }
        every = " ".join(fields.values()).split()
        if asked and all(w in every or (i == len(asked) - 1 and any(x.startswith(w) for x in every)) for i, w in enumerate(asked)):  # fmt: skip
            where = next((k for k, v in fields.items() if asked[0] in v.split() or any(x.startswith(asked[0]) for x in v.split())), "text")  # fmt: skip
            text = " ".join(n.body.split())
            at = max(text.casefold().find(asked[0]), 0)
            out.append(Hit(n, where, text[max(0, at - 60) : at + 100]))
    return sorted(out, key=lambda h: h.where != "name")


def rests(quilt: Path, report: texreport.Report, lib: store.Library) -> list[tuple[str, int, Node]]:
    """What a draft rests on in the library, from its last good compile: each citation of a work it holds, as the work, or the result its locator names, with the file and line it stands at.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    report : texreport.Report
        The draft's last good compile's report.
    lib : store.Library
        The library as it stands.

    Returns
    -------
    list of tuple of (str, int, Node)
        In the draft's order; a citation of a work the library does not hold gives none.
    """
    out = []
    for c in report.references:
        if c.kind != "cite":
            continue
        for key in c.keys:
            work = lib.reference(key)
            if work is None:
                continue
            named = gather.located(c.text) if len(c.keys) == 1 else []
            found = [n for n in lib.of(work.id) if n.kind == node.STATEMENT and (n.taxon, n.number) in named]
            for n in found or [work]:
                out.append((c.file.removeprefix("./"), c.line, n))
    return out


def plain(text: str, *, commands: bool = True) -> str:
    """Text as a search compares it: TeX's accents and named letters as the letters they print, its other control words as words, case and accents gone, a letter of its own as its ASCII spelling, and every other mark a space.

    Parameters
    ----------
    text : str
        LaTeX, or plain text.
    commands : bool, default True
        Keep each other control word as a word; False drops it, as titles are compared (`\\emph`, `\\textbf`).

    Returns
    -------
    str
        Its words, one space apart.
    """
    letters = "o|O|l|L|ss|ae|AE|oe|OE|aa|AA|i|j"
    named = rf"\{{\\({letters})\}}|\\({letters})(?![A-Za-z])"
    text = re.sub(named, lambda m: _NAMED.get(m[1] or m[2], m[1] or m[2]).lower(), text)
    text = re.sub(r"\{?\\(?:[`'^\"~=.]\s*|[uvHcdbrtk](?:\s+|(?=\{)))\{?([A-Za-z])\}?\}?", r"\1", text)
    # a command before a group is unwrapped, so \emph{x} is two words
    text = re.sub(r"\\([A-Za-z]+)", r" \1 " if commands else " ", text)
    text = re.sub(r"\{([A-Za-z]+)\}", r"\1", text)
    text = unicodedata.normalize("NFKD", text.casefold()).translate(_LETTERS)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w.]+|(?<!\d)\.|\.(?!\d)", " ", text).split())
