"""Between the PDF and its source (`loom.pdfmap`): a selection mapped to the LaTeX it came from, and a record's words found again on the page.

The compile here is written by hand: a one-page PDF whose lines of text stand where its report places two lemmas, and the source they came from. The real paper is compiled with latexmk as `loom serve` compiles it, in an isolated TeX tree, where a copy is at hand (`test_texreport.paper`).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from conftest import needs_tex
from loom import markup, pdfmap, records, texreport
from loom.tex import Build
from test_serve import PT
from test_texreport import paper

sys.path.insert(0, str(Path(__file__).parent / "tools" / "selection"))
import score  # noqa: E402

SOURCE = r"""\documentclass{amsart}
\newtheorem{lemma}{Lemma}
\newcommand{\cX}{\mathcal{X}}
\begin{document}
\begin{lemma}\label{cycle}
Every finite graph with minimum degree three contains an even cycle.
\end{lemma}
\begin{lemma}
Let \(G\) act on \(\cX\) and let \(e:S\to G\) be its unit section, so
\[ G\times X \to X \]
is an action of \(G\) on \(X\), as in \cite{rom}.
\end{lemma}
\end{document}
"""
#: The page's lines, (x, baseline, text) in PDF points, as TeX set the two lemmas: an arrow printed as `!`, as old-arrows' fonts carry it, `\327` the times sign, and a superscript the source does not hold.
LINES = [
    (72, 700, "Lemma 1. Every finite graph with minimum degree three contains"),
    (72, 688, "an even cycle."),
    (72, 660, "Lemma 2. Let G act on X and let e : S ! G be its unit section, so"),
    (200, 640, "G \\327 X"),
    (227, 644, "T"),
    (234, 640, "! X"),
    (72, 620, "is an action of G on X, as in [Rom05]."),
]


def tiny_pdf(lines: list[tuple[float, float, str]]) -> bytes:
    """A letter page with each line of text in 10 pt Helvetica at its place."""
    text = " ".join(f"BT /F1 10 Tf {x} {y} Td ({s}) Tj ET" for x, y, s in lines)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
    ]
    out, at = "%PDF-1.4\n", []
    for i, o in enumerate(objects):
        at.append(len(out))
        out += f"{i + 1} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{n:010d} 00000 n \n" for n in at)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def sp(pt: float) -> str:
    return str(round(pt * PT))


REPORT = "\n".join(
    [
        "loom|1",
        "env|lemma",
        "|".join(["page", sp(792), sp(72), sp(468), sp(72), sp(648)]),
        "begin|1|0|./main.tex|5|lemma",
        "head|1|1|1",
        "number|1|1",
        "name|1|Lemma",
        "label|1|./main.tex|5|cycle|1",
        f"pos|b|1|1|{sp(72)}|{sp(700)}",
        "end|1|7",
        f"pos|e|1|1|{sp(72)}|{sp(684)}",
        "begin|2|0|./main.tex|8|lemma",
        "head|2|1|2",
        "number|2|2",
        "name|2|Lemma",
        f"pos|b|2|1|{sp(72)}|{sp(660)}",
        "end|2|12",
        f"pos|e|2|1|{sp(72)}|{sp(616)}",
    ]
)


@pytest.fixture
def out(tmp_path: Path) -> Path:
    """A build's output as a compile leaves it: the PDF, its report, and the source it read."""
    root, out = tmp_path / "quilt", tmp_path / "out"
    (out / ".sources").mkdir(parents=True)
    root.mkdir()
    for folder in (root, out / ".sources"):
        (folder / "main.tex").write_text(SOURCE, encoding="utf-8")
    (out / "main.loom").write_text(REPORT, encoding="utf-8")
    (out / "main.pdf").write_bytes(tiny_pdf(LINES))
    return out


def compiled(out: Path) -> records.Compiled:
    got = records.compiled(out, "main.tex")
    assert got is not None and len(got.results) == 2
    return got


def selected(out: Path, start: str, end: str, after: str = "") -> tuple[float, float, str]:
    """A drag on the page from `start`, after `after`, to the end of `end`: its middle and its text."""
    page = score.read_pages(out / "main.pdf")[0]
    a = page.text.find(start, page.text.find(after) + len(after) if after else 0)
    b = page.text.find(end, a) + len(end)
    assert 0 <= a < b
    text, x, y = score.drag(page, a, b)
    return x, y, text


def quote(now: records.Compiled, got: pdfmap.Picked | None) -> str:
    assert got is not None and got.span is not None
    return now.results[got.statement].text[got.span[0] : got.span[1]]


def test_source_tokens_read_as_the_page_prints_them() -> None:
    known = {"cX": "\\mathcal{X}", "Aut": "\\operatorname{Aut}", "pair": ["(#1,#2)", 2]}
    got = [t for t, _, _ in pdfmap.tokens(r"Let \(e:S\to G\) act on \(\cX\), \cite{rom}\label{x} \Aut", known) if t]
    assert got == ["let", "e", ":", "s", "→", "g", "act", "o", "n", "x", ",", "aut"]
    # glyphs a formula runs together on the page, a broken word, and an accent compare as their source does
    want = ["x", "t", "'", "α", "t", "romagny", "finite", "etale", "embedded"]
    assert pdfmap.printed("XT′ αt Romagny ﬁnite étale em\x02\r\nbedded") == want
    assert [t for t, _, _ in pdfmap.tokens(r"X^{T'} \alpha_t Romagny finite \'etale embedded") if t] == want


def test_the_page_s_words_are_read_with_their_boxes(out: Path) -> None:
    words = pdfmap.pages((out / "main.pdf").read_bytes())
    assert len(words) == 1
    texts = [w.text for w in words[0]]
    assert texts[:3] == ["Lemma", "1.", "Every"] and "×" in texts
    cycle = words[0][texts.index("cycle.")]
    assert cycle.box[0] > 72 and cycle.box[1] < 688 < cycle.box[3]
    assert pdfmap.pages(b"%PDF 1 not a PDF") == []


def test_a_selection_maps_to_whole_latex_in_the_result_that_holds_it(out: Path) -> None:
    now = compiled(out)
    known = {"cX": "\\mathcal{X}"}
    assert (
        quote(now, pdfmap.pick(now.results, now.report, 1, *selected(out, "minimum", "three")))
        == "minimum degree three"
    )
    # words cut out of formulas take the formulas whole, the arrow printed as ! read as \to
    got = pdfmap.pick(now.results, now.report, 1, *selected(out, "act", "unit", "Lemma 2."), known)
    assert quote(now, got) == r"act on \(\cX\) and let \(e:S\to G\) be its unit"
    # glyphs inside a display take the display whole
    got = pdfmap.pick(now.results, now.report, 1, *selected(out, "×", "X", "section, so"))
    assert got is not None and got.display and quote(now, got) == r"\[ G\times X \to X \]"
    # a citation its brackets show was taken is taken whole
    got = pdfmap.pick(now.results, now.report, 1, *selected(out, "as in", "]."))
    assert quote(now, got) == r"as in \cite{rom}"
    # the head TeX printed asks nothing of the source
    assert (
        quote(now, pdfmap.pick(now.results, now.report, 1, *selected(out, "Lemma 1.", "graph"))) == "Every finite graph"
    )


def test_a_selection_matching_nothing_falls_back_to_its_result_and_one_outside_every_result_to_none(out: Path) -> None:
    now = compiled(out)
    got = pdfmap.pick(now.results, now.report, 1, 300, 662, "Zq Wv")
    assert got == pdfmap.Picked(1, None)
    assert pdfmap.pick(now.results, now.report, 1, 300, 400, "minimum degree") is None
    assert pdfmap.pick(now.results, now.report, 2, 300, 700, "minimum degree") is None


def test_equal_runs_are_told_apart_by_synctex_s_line(out: Path) -> None:
    now = compiled(out)
    text = now.results[1].text
    assert text.count(" on ") == 2

    class Synced(texreport.Report):
        def line_at(self, page: int, x: float, y: float) -> tuple[str, int] | None:
            return ("/stage/main.tex", 9 if y > 650 else 11)

    synced = Synced(**vars(now.report))
    first, second = (pdfmap.pick(now.results, synced, 1, 100, y, "on") for y in (662, 621))
    assert first is not None and first.span is not None and first.span[0] == text.index(" on ") + 1
    assert second is not None and second.span is not None and second.span[0] == text.rindex(" on ") + 1


def test_a_span_is_drawn_on_its_words_one_box_a_line_and_glyphs_between_its_ends_with_it(out: Path) -> None:
    now = compiled(out)
    words = pdfmap.pages((out / "main.pdf").read_bytes())
    lemma = now.results[0]
    assert lemma.report is not None
    held = pdfmap.region(lemma.report, now.report.block, words)
    assert [words[0][i].text for _, i in held][:3] == ["Lemma", "1.", "Every"] and len(held) == 13
    at = lemma.text.index("an even cycle")
    [(page, left, bottom, right, top)] = pdfmap.boxes(lemma.text, (at, at + 13), words, held)
    assert page == 1 and 70 < left < 75 and bottom < 688 < top and right < 150
    at = lemma.text.index("three contains an")
    assert [b[0] for b in pdfmap.boxes(lemma.text, (at, at + 17), words, held)] == [1, 1]
    # a span whose own glyphs match nothing, \to printed as !, is drawn on what stands between the words either side
    action = now.results[1]
    assert action.report is not None
    held = pdfmap.region(action.report, now.report.block, words)
    arrow = action.text.index(r"\to X \]")
    [(_, left, bottom, right, top)] = pdfmap.boxes(action.text, (arrow, arrow + 3), words, held)
    assert left < 236 < right < 250 and bottom < 640 < top
    # a display's line is one box, its superscript with it
    display = action.text.index(r"\[")
    [(_, left, bottom, right, top)] = pdfmap.boxes(action.text, (display, action.text.index(r"\]") + 2), words, held)
    assert left < 205 and right > 240 and bottom < 640 < top


@needs_tex
def test_on_relloc_selections_map_to_source_as_v002_measured(tmp_path: Path) -> None:
    source = paper("relloc")
    if source is None:
        pytest.skip("no copy of relloc")
    quilt = tmp_path / "relloc"
    shutil.copytree(source, quilt)
    build = Build(quilt, "draft3.tex")
    assert build.compile().ok
    now = records.compiled(build.out, "draft3.tex")
    assert now is not None
    pages = score.read_pages(build.pdf)
    known = markup.macros(quilt, build.inputs())
    assert "loc" in known
    chosen = score.chosen(now, pages, known)
    assert [name for name, ok, _ in chosen if not ok] == []
    swept = score.sweep(now, pages, 1, known)
    assert len(swept) >= 25 and sum(right for _, right, _, _, _ in swept) >= len(swept) - 3
    assert sum(fair for _, _, fair, _, _ in swept) >= len(swept) - 1
    # each chosen selection's source drawn back covers the words selected
    words = pdfmap.pages(build.pdf.read_bytes())
    lemma = next(r for r in now.results if r.report is not None and r.report.printed == "Theorem 4.4")
    assert lemma.report is not None and lemma.report.start is not None
    at = lemma.text.index("For all")
    held = pdfmap.region(lemma.report, now.report.block, words)
    drawn = pdfmap.boxes(lemma.text, (at, at + 7), words, held, known)
    assert len(drawn) == 1 and drawn[0][0] == lemma.report.start.page
    assert abs(drawn[0][2] - lemma.report.start.y) < 12
