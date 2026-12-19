"""A Markdown file rendered for the viewer, every page rebuilt from the allowlist, and the quilt's macros for MathJax."""

from __future__ import annotations

from pathlib import Path

from conftest import unplaced
from loom import allow, markup

LISTED = {"notes/a.md", "notes/b.org", "notes/c.html", "notes/fig.png", "notes/data.csv", "paper/macros.sty", "top.md"}


def clean(html: str, page: str = "notes/a.md") -> str:
    return allow.clean(html, page, LISTED)


def test_what_could_run_or_dress_as_the_viewer_is_written_out_as_text_or_dropped() -> None:
    out = clean(
        '<div onclick="go()" style="color:red" class="outline env" id="x1" data-secret="1">a<script>alert(1)</script>'
        '<style>body{}</style><iframe src="https://example.org"></iframe><svg onload="go()"></svg></div>'
    )
    assert out.startswith('<div class="m-outline m-env" data-anchor="x1">a&lt;script&gt;alert(1)&lt;/script&gt;')
    for gone in ("onclick", "style=", "data-secret", "<script", "<style", "<iframe", "<svg"):
        assert gone not in out
    assert (
        clean('<p data-line="7" data-why="outside" title="t">x</p>')
        == '<p data-line="7" data-why="outside" title="t">x</p>'
    )
    assert clean('<p data-line="seven" data-why="anything">x</p>') == "<p>x</p>"


def test_a_link_opens_a_file_of_the_quilt_or_the_web_and_anything_else_keeps_only_its_words() -> None:
    assert (
        clean('<a href="b.org#one">b</a>')
        == '<a href="notes/b.org#one" data-path="notes/b.org" data-fragment="one">b</a>'
    )
    assert clean('<a href="../top.md">t</a>') == '<a href="top.md" data-path="top.md">t</a>'
    assert clean('<a href="/notes/b.org">r</a>') == '<a href="notes/b.org" data-path="notes/b.org">r</a>'
    assert clean('<a href="#here">h</a>') == '<a href="#here" data-fragment="here">h</a>'
    chart = 'href="notes/c.html?k=1&amp;m=a%20b#top" data-path="notes/c.html" data-state="?k=1&amp;m=a%20b#top"'
    assert f"<a {chart} data-fragment" in clean('<a data-state="?x" href="c.html?k=1&amp;m=a%20b#top">c</a>')
    assert clean('<a href="b.org?k=1">b</a>') == '<a href="notes/b.org" data-path="notes/b.org">b</a>'
    for said in ("page=13", "page=0", "page=13&zoom=2", "page=x", "nameddest=a"):
        held = f' data-fragment="{said}"' if said in ("page=13", "page=0") else ""
        sent = said.replace("&", "&amp;")
        got = allow.clean(f'<a href="../refs/b.pdf#{sent}">b</a>', "notes/a.org", {"refs/b.pdf"})
        assert got == f'<a href="refs/b.pdf#{sent}" data-path="refs/b.pdf"{held}>b</a>'
    assert "data-fragment" not in clean('<a href="b.org#page=13">b</a>')
    assert clean('<a href="https://example.org/x">w</a>') == (
        '<a href="https://example.org/x" target="_blank" rel="noopener noreferrer">w</a>'
    )
    refused = {
        "../../outside.md": "outside",
        "/etc/passwd": "missing",
        "//example.org/x": "outside",
        "/../x.md": "outside",
        "~/notes/x.org": "outside",
        "gone.md": "missing",
        "javascript:alert(1)": "scheme",
        " jav\tascript:alert(1)": "scheme",
        "file:///Users/someone/x.org": "scheme",
    }
    for href, why in refused.items():
        assert (
            clean(f'<a href="{href}" class="c">x <em>y</em></a>')
            == f'<span class="m-refused" data-why="{why}">x <em>y</em></span>'
        )


def test_an_image_of_the_quilt_is_served_by_loom_and_one_on_the_web_or_outside_is_its_words() -> None:
    assert clean('<img src="fig.png" alt="a figure">') == '<img src="/api/file?path=notes%2Ffig.png" alt="a figure">'
    assert clean('<img src="data:image/png;base64,AAAA">') == '<img src="data:image/png;base64,AAAA">'
    assert (
        clean('<img src="https://example.org/t.png" alt="tracked">')
        == '<span class="m-refused" data-why="web">tracked</span>'
    )
    assert clean('<img src="data.csv" alt="d">') == '<span class="m-refused" data-why="missing">d</span>'
    assert clean('<img src="../../x.png" alt="o">') == '<span class="m-refused" data-why="outside">o</span>'


def test_markdown_keeps_its_mathematics_for_mathjax_and_dollars_that_are_money_as_words() -> None:
    html = markup.markdown(
        "It costs $5 and $10, while $a_i b_i$ and \\(x_1 * y_2\\) are maths.\n\n$$\n\\sum_i a_i\n$$\n\n"
        "\\begin{align}\na &= b \\\\\nc &= d\n\\end{align}\n"
    )
    assert "It costs $5 and $10, while" in html
    assert '<span class="math">\\(a_i b_i\\)</span>' in html and '<span class="math">\\(x_1 * y_2\\)</span>' in html
    assert '<div class="math" data-line="3">\\[\n\\sum_i a_i\n\\]</div>' in html
    assert "\\begin{align}\na &amp;= b \\\\\nc &amp;= d\n\\end{align}" in html
    assert "<em>" not in html


def test_a_display_inside_a_paragraph_across_lines_or_in_a_list_is_a_display_and_code_keeps_its_dollars() -> None:
    html = clean(
        markup.markdown(
            "Suppose the price follows $$ dS_t = \\sigma\\, dW_t , $$ and orders arrive.\n\n"
            "Then\n$$\nS_T = S_0 + \\sigma W_T\n$$\nholds.\n\n$$x = 1$$\n\n"
            "- an item $$ y = 2 $$ ends\n\n"
            "Inline $a$ and \\(b\\) stay, `$$c$$` is code.\n\n```\n$$d$$\n```\n"
        )
    )
    display = '<span class="m-math m-display">'
    assert f"follows {display}\\[ dS_t = \\sigma\\, dW_t , \\]</span> and orders" in html
    assert f"Then\n{display}\\[\nS_T = S_0 + \\sigma W_T\n\\]</span>\nholds." in html
    assert '<div class="m-math" data-line="9">\\[x = 1\\]</div>' in html
    assert f'<li data-line="11">an item {display}\\[ y = 2 \\]</span> ends</li>' in html
    assert '<span class="m-math">\\(a\\)</span> and <span class="m-math">\\(b\\)</span>' in html
    assert "<code>$$c$$</code>" in html and '<code data-line="15">$$d$$\n</code>' in html
    assert "$$" not in html.replace("<code>$$c$$</code>", "").replace("$$d$$", "")


def test_each_markdown_block_carries_the_line_it_begins_on_and_a_heading_its_anchor() -> None:
    html = markup.markdown(
        "---\ntitle: x\n---\n# One\n\nA paragraph\nof two lines.\n\n- a\n- b\n\n| x | y |\n|---|---|\n| 1 | 2 |\n"
    )
    assert '<h1 id="one" data-line="4">One</h1>' in html
    assert '<p data-line="6">A paragraph' in html and "title: x" not in html
    assert '<ul data-line="9">' in html and '<li data-line="10">' in html
    assert '<table data-line="12">' in html


def test_a_markdown_file_renders_rebuilt_from_the_allowlist(tmp_path: Path) -> None:
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes/a.md").write_text(
        '# A\n\nSee [b](b.org) and [away](../../x.md).\n\n<div onclick="x()">raw <b>bold</b></div>\n', encoding="utf-8"
    )
    page = markup.render(tmp_path, "notes/a.md", LISTED)
    assert page.why is None and page.html is not None
    assert '<h1 data-anchor="a" data-line="1">A</h1>' in unplaced(page.html)
    assert '<a href="notes/b.org" data-path="notes/b.org">b</a>' in unplaced(page.html)
    assert '<span class="m-refused" data-why="outside">away</span>' in unplaced(page.html)
    assert "<div>raw <b>bold</b></div>" in unplaced(page.html)


def test_the_quilt_s_macros_come_from_its_style_files_for_mathjax(tmp_path: Path) -> None:
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper/macros.sty").write_text(
        "\\newcommand{\\RR}{\\mathbb{R}} % the reals\n"
        "\\newcommand{\\norm}[1]{\\lVert #1\\rVert}\n"
        "\\DeclareMathOperator*{\\argmax}{arg\\,max}\n"
        "\\DeclareMathOperator{\\Spec}{Spec}\n"
        "\\def\\eps{\\varepsilon}\n"
        "% \\newcommand{\\hidden}{x}\n"
        "\\makeatletter\n",
        encoding="utf-8",
    )
    (tmp_path / "late.sty").write_text("\\renewcommand{\\RR}{\\mathbf{R}}\n", encoding="utf-8")
    assert markup.macros(tmp_path, ["paper/macros.sty", "late.sty", "notes/a.md"]) == {
        "RR": "\\mathbb{R}",
        "norm": ["\\lVert #1\\rVert", 1],
        "argmax": "\\operatorname*{arg\\,max}",
        "Spec": "\\operatorname{Spec}",
        "eps": "\\varepsilon",
    }  # paper/macros.sty sorts after late.sty, so its \\RR stands


def test_a_document_s_macros_are_its_preamble_s_and_its_inputs_and_another_s_are_not(tmp_path: Path) -> None:
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper/main.tex").write_text(
        "\\documentclass{article}\n\\usepackage{xspace}\n\\input{defs}\n"
        "\\newcommand{\\potE}{\\check{E}}\n"
        "\\newcommand\\pair[2][x]{\\langle #1,\n  #2\\rangle}\n"
        "\\renewcommand{\\RR}{\\mathbf{R}}\n"
        "\\providecommand{\\RR}{\\mathbb{Q}}\n"
        "\\def\\hom#1#2{\\mathrm{Hom}(#1, #2)}\n"
        "\\def\\delim#1.{#1}\n"
        "\\newcommand{\\eg}{e.g.\\xspace}\n"
        "\\newcommand{\\R}{\\ifmmode\\mathbb{R}\\else$\\mathbb{R}$\\fi}\n"
        "\\newcommand{\\equi}{\\iff}\n"
        "\\makeatletter\\newcommand{\\in@ner}{x}\\makeatother\n"
        "\\AtBeginDocument{\\newcommand{\\late}{y}}\n"
        "% \\newcommand{\\hidden}{z}\n"
        "\\begin{document}\n\\newcommand{\\body}{w}\n\\end{document}\n",
        encoding="utf-8",
    )
    (tmp_path / "paper/defs.tex").write_text("\\DeclareMathOperator{\\Ext}{Ext}\n", encoding="utf-8")
    (tmp_path / "paper/other.tex").write_text("\\documentclass{article}\n\\begin{document}\n\\end{document}\n")
    (tmp_path / "macros.sty").write_text("\\newcommand{\\RR}{\\mathbb{R}}\n", encoding="utf-8")
    listed = ["macros.sty", "paper/main.tex", "paper/defs.tex", "paper/other.tex"]
    assert markup.macros(tmp_path, listed, "paper/main.tex", {"paper/main.tex", "paper/defs.tex", "macros.sty"}) == {
        "RR": "\\mathbf{R}",
        "Ext": "\\operatorname{Ext}",
        "potE": "\\check{E}",
        "pair": ["\\langle #1,\n  #2\\rangle", 2, "x"],
        "hom": ["\\mathrm{Hom}(#1, #2)", 2],
        "eg": "e.g.",
        "equi": "\\iff",
    }
    assert markup.macros(tmp_path, listed, "paper/other.tex", {"paper/other.tex"}) == {"RR": "\\mathbb{R}"}
