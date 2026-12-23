"""Works the person adds to the library by hand: what they paste or choose read into rows, each the entry loom would keep, for them to check; then the rows they choose written at once, `how` `added`, and a work so added taken out again.

Nothing here is written before `add`. A row is read from a pasted text or a `.bib` (`read`), from a PDF (`read_pdf`), or from what a service answers for an identifier (`look_up`). Each says whether the library holds the work already, by its arXiv number or DOI, its whole title and first author (`alike.same`), or, for an entry whose key someone chose, its key; a work only a digested work's bibliography named, which the Library does not list, is the person's once they add it, and no reason to hold a row back. Rows not yet added are told from one another by the same rules (`compare`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from loom import door, records
from loom.library import alike, bib, lookup, node, pdfs, store, tasks
from loom.library.node import Node

#: The longest entry and the longest text read at once, in characters.
ENTRY, TEXT = 512 * 1024, 4 * 1024 * 1024
#: The key of an entry nothing names yet: one is made for it from its author, title and year whenever it is read.
UNNAMED = "untitled"
#: The rows whose key loom made, which it makes again so that no work holds it; any other's is the person's.
MADE = ("arxiv", "doi", "pdf", "hand", "agent")
#: The words a key's title part passes over, as Better BibTeX's does: articles, prepositions and conjunctions of the languages a mathematical library holds.
FUNCTION_WORDS = frozenset(
    "a about above across after against along amid among an and around as at before behind below beneath beside between beyond but by d das de dei del della der des die down du during ein eine einem einen einer eines el et except for from gli i il in inside into is l la las le les like lo los near nor of off on onto or over past per plus round since so some sur than the through to toward towards un una under une unlike until up upon versus via von while with within without yet zu zum zur".split()
)


class Shelf:
    """The works a library holds, `without` one where it is named, or with no `quilt` none yet, for telling whether an entry is one of them; `take` adds one a row is about to make, so the same work twice in one act is one."""

    def __init__(self, quilt: Path | None = None, *, without: str = "") -> None:
        self.lib, made = (store.load(quilt), store.written(quilt)) if quilt else (store.Library({}, {}, []), {})
        self.copies = {w.id for w in self.lib.works() if made.get(w.id, ("", ""))[1] == "extracted" and not w.pdf}
        self.taken: set[str] = set()  #: keys given to rows not yet added
        self.ids: dict[tuple[str, str], Node] = {}
        self.titles: dict[str, list[tuple[Node, bib.Entry]]] = {}
        self.keys: dict[str, Node] = {}
        self.pdfs: dict[str, Node] = {}
        for w in self.lib.works():
            if w.id != without:
                self.take(w)

    def take(self, w: Node) -> None:
        e = (bib.read(w.body) or [bib.Entry("misc", "")])[0]
        for named in bib.ids(e).items():
            self.ids.setdefault(named, w)
        self.titles.setdefault(alike.title(e.fields.get("title", "")), []).append((w, e))
        self.keys[store.entry_key(w.body).casefold()] = w
        if w.pdf:
            self.pdfs.setdefault(w.pdf, w)

    def same(self, e: bib.Entry, *, key: bool, pdf: str = "") -> tuple[Node, str] | None:
        """The work `e` is, and how that shows (`pdf`, the hash of the PDF it came with, `arxiv`, `doi`, `title`, `key`); None for one the library lacks. Its key is read only where `key`."""
        if pdf in self.pdfs:
            return self.pdfs[pdf], "pdf"
        for named in bib.ids(e).items():
            if named in self.ids:
                return self.ids[named], named[0]
        for w, its in self.titles.get(alike.title(e.fields.get("title", "")), []):
            if alike.same(its, e, named=True):
                return w, "title"
        w_ = self.keys.get(e.key.casefold()) if key else None
        return (w_, "key") if w_ and w_.id not in self.copies else None


def read(
    quilt: Path, text: str, *, file: bool = False, origin: str = "bibtex", shelf: Shelf | None = None
) -> list[dict[str, Any]]:
    """The rows a text makes: one for each BibTeX entry in it, and, unless it is a `.bib` file's, whose other text is a comment, one for each arXiv number, DOI or link to either, its details still to look up.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    text : str
        What was pasted, or the file's text.
    file : bool, default False
        Whether it is a `.bib` file's.
    origin : str, default 'bibtex'
        Where its entries came from, as their rows say (`from`); `you` for one the person corrected, `agent` for one an agent gave, whose key loom makes again.
    shelf : Shelf, optional
        The library's works, read once for many texts; default read afresh.

    Returns
    -------
    list of dict
        Each as `_row` makes one; or a `problem` with the whole `text` it is about: `entry` that does not read, `unknown`, a line naming nothing loom recognises or what looks like an identifier and is none, or `empty`, a file with no entry.
    """
    if len(text) > TEXT:
        raise records.Refused("too-large", f"a text is read up to {TEXT >> 20} MB")
    held, rows = shelf or Shelf(quilt), list[dict[str, Any]]()
    for raw, e in bib.pieces(clean(text)):
        if e is not None and len(raw) <= ENTRY:
            rows.append(_row(held, e, origin))
        elif raw.startswith("@"):
            rows.append({"problem": "entry", "text": raw})
        elif not file:
            found, other = lookup.identifiers(raw)
            rows += [{**_row(held, _blank({"eprint": v, "archiveprefix": "arXiv"} if k == "arxiv" else {"doi": v}), "hand"), "lookup": [k, v]} for k, v in found]  # fmt: skip
            rows += [{"problem": "unknown", "text": x} for x in other]
    return rows or [{"problem": "empty", "text": ""}]


def read_pdf(quilt: Path, data: bytes) -> dict[str, Any]:
    """The row a PDF makes: its title and authors as it gives them (`pdfs.printed`), and the arXiv number or DOI it states of itself to look up, where it states one; held by `pdf` where the library keeps these very bytes, whose hash it says (`pdf`)."""
    told, held = pdfs.said(data), Shelf(quilt)
    stated = [tuple(i.split(":", 1)) for i in told["ids"]]
    own = {k: v[0] for k in ("arxiv", "doi") if len(v := [x for kind, x in stated if kind == k]) == 1}
    named = lookup.recognise(own["arxiv"] + told["version"] if "arxiv" in own else own.get("doi", ""))
    title, authors = (lookup.plain(x) for x in pdfs.printed(told))
    ids = {} if named is None else {"doi": named[1]} if named[0] == "doi" else {"eprint": named[1], "archiveprefix": "arXiv"}  # fmt: skip
    made = node.digest(data)
    row = {**_row(held, _blank({"author": authors, "title": title, **ids}), "pdf", made), "pdf": made}
    return row if made in held.pdfs or not named else {**row, "lookup": list(named)}


def compare(quilt: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """How each of the rows not yet added stands beside the library and the rows before it, by the rules of `Shelf.same` for both.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    items : list of dict
        The rows in their order, each its `entry`, where it came `from`, and the hash of its `pdf`, where it has one.

    Returns
    -------
    list of dict
        For each, `held` and `free` as `_row` says them now, and `like`, the place in `items` of an earlier row of the same work (`row`) and how that shows (`by`), or None.
    """
    held, before, out = Shelf(quilt), Shelf(), list[dict[str, Any]]()
    for i, item in enumerate(items):
        text, origin, pdf = (str(item.get(k) or "") for k in ("entry", "from", "pdf"))
        like = None
        row: dict[str, Any] = {"held": None, "free": ""}
        for e in bib.read(text)[:1]:
            row = _row(held, e, origin, pdf)
            like = before.same(e, key=_own(e, origin), pdf=pdf)
            before.take(Node(str(i), "reference", text, pdf=pdf))
        out.append({"held": row["held"], "free": row["free"], "like": {"row": int(like[0].id), "by": like[1]} if like else None})  # fmt: skip
    return out


def look_up(quilt: Path, kind: str, values: list[str]) -> list[dict[str, Any]]:
    """What the service says of each identifier of one kind (`lookup.look_up`): how it answered (`state`) and, where it `found` one, its row."""
    known = [lookup.recognise(v) for v in values]
    if kind not in lookup.SWITCH or len(values) > 1000 or any(k is None or k[0] != kind for k in known):
        raise records.Refused("bad-identifier", "loom looks up arXiv numbers and DOIs alone")
    held, out = Shelf(quilt), []
    for state, typ, fields in lookup.look_up(kind, [k[1] for k in known if k]):
        row = {}
        if state == "found":
            row = _row(held, bib.read(bib.write(typ, UNNAMED, fields))[0], kind)
            held.taken.add(row["key"].casefold())
        out.append({"state": state, **row})
    return out


def add(quilt: Path, items: list[dict[str, Any]], *, by: str) -> list[dict[str, Any]]:
    """Add the works the person chose, each as a reference of its own, in one write.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    items : list of dict
        Each an `entry`, BibTeX's text of one; where it came `from`; and whether it is `another` work than the one the library holds that it looks like.
    by : str
        Who adds them.

    Returns
    -------
    list of dict
        For each, in order: the `id` and `key` of the work made; or `error`, `entry` where it is not one entry loom reads, `no-title` where it names no work, or `held`, with the row as it stands now, where the library holds it.
    """
    with door.lock(quilt):
        held, made, out = Shelf(quilt), list[Node](), list[dict[str, Any]]()
        for item in items:
            text = clean(str(item["entry"]))
            got = [e for _, e in bib.pieces(text)]
            if len(got) != 1 or got[0] is None or len(text) > ENTRY:
                out.append({"error": "entry"})
                continue
            row = _row(held, got[0], str(item.get("from", "bibtex")))
            if row["untitled"]:
                out.append({"error": "no-title"})
                continue
            if row["held"] and not item.get("another"):
                out.append({"error": "held", "row": row})
                continue
            key = row["free"] if row["held"] else row["key"]
            body = bib.rekey(row["entry"], key)
            if item.get("from") != "bibtex":  # the fields of loom's own blank entry left so
                body = re.sub(r"(?m)^ *\w+ = \{\},\n", "", body)
            copy = held.lib.nodes.get(row.get("copy", ""))
            new = Node(copy.id if copy else store.mint(quilt, held.lib, taken=" ".join(n.id for n in made))[0] + "-ref", "reference", body, tex=copy.tex if copy else "")  # fmt: skip
            if node.problems(new, {}) or len(bib.read(body)) != 1:
                out.append({"error": "entry"})
                continue
            made.append(new)
            held.copies.discard(new.id)
            held.take(new)
            out.append({"id": new.id, "key": key})
        if made:
            store.write(quilt, made, how="added", by=by)
    return out


def removal_reasons(quilt: Path, lib: store.Library, cited: Iterable[str]) -> dict[str, str]:
    """Each work and the first reason the viewer should give for keeping it, empty where it may go."""
    added = store.added(quilt)
    sources = {n.source for n in lib.nodes.values()}
    named = {x for n in lib.nodes.values() for x in (node.parent(n.id), *n.uses, *n.mentions) if x}
    asked = {t.record for t, state in tasks.standing(quilt) if state == "open"}
    reasons = {"cited": set(cited), "source": sources, "linked": named, "task": asked}
    return {
        w.id: next((why for why, ids in reasons.items() if w.id in ids), "" if w.id in added else "origin")
        for w in lib.works()
    }


def removable(quilt: Path, lib: store.Library, cited: Iterable[str]) -> set[str]:
    """Only works added by hand that nothing rests on may go."""
    return {i for i, reason in removal_reasons(quilt, lib, cited).items() if not reason}


def remove(quilt: Path, work: str, cited: Iterable[str], *, by: str) -> None:
    """Take a work added by hand out of the library; refused (`not-removable`) where `removable` does not hold it."""
    with door.lock(quilt):
        if work not in removable(quilt, store.load(quilt), cited):
            raise records.Refused("not-removable", "only a work added by hand, with no results and cited nowhere, is removed")  # fmt: skip
        store.remove(quilt, work, by=by)


def clean(text: str) -> str:
    """Pasted text as a node's body may hold it: line feeds alone, no control character, and an entry that lacks a key given `UNNAMED`."""
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff﻿]", "", text)
    return re.sub(r"(?m)^(\s*@\s*(?!comment|string|preamble)\w+\s*\{)\s*(?=,)", rf"\1{UNNAMED}", text)


def key_for(e: bib.Entry) -> str:
    """The key Better BibTeX's default makes: the first author's surname in lower case, the title's first three words that are not function words, capitalised, and the year; `UNNAMED` where neither author nor title gives a letter."""
    ascii_: list[list[str]] = [[w for x in pdfs.words_of(v) if (w := re.sub(r"[^a-z0-9]", "", x))] for v in (pdfs.surname_of(e.fields.get("author", "")), e.fields.get("title", ""))]  # fmt: skip
    short = "".join(w.capitalize() for w in [w for w in ascii_[1] if w not in FUNCTION_WORDS][:3])
    made = "".join(ascii_[0]) + short
    return made + "".join(re.findall(r"^\d{4}", bib.year(e))) if re.search("[a-z]", made, re.I) else UNNAMED


def _blank(fields: dict[str, str]) -> bib.Entry:
    """An entry for the person to fill in: the fields known, with an author, a title and a year whether or not they are."""
    return bib.read(bib.write("misc", UNNAMED, {"author": "", "title": "", "year": "", **fields}))[0]


def _held(w: Node, how: str) -> dict[str, Any]:
    e = (bib.read(w.body) or [bib.Entry("misc", "")])[0]
    return {"id": w.id, "key": e.key, "by": how, "pdf": bool(w.pdf), "title": e.fields.get("title", "")}


def _own(e: bib.Entry, origin: str) -> bool:
    """Whether someone chose the key of an entry that came from `origin`, rather than loom."""
    return origin not in MADE and not re.fullmatch(UNNAMED + r"[a-z]?\d*", e.key)


def _row(held: Shelf, e: bib.Entry, origin: str, pdf: str = "") -> dict[str, Any]:
    """What a row shows of an entry: its text (`entry`), where it came `from`, its key, title, authors and year, whether it names no work yet (`untitled`), the work the library holds that it is (`held`: its `id`, `key` and `title`, `by` what, and whether it has a `pdf`), the key `free` for it as another work, and the unlisted `copy` it would take the place of."""
    own = _own(e, origin)
    found = held.same(e, key=own, pdf=pdf)
    copy = found[0].id if found and found[0].id in held.copies else ""
    taken = {k for k, w in held.keys.items() if w.id != copy} | held.taken
    key: str = bib.free(e.key if own else key_for(e), taken)
    shown = e.key if own and found and not copy else key
    title = next((e.fields[k] for k in ("title", "booktitle", "note") if e.fields.get(k, "").strip()), "")
    return {"entry": bib.rekey(e.text, shown), "from": origin, "key": shown, "title": title, "authors": e.fields.get("author") or e.fields.get("editor", ""), "year": bib.year(e), "untitled": not title, "held": _held(*found) if found and not copy else None, "free": key, **({"copy": copy} if copy else {})}  # fmt: skip
