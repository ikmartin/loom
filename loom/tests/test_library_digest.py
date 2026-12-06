"""A work's TeX source fetched from a stand-in for arXiv and unpacked safely, and digested by a compile with loom's hooks into exact nodes: each result's kind, number, label and page from TeX's report, its pointers rewritten to ids, and the work's macros."""

from __future__ import annotations

import gzip
import io
import shutil
import tarfile
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from conftest import needs_tex
from loom import person, records
from loom.library import bib, digest, fetch, store
from loom.library.node import Node

WORK = r"""\documentclass{article}
\usepackage{amsmath,amsthm}
\newtheorem{theorem}{Theorem}[section]
\newtheorem{lemma}[theorem]{Lemma}
\newtheorem{definition}[theorem]{Definition}
\newtheorem{proposition}[theorem]{Proposition}
\newcommand{\Wid}{\mathcal{W}}
\DeclareMathOperator{\diam}{diam}
\newcommand{\myref}[1]{\ref{#1}}
\ifdefined\foo\newcommand{\bar}{x}\fi
\title{Widgets}
\begin{document}
\section{Widgets}\label{sec:w}
\begin{definition}[Widget]\label{def:widget}
A \emph{widget} is a compact set $W \subset \Wid$.
\end{definition}
\begin{lemma}\label{lem:test}
Let $W$ be a widget (Definition~\ref{def:widget}). Then
\begin{equation}\label{eq:bound}
  |x| \le \diam W .
\end{equation}
\end{lemma}
\begin{proof}
By Section~\ref{sec:w} and \cite[Lemma 2.1]{Jon19}, and \cite{Jon19}.
\end{proof}
\begin{proposition}\label{prop:test}
The bound \eqref{eq:bound} of Lemma~\ref{lem:test} holds.
\end{proposition}
\begin{theorem}\label{thm:wrapped}
See \myref{def:widget}.
\end{theorem}
\begin{thebibliography}{9}
\bibitem{Jon19} A. Jones, Covering estimates, 2019.
\end{thebibliography}
\end{document}
"""
REF = Node("q-0001-ref", "reference", "@article{Smi24,\n  title = {Widgets},\n  eprint = {2401.01234},\n}\n")
STUB = Node("q-0002", "proposition", number="1.3", source="q-0001-ref")
#: A work whose `\\bibitem`s give each title only in their note, as Manolache's "Virtual pull-backs" does.
CITING = r"""\documentclass{article}
\newtheorem{definition}{Definition}[section]
\begin{document}
\section{Cones}
\begin{definition}\label{def:cone}
The intrinsic normal cone is that of \cite{bf}.
\end{definition}
\begin{definition}\label{def:loc}
A residue is as in \cite{eg}.
\end{definition}
\begin{thebibliography}{9}
\bibitem{bf} K. Behrend, B. Fantechi, The intrinsic normal
cone. Invent. Math. \textbf{127} (1997), no.1, 45--88.
\bibitem{eg} D. Edidin, W. Graham, Localization in equivariant intersection theory and the Bott residue formula. Amer. J. Math. \textbf{120} (1998), 619--636.
\end{thebibliography}
\end{document}
"""
#: The person's own works, as relloc's biblatex entries state them.
BF = "@article{behrend-fantechi_IntrinsicNormalCone1997,\n  title = {The Intrinsic Normal Cone},\n  author = {Behrend, K. and Fantechi, B.},\n  date = {1997-03},\n}\n"  # fmt: skip
EG = "@article{edidin-graham_EquivariantIntersectionTheory1998,\n  title = {Equivariant Intersection Theory},\n  author = {Edidin, Dan and Graham, William},\n  date = {1998-03-19},\n}\n"  # fmt: skip
EGL = "@article{edidin-graham_LocalizationEquivariantIntersection1998,\n  title = {Localization in Equivariant Intersection Theory and the Bott Residue Formula},\n  author = {Edidin, Dan and Graham, William},\n  date = {1998},\n}\n"  # fmt: skip


@pytest.fixture
def arxiv() -> Iterator[tuple[str, dict[str, bytes]]]:
    """A stand-in for arXiv on this machine: its address, and what it serves at `/e-print/<number>`, which a test fills."""
    served: dict[str, bytes] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            data = served.get(self.path.removeprefix("/e-print/"))
            self.send_response(200 if data is not None else 404)
            self.end_headers()
            self.wfile.write(data or b"")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", served
    server.shutdown()
    server.server_close()


def _tar(members: list[tarfile.TarInfo], data: bytes = b"x") -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for m in members:
            m.size = len(data) if m.isreg() else 0
            tar.addfile(m, io.BytesIO(data) if m.isreg() else None)
    return out.getvalue()


def test_an_archive_is_unpacked_by_loom_alone_and_refused_where_it_reaches_outside_or_holds_too_much(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert fetch.unpack(gzip.compress(b"\\documentclass{article}"), "0805.2065.tex") == {"0805.2065.tex": b"\\documentclass{article}"}  # fmt: skip
    assert fetch.unpack(_tar([tarfile.TarInfo("./a/main.tex")]), "x") == {"a/main.tex": b"x"}
    link = tarfile.TarInfo("evil")
    link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
    for bad in (_tar([link]), _tar([tarfile.TarInfo("../up.tex")]), _tar([tarfile.TarInfo("/abs.tex")]), b"%PDF-1.5"):
        with pytest.raises(ValueError):
            fetch.unpack(bad, "x")
    monkeypatch.setattr(fetch, "TOTAL", 10)
    with pytest.raises(ValueError, match="over"):
        fetch.unpack(gzip.compress(b"x" * 100), "x")
    packed = fetch.pack({"b.tex": b"2", "a.tex": b"1"})
    assert packed == fetch.pack({"a.tex": b"1", "b.tex": b"2"}) and fetch.unpack(packed, "x") == {"a.tex": b"1", "b.tex": b"2"}  # fmt: skip


def test_a_source_is_fetched_from_arxiv_only_while_the_person_s_settings_allow_it(
    tmp_path: Path, arxiv: tuple[str, dict[str, bytes]], monkeypatch: pytest.MonkeyPatch
) -> None:
    base, served = arxiv
    store.write(tmp_path, [REF], how="gathered", by="loom")
    served["2401.01234"] = gzip.compress(WORK.encode())
    person.save({"library": {"fetch": False}})
    with pytest.raises(records.Refused, match="off in your settings"):
        fetch.fetch(tmp_path, REF.id, by="agent", base=base)
    person.save({"library": {"fetch": True}})
    monkeypatch.setenv(fetch.STAND_IN, base)  # as a check by hand names its stand-in
    made = fetch.fetch(tmp_path, REF.id, by="agent")
    assert store.load(tmp_path).nodes[REF.id].tex == made and store.written(tmp_path)[REF.id][1] == "gathered"
    assert fetch.unpack(store.document(tmp_path, made, ".tar").read_bytes(), "x") == {"2401.01234.tex": WORK.encode()}
    del served["2401.01234"]
    store.write(tmp_path, [Node("q-0003-ref", "reference", "@misc{X, eprint = {2401.09999}, archivePrefix = {arXiv}}\n")], how="gathered", by="loom")  # fmt: skip
    with pytest.raises(records.Refused, match="no TeX source"):
        fetch.fetch(tmp_path, "q-0003-ref", by="agent", base=base)
    assert [e["outcome"] for e in store.events(tmp_path) if e["event"] == "fetched"] == ["fetched", "failed"]


@needs_tex
def test_a_work_digested_from_its_source_makes_exact_nodes_and_its_macros(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "widgets.tex").write_text(WORK)
    store.write(tmp_path, [REF, STUB], how="stub", by="loom")
    fetch.attach(tmp_path, REF.id, fetch.source(tmp_path / "src"), ".tar", by="person")
    done = digest.digest(tmp_path, REF.id, by="person")
    lib = store.load(tmp_path)
    by_number = {n.number: n for n in lib.of(REF.id) if n.kind == "statement"}
    prop, lemma, definition = by_number["1.3"], by_number["1.2"], by_number["1.1"]
    assert prop.id == STUB.id and not prop.stub and "1.4" not in by_number
    assert (definition.taxon, definition.title, definition.label, definition.pages) == ("definition", "Widget", "def:widget", "1")  # fmt: skip
    assert lemma.body == f"Let $W$ be a widget (Definition~\\ref{{{definition.id}}}). Then\n\\begin{{equation}}\\label{{{lemma.id}-eq00}}\n  |x| \\le \\diam W .\n\\end{{equation}}\n"  # fmt: skip
    assert (lemma.anchors, lemma.uses, lemma.label) == ({f"{lemma.id}-eq00": "1"}, (definition.id,), "lem:test")
    assert prop.body == f"The bound \\eqref{{{lemma.id}-eq00}} of Lemma~\\ref{{{lemma.id}}} holds.\n" and prop.uses == (
        lemma.id,
    )
    proof = lib.nodes[f"{lemma.id}-proof00"]
    jones = next(n for n in lib.works() if "Jones" in n.body)
    cited = next(n for n in lib.of(jones.id) if n.stub)
    assert (cited.taxon, cited.number) == ("lemma", "2.1")
    assert proof.body == f"By Section~1 and \\ref{{{cited.id}}}, and \\cite{{{jones.id}}}.\n"
    assert proof.uses == tuple(sorted((jones.id, cited.id))) and proof.pages == "1"
    macros = lib.nodes["q-0001-macros"].body
    assert "\\newcommand{\\Wid}{\\mathcal{W}}" in macros and "\\DeclareMathOperator{\\diam}{diam}" in macros
    assert "\\usepackage{amsmath,amsthm}" in macros and "% left out: \\ifdefined" in macros
    assert "newtheorem" not in macros and "title" not in macros
    assert lib.nodes[REF.id].pdf and done.waiting == {}
    again = digest.digest(tmp_path, REF.id, by="person", scope="all", compiled=tmp_path / "build")
    assert again.waiting == {"Theorem 1.4": "it uses \\myref, which loom cannot read as a pointer"}
    assert store.load(tmp_path).nodes[lemma.id] == lemma and store.load(tmp_path).nodes[proof.id] == proof
    # the first compile made the kept PDF, so its report places each result there; another PDF kept places none
    block, at = digest.placed(lib, lib.nodes[REF.id])
    assert len(block) == 5 and {n: (r.number, r.start.page if r.start else 0) for n, r in at.items()} == {definition.id: ("1.1", 1), lemma.id: ("1.2", 1), prop.id: ("1.3", 1)}  # fmt: skip
    fetch.attach(tmp_path, REF.id, b"%PDF-1.5\nanother\n", ".pdf", by="person")
    assert digest.placed(store.load(tmp_path), store.load(tmp_path).nodes[REF.id]) == ((), {})


@needs_tex
def test_a_digest_of_chosen_results_reads_those_alone_with_what_they_use(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "widgets.tex").write_text(WORK)
    chosen = Node("q-0003", "lemma", number="1.2", source="q-0001-ref")
    store.write(tmp_path, [REF, STUB, chosen], how="stub", by="loom")
    fetch.attach(tmp_path, REF.id, fetch.source(tmp_path / "src"), ".tar", by="person")
    digest.digest(tmp_path, REF.id, by="person", scope="chosen", chosen=(chosen.id,))
    read = {n.number for n in store.load(tmp_path).of(REF.id) if n.kind == "statement" and not n.stub}
    # Lemma 1.2 and the definition its statement uses; Proposition 1.3, a stub not chosen, stays unread
    assert read == {"1.1", "1.2"} and store.load(tmp_path).nodes[STUB.id].stub
    with pytest.raises(records.Refused, match="scope"):
        digest.digest(tmp_path, REF.id, by="person", scope="some")
    # a compile that sets the PDF anew, as one in an emptied cache does, keeps the work's marks: the work takes the new PDF, since it held its digest's
    shutil.rmtree(digest._built(store.load(tmp_path).nodes[REF.id].tex))
    digest.digest(tmp_path, REF.id, by="person", scope="chosen", chosen=(STUB.id,))
    lib = store.load(tmp_path)
    assert digest.placed(lib, lib.nodes[REF.id])[1]
    # a PDF of the person's own is never replaced by a digest
    fetch.attach(tmp_path, REF.id, b"%PDF-1.5\njournal\n", ".pdf", by="person")
    digest.digest(tmp_path, REF.id, by="person", scope="all")
    assert (
        store.document(tmp_path, store.load(tmp_path).nodes[REF.id].pdf, ".pdf").read_bytes() == b"%PDF-1.5\njournal\n"
    )


def test_two_entries_are_one_paper_by_their_whole_titles_and_year_read_from_a_field_or_a_note() -> None:
    bf, eg, egl = (bib.read(x)[0] for x in (BF, EG, EGL))

    def note(text: str) -> bib.Entry:
        return bib.Entry("misc", "x", {"note": text})

    cited = note(
        "K. Behrend, B. Fantechi, The intrinsic normal\ncone. Invent. Math. \\textbf{127} (1997), no.1, 45--88."
    )
    assert digest._same(cited, bf) and digest._same(bf, cited)
    assert not digest._same(note("K. Behrend, B. Fantechi, The intrinsic normal cone. Preprint, 1995."), bf)
    # the same authors in the same year: one title standing inside the other is not that paper
    loc = note("D. Edidin, W. Graham, \\emph{Localization in equivariant intersection theory and the Bott residue formula}, Amer. J. Math. \\textbf{120} (1998).")  # fmt: skip
    eq = note("D. Edidin and W. Graham, ``Equivariant intersection theory,'' Invent. Math. 131 (1998), 595--634.")
    assert [digest._same(loc, w) for w in (eg, egl)] == [False, True]
    assert [digest._same(eq, w) for w in (eg, egl)] == [True, False]
    assert not digest._same(eg, egl) and not digest._same(egl, eg)
    assert not digest._same(note("D. Edidin, W. Graham, Equivariant intersection theory and the Bott residue formula, 1998."), eg)  # fmt: skip
    # a part of a series after a break is a title of its own
    ms = bib.Entry("article", "ms", {"title": "Mirror symmetry", "year": "2003"})
    assert digest._same(note("K. Hori et al., Mirror symmetry. Clay Math. Monogr. 1 (2003)."), ms)
    assert not digest._same(note("K. Hori et al., Mirror symmetry. II. Clay Math. Monogr. 1 (2003)."), ms)
    # TeX's markup and accents, case and punctuation, in a field as in a note
    kegel = bib.Entry("article", "k", {"title": '{\\"U}ber die {K}egel von M\\"{u}ller', "date": "1950"})
    assert digest._same(bib.Entry("article", "k2", {"title": "Über die Kegel von Müller.", "year": "1950"}), kegel)
    assert digest._same(note("A. Schmidt: Über die Kegel von Müller. Math. Ann. 1950."), kegel)


@needs_tex
def test_a_work_a_digest_cites_is_the_person_s_own_where_its_note_gives_the_title_and_year(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "citing.tex").write_text(CITING)
    bf, eg = Node("q-0002-ref", "reference", BF), Node("q-0003-ref", "reference", EG)
    store.write(tmp_path, [REF, bf, eg], how="gathered", by="loom")
    fetch.attach(tmp_path, REF.id, fetch.source(tmp_path / "src"), ".tar", by="person")
    digest.digest(tmp_path, REF.id, by="person", scope="all")
    lib = store.load(tmp_path)
    uses = {n.label: n.uses for n in lib.of(REF.id) if n.kind == "statement"}
    # Behrend and Fantechi's paper is the person's own; Edidin and Graham's other paper of 1998 is not theirs, and is made from the entry
    assert uses["def:cone"] == (bf.id,)
    made = uses["def:loc"][0]
    assert made not in (bf.id, eg.id) and lib.nodes[made].body.startswith("@misc{eg,") and len(lib.works()) == 4
    # digested again, the entry an earlier digest made is the work cited, and no other is made
    digest.digest(tmp_path, REF.id, by="person", scope="all", compiled=tmp_path / "build")
    lib = store.load(tmp_path)
    assert {n.label: n.uses for n in lib.of(REF.id) if n.kind == "statement"} == uses and len(lib.works()) == 4
    # once the person holds that paper, a digest moves the use to theirs and leaves the copy as it is
    egl = Node(store.mint(tmp_path, lib)[0] + "-ref", "reference", EGL)
    store.write(tmp_path, [egl], how="gathered", by="loom")
    digest.digest(tmp_path, REF.id, by="person", scope="all")
    lib = store.load(tmp_path)
    assert {n.label: n.uses for n in lib.of(REF.id) if n.kind == "statement"} == {"def:cone": (bf.id,), "def:loc": (egl.id,)}  # fmt: skip
    assert lib.nodes[made].body.startswith("@misc{eg,") and len(lib.works()) == 5
    # whatever the ids' order: the person's own before a digest's copy of the entry, and a digest's reference of the same paper before a new one
    quilt = tmp_path / "earlier"
    copy = Node("q-0002-ref", "reference", "@misc{bf,\n  note = {K. Behrend, B. Fantechi, The intrinsic normal cone. Invent. Math. \\textbf{127} (1997), no.1, 45--88.},\n}\n")  # fmt: skip
    theirs = Node("q-0004-ref", "reference", "@article{EG98b,\n  title = {Localization in equivariant intersection theory and the Bott residue formula},\n  year = {1998},\n}\n")  # fmt: skip
    store.write(quilt, [REF, Node("q-0003-ref", "reference", BF)], how="gathered", by="loom")
    store.write(quilt, [copy, theirs], how="extracted", by="loom")
    fetch.attach(quilt, REF.id, fetch.source(tmp_path / "src"), ".tar", by="person")
    digest.digest(quilt, REF.id, by="person", scope="all")
    lib = store.load(quilt)
    assert {n.label: n.uses for n in lib.of(REF.id) if n.kind == "statement"} == {"def:cone": ("q-0003-ref",), "def:loc": (theirs.id,)}  # fmt: skip
    assert len(lib.works()) == 4


def test_a_stand_in_for_arxiv_is_taken_only_on_this_machine_s_own_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(fetch.STAND_IN, "http://127.0.0.1:8977/")
    assert fetch._stand_in() == "http://127.0.0.1:8977"
    for elsewhere in ("https://example.org", "http://10.0.0.5:8977", "file:///etc", "nonsense"):
        monkeypatch.setenv(fetch.STAND_IN, elsewhere)
        assert fetch._stand_in() is None
