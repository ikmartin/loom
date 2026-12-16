"""Between the PDF and its source (`loom.pdfmap`): a selection mapped to the LaTeX it came from, and a record's words found again on the page; through the server, `/api/selection` and the boxes `/api/records` gives.

The compile here is written by hand: a one-page PDF whose lines of text stand where its report places two lemmas, and the source they came from. The real paper is compiled with latexmk as `loom serve` compiles it, in an isolated TeX tree, where a copy is at hand (`test_texreport.paper`).
"""

from __future__ import annotations

import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

from conftest import drawn, needs_tex, serving
from loom import markup, pdfmap, records, serve, texreport
from loom.serve import listen
from loom.tex import Build, Outcome
from test_serve import PT, _get, _post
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
    unit = now.unit(got.statement)
    assert unit is not None
    return unit.text[got.span[0] : got.span[1]]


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


def test_a_selection_begun_or_ended_inside_a_word_quotes_that_word_s_source(out: Path) -> None:
    now = compiled(out)
    words = pdfmap.pages((out / "main.pdf").read_bytes())
    for start, end, after, want in (
        ("inimum", "inimum", "", "minimum"),  # from inside a word to its end
        ("minim", "minim", "", "minimum"),  # from a word's start to inside it
        ("inimu", "inimu", "", "minimum"),  # within one word
        ("ite", "gra", "", "finite graph"),  # from inside one word into the next
        ("nit", "s", "its u", "unit section"),  # never a formula's letter elsewhere, `\(e:S\to G\)` for the "s"
        ("tion", "tion", "an ac", "action"),  # the end of "section" too, on the same line of source: where each prints
    ):
        got = pdfmap.pick(now.results, now.report, 1, *selected(out, start, end, after), words=words)
        assert quote(now, got) == want


def test_a_selection_matching_nothing_falls_back_to_its_result_and_one_outside_every_result_to_none(out: Path) -> None:
    now = compiled(out)
    got = pdfmap.pick(now.results, now.report, 1, 300, 662, "Zq Wv")
    assert got == pdfmap.Picked("1", None)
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


class Served:
    """A build whose output is the hand-written compile: the server reads its PDF and report and finds nothing to compile."""

    def __init__(self, out: Path) -> None:
        self.quilt, self.document, self.out = out.parent / "quilt", "main.tex", out
        self.pdf, self.report = out / "main.pdf", out / "main.loom"

    def files(self) -> dict[str, tuple[int, int]]:
        return {}

    def numbers(self) -> dict[str, str]:
        return {}

    def inputs(self) -> set[str]:
        return {"main.tex"}

    def compile(self, **how: object) -> Outcome:
        return Outcome(True, 0.0)

    def stop(self) -> None:
        pass


def test_the_server_maps_a_selection_and_draws_each_record_on_its_words(out: Path) -> None:
    session = serving(Served(out), poll=0.05, look=0.05)
    session.start()
    server = listen(session, out, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(path: str, body: dict[str, object], origin: str | None = f"http://127.0.0.1:{port}") -> tuple[int, dict]:
        status, answer = _post(port, path, json.dumps(body).encode(), origin)
        return status, json.loads(answer) if answer else {}

    try:
        x, y, text = selected(out, "an even", "cycle", "contains")
        status, got = post("/api/selection", {"document": "main.tex", "v": 1, "page": 1, "x": x, "y": y, "text": text})
        assert status == 200 and (got["result"], got["quote"], got["display"]) == (1, "an even cycle", False)
        assert (
            post("/api/selection", {"document": "main.tex", "v": 2, "page": 1, "x": x, "y": y, "text": text})[1][
                "error"
            ]
            == "stale-pdf"
        )
        # part of a word ending two words of one line of source, told apart by where each prints
        tx, ty, tion = selected(out, "tion", "tion", "an ac")
        assert (
            post("/api/selection", {"document": "main.tex", "v": 1, "page": 1, "x": tx, "y": ty, "text": tion})[1][
                "quote"
            ]
            == "action"
        )
        assert post("/api/selection", {"document": "main.tex", "v": 1, "page": 1})[0] == 400
        assert (
            post(
                "/api/selection",
                {"document": "main.tex", "v": 1, "page": 1, "x": x, "y": y, "text": text},
                "http://elsewhere.test",
            )[0]
            == 403
        )
        assert (
            post("/api/selection", {"document": "main.tex", "v": 1, "page": 1, "x": 300, "y": 400, "text": "x"})[1][
                "result"
            ]
            is None
        )
        assert (
            post(
                "/api/comments",
                {
                    "document": "main.tex",
                    "v": 1,
                    "result": 1,
                    "quote": got["quote"],
                    "span": got["span"],
                    "body": "Why?",
                },
            )[0]
            == 201
        )
        assert (
            post("/api/comments", {"document": "main.tex", "v": 1, "result": 2, "body": "The whole lemma."})[0] == 201
        )
        status, made = post(
            "/api/suggestions", {"document": "main.tex", "v": 1, "result": 2, "old": "unit section", "new": "identity"}
        )
        assert status == 201, made
        listed = json.loads(_get(port, "/api/records?document=main.tex&v=1")[2])
        quoted, whole = sorted(listed["comments"], key=lambda n: n["result"])
        assert quoted["now"] == "an even cycle" and len(quoted["boxes"]) == 1
        page, left, bottom, right, top = quoted["boxes"][0]
        assert page == 1 and bottom < 688 < top and left < 80
        assert whole["state"] == "whole" and whole["boxes"] == []
        [suggestion] = listed["suggestions"]
        assert suggestion["state"] == "placed" and [b[0] for b in suggestion["boxes"]] == [1]
        assert suggestion["boxes"][0][2] < 660 < suggestion["boxes"][0][4]
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


#: A document with prose before and after its sections' heads, and a proof.
PROSE = r"""\documentclass{amsart}
\newtheorem{lemma}{Lemma}
\begin{document}
Front words of the paper, before any section begins.

\section{Graphs}\label{sec:graphs}
Every graph here is finite and simple, and we say so once.
\begin{lemma}\label{cycle}
Every finite graph with minimum degree three contains an even cycle.
\end{lemma}
\begin{proof}
Take a longest path and look at the neighbours of its last vertex.
\end{proof}
\end{document}
"""


@needs_tex
def test_a_selection_in_a_proof_or_in_prose_maps_to_its_words_and_a_comment_there_is_drawn_on_them(
    tmp_path: Path,
) -> None:
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    (quilt / "main.tex").write_text(PROSE, encoding="utf-8")
    build = Build(quilt, "main.tex", carry=records.carry(quilt, "main.tex"))
    assert build.compile().ok
    served = Served(build.out)
    served.quilt = quilt  # the stand-in serves the compile just made, and compiles nothing more
    session = serving(served)
    session.start()
    try:
        page = score.read_pages(build.pdf)[0]
        for start, end, head, paragraph, quote in (
            ("longest", "neighbours", "the proof of Lemma 1", None, "longest path and look at the neighbours"),
            ("finite and", "simple", "Section 1 (Graphs)", 1, "finite and simple"),
            ("Front", "paper", "the front matter", 0, "Front words of the paper"),
        ):
            a = page.text.find(start)
            text, x, y = score.drag(page, a, page.text.find(end, a) + len(end))
            status, got = serve.selection(
                session, "/api/selection", {"document": "main.tex", "v": 1, "page": 1, "x": x, "y": y, "text": text}
            )
            assert status == 200 and (got["head"], got["paragraph"], got["quote"]) == (head, paragraph, quote)
            asked = {k: got[k] for k in ("result", "proof", "paragraph", "quote", "span")}
            status, made = serve.record(
                session, "/api/comments", {"document": "main.tex", "v": 1, **asked, "body": f"On {head}."}
            )
            assert status == 201, made
            [note] = [n for n in drawn(session)["comments"] if n["id"] == made["id"]]
            assert (note["state"], note["now"]) == ("placed", quote) and note["at"]["page"] == 1
            assert any(b[1] - 1 <= x <= b[3] + 1 and b[2] - 1 <= y <= b[4] + 1 for b in note["boxes"]), note["boxes"]
    finally:
        session.stop()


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
    # a selection begun or ended inside a word in Lemma 2.9 quotes that word, never the statement's `\(S\)`
    nice = next(r for r in now.results if r.report is not None and r.report.printed == "Lemma 2.9")
    assert nice.report is not None and nice.report.start is not None
    page = pages[nice.report.start.page - 1]
    at = page.text.index("locally noetherian scheme")
    for a, b, want in ((9, 18, "noetherian"), (8, 13, "noetherian"), (9, 15, "noetherian"), (3, 13, "locally noetherian"), (9, 20, "noetherian scheme")):  # fmt: skip
        text, x, y = score.drag(page, at + a, at + b)
        got = pdfmap.pick(now.results, now.report, nice.report.start.page, x, y, text, known)
        assert got is not None and got.statement == str(now.results.index(nice)), text
        assert quote(now, got) == want, text
    # each chosen selection's source drawn back covers the words selected
    words = pdfmap.pages(build.pdf.read_bytes())
    lemma = next(r for r in now.results if r.report is not None and r.report.printed == "Theorem 4.4")
    assert lemma.report is not None and lemma.report.start is not None
    at = lemma.text.index("For all")
    held = pdfmap.region(lemma.report, now.report.block, words)
    drawn = pdfmap.boxes(lemma.text, (at, at + 7), words, held, known)
    assert len(drawn) == 1 and drawn[0][0] == lemma.report.start.page
    assert abs(drawn[0][2] - lemma.report.start.y) < 12
