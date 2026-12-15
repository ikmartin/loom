"""A draft's compile makes the library's references from the bibliographies it read and its stubs from the results it cites by kind and number, read from TeX's report."""

from __future__ import annotations

from pathlib import Path

from loom.library import bib, gather, store
from loom.library.node import Node

BIB = """@string{jag = "J. Algebraic Geom."}
@comment{ignored @article{nope, title = {x}}}
@article{Man12,
  author  = {Manolache, Cristina},
  title   = {Virtual pull-backs},
  journal = jag,
  year    = 2012,
  eprint  = {0805.2065},
  archivePrefix = {arXiv},
}
@book(Ful98, title = "Intersection {T}heory", year = {1998}, month = jan)
"""


def _compiled(tmp_path: Path, cites: list[str]) -> tuple[Path, Path]:
    """A quilt with `paper/main.tex` and `paper/refs.bib`, and the folder of a compile of it whose report holds `cites`, each `KEYS|NOTE`."""
    quilt, out = tmp_path / "q", tmp_path / "out"
    (quilt / "paper").mkdir(parents=True)
    out.mkdir()
    (quilt / "paper" / "main.tex").write_text("\\documentclass{article}\n")
    (quilt / "paper" / "refs.bib").write_text(BIB)
    (out / "main.aux").write_text("\\bibdata{refs}\n")
    lines = ["loom|1", *(f"cite|0|./main.tex|{k}|{c}" for k, c in enumerate(cites, 1))]
    (out / "main.loom").write_text("\n".join(lines) + "\n")
    return quilt, out


def test_entries_are_read_with_their_abbreviations_written_out() -> None:
    man, ful = bib.read(BIB)
    assert (man.key, man.fields["journal"], man.fields["year"], bib.arxiv(man)) == ("Man12", "J. Algebraic Geom.", "2012", "0805.2065")  # fmt: skip
    assert man.text.startswith("@article{Man12,\n  author = {Manolache, Cristina},\n  title = {Virtual pull-backs},")
    assert ful.text == '@book(Ful98, title = "Intersection {T}heory", year = {1998}, month = jan)\n'
    assert (ful.fields["title"], ful.fields["month"]) == ("Intersection {T}heory", "jan")


def test_a_locator_names_results_by_kind_and_number_and_nothing_else() -> None:
    assert gather.located("Lemma~2.1") == [("lemma", "2.1")]
    assert gather.located("Thm. A.20, Rmk A.19") == [("theorem", "A.20"), ("remark", "A.19")]
    assert gather.located("Prop. 3.11 (ii)") == [("proposition", "3.11")]
    for none in ("p.~2", "Section 4.1", "Lemma 05QA", "Exp. IX", "\\href{https://x/tag/04Y5}{Tag 04Y5}"):
        assert gather.located(none) == []


def test_a_compile_makes_references_and_the_stubs_its_located_citations_name(tmp_path: Path) -> None:
    cites = ["Man12|Lemma~2.1", "man12|Prop. 3.11", "Man12|p.~4", "Man12,Ful98|Theorem 1", "Nobody|Lemma 1", "Man12|Lemma 2.1"]  # fmt: skip
    quilt, out = _compiled(tmp_path, cites)
    made = gather.gather(quilt, {"paper/main.tex": out})
    lib = store.load(quilt)
    man, ful = lib.reference("Man12"), lib.reference("ful98")
    assert man is not None and ful is not None and man.body.startswith("@article{Man12,")
    stubs = sorted((n.taxon, n.number, n.source) for n in lib.nodes.values() if n.stub)
    assert stubs == [("lemma", "2.1", man.id), ("proposition", "3.11", man.id)]
    assert len(made) == 4 and gather.gather(quilt, {"paper/main.tex": out}) == []


def test_a_changed_entry_rewrites_loom_s_reference_until_someone_else_writes_it(tmp_path: Path) -> None:
    quilt, out = _compiled(tmp_path, [])
    gather.gather(quilt, {"paper/main.tex": out})
    ref = store.load(quilt).reference("Ful98")
    assert ref is not None
    (quilt / "paper" / "refs.bib").write_text(BIB.replace("year = {1998}", "year = {1999}"))
    assert gather.gather(quilt, {"paper/main.tex": out}) == [ref.id]
    store.write(quilt, [Node(ref.id, "reference", "@book{Ful98, title = {Mine}}\n")], how="edited", by="person")
    (quilt / "paper" / "refs.bib").write_text(BIB)
    assert gather.gather(quilt, {"paper/main.tex": out}) == []


def test_a_compile_that_calls_for_nothing_writes_nothing_into_the_quilt(tmp_path: Path) -> None:
    quilt, out = _compiled(tmp_path, ["Nobody|Lemma 1"])
    (out / "main.aux").write_text("\\relax\n")
    assert gather.gather(quilt, {"paper/main.tex": out}) == [] and not (quilt / ".loom").exists()
