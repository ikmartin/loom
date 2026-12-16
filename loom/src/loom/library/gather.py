"""What the documents' compiles make in the library, by loom's own hand: a reference for each entry of the bibliographies they read, and a stub for each result they cite by kind and number (`docs/specs/nodes.md` §6, §7).

The bibliographies are those TeX's run named, BibTeX's `\\bibdata` in the `.aux` and biblatex's data sources in the `.bcf`, read from each document's folder in the quilt. A reference is made for an entry key no reference holds, compared ignoring case, and one loom made is written again when its entry changes, until someone else writes it. A work the person added by hand (`add`) that an entry states the arXiv number or DOI of is that entry's: it takes the entry's text and key, whoever corrected it, and keeps its id, documents and results, with its own arXiv number, DOI and note where the entry states none (`KEPT`), which stay as the entry changes, while it is still that paper; once the key is another paper's, the work comes back as the person gave it. One whose key alone is an entry's, its title, author or identifiers another work's, is re-keyed, and the entry has a reference of its own with the key and the stubs citations of it made; the log's `rekeyed` says so. A stub is made where TeX's report has a citation of one work with a locator naming a result by its kind and number (`\\cite[Lemma~2.1]{key}`), the work is a reference of the library, and no statement of that work has that kind and number; a page, a section or a part of a work makes none, and loom corrects no kind.
"""

from __future__ import annotations

import re
from collections import Counter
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
    mine, theirs = store.written(quilt), store.added(quilt)
    first = {i: _entry(body) for i, body in store.kept(quilt).items()}
    keyed, by_hand = dict[str, Node](), dict[tuple[str, str], list[Node]]()
    for w in lib.works():
        keyed.setdefault(store.entry_key(w.body).casefold(), w)
        for named in bib.ids(_entry(w.body)).items() if w.id in theirs else ():
            by_hand.setdefault(named, []).append(w)
    stated = Counter(i for e in entries.values() for i in bib.ids(e).items()) if first or theirs else Counter()
    taken = set(keyed) | set(entries)
    stems = iter(store.mint(quilt, lib, len(entries))) if entries else iter(())
    made, stubs, kept = dict[str, Node](), list[Node](), dict[str, str]()
    moved, rekeyed = dict[str, Node](), dict[str, list[str]]()
    for e in entries.values():
        ref = keyed.get(e.key.casefold())
        if ref is not None and ref.id in made:  # another entry's, which states what it is
            ref = None
        own = ref is not None and mine.get(ref.id) == (lib.hashes[ref.id], "gathered")
        other = None  # the work that has the key and is another than the entry's
        if ref is not None and ref.id in theirs:
            other = None if _states(_entry(ref.body), e) or _alike(_entry(ref.body), e) else ref
        elif ref is not None and own and ref.id in first:
            other = None if any(_still(x, e) for x in (first[ref.id], _entry(ref.body))) else ref
        ref = None if other else ref
        hand = [ref] if ref else [w for i in bib.ids(e).items() for w in by_hand.get(i, ())] if by_hand else []
        at = next((w for w in hand if w.id in theirs and _states(_entry(w.body), e)), None)
        if at is not None:
            kept[at.id] = at.body
            made[at.id] = replace(at, body=_with(e, _entry(at.body), stated))
            theirs.discard(at.id)
            moved.pop(at.id, None)
        elif ref is None:
            new = next(stems) + "-ref"
            made[new] = Node(new, "reference", e.text)
        elif own and ref.body != (text := _with(e, first.get(ref.id), stated)):
            made[ref.id] = replace(ref, body=text)
        if other is not None:  # one taken over comes back as the person gave it
            body = first[other.id].text if other.id in first else other.body
            key = bib.free(store.entry_key(body), taken)
            taken.add(key.casefold())
            moved[other.id] = replace(other, body=bib.rekey(body, key))
            rekeyed[other.id] = [store.entry_key(other.body), key]
            to = at.id if at is not None else new
            stubs += [replace(n, source=to) for n in lib.of(other.id) if n.stub and mine.get(n.id, ("", ""))[1] == "stub"]  # fmt: skip
    good = [n for n in made.values() if not node.problems(n, {**lib.nodes, n.id: n})]
    ids = {n.id for n in good}
    stubs = [n for n in stubs if n.source in ids]
    writes: list[tuple[str, list[Node], dict[str, Any]]] = [
        ("added", list(moved.values()), {"rekeyed": {i: k for i, k in rekeyed.items() if i in moved}}),
        ("gathered", good, {"kept": kept} if (kept := {i: b for i, b in kept.items() if i in ids}) else {}),
        ("stub", stubs, {}),
    ]
    return [w for w in writes if w[1]]


def _entry(body: str) -> bib.Entry:
    return (bib.read(body) or [bib.Entry("misc", "")])[0]


def _with(e: bib.Entry, first: bib.Entry | None, stated: Counter[tuple[str, str]]) -> str:
    """`e`'s text with what the person's own entry of the work it took over, `first`, says and `e` does not (`KEPT`), but no identifier another of the entries states (`stated` counts each), which is that entry's."""
    if first is None:
        return e.text
    fields, ids = {k: v for k in KEPT if (v := first.fields.get(k, "").strip())}, bib.ids(e)
    if number := bib.arxiv(first):  # wherever it stands, as in Google Scholar's `journal`
        fields |= {"eprint": number, "archiveprefix": "arXiv"}
    for group in (NUMBER, ("doi",), ("note",)):
        said = bib.ids(bib.Entry("misc", "", {k: fields[k] for k in group if k in fields}))
        if any(stated[i] > (i in ids.items()) for i in said.items()) or (group == NUMBER and "arxiv" in ids):
            fields = {k: v for k, v in fields.items() if k not in group}
    return bib.having(e.text, {k: v for k, v in fields.items() if not e.fields.get(k, "").strip()})


def _states(held: bib.Entry, e: bib.Entry) -> bool:
    """Whether the two state one arXiv number or DOI; two versions of one paper, each named, are two works."""
    return len(_versions(held, e)) < 2 and bool(bib.ids(held).items() & bib.ids(e).items())


def _alike(held: bib.Entry, e: bib.Entry) -> bool:
    """Whether the two have one title and first author, and no identifier that differs."""
    stated = bib.ids(e)
    differ = any(stated.get(k, v) != v for k, v in bib.ids(held).items())
    return not differ and len(_versions(held, e)) < 2 and _titled(held, e)


def _still(was: bib.Entry, e: bib.Entry) -> bool:
    """Whether `e` is still the paper `was` is: it states an identifier of it, in any version, or has its title and first author and no other arXiv number."""
    a, b = bib.ids(was), bib.ids(e)
    return bool(a.items() & b.items()) or (_titled(was, e) and a.get("arxiv", "") in ("", b.get("arxiv", a.get("arxiv"))))  # fmt: skip


def _titled(a: bib.Entry, b: bib.Entry) -> bool:
    """Whether the two have one title, as `pdfs.words_of` compares it, and one first author, where both name one."""
    from loom.library import pdfs

    title, other = (pdfs.words_of(x.fields.get("title", "")) for x in (a, b))
    one, two = (pdfs.words_of(pdfs.surname_of(x.fields.get("author", ""))) for x in (a, b))
    k = min(len(one), len(two))
    return bool(title) and title == other and (not k or one[-k:] == two[-k:])


def _versions(*entries: bib.Entry) -> set[str]:
    return {v[0] for x in entries if (v := re.findall(r"v\d+$", bib.arxiv(x)))}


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
