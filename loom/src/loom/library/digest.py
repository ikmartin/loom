"""Digest a work from its TeX source (`docs/specs/nodes.md` §6): compiled with loom's hooks inside the fence, so TeX's report gives each result's kind, number, label and page, and its node is exact.

The source is the work's kept `tex`, fetched from arXiv first where it has none and the person's settings allow it. Each result TeX ran at the top level, holding no other, is a statement, its text the source's with its own `[title]` and `\\label` taken into the header; each proof `texsource` attaches to it is a proof node. Every pointer is rewritten to an id (§4): a result of the work to its node, a stub where it is not digested; a `\\label` inside one to an anchor, numbered as the compile printed it; a `\\ref` of a heading or a display outside every result to the number the work prints; a citation to the reference of the work cited, made from the work's own bibliography where the library holds none, and a citation locating one result of it to that result's node. Every pointer is a use. A result waits, saying why, where it uses a pointer loom cannot read, a command of the work's own around one, or a label the compile does not know; one of the person's, or another hand's, is never written over. Scope `used` digests the results the library's stubs of the work name and, from each statement digested, the results of the work its own text points at; `all`, every result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from loom import fence, records, tex, texreport, texsource
from loom.library import bib, fetch, find, gather, macros, node, store
from loom.library.node import Node

#: The environments whose `\\label` is a display's, an anchor `-eqNN`; any other is `-itNN`.
DISPLAYS = {"equation", "align", "gather", "multline", "eqnarray", "flalign", "alignat", "displaymath", "split"}
DISPLAYS |= {d + "*" for d in DISPLAYS}
_OPTION = re.compile(r"\s*\[((?:[^\[\]{}]|\{[^{}]*\})*)\]")
_NEWLABEL = re.compile(r"\\newlabel\{([^{}]+)\}\{\{((?:[^{}]|\{[^{}]*\})*)\}")
_ENV = re.compile(r"\\(begin|end)\s*\{([^{}]*)\}")
#: A `\\bibitem` of a `.bbl` or an inline bibliography, its key and its text.
_BIBITEM = re.compile(
    r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}(.*?)(?=\\bibitem|\\end\s*\{thebibliography\}|\Z)", re.S
)
#: Where a `\\bibitem`'s note breaks between its parts: punctuation before a space, a tie, a command, a brace, a quote or the note's end, never TeX's own `\\,` or `\\.`; and a quote.
_BREAK = re.compile(r"(?<!\\)[,.;:!?](?=[\s}'”~\\]|$)|``|''|[“”«»]")


@dataclass
class Digested:
    """What a digest did: the work, the ids it wrote, each result that waits by its printed head with why, and whether the work's PDF is the compile's."""

    work: str
    written: list[str] = field(default_factory=list)
    waiting: dict[str, str] = field(default_factory=dict)


def digest(
    quilt: Path,
    work: str,
    *,
    by: str,
    scope: str = "used",
    chosen: tuple[str, ...] = (),
    base: str | None = None,
    compiled: Path | None = None,
) -> Digested:
    """Digest work `work` from its TeX source, by `scope`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    work : str
        The reference's id.
    by : str
        Who asked.
    scope : str, default 'used'
        `used`, what the library's stubs of the work call for; `chosen`, the stubs `chosen` names; or `all`.
    chosen : tuple of str, default ()
        For `chosen`, the work's stubs to read, by id.
    base : str, optional
        arXiv's address, where the source is fetched.
    compiled : Path, optional
        Where the compile is kept; default a folder of loom's cache named by the source's hash.

    Returns
    -------
    Digested

    Raises
    ------
    records.Refused
        `no-such-work`; a refusal of `fetch.fetch` where the work holds no source; `no-main` where the source holds no one document; `compile` where it did not compile.
    """
    if scope not in ("used", "chosen", "all"):
        raise records.Refused("bad-scope", f"a scope is used, chosen or all, not {scope}")
    lib = store.load(quilt)
    ref = lib.nodes.get(work)
    if ref is None or ref.kind != node.REFERENCE:
        raise records.Refused("no-such-work", f"the library holds no work {work}")
    if not ref.tex:
        fetch.fetch(quilt, work, by=by, base=base)
        ref = store.load(quilt).nodes[work]
    folder = fetch.unpacked(quilt, ref.tex)
    main = _main(folder)
    build = tex.Build(folder, main, folder=compiled or _built(ref.tex))
    outcome = build.compile()
    if not outcome.ok:
        raise records.Refused("compile", f"the work's source did not compile: {outcome.message}")
    report = texreport.read(build.report)
    plan = _Plan(quilt, ref, folder, build, report)
    done = plan.write(scope, by, chosen)
    # the work keeps the PDF this compile made where it kept the one an earlier digest's made, so its marks follow a compile that set it anew
    made = {x.get("pdf") for x in store.events(quilt) if x.get("event") == "digested" and x.get("work") == work}
    pdf = fetch.attach(quilt, work, build.pdf.read_bytes(), ".pdf", by=by) if not ref.pdf or ref.pdf in made else None
    store.log(quilt, "digested", by, work=work, scope=scope, written=done.written, waiting=done.waiting, pdf=pdf)
    return done


def placed(lib: store.Library, ref: Node) -> tuple[tuple[float, ...], dict[str, texreport.Result]]:
    """Where TeX set each of a work's statements, stubs among them, on its kept PDF.

    Read from the report of the compile the work's last digest ran, and only where that compile made the kept PDF, so a place is never one of another version's pages; a node is its result by its label, else by its kind and number.

    Parameters
    ----------
    lib : store.Library
        The library as it stands.
    ref : Node
        The work's reference.

    Returns
    -------
    tuple of (tuple of float, dict of str to texreport.Result)
        The report's text block, then each node's result by the node's id; both empty where the kept PDF is another.
    """
    if not (ref.tex and ref.pdf):
        return (), {}
    for path in sorted((_built(ref.tex) / "out").glob("*.loom")):
        if path.with_suffix(".pdf").is_file() and node.digest(path.with_suffix(".pdf").read_bytes()) == ref.pdf:
            report = texreport.read(path)
            out = {}
            for n in lib.of(ref.id):
                hit = [r for r in report.results if r.start and ((n.label and n.label in r.labels) or (r.number and (taxon(r.name), r.number) == (n.taxon, n.number)))]  # fmt: skip
                if n.kind == node.STATEMENT and hit:
                    out[n.id] = hit[0]
            return report.block, out
    return (), {}


def _built(tex_hash: str) -> Path:
    """Where a source's digest compiles, in loom's cache beside its unpacked copy (`fetch.unpacked`)."""
    return fence.cache_dir() / "library" / tex_hash.removeprefix("sha256:")[:16] / "build"


def _main(folder: Path) -> str:
    """The source's main file: the one `.tex` file that begins and opens a document, else the largest of several."""
    try:
        return tex.main_document(folder)
    except tex.NoMainDocument as no:
        if not no.found:
            raise records.Refused("no-main", "the work's source holds no .tex file that begins a document") from None
        return max(no.found, key=lambda f: (folder / f).stat().st_size)


def taxon(name: str) -> str:
    """A statement's taxon from the name its head prints: the word lower-cased, `other` where it is no word."""
    word = "-".join(name.lower().split())
    return word if node.TAXON.fullmatch(word) and word not in node.TAXA.values() else "other"


class _Plan:
    """One digest's reading of a work: its results, their ids and anchors, and the nodes their texts make."""

    def __init__(self, quilt: Path, ref: Node, folder: Path, build: tex.Build, report: texreport.Report) -> None:
        self.quilt, self.ref, self.folder, self.report, self.main = quilt, ref, folder, report, build.document
        self.lib, self.mine = store.load(quilt), store.written(quilt)
        results = [r for r in texsource.read(folder / build.document, report, build.sources) if r.report]
        parents = {x.report.parent for x in results if x.report}
        self.results = [r for r in results if r.report and r.report.parent == 0 and r.report.id not in parents]
        self.nested = {_head(r): "it holds another result, or stands inside one" for r in results if r not in self.results}  # fmt: skip
        aux = build.out / f"{Path(build.document).stem}.aux"
        self.printed = {m[1]: m[2] for m in _NEWLABEL.finditer(aux.read_text("utf-8", "replace") if aux.is_file() else "")}  # fmt: skip
        self.entries = {
            e.key: e
            for p in gather.bibliographies(folder, build.document, build.out)
            for e in bib.read(p.read_text("utf-8", "replace"))
        }
        for path in [build.out / f"{Path(build.document).stem}.bbl", *sorted(build.sources.rglob("*.tex"))]:
            text = macros._blank(path.read_text("utf-8", "replace")) if path.is_file() else ""
            for m in _BIBITEM.finditer(text):
                note = " ".join(m[2].split())
                if note.count("{") == note.count("}"):
                    self.entries.setdefault(m[1], bib.Entry("misc", m[1], {"note": note}, f"@misc{{{m[1]},\n  note = {{{note}}},\n}}\n"))  # fmt: skip
        self.ids: dict[int, str] = {}
        self.made: dict[str, Node] = {}  # what the digest writes, by id
        self.taken = ""
        self.cited: dict[str, str] = {}  # the reference made for each key of the work's bibliography
        # what a digest made: the nodes whose first write was a digest's
        wrote = [x for x in store.events(quilt) if x.get("event") == "wrote"]
        first = {i: x.get("how") for x in reversed(wrote) for i in x.get("nodes", {})}
        self.copies = {i for i, how in first.items() if how == "extracted"}
        for i, r in enumerate(self.results):
            if (n := self._held(r)) is not None:
                self.ids[i] = n.id
        self.owner = {k: i for i, r in enumerate(self.results) for k in r.labels}

    def write(self, scope: str, by: str, chosen_ids: tuple[str, ...] = ()) -> Digested:
        """Write the scope's statements, their proofs, the stubs and references they point at, and the work's macros, as one write."""
        out = Digested(self.ref.id, waiting=dict(self.nested))
        stubs = {
            (n.taxon, n.number)
            for n in self.lib.of(self.ref.id)
            if n.stub and (scope != "chosen" or n.id in chosen_ids)
        }
        todo = [i for i, r in enumerate(self.results) if scope == "all" or (taxon(_name(r)), r.number) in stubs]
        chosen: dict[int, list[Node]] = {}
        while todo:
            i = todo.pop(0)
            if i in chosen:
                continue
            r = self.results[i]
            kept = self._held(r)
            if kept is not None and not kept.stub and self.mine.get(kept.id, ("", ""))[0] != self.lib.hashes[kept.id]:
                chosen[i] = []  # another hand's: kept as it stands
                continue
            try:
                chosen[i] = self._statement(i)
            except _Waits as why:
                out.waiting[_head(r)] = str(why)
                chosen[i] = []
                continue
            todo += [j for j, sid in self.ids.items() if sid in chosen[i][0].uses]
        made = [n for nodes in chosen.values() for n in nodes]
        if macro := self._macros():
            made.append(macro)
        ids, due = {n.id for n in made}, [t for n in made for t in (*n.uses, n.source)]
        while due:  # the stubs and references what is written points at, and their works
            t = node.owner(t := due.pop()) or t
            if t in self.made and t not in ids:
                ids.add(t)
                made.append(self.made[t])
                due += [*self.made[t].uses, self.made[t].source]
        lib = store.write(self.quilt, made, how="extracted", by=by, work=self.ref.id) if made else self.lib
        out.written = [n.id for n in made if lib.nodes.get(n.id) == n]
        return out

    def _held(self, r: texsource.Result) -> Node | None:
        """The library's statement of the work that `r` is: by its label, else by its kind and number."""
        mine = [n for n in self.lib.of(self.ref.id) if n.kind == node.STATEMENT]
        found = [n for n in mine if r.label and n.label == r.label] or [n for n in mine if (n.taxon, n.number) == (taxon(_name(r)), r.number) and r.number]  # fmt: skip
        return found[0] if found else None

    def _id(self, i: int) -> str:
        """The id of result `i`: its node's, else a new one, and a stub of it made ready for a body that points at it."""
        if i not in self.ids:
            self.ids[i] = store.mint(self.quilt, self.lib, taken=self.taken)[0]
            self.taken += " " + self.ids[i]
            r = self.results[i]
            stub = Node(self.ids[i], taxon(_name(r)), number=r.number, source=self.ref.id, label=r.label, pages=_pages(r.report))  # fmt: skip
            self.made[stub.id] = stub
        return self.ids[i]

    def _statement(self, i: int) -> list[Node]:
        """Result `i`'s statement and proofs, their bodies rewritten (§4)."""
        r, sid = self.results[i], self._id(i)
        option = _OPTION.match(r.text)
        title = option[1].strip() if option else ""
        if title and node.pointers(title):
            raise _Waits("its title points at something")
        text = r.text[option.end() :] if option else r.text
        self._wrappers(r)
        body, uses, anchors = self._rewrite(text, sid, set(r.labels))
        n = Node(sid, taxon(_name(r)), body, number=r.number, title=title, source=self.ref.id, label=r.label, pages=_pages(r.report), anchors=anchors, uses=uses)  # fmt: skip
        out = [n]
        held = sorted(p for p in self.lib.nodes if node.parent(p) == sid and self.mine.get(p, ("", ""))[0] == self.lib.hashes[p])  # fmt: skip
        for k, proof in enumerate(r.proofs):
            pid = held[k] if k < len(held) else store.mint_proof(self.quilt, self.lib, sid, taken=self.taken)
            self.taken += " " + pid
            option = _OPTION.match(proof.text)
            body, uses, anchors = self._rewrite(proof.text[option.end() :] if option else proof.text, pid, set())
            extent = self.report.extent(proof.file, proof.begin, proof.end)
            pages = _span(extent[0].page, extent[1].page) if extent else ""
            out.append(Node(pid, "proof", body, source=self.ref.id, pages=pages, anchors=anchors, uses=uses))
        return out

    def _wrappers(self, r: texsource.Result) -> None:
        """Wait where TeX's report has the result point at a label or key its text names in no command loom reads: a command of the work's own around `\\ref` or `\\cite`."""
        named = {k for p in node.pointers(r.text) for k in p.keys}
        for ref in self.report.references:
            if r.report and ref.result == r.report.id and ref.kind in ("ref", "xref", "cite") and not set(ref.keys) <= named:  # fmt: skip
                raise _Waits(f"it points at {', '.join(ref.keys)} through a command of the work's own")

    def _rewrite(self, text: str, owner: str, own: set[str]) -> tuple[str, tuple[str, ...], dict[str, str]]:
        """`text` with every pointer rewritten to an id, what it uses, and its anchors with their printed numbers."""
        parts: list[str] = []
        at, uses = 0, set[str]()
        names = _anchors(text, owner, own)
        anchors = {a: self.printed[k] for k, a in names.items() if self.printed.get(k)}
        for p in node.pointers(text):
            if p.kind == "unread":
                raise _Waits(f"it uses \\{p.cmd}, which loom cannot read as a pointer")
            if p.kind == "label":
                new = (
                    [(p.span, "")]
                    if p.keys[0] in own
                    else [(s, names[k]) for s, k in zip(p.spans, p.keys, strict=True)]
                )
            elif p.kind == "cite":
                new = self._cite(p, text, uses)
            else:
                new = []
                for s, key in zip(p.spans, p.keys, strict=True):
                    target = names.get(key) or self._target(key)
                    if target is None and p.cmd in ("ref", "eqref") and len(p.keys) == 1 and self.printed.get(key):
                        number = self.printed[key]
                        new = [(p.span, f"({number})" if p.cmd == "eqref" else number)]
                        break
                    if target is None:
                        raise _Waits(f"it points at {key}, which loom cannot place in the work")
                    new.append((s, target))
                    uses.add(node.owner(target) or target)
            for (a, b), value in new:
                parts += [text[at:a], value]
                at = b
        body = ("".join(parts) + text[at:]).strip() + "\n"
        return body, tuple(sorted(uses - {owner, node.parent(owner) or owner})), anchors

    def _target(self, key: str) -> str | None:
        """The id or anchor a label of the work names: a result's own label its node, a label inside one its anchor."""
        if key in self.owner:
            return self._id(self.owner[key])
        label = self.report.labels.get(key)
        holder = next(
            (i for i, r in enumerate(self.results) if label and r.report and r.report.id == label.result), None
        )
        if holder is None:
            return None
        r = self.results[holder]
        option = _OPTION.match(r.text)
        return _anchors(r.text[option.end() :] if option else r.text, self._id(holder), set(r.labels)).get(key)

    def _cite(self, p: node.Pointer, text: str, uses: set[str]) -> list[tuple[tuple[int, int], str]]:
        """A citation rewritten: each key to its reference's id; one work and a locator naming one result of it, to that result's node."""
        refs = [self._reference(k) for k in p.keys]
        note = re.match(r"\*?\s*(?:\[[^\]]*\]\s*)?\[([^\]]*)\]", text[p.span[0] + len(p.cmd) + 1 : p.spans[0][0]])
        named = gather.located(note[1]) if note and len(refs) == 1 else []
        if len(named) == 1:
            target = self._stub(refs[0], *named[0])
            uses.add(target)
            return [(p.span, f"\\ref{{{target}}}")]
        uses.update(refs)
        return list(zip(p.spans, refs, strict=True))

    def _reference(self, key: str) -> str:
        """The id of the reference a key of the work's bibliography is: the person's own of the same paper, by arXiv number or by title and year (`_same`); else one an earlier digest made from this entry; else one a digest made of the same paper; else one made from the entry.

        A reference is a digest's where its first write was (`self.copies`), so a copy made before the person held the paper never keeps a use from theirs.
        """
        e = self.entries.get(key)
        if e is None:
            raise _Waits(f"it cites {key}, which the work's bibliography does not hold")
        if key in self.cited:
            return self.cited[key]
        number, pool = bib.arxiv(e), [*self.lib.works(), *(m for m in self.made.values() if m.kind == node.REFERENCE)]
        papers = [n for n in pool if (got := bib.read(n.body)) and ((number and bib.arxiv(got[0]) == number) or _same(e, got[0]))]  # fmt: skip
        earlier = [n for n in pool if n.body.replace(store.entry_key(n.body), key, 1) == e.text]
        if found := [n for n in papers if n.id not in self.copies] or earlier or papers:
            self.cited[key] = found[0].id
            return found[0].id
        stem = store.mint(self.quilt, self.lib, taken=self.taken)[0]
        self.taken += " " + stem
        body = e.text
        if self.lib.reference(key) is not None or any(store.entry_key(m.body).casefold() == key.casefold() for m in self.made.values()):  # fmt: skip
            body = body.replace(key, f"{key}-{stem}", 1)
        self.made[stem + "-ref"] = Node(stem + "-ref", "reference", body)
        self.copies.add(stem + "-ref")
        self.cited[key] = stem + "-ref"
        return stem + "-ref"

    def _stub(self, work: str, kind: str, number: str) -> str:
        """The node of result `kind number` of another work: its statement, else a stub of it."""
        found = [n for n in [*self.lib.of(work), *self.made.values()] if n.source == work and n.kind == node.STATEMENT and (n.taxon, n.number) == (kind, number)]  # fmt: skip
        if found:
            return found[0].id
        stem = store.mint(self.quilt, self.lib, taken=self.taken)[0]
        self.taken += " " + stem
        self.made[stem] = Node(stem, kind, number=number, source=work)
        return stem

    def _macros(self) -> Node | None:
        """The work's macros node from its preamble, unless another hand wrote the one it has; None where its preamble defines nothing."""
        mid = self.ref.id.removesuffix("-ref") + "-macros"
        if mid in self.lib.nodes and self.mine.get(mid, ("", ""))[0] != self.lib.hashes[mid]:
            return None
        found = macros.items(macros.preamble(self.folder / self.main), self.folder)
        if not any(not x.startswith("%") for x in found):
            return None
        return Node(mid, "macros", "\n".join(found) + "\n")


class _Waits(Exception):
    """A result loom does not digest now, and why."""


def _name(r: texsource.Result) -> str:
    return r.report.name if r.report else r.env


def _head(r: texsource.Result) -> str:
    return r.report.printed if r.report else r.env


def _anchors(text: str, owner: str, own: set[str]) -> dict[str, str]:
    """Each `\\label` of a body but its own, by key, with the anchor it becomes: `owner-eqNN` in a display, else `owner-itNN`, numbered in the order the body defines them."""
    out: dict[str, str] = {}
    count = {"eq": 0, "it": 0}
    for p in node.pointers(text):
        if p.kind == "label" and p.keys and p.keys[0] not in own and p.keys[0] not in out:
            kind = "eq" if _inside(text, p.span[0]) in DISPLAYS else "it"
            out[p.keys[0]] = f"{owner}-{kind}{count[kind]:02d}"
            count[kind] += 1
    return out


def _pages(r: texreport.Result | None) -> str:
    return _span(r.start.page, (r.stop or r.start).page) if r and r.start else ""


def _span(a: int, b: int) -> str:
    return str(a) if a == b else f"{a}-{b}"


def _inside(text: str, at: int) -> str:
    """The innermost environment open at offset `at` of `text`; '' for none."""
    open_: list[str] = []
    for m in _ENV.finditer(text, 0, max(at, 0)):
        if m[1] == "begin":
            open_.append(m[2].strip())
        elif open_ and open_[-1] == m[2].strip():
            open_.pop()
    return open_[-1] if open_ else ""


def _same(a: bib.Entry, b: bib.Entry) -> bool:
    """Whether two entries are one paper: their titles' words alike and their years, or, where one has no title, as a `\\bibitem` has none, the other's title whole in its note and its year there too.

    Words as `_words` reads them, so TeX's markup, accents, case and punctuation never tell two apart; a title is never matched as part of a longer one (`_within`), since one pair of authors may write "Equivariant intersection theory" and "Localization in equivariant intersection theory…" in one year.
    """
    a, b = (b, a) if "title" not in a.fields else (a, b)
    title, year = a.fields.get("title", ""), bib.year(a)
    if not _words(title):
        return False
    if "title" in b.fields:
        return _words(title) == _words(b.fields["title"]) and year == bib.year(b)
    note = b.fields.get("note", "")
    return bool(year) and year in _words(note) and _within(title, note)


def _within(title: str, note: str) -> bool:
    """Whether `title` stands whole in a note: its words a run that a break of the note (`_BREAK`) begins and another ends, the part after it no part number standing alone (`Mirror symmetry. II.`)."""
    want, words, breaks = _words(title), list[str](), {0}
    for part in _BREAK.split(note):
        words += _words(part)
        breaks.add(len(words))
    k = len(want)
    return any(
        words[i : i + k] == want
        and {i, i + k} <= breaks
        and not (i + k + 1 in breaks and re.fullmatch(r"[ivx]+", words[i + k]))
        for i in range(len(words) - k + 1)
    )


def _words(text: str) -> list[str]:
    """A title's or a note's words as they are compared: as a search reads them (`find.plain`), every command but an accent or a named letter dropped."""
    return find.plain(text, commands=False).split()
