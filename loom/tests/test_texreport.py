"""TeX's report of a document's structure (`loom.texreport`), held against what the PDF prints.

Each document is compiled with pdflatex, and one with lualatex too, in an isolated TeX tree (an empty HOME and TEXMF trees, no TEXINPUTS) in its own folder. The synthetic documents in `texreport/` cover each case; the real papers are compiled where a copy is at hand, in the main checkout's `tests/fixtures/` or under `$LOOM_PAPERS/<id>/`, and skipped elsewhere.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from loom import texreport
from pdf_heads import glyphs, printed

DOCS = Path(__file__).with_name("texreport")
PDFLATEX = shutil.which("pdflatex")
pytestmark = pytest.mark.skipif(PDFLATEX is None, reason="pdflatex is not installed")

#: The papers: main file, and the paragraph heads each sets in bold by hand, which its text reads as results.
PAPERS = {
    "relloc": ("draft3.tex", {"Convention"}),
    "0805.2065": ("virtual6.tex", set()),
    "1709.09864": ("decomposition-formula.tex", set()),
    "2012.12270": ("slice4D.tex", set()),
    "2605.29265": ("mZK_paper.tex", {"Acknowledgements"}),
    "2009.07720": ("puncturedmap.tex", set()),
    "1401.6695": ("HoMuQi.tex", set()),
    "1203.1300": ("document.tex", set()),
}


#: What a compile writes beside its main file, left out of a fresh copy.
BUILT = (
    ".aux",
    ".log",
    ".pdf",
    ".loom",
    ".out",
    ".toc",
    ".lof",
    ".lot",
    ".synctex.gz",
    ".synctex",
    ".fls",
    ".bcf",
    ".blg",
)


def fresh(source: Path, folder: Path, stem: str) -> Path:
    """A copy of a document's folder, or of its one file, in `folder`, without what an earlier compile of it left there."""
    if source.is_file():
        folder.mkdir(parents=True)
        shutil.copy(source, folder)
    else:
        shutil.copytree(source, folder, ignore=lambda d, names: [n for n in names if n in {stem + s for s in BUILT}])
    return folder


def compile_tex(
    folder: Path,
    stem: str,
    *,
    hooks: bool = True,
    runs: int = 1,
    synctex: bool = False,
    before: str = "",
    engine: str = "pdflatex",
) -> None:
    """Compile `folder/stem.tex` in place by `engine`, with an empty HOME and TEXMF trees beside the folder, shared by its siblings, and no TEXINPUTS; `before` is TeX run ahead of the hooks.

    Fails with TeX's first error where no PDF is made, so a missing package reads as one and not as an empty report.
    """
    assert PDFLATEX is not None
    home = folder.parent / "texhome"
    trees = {"TEXMFHOME": "texmf", "TEXMFVAR": "texmf-var", "TEXMFCONFIG": "texmf-config", "TEXMFLOCAL": "texmf-local"}
    for sub in trees.values():
        (home / sub).mkdir(parents=True, exist_ok=True)
    env = {"PATH": os.pathsep.join((str(Path(PDFLATEX).parent), "/usr/bin", "/bin")), "HOME": str(home)}
    env.update({var: str(home / sub) for var, sub in trees.items()})
    args = [f"-jobname={stem}", before + texreport.pretex() + "\\input{" + stem + "}"] if hooks else [f"{stem}.tex"]
    for _ in range(runs):
        cmd = [str(Path(PDFLATEX).with_name(engine)), "-interaction=nonstopmode", f"-synctex={int(synctex)}", *args]
        subprocess.run(cmd, cwd=folder, env=env, capture_output=True, timeout=600)
    if not (folder / f"{stem}.pdf").exists():
        log = folder / f"{stem}.log"
        errors = (
            [line for line in log.read_text(errors="replace").splitlines() if line.startswith("!")]
            if log.exists()
            else []
        )
        pytest.fail(f"{stem}.tex made no PDF: {errors[0] if errors else 'TeX logged no error'}", pytrace=False)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], Path]:
    """A synthetic document compiled twice with the hooks and SyncTeX, once a module: its folder."""
    done: dict[str, Path] = {}

    def build(stem: str) -> Path:
        if stem not in done:
            folder = fresh(DOCS / f"{stem}.tex", tmp_path_factory.mktemp("built") / stem, stem)
            compile_tex(folder, stem, runs=2, synctex=True)
            done[stem] = folder
        return done[stem]

    return build


def report(folder: Path, stem: str) -> texreport.Report:
    """The report the compile in `folder` wrote."""
    return texreport.read(folder / f"{stem}.loom")


def by_printed(rep: texreport.Report) -> dict[str, texreport.Result]:
    """The report's results by what their heads print (`Lemma 1.2`)."""
    return {r.printed: r for r in rep.results}


def against_the_pdf(
    folder: Path, stem: str, by_hand: set[str] | None = None
) -> tuple[Counter[tuple[int, str]], Counter[tuple[int, str]]]:
    """What the PDF prints as results and what the report says, each as (page, `Lemma 3.2`), proofs and hand-set heads left out."""
    pdf = Counter((page, head) for page, head, _ in printed(folder / f"{stem}.pdf") if head not in (by_hand or set()))
    rep = Counter(
        (r.start.page if r.start else 0, r.printed) for r in report(folder, stem).results if r.name != "Proof"
    )
    return pdf, rep


def unchanged(source: Path, folder: Path, stem: str, runs: int, engine: str = "pdflatex") -> list[int]:
    """The pages whose glyphs differ between `folder`, a fresh copy of `source` compiled `runs` times with the hooks, and another fresh copy compiled as often without them.

    Both start with no auxiliary files and read the same ones at every run, which the hooks leave as they would be; a PDF compared with a compile that read a later run's `.aux` differs wherever a reference or the contents changed.
    """
    plain = fresh(source, folder.with_name(folder.name + "-plain"), stem)
    compile_tex(plain, stem, hooks=False, runs=runs, engine=engine)
    with_hooks, without = glyphs(folder / f"{stem}.pdf"), glyphs(plain / f"{stem}.pdf")
    assert len(with_hooks) == len(without), "as many pages"
    return [i + 1 for i, (a, b) in enumerate(zip(with_hooks, without, strict=True)) if a != b]


SYNTHETIC = ["amsart", "thmtools", "llncs", "ntheorem", "article", "unchanged", "sections", "lyx", "labels", "thmmarks"]


@pytest.mark.parametrize("stem", SYNTHETIC)
def test_every_result_the_pdf_prints_is_reported_with_its_name_number_and_page(
    built: Callable[[str], Path], stem: str
) -> None:
    pdf, rep = against_the_pdf(built(stem), stem)
    assert pdf and rep == pdf


@pytest.mark.parametrize("stem", SYNTHETIC)
def test_the_hooks_change_nothing_on_the_page(built: Callable[[str], Path], stem: str) -> None:
    assert unchanged(DOCS / f"{stem}.tex", built(stem), stem, runs=2) == []


@pytest.mark.skipif(shutil.which("lualatex") is None, reason="lualatex is not installed")
@pytest.mark.parametrize("name", [*SYNTHETIC, *PAPERS] if os.environ.get("LOOM_LUALATEX") else ["unchanged"])
def test_the_hooks_change_nothing_on_the_page_under_lualatex(name: str, tmp_path: Path) -> None:
    """Before a release, every document and every paper at hand, from `loom/`: `LOOM_LUALATEX=1 uv run pytest tests/test_texreport.py -k lualatex`."""
    source = DOCS / f"{name}.tex" if name in SYNTHETIC else paper(name)
    if source is None:
        pytest.skip(f"no copy of {name}")
    stem = name if name in SYNTHETIC else PAPERS[name][0].removesuffix(".tex")
    folder = fresh(source, tmp_path / name, stem)
    compile_tex(folder, stem, runs=2, engine="lualatex")
    assert unchanged(source, folder, stem, runs=2, engine="lualatex") == []


def test_a_paper_with_ntheorem_s_marks_compiles_without_an_error(built: Callable[[str], Path]) -> None:
    """Where the glue a statement ends in is lost, ntheorem's mark goes into the statement's display on the second run, an error that stops loom's compile."""
    log = (built("thmmarks") / "thmmarks.log").read_text(errors="replace")
    assert [line for line in log.splitlines() if line.startswith("!")] == []


def test_a_starred_result_whose_name_writes_out_its_number_is_read_with_it(built: Callable[[str], Path]) -> None:
    results = {r.env: r for r in report(built("amsart"), "amsart").results}
    assert (results["mainthm"].name, results["mainthm"].number) == ("Theorem", "1.3")
    assert (results["Petersson"].name, results["Petersson"].number) == ("Lemma", "4")
    assert results["Petersson"].note == "Petersson trace formula, [knuth]"
    assert (results["namedthm"].name, results["namedthm"].number) == ("Theorem", "A")  # a wrapper's inner environment
    assert (results["remark"].name, results["remark"].number) == ("Remark", "")


def test_every_sectioning_command_tex_ran_is_reported_with_the_number_it_printed(
    built: Callable[[str], Path],
) -> None:
    rep = report(built("sections"), "sections")
    assert [(s.name, s.line, s.number) for s in rep.sections] == [
        ("section", 6, "1"),
        ("subsection", 8, "1.1"),
        ("paragraph", 13, ""),  # below the depth that numbers
        ("section", 14, ""),  # starred
        ("section", 20, "2"),  # the one in \iffalse is not reported
        ("section", 22, "A"),  # in the appendix
    ]


@pytest.mark.parametrize("stem", ["amsart", "sections"])
def test_the_page_s_height_is_the_pdf_page_s_whatever_paper_the_class_sets(
    built: Callable[[str], Path], stem: str
) -> None:
    import pypdfium2 as pdfium

    folder = built(stem)
    doc = pdfium.PdfDocument(folder / f"{stem}.pdf")
    try:
        assert abs(report(folder, stem).block[0] - doc[0].get_height()) < 0.01  # SyncTeX's heights are taken from it
    finally:
        doc.close()


def test_a_label_names_its_result_and_not_an_equation_or_item_inside_it(built: Callable[[str], Path]) -> None:
    rep = report(built("amsart"), "amsart")
    lemma = by_printed(rep)["Lemma 1.2"]
    assert lemma.labels == ["lem:b"]  # inside a group of its own
    assert rep.target("eq:ab") is lemma and rep.target("it:one") is lemma
    assert by_printed(rep)["Theorem A"].labels == ["thm:A"]
    assert by_printed(rep)["Lemma 2.1"].labels == ["lem:display"]


#: What a reference to each label of the third turn of `labels.tex` prints, and, below, as hyperref's and cleveref's names have it.
PRINTED = {
    "section": "Section 3",
    "subsection": "Section 3.1",
    "starred": "Notation and names",
    "aside": "Aside",
    "alone": "Section 3.1",
    "inside": "(9)",
    "align": "(10)",
    "tag": "(\\(\\star\\))",
    "gather": "(11)",
    "multline": "(12)",
    "footnote": "Footnote 3",
    "figure": "Figure 3",
    "table": "Table 3",
    "item": "Item 2",
    "step": "Step 2",
    "part": "Step 2(a)",
}


@pytest.mark.parametrize(
    "load, called",
    [
        ("", {}),
        ("\\usepackage{hyperref}", {"subsection": "Subsection 3.1", "alone": "Subsection 3.1"}),
        ("\\usepackage{cleveref}", {}),
        ("\\usepackage{hyperref,cleveref}", {}),
        (
            "\\usepackage{cleveref}\\crefname{figure}{plate}{plates}",
            {"figure": "Plate 3"},
        ),
        ("\\usepackage{showkeys}", {}),
    ],
    ids=["plain", "hyperref", "cleveref", "both", "crefname", "showkeys"],
)
def test_every_label_is_reported_once_with_what_a_reference_prints_and_its_place_and_moves_nothing(
    load: str, called: dict[str, str], tmp_path: Path
) -> None:
    (tmp_path / "labels.tex").write_text(
        (DOCS / "labels.tex").read_text().replace("\\newtheorem", load + "\n\\newtheorem", 1)
    )
    folder = fresh(tmp_path / "labels.tex", tmp_path / "a" / "labels", "labels")
    compile_tex(folder, "labels", runs=2, synctex=True)
    rep = report(folder, "labels")
    printed = {key.removesuffix("-3"): s.printed for key, s in rep.spots.items() if key.endswith("-3")}
    assert {k: printed[k] for k in PRINTED} == PRINTED | called
    raw = (folder / "labels.loom").read_text().splitlines()
    marked = Counter(x.split("|")[3] for x in raw if x.startswith("mark|"))
    written = re.findall(r"\\newlabel\{([^{}@]+)\}", (folder / "labels.aux").read_text())
    assert marked == Counter(written) and marked["twice"] == 2
    assert sum(x.startswith("at|") for x in raw) == sum(marked.values())
    assert "lemma-3" not in rep.spots and rep.target("lemma-3") is not None
    assert all(s.place is not None for s in rep.spots.values())
    assert (rep.spots["top"].printed, rep.spots["before"].printed) == ("", "Before")  # under no number yet
    assert rep.spots["twice"].printed.startswith("(")  # the last of two, as \\ref prints it
    assert (rep.spots["section-3"].title, rep.spots["aside-3"].title) == ("Walks in \\(\\Gamma\\)", "Aside")
    for n, page in enumerate(glyphs(folder / "labels.pdf"), start=1):  # a heading's label stands just under its words
        for at in re.finditer(r"(\d)\s*Walks in", "".join(c for c, _ in page)):
            under = rep.spots[f"section-{at[1]}"].place
            assert under is not None and under.page == n and 0 < page[at.start()][1][1] - under.y < 30
    assert unchanged(tmp_path / "labels.tex", folder, "labels", runs=2) == []


def test_a_class_whose_sections_tex_reports_none_of_has_their_labels_called_sections_still(tmp_path: Path) -> None:
    (tmp_path / "koma.loom").write_text("loom|1\nmark|0|section|one|||1\nmark|0|custom|two|||7\n")
    spots = texreport.read(tmp_path / "koma.loom").spots
    assert [s.printed for s in spots.values()] == ["Section 1", "7"]


def test_a_title_is_told_as_it_prints_and_a_formula_in_it_as_written(tmp_path: Path) -> None:
    title = "``Fuchs'' \\& Euler's 5\\% --- pages 1--2 of $f'' \\& a--b$"
    (tmp_path / "t.loom").write_text(f"loom|1\nsection|1|t.tex|1|section\ntitle|1|{title}\n")
    assert (
        texreport.read(tmp_path / "t.loom").sections[0].title
        == "“Fuchs” & Euler’s 5% — pages 1–2 of \\(f'' \\& a--b\\)"
    )


def test_the_first_item_s_label_in_lemma_1_is_not_taken_for_the_lemma_s(tmp_path: Path) -> None:
    (tmp_path / "item.tex").write_text(
        "\\documentclass{article}\\usepackage{amsthm}\\newtheorem{lemma}{Lemma}\\begin{document}\n"
        "\\begin{lemma}\\label{lem}\n\\begin{enumerate}\\item\\label{one} x\\end{enumerate}\n\\end{lemma}\n\\end{document}\n"
    )
    compile_tex(tmp_path, "item")
    rep = report(tmp_path, "item")
    assert rep.results[0].labels == ["lem"] and {k: s.printed for k, s in rep.spots.items()} == {"one": "Item 1"}


def test_a_latex_without_the_label_hook_compiles_as_it_did_and_reports_no_spot(tmp_path: Path) -> None:
    folder = fresh(DOCS / "labels.tex", tmp_path / "old", "labels")
    compile_tex(folder, "labels", before="\\RequirePackage[2022-11-01]{latexrelease}")
    log = (folder / "labels.log").read_text(errors="replace")
    assert not [x for x in log.splitlines() if x.startswith("!")]
    rep = report(folder, "labels")
    assert rep.spots == {} and rep.labels["section-1"].value == "1" and len(rep.results) == 8


def test_what_iffalse_hides_is_not_reported(built: Callable[[str], Path]) -> None:
    rep = report(built("amsart"), "amsart")
    assert "lem:hidden" not in rep.labels
    assert [r.printed for r in rep.results if r.env == "lemma"] == ["Lemma 1.2", "Lemma 2.1"]


def test_a_statement_opening_with_a_display_or_empty_is_placed_on_its_head(built: Callable[[str], Path]) -> None:
    results = report(built("amsart"), "amsart").results
    display, empty = results[-2], results[-1]
    assert display.printed == "Lemma 2.1" and display.start is not None and display.stop is not None
    assert display.start.y > display.stop.y
    assert empty.printed == "Remark" and empty.start is not None and empty.stop is not None


def test_references_citations_uses_lean_and_todos_are_reported_where_they_stand(built: Callable[[str], Path]) -> None:
    rep = report(built("amsart"), "amsart")
    theorem, lemma = by_printed(rep)["Theorem 1.1"], by_printed(rep)["Lemma 1.2"]
    within = [(ref.kind, ref.keys, ref.text, ref.line) for ref in rep.references if ref.result == theorem.id]
    assert within == [
        ("todo", (), "say which x", 17),
        ("uses", ("lem:b",), "", 17),
        ("lean", ("Widget.self_eq",), "", 18),
    ]
    kinds = [(ref.kind, ref.keys) for ref in rep.references if ref.result == lemma.id]
    assert kinds == [("ref", ("thm:a",)), ("xref", ("thm:a",)), ("cite", ("knuth", "lamport")), ("ref", ("eq:ab",))]
    assert [rep.target(key) for _, (key, *_) in kinds[:2]] == [theorem, theorem]
    assert rep.provided == []  # amsart.tex defines \uses and \lean


def test_lean_and_uses_a_paper_leaves_undefined_are_defined_by_the_hooks_and_reported(tmp_path: Path) -> None:
    text = "\\documentclass{article}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n\\begin{lemma}\\label{a}\nA. \\lean{A.a, A.b}\n\\end{lemma}\n\\begin{lemma}\nB, by \\uses{a}.\n\\end{lemma}\n\\end{document}\n"  # fmt: skip
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "lean.tex").write_text(text)
    compile_tex(tmp_path / "doc", "lean")
    rep = report(tmp_path / "doc", "lean")
    assert rep.provided == ["lean", "uses"] and [r.printed for r in rep.results] == ["Lemma 1", "Lemma 2"]
    assert [(r.kind, r.keys, r.result) for r in rep.references] == [("lean", ("A.a", "A.b"), 1), ("uses", ("a",), 2)]


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("thmtools", [("cite", ("knuth",)), ("cite", ("lamport",)), ("cite", ("knuth",)), ("ref", ("thm:main",))]),
        (
            "article",
            [("cite", ("knuth",)), ("cite", ("lamport",)), ("xref", ("thm:a",)), ("ref", ("thm:a",)), ("todo", ())],
        ),
    ],
)
def test_natbib_biblatex_and_hyperref_references_are_reported(
    built: Callable[[str], Path], stem: str, expected: list[tuple[str, tuple[str, ...]]]
) -> None:
    rep = report(built(stem), stem)
    assert [(ref.kind, ref.keys) for ref in rep.references] == expected


def test_a_citation_s_last_note_is_reported_as_its_locator(built: Callable[[str], Path], tmp_path: Path) -> None:
    """natbib's `\\citep[see][p.~2]{key}` gives its second note, a lone note is the locator, and a citation with none gives ''; biblatex's alike."""
    rep = report(built("article"), "article")
    assert [(ref.keys, ref.text) for ref in rep.references if ref.kind == "cite"] == [
        (("knuth",), ""),
        (("lamport",), "p.~2"),
    ]
    text = "\\documentclass{article}\n\\begin{document}\nAs \\cite[Lemma~2.1]{k} and \\cite[see][Thm. 3]{k}.\n\\begin{thebibliography}{9}\\bibitem{k} K.\\end{thebibliography}\n\\end{document}\n"
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "cites.tex").write_text(text)
    compile_tex(tmp_path / "doc", "cites")
    assert [ref.text for ref in report(tmp_path / "doc", "cites").references] == ["Lemma~2.1", "Thm. 3"]


def test_a_paper_defining_todo_itself_has_its_todo_reported_with_its_text(built: Callable[[str], Path]) -> None:
    rep = report(built("article"), "article")
    assert [(ref.text, ref.result) for ref in rep.references if ref.kind == "todo"] == [
        ("a gap", by_printed(rep)["Proposition 1.2"].id)
    ]


def test_a_classs_own_theorems_are_learnt_at_their_first_use(built: Callable[[str], Path]) -> None:
    rep = report(built("llncs"), "llncs")
    printed = [r.printed for r in rep.results]
    assert printed == ["Theorem 1", "Lemma 1", "Observation 1", "Fact", "Proof"]  # llncs's proof is a theorem
    assert {"theorem", "lemma", "observation", "fact"} <= set(rep.environments)
    assert by_printed(rep)["Lemma 1"].note == "Key" and by_printed(rep)["Fact"].note == "Folklore"


def test_a_name_a_macro_sets_is_reported_as_the_head_prints_it(built: Callable[[str], Path]) -> None:
    """LyX names each theorem `\\protect\\lemmaname`, the macro its preamble provides, under `\\newtheorem*` and a `\\newtheoremstyle` too."""
    rep = report(built("lyx"), "lyx")
    assert [r.printed for r in rep.results] == ["Theorem 1.1", "Lemma 2.1", "Remark", "Conjecture 2.2"]
    assert by_printed(rep)["Conjecture 2.2"].note == "Widget"


def test_a_name_set_for_each_of_babel_s_languages_is_reported_in_the_one_in_force(tmp_path: Path) -> None:
    text = (
        "\\documentclass[french,ngerman]{article}\n\\usepackage[utf8]{inputenc}\n\\usepackage{amsthm}\n"
        "\\newtheorem{thm}{\\protect\\theoremname}\n\\newtheorem{lem}[thm]{\\protect\\lemmaname}\n"
        "\\newtheorem{defn}[thm]{\\protect\\definitionname}\n\\usepackage{babel}\n"
        "\\addto\\captionsngerman{\\renewcommand{\\lemmaname}{Hilfssatz}\\renewcommand{\\theoremname}{Satz}}\n"
        "\\addto\\captionsfrench{\\renewcommand{\\lemmaname}{Lemme}\\renewcommand{\\theoremname}{Théorème}}\n"
        "\\addto\\captionsfrench{\\renewcommand{\\definitionname}{D\\'efinition}}\n"  # an 8-bit file's é, as TeX reads it
        "\\providecommand{\\lemmaname}{Lemma}\\providecommand{\\theoremname}{Theorem}\\providecommand{\\definitionname}{Definition}\n"
        "\\begin{document}\n\\begin{thm}A.\\end{thm}\n\\begin{lem}B.\\end{lem}\n"
        "\\selectlanguage{french}\n\\begin{thm}C.\\end{thm}\n\\begin{lem}D.\\end{lem}\n\\begin{defn}E.\\end{defn}\n\\end{document}\n"
    )
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "babel.tex").write_text(text, encoding="utf-8")
    compile_tex(tmp_path / "doc", "babel")
    rep = report(tmp_path / "doc", "babel")
    assert [r.printed for r in rep.results] == ["Satz 1", "Hilfssatz 2", "Théorème 3", "Lemme 4", "Définition 5"]


def test_a_style_that_prints_no_number_reports_none(built: Callable[[str], Path]) -> None:
    rep = report(built("ntheorem"), "ntheorem")
    assert [r.printed for r in rep.results] == ["Theorem 1.1", "Fact", "Definition 1.2", "Lemma 1.3"]
    assert by_printed(rep)["Definition 1.2"].note == "Widget"


def test_references_printed_a_run_behind_their_labels_are_stale(tmp_path: Path) -> None:
    folder = tmp_path / "doc"
    folder.mkdir()
    shutil.copy(DOCS / "amsart.tex", folder)
    compile_tex(folder, "amsart")
    # the first run prints ?? for each; a display's label takes its number after the hooks see it, so a reference to it is never judged
    assert {ref.keys[0] for ref in report(folder, "amsart").stale} == {"thm:a", "lem:b", "it:one"}
    compile_tex(folder, "amsart")
    assert report(folder, "amsart").stale == []
    source = (folder / "amsart.tex").read_text()
    (folder / "amsart.tex").write_text(
        source.replace("\\section{One}\n", "\\section{One}\n\\begin{lemma}New.\\end{lemma}\n")
    )
    compile_tex(folder, "amsart")
    rep = report(folder, "amsart")
    assert by_printed(rep)["Theorem 1.2"].labels == ["thm:a"]  # its own number is this run's
    assert {(ref.keys[0], ref.printed) for ref in rep.stale} == {("thm:a", "1.1"), ("lem:b", "1.2")}


def test_synctex_gives_the_source_line_of_a_point_on_the_page(built: Callable[[str], Path]) -> None:
    rep = report(built("amsart"), "amsart")
    lemma = by_printed(rep)["Lemma 1.2"]
    assert lemma.start is not None
    assert rep.line_at(lemma.start.page, lemma.start.x + 300, lemma.start.y + 2) == ("amsart.tex", 26)
    display = by_printed(rep)["Lemma 2.1"]
    assert display.start is not None and display.stop is not None
    assert rep.line_at(display.start.page, display.start.x + 200, (display.start.y + display.stop.y) / 2) == (
        "amsart.tex",
        49,
    )


def test_synctex_gives_the_place_on_the_page_of_a_source_line(built: Callable[[str], Path]) -> None:
    folder = built("amsart")
    rep = report(folder, "amsart")
    lemma = by_printed(rep)["Lemma 1.2"]
    assert lemma.start is not None
    page, y = rep.place_of(str(folder / "amsart.tex"), 26) or (0, 0.0)
    assert page == lemma.start.page and abs(y - lemma.start.y) < 15
    assert rep.place_of(str(folder / "amsart.tex"), 1) is None  # the preamble sets nothing
    assert rep.place_of(str(folder / "elsewhere.tex"), 26) is None


def test_the_hooks_load_from_a_path_with_spaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spaced = tmp_path / "a folder" / "texreport.tex"
    spaced.parent.mkdir()
    shutil.copy(texreport.HOOKS, spaced)
    monkeypatch.setattr(texreport, "HOOKS", spaced)
    monkeypatch.setattr(texreport.pretex, "__defaults__", (spaced,))
    folder = tmp_path / "doc"
    folder.mkdir()
    shutil.copy(DOCS / "llncs.tex", folder)
    compile_tex(folder, "llncs")
    assert [r.printed for r in report(folder, "llncs").results][:2] == ["Theorem 1", "Lemma 1"]


def test_a_compile_that_makes_no_pdf_fails_with_texs_error(tmp_path: Path) -> None:
    folder = tmp_path / "doc"
    folder.mkdir()
    (folder / "missing.tex").write_text(
        "\\documentclass{article}\\usepackage{loom-absent}\\begin{document}x\\end{document}\n"
    )
    with pytest.raises(
        pytest.fail.Exception, match=r"missing\.tex made no PDF: ! LaTeX Error: File `loom-absent\.sty' not found"
    ):
        compile_tex(folder, "missing")


def paper(name: str) -> Path | None:
    """A copy of the paper: under `$LOOM_PAPERS`, else in the main checkout's `tests/fixtures/`; None where neither holds one."""
    roots = [Path(os.environ["LOOM_PAPERS"])] if os.environ.get("LOOM_PAPERS") else []
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=DOCS, capture_output=True, text=True
    )
    if common.returncode == 0:
        roots.append(Path(common.stdout.strip()).parent / "tests" / "fixtures")
    return next((root / name for root in roots if (root / name / PAPERS[name][0]).exists()), None)


@pytest.mark.parametrize("name", list(PAPERS))
def test_on_a_real_paper_every_printed_result_is_reported_and_the_page_is_unchanged(name: str, tmp_path: Path) -> None:
    source = paper(name)
    if source is None:
        pytest.skip(f"no copy of {name}")
    main, by_hand = PAPERS[name]
    stem = main.removesuffix(".tex")
    # twice, as a build does: a head that prints a \ref shows ?? on a first run, where the report already has its value
    folder = fresh(source, tmp_path / name, stem)
    compile_tex(folder, stem, runs=2)
    pdf, rep = against_the_pdf(folder, stem, by_hand)
    assert pdf and rep == pdf
    assert unchanged(source, folder, stem, runs=2) == []
