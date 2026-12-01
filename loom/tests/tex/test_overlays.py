"""TeX tier: a figure that writes labels over a graphic, as xfig's `.pspdftex` does, is drawn whole by TeX, graphic and labels in one picture, where TeX4ht drew the labels alone."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from loom.render.overlays import draw, is_overlay
from loom.tex.runner import compile_document
from tests.helpers import exits, ok

#: The graphic xfig exports beside the labels: a filled bar, 3cm by 1cm.
GRAPHIC = r"""\documentclass{article}
\usepackage[paperwidth=3cm,paperheight=1cm,margin=0pt]{geometry}
\pagestyle{empty}
\begin{document}\noindent\rule{3cm}{1cm}\end{document}
"""
#: What xfig's `pspdftex` export writes: the graphic in a picture of no size, then the labels in one the size of the figure.
OVERLAY = r"""\begin{picture}(0,0)%
\includegraphics{bar_pspdftex}%
\end{picture}%
\setlength{\unitlength}{4144sp}%
\begin{picture}(1345,448)(0,0)
\put(100,200){\makebox(0,0)[lb]{$x_0$}}%
\end{picture}%
"""
MAIN = r"""\documentclass{amsart}
\usepackage{graphicx}
\begin{document}
\section{One}
Before the figure.
\begin{figure}[ht]
\input{bar.pspdftex}
\caption{A bar.}
\end{figure}
After the figure.
\end{document}
"""


def _paper(at: Path) -> Path:
    at.mkdir(parents=True)
    (at / "bar.tex").write_text(GRAPHIC, encoding="utf-8")
    made = compile_document(at, "", "bar.tex", at / "out")
    assert made.pdf is not None, made.first_error
    shutil.copy(made.pdf, at / "bar_pspdftex.pdf")
    shutil.rmtree(at / "out")
    (at / "bar.tex").unlink()
    (at / "bar.pspdftex").write_text(OVERLAY, encoding="utf-8")
    (at / "main.tex").write_text(MAIN, encoding="utf-8")
    return at


def _shapes(svg: str) -> str:
    """An SVG pdftocairo made, without its glyph outlines and clip paths: what is left draws the figure's own shapes, if any."""
    svg = re.sub(r'<(g|symbol) id="glyph[^"]*"[^>]*>.*?</\1>', "", svg, flags=re.S)
    return re.sub(r"<clipPath\b.*?</clipPath>", "", svg, flags=re.S)


def _drawn(svg: str) -> bool:
    """Whether an SVG pdftocairo made draws a shape besides its glyphs, as the bar is: drawn in place, or kept in `<defs>` and `<use>`d, as cairo does a graphic painted as a group."""
    return re.search(r"<(path|rect|image|polygon|polyline|circle|ellipse|line)\b", _shapes(svg)) is not None


@pytest.mark.tex
@pytest.mark.skipif(shutil.which("pdftocairo") is None, reason="no pdftocairo to make the SVG")
def test_an_overlay_is_drawn_whole_and_the_page_shows_it(tmp_path: Path) -> None:
    p = _paper(tmp_path / "p")
    assert is_overlay(p, "bar.pspdftex") and not is_overlay(p, "main.tex")
    [svg] = draw(p, "", "\\documentclass{amsart}\n\\usepackage{graphicx}", ["bar.pspdftex"], tmp_path / "cache")
    assert svg is not None
    text = svg.read_text(encoding="utf-8")
    assert _drawn(text), _shapes(text)
    # the page: one picture where TeX4ht drew two, the drawing
    ok("init", str(tmp_path / "q"), "--from", str(p / "main.tex"), "--prefix", "ov", "--yes", cwd=tmp_path)
    q = tmp_path / "q"
    ok("compile", "main/main.tex", "--html", cwd=q)
    exits(0, "build", cwd=q)
    frag = (q / ".loom/cache/site/fragments/masters/main/main.html").read_text(encoding="utf-8")
    figure = re.search(r"<figure>(.*?)</figure>", frag, re.S)
    assert figure is not None, frag
    pictures = re.findall(r'<img src="([^"]+)"', figure.group(1))
    assert len(pictures) == 1, figure.group(1)
    text = (q / ".loom/cache/site" / pictures[0]).read_text(encoding="utf-8")
    assert _drawn(text), _shapes(text)


@pytest.mark.tex
@pytest.mark.skipif(shutil.which("pdftocairo") is None, reason="no pdftocairo to make the SVG")
def test_an_overlay_straight_inside_its_figure_is_drawn_too(tmp_path: Path) -> None:
    """arXiv 2009.07720's figures: TeX4ht sets the file's pictures straight inside the figure, no paragraph round them, and the drawing takes their place there too."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.scan.quilt import load_quilt
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "ov", "--yes", cwd=tmp_path)
    p = _paper(q / "drafting")
    assert p == q / "drafting"
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))
    page = (
        '<figure> <span class="loom-file" data-file="bar.pspdftex"></span><img src="main0x.svg" alt="PICT">'
        '<img src="main1x.svg" alt="PICT"><span class="loom-file-end"></span>'
        '<figcaption data-at=":7"><span class="number" data-made="">Figure 1: </span>A bar.</figcaption></figure>'
    )
    doc = DocumentHtml(renderer, renderer.owner("drafting/main.tex"), Page(page, {}, "", normalised=True))
    figure = re.search(r"<figure>(.*?)</figure>", doc.master_html(), re.S)
    assert figure is not None
    pictures = re.findall(r'<img src="([^"]+)"', figure.group(1))
    assert len(pictures) == 1, figure.group(1)
    text = (tmp_path / "s" / pictures[0].removeprefix("svg/")).read_text(encoding="utf-8")
    assert _drawn(text), _shapes(text)
