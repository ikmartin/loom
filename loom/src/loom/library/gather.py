"""What the documents' compiles make in the library, by loom's own hand: a reference for each entry of the bibliographies they read, and a stub for each result they cite by kind and number (`docs/specs/nodes.md` §6, §7).

The bibliographies are those TeX's run named, BibTeX's `\\bibdata` in the `.aux` and biblatex's data sources in the `.bcf`, read from each document's folder in the quilt. A reference is made for an entry key no reference holds, compared ignoring case, and one loom made is written again when its entry changes, until someone else writes it. A work the person added by hand (`add`) that an entry states the arXiv number or DOI of is that entry's: it takes the entry's text and key, whoever corrected it, and keeps its id, documents and results, with its own arXiv number, DOI and note where the entry states none (`KEPT`), which stay as the entry changes. One whose key alone is an entry's, its title, author or identifiers another work's, is re-keyed, and the entry has a reference of its own with the key and the stubs citations of it made; the log's `rekeyed` says so. A stub is made where TeX's report has a citation of one work with a locator naming a result by its kind and number (`\\cite[Lemma~2.1]{key}`), the work is a reference of the library, and no statement of that work has that kind and number; a page, a section or a part of a work makes none, and loom corrects no kind.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from loom import door, texreport
from loom.library import bib, node, store
from loom.library.node import Node

#: Who writes what loom gathers, in the log.
LOOM = "loom"
#: The fields of a hand-added work's own entry that outlive its taking over, the first three its arXiv number's.
NUMBER = ("eprint", "archiveprefix", "primaryclass")
KEPT = (*NUMBER, "doi", "note")
#: The kinds a locator names, by the words and abbreviations papers write them with, each with its taxon.
KINDS = {
    "theorem": ("theorem", "thm", "th"),
    "proposition": ("proposition", "prop"),
    "lemma": ("lemma", "lem"),
    "corollary": ("corollary", "cor", "coro"),
    "definition": ("definition", "def", "defn"),
    "example": ("example", "ex", "exa", "exam"),
    "remark": ("remark", "rem", "rmk"),
    "conjecture": ("conjecture", "conj"),
    "construction": ("construction", "constr"),
    "convention": ("convention", "conv"),
}
_TAXON = {word: taxon for taxon, words in KINDS.items() for word in words}
_LOCATED = re.compile(r"(?<![A-Za-z])(?P<kind>[A-Za-z]+)\.?\s*(?P<number>(?:[A-Z]|\d+)(?:\.\d+)*[a-z]?)(?![\w.]*\w)")


def located(note: str) -> list[tuple[str, str]]:
    """The results a citation's locator names, each as its taxon and number: `Lemma~2.1` gives lemma 2.1, `Thm. A.20, Rmk A.19` two; a page, a section or a tag gives none.

    Parameters
    ----------
    note : str
        The locator as written.

    Returns
    -------
    list of tuple of str
        In the order the locator names them.
    """
    plain = re.sub(r"\\protect\s*|\\href\s*\{[^{}]*\}|\\[,;: ]", " ", note).replace("~", " ")
    return [(_TAXON[m["kind"].lower()], m["number"]) for m in _LOCATED.finditer(plain) if m["kind"].lower() in _TAXON]


def bibliographies(quilt: Path, document: str, out: Path) -> list[Path]:
    """The `.bib` files of the quilt the document's last good compile read, as BibTeX's `\\bibdata` or biblatex's data sources name them, in order."""
    stem, folder = Path(document).stem, (quilt / document).parent
    aux, bcf = (out / f"{stem}{s}" for s in (".aux", ".bcf"))
    names = [n for m in re.finditer(r"\\bibdata\{([^{}]*)\}", _text(aux)) for n in m[1].split(",")]
    names += re.findall(r"<bcf:datasource[^>]*datatype=\"bibtex\"[^>]*>([^<]+)</bcf:datasource>", _text(bcf))
    found: list[Path] = []
    for name in (n.strip() for n in names):
        path = (folder / (name if name.endswith(".bib") else name + ".bib")).resolve()
        if path.is_file() and path.is_relative_to(quilt.resolve()) and path not in found:
            found.append(path)
    return found


def gather(quilt: Path, documents: Mapping[str, Path]) -> list[str]:
    """Make the references and stubs the documents' last good compiles call for, as the module says.

    Two documents' bibliographies may hold one key with different entries, as two drafts' do: the entry of the document whose bibliography was saved last is the reference's, whichever compiled last.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    documents : mapping of str to Path
        Each document, quilt-relative, with its last good compile's folder (`tex.Build.out`).

    Returns
    -------
    list of str
        The ids written, references first; none where nothing was due, and then nothing is written.
    """
    bibs = [bibliographies(quilt, document, out) for document, out in documents.items()]
    bibs.sort(key=lambda found: max((p.stat().st_mtime_ns for p in found), default=0), reverse=True)
    entries: dict[str, bib.Entry] = {}
    for path in (p for found in bibs for p in found):
        for e in bib.read(path.read_text(encoding="utf-8", errors="replace")):
            entries.setdefault(e.key.casefold(), e)
    reports = [out / f"{Path(document).stem}.loom" for document, out in documents.items()]
    cited = [c for r in reports if r.is_file() for c in texreport.read(r).references]
    lib = store.load(quilt)
    if not _references(quilt, lib, entries) and not _stubs(quilt, lib, cited):
        return []  # nothing due: no lock taken, nothing written
    with door.lock(quilt):  # decided again under the lock
        lib, made = store.load(quilt), list[Node]()
        for how, nodes, more in _references(quilt, lib, entries):
            lib = store.write(quilt, nodes, how=how, by=LOOM, **more)
            made += nodes
        stubs = _stubs(quilt, lib, cited)
        if stubs:
            store.write(quilt, stubs, how="stub", by=LOOM)
    return [n.id for n in made + stubs]


def _references(quilt: Path, lib: store.Library, entries: dict[str, bib.Entry]) -> list[tuple[str, list[Node], dict[str, Any]]]:  # fmt: skip
    """The writes the entries call for, each `how`, its nodes and what else the log says: a hand-added work re-keyed whose key an entry of another work has; a reference for each entry no reference holds, and loom's own written again where its entry changed, an entry the checks refuse left out; and the stubs the citations of a key made under the work that had it, now under the entry's."""
    mine, theirs, kept = store.written(quilt), store.added(quilt), store.kept(quilt)
    by_hand = [w for w in lib.works() if w.id in theirs]
    taken = {store.entry_key(w.body).casefold() for w in lib.works()} | set(entries)
    stems = iter(store.mint(quilt, lib, len(entries))) if entries else iter(())
    made, stubs = dict[str, Node](), list[Node]()
    moved, rekeyed = dict[str, Node](), dict[str, list[str]]()
    for e in entries.values():
        ref = lib.reference(e.key)
        if ref is not None and ref.id in made:  # another entry's, which states what it is
            ref = None
        other = ref if ref is not None and ref.id in theirs and not (_states(ref, e) or _alike(ref, e)) else None
        ref = None if other else ref
        at = next((w for w in ([ref] if ref else by_hand) if w.id in theirs and _states(w, e)), None)
        if at is not None:
            kept[at.id] = {k: v for k, v in _entry(at).fields.items() if k in KEPT and v}
            made[at.id] = Node(at.id, "reference", _with(e, kept[at.id], entries), pdf=at.pdf, tex=at.tex)
            theirs.discard(at.id)
            moved.pop(at.id, None)
        elif ref is None:
            new = next(stems) + "-ref"
            made[new] = Node(new, "reference", e.text)
            if other is not None:
                key = bib.free(store.entry_key(other.body), taken)
                taken.add(key.casefold())
                moved[other.id] = replace(other, body=bib.rekey(other.body, key))
                rekeyed[other.id] = [store.entry_key(other.body), key]
                stubs += [replace(n, source=new) for n in lib.of(other.id) if n.stub and mine.get(n.id, ("", ""))[1] == "stub"]  # fmt: skip
        elif mine.get(ref.id) == (lib.hashes[ref.id], "gathered"):
            if ref.body != (text := _with(e, kept.get(ref.id, {}), entries)):
                made[ref.id] = replace(ref, body=text)
    good = [n for n in made.values() if not node.problems(n, {**lib.nodes, n.id: n})]
    held = {n.id: kept[n.id] for n in good if kept.get(n.id)}
    stubs = [n for n in stubs if n.source in {g.id for g in good}]
    writes: list[tuple[str, list[Node], dict[str, Any]]] = [
        ("added", list(moved.values()), {"rekeyed": {i: k for i, k in rekeyed.items() if i in moved}}),
        ("gathered", good, {"kept": held} if held else {}),
        ("stub", stubs, {}),
    ]
    return [w for w in writes if w[1]]


def _entry(work: Node) -> bib.Entry:
    return (bib.read(work.body) or [bib.Entry("misc", "")])[0]


def _with(e: bib.Entry, kept: dict[str, str], entries: dict[str, bib.Entry]) -> str:
    """`e`'s text with what was `kept` of a work's own entry that `e` does not state, but no identifier another entry states, which is that entry's."""
    others = {i for o in entries.values() if o is not e for i in bib.ids(o).items()}
    numbered = {k: v for k, v in kept.items() if k in NUMBER}
    if bib.arxiv(e) or others & bib.ids(bib.Entry("misc", "", numbered)).items():
        numbered = {}
    rest = {k: v for k, v in kept.items() if k not in NUMBER and not e.fields.get(k)}
    if others & bib.ids(bib.Entry("misc", "", {k: v for k, v in rest.items() if k == "doi"})).items():
        rest.pop("doi")
    return bib.having(e.text, {**numbered, **rest})


def _alike(work: Node, e: bib.Entry) -> bool:
    """Whether `work`'s entry and `e` have one title and first author, and no identifier that differs."""
    from loom.library import pdfs

    held, stated = _entry(work), bib.ids(e)
    if any(stated.get(k, v) != v for k, v in bib.ids(held).items()) or len(_versions(held, e)) > 1:
        return False
    reading = {f: " ".join(pdfs.words_of(e.fields.get(f, ""))) for f in ("title", "author")}
    return bool(pdfs.match({**(pdfs.wants(work) or {"title": [], "surname": [], "said": ""}), "ids": {}}, reading))


def _versions(*entries: bib.Entry) -> set[str]:
    return {v[0] for x in entries if (v := re.findall(r"v\d+$", bib.arxiv(x)))}


def _states(work: Node, e: bib.Entry) -> bool:
    """Whether `work`'s entry states the arXiv number or the DOI `e` does; two versions of one paper, each named, are two works."""
    held = _entry(work)
    return len(_versions(held, e)) < 2 and bool(bib.ids(held).items() & bib.ids(e).items())


def _stubs(quilt: Path, lib: store.Library, cited: list[texreport.Reference]) -> list[Node]:
    """A stub for each result the citations name by kind and number that its work holds no statement of."""
    due: dict[tuple[str, str, str], None] = {}
    for c in cited:
        work = lib.reference(c.keys[0]) if c.kind == "cite" and len(c.keys) == 1 and c.text else None
        for taxon, number in located(c.text) if work is not None else []:
            assert work is not None
            held = any(n.taxon == taxon and n.number == number for n in lib.of(work.id) if n.kind == node.STATEMENT)
            if not held:
                due[(work.id, taxon, number)] = None
    stems = store.mint(quilt, lib, len(due)) if due else []
    return [Node(s, taxon, number=number, source=work) for s, (work, taxon, number) in zip(stems, due, strict=True)]


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
