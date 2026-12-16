"""What the documents' compiles make in the library, by loom's own hand: a reference for each entry of the bibliographies they read, and a stub for each result they cite by kind and number (`docs/specs/nodes.md` §6, §7).

The bibliographies are those TeX's run named, BibTeX's `\\bibdata` in the `.aux` and biblatex's data sources in the `.bcf`, read from each document's folder in the quilt. A reference is made for an entry key no reference holds, compared ignoring case, and one loom made is written again when its entry changes, until someone else writes it. A work the person added by hand (`add`) that an entry states the arXiv number or DOI of is that entry's: it takes the entry's text and key, whoever corrected it, and keeps its id, documents and results. A stub is made where TeX's report has a citation of one work with a locator naming a result by its kind and number (`\\cite[Lemma~2.1]{key}`), the work is a reference of the library, and no statement of that work has that kind and number; a page, a section or a part of a work makes none, and loom corrects no kind.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from loom import door, texreport
from loom.library import bib, node, store
from loom.library.node import Node

#: Who writes what loom gathers, in the log.
LOOM = "loom"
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
        made = _references(quilt, store.load(quilt), entries)
        lib = store.write(quilt, made, how="gathered", by=LOOM) if made else store.load(quilt)
        stubs = _stubs(quilt, lib, cited)
        if stubs:
            store.write(quilt, stubs, how="stub", by=LOOM)
    return [n.id for n in made + stubs]


def _references(quilt: Path, lib: store.Library, entries: dict[str, bib.Entry]) -> list[Node]:
    """A reference for each entry no reference holds, and loom's own written again where its entry changed; an entry the checks refuse is left out."""
    mine, made, theirs = store.written(quilt), list[Node](), store.added(quilt)
    by_hand = [w for w in lib.works() if w.id in theirs]
    stems = iter(store.mint(quilt, lib, len(entries))) if entries else iter(())
    for e in entries.values():
        ref = lib.reference(e.key)
        at = next((w for w in ([ref] if ref else by_hand) if w.id in theirs and _states(w, e)), None)
        if at is not None:
            made.append(Node(at.id, "reference", e.text, pdf=at.pdf, tex=at.tex))
            theirs.discard(at.id)
        elif ref is None:
            made.append(Node(next(stems) + "-ref", "reference", e.text))
        elif ref.body != e.text and mine.get(ref.id) == (lib.hashes[ref.id], "gathered"):
            made.append(Node(ref.id, "reference", e.text, pdf=ref.pdf, tex=ref.tex))
    return [n for n in made if not node.problems(n, {**lib.nodes, n.id: n})]


def _states(work: Node, e: bib.Entry) -> bool:
    """Whether `work`'s entry states the arXiv number or the DOI `e` does; two versions of one paper, each named, are two works."""
    held = (bib.read(work.body) or [bib.Entry("misc", "")])[0]
    versions = {v[0] for x in (held, e) if (v := re.findall(r"v\d+$", bib.arxiv(x)))}
    return len(versions) < 2 and bool(bib.ids(held).items() & bib.ids(e).items())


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
