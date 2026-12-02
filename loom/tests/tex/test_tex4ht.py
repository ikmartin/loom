"""TeX tier: a document's HTML made by TeX4ht (plan 0.29.2): it runs nothing a quilt carries, numbers every row of a display as amsmath does, stamps where each node begins and which label each reference prints, keeps the last good page when a run makes none, and nothing a document writes with `\\HCode` survives the normaliser."""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

from loom import fence
from loom.paths import document_build
from loom.render.normalise import normalise
from loom.tex import runner
from loom.tex.runner import EXTERNALS, compile_document
from loom.tex.tex4ht import _listed, compile_html, page_current, printed_contents
from tests.helpers import json_of, ok
from tests.unit._quilts import demo

DOC = r"""\documentclass{article}
\usepackage{amsmath,amsthm}
\numberwithin{equation}{section}
\newtheorem{lemma}[equation]{Lemma}
\begin{document}
\section{One}
\begin{lemma}\label{l1}First.\end{lemma}
\begin{align}
a&=b\label{r1}\\
c&=d\nonumber\\
e&=f\label{r3}
\end{align}
\begin{lemma}\label{l2}Second.\end{lemma}
\input{part}
See \ref{l1}, \ref{l2}, \eqref{r1} and \eqref{r3}.%s
\end{document}
"""
PART = "Text of the part.\n\\begin{lemma}\\label{l3}Third.\\end{lemma}\n"


def _quilt(q: Path, extra: str = "") -> Path:
    q.mkdir(parents=True, exist_ok=True)
    (q / "main.tex").write_text(DOC % extra, encoding="utf-8")
    (q / "part.tex").write_text(PART, encoding="utf-8")
    return q


def _html(q: Path, **kw):  # type: ignore[no-untyped-def]
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error
    return compile_html(
        q,
        "",
        "main.tex",
        q / ".loom/cache/tex/main/html",
        envs=["lemma", "proof"],
        seed=q / ".loom/cache/tex/main",
        **kw,
    )


@pytest.mark.tex
def test_every_row_and_every_reference_numbers_as_the_pdf_does_and_each_node_is_stamped(tmp_path: Path) -> None:
    q = _quilt(tmp_path / "q")
    res = _html(q)
    assert res.html is not None and res.passes == 1, res.first_error
    assert page_current(res.outdir)  # the page says how it was made, so a later fix to the run makes it again
    n = normalise(res.html.read_text(encoding="utf-8"))
    heads = re.findall(r"Lemma (\d+\.\d+)", n.html)
    assert heads == ["1.1", "1.4", "1.5"], heads  # two numbered rows between the first two
    refs = dict(re.findall(r'<a class="ref" data-label="([^"]+)" data-made="">\(?([\d.]+)\)?</a>', n.html))
    assert refs == {"l1": "1.1", "l2": "1.4", "r1": "1.2", "r3": "1.3"}, refs
    nodes = re.findall(r'<div class="node" data-env="lemma" data-file="([^"]*)" data-line="(\d+)">', n.html)
    assert nodes == [("", "7"), ("", "13"), ("part.tex", "2")], nodes


@pytest.mark.tex
def test_a_label_holding_html_s_own_characters_numbers_its_reference(tmp_path: Path) -> None:
    """arXiv 2009.07720 labels a lemma `Lem: properties of cX->B`: the label TeX4ht's stamp names is escaped, so its `>` ends no tag, the reference prints the number alone and names its label whole."""
    q = tmp_path / "q"
    q.mkdir()
    doc = DOC % ""
    doc = doc.replace("\\label{l2}", '\\label{l: X->B & "y" <z>}').replace("\\ref{l2}", '\\ref{l: X->B & "y" <z>}')
    (q / "main.tex").write_text(doc, encoding="utf-8")
    (q / "part.tex").write_text(PART, encoding="utf-8")
    res = _html(q)
    assert res.html is not None, res.first_error
    n = normalise(res.html.read_text(encoding="utf-8"))
    refs = dict(re.findall(r'<a class="ref" data-label="([^"]+)" data-made="">\(?([\d.]+)\)?</a>', n.html))
    assert refs == {"l1": "1.1", "l: X-&gt;B &amp; &quot;y&quot; &lt;z&gt;": "1.4", "r1": "1.2", "r3": "1.3"}, refs


@pytest.mark.tex
def test_nothing_a_quilt_carries_for_tex4ht_runs(tmp_path: Path) -> None:
    """A `.mk4` build file and a `.make4ht` configuration are Lua programs, and `tex4ht.env` names commands; the run removes all three from its copy."""
    marker = tmp_path / "ran"
    q = _quilt(tmp_path / "q")
    lua = f'os.execute("touch {marker}")\n'
    (q / "main.mk4").write_text(lua, encoding="utf-8")
    (q / ".make4ht").write_text(lua, encoding="utf-8")
    (q / "tex4ht.env").write_text(f"G.svg\nGtouch {marker}\n", encoding="utf-8")
    res = _html(q)
    assert res.html is not None, res.first_error
    assert not marker.exists()


@pytest.mark.tex
def test_html_a_document_writes_for_itself_is_neutralised(tmp_path: Path) -> None:
    # guarded as a document that writes HTML for itself is, since `\HCode` exists only under TeX4ht
    hostile = r"\ifdefined\HCode\HCode{<script>window.loomHostile=1</script><img src=x onerror=alert(2)><a href=javascript:alert(3)>go</a>}\fi"
    q = _quilt(tmp_path / "q", hostile)
    res = _html(q)
    assert res.html is not None, res.first_error
    raw = res.html.read_text(encoding="utf-8")
    assert "<script>window.loomHostile" in raw  # TeX4ht writes what it is told
    n = normalise(raw)
    assert "script" in n.dropped
    for gone in ("<script", "loomHostile", "onerror", "javascript:"):
        assert gone not in n.html


@pytest.mark.tex
def test_a_run_that_makes_no_page_leaves_the_last_good_one(tmp_path: Path) -> None:
    q = _quilt(tmp_path / "q")
    good = _html(q)
    assert good.html is not None
    page = good.html.read_text(encoding="utf-8")
    (q / "main.tex").write_text("\\documentclass{article}\\begin{document}\\input{nowhere}\n", encoding="utf-8")
    bad = compile_html(q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["lemma"], timeout=120)
    assert bad.html is None and not bad.ok
    assert (q / ".loom/cache/tex/main/html/main.html").read_text(encoding="utf-8") == page


#: A footnote sits at the foot of the PDF's page and at its mark on the page; the PDF's end-of-proof box has no text.
FOOTNOTE = "inner note"


def _plain(fragment: str) -> str:
    """A fragment's text as a reader reads it, each display set apart as one mark: MathJax typesets it, so its words are not compared."""
    t = re.sub(r'<div class="math display"[^>]*>.*?</div>', "⟦DISPLAY⟧", fragment, flags=re.S)
    t = re.sub(r"<(?:/p|/li|/dd|/dt|/div|/h\d|br|/tr|/td|/figcaption)[^>]*>", " ", t)
    return html.unescape(re.sub(r"<[^>]+>", "", t))


def _features(text: str) -> dict[str, str]:
    return {
        m.group(1): part[m.end() :]
        for part in re.split(r"(?=\bF\d\db?\b)", text)
        if (m := re.match(r"(F\d\db?)\b", part))
    }


def _squash(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for a, b in {
        "“": "''",
        "”": "''",
        "‘": "'",
        "’": "'",
        "``": "''",
        "–": "-",
        "—": "-",
        "--": "-",
        "\\(": "",
        "\\)": "",
        "$": "",
        "□": "",
    }.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", "", re.sub(r"\.\s*\.\s*\.", "…", s))


def census_score(pdf_text: str, fragment: str) -> tuple[set[str], set[str]]:
    """The census's features whose words the fragment shows as the PDF prints them (`pdftotext -layout`), and the rest.

    A display is judged by what follows it; two neighbours holding the same characters between them are both right, since a table set beside a feature's tag comes out of `pdftotext` in the order of its lines.
    """
    lines = [ln for ln in pdf_text.split("\n") if not re.fullmatch(r"\s*\d+\s*", ln) and FOOTNOTE not in ln]
    pdf = "\n".join(lines).replace("TEX", "TeX").replace("LATEX", "LaTeX").replace("LATeX", "LaTeX")
    expect, got = _features(pdf), _features(_plain(fragment.replace(FOOTNOTE, "")))
    said: dict[str, tuple[str, str]] = {}
    for k in sorted(expect):
        e, g = _squash(expect[k]), _squash(got.get(k, "∅"))
        if "⟦DISPLAY⟧" in g:
            after = g.rsplit("⟦DISPLAY⟧", 1)[1]
            e, g = (e[len(e) - len(after) :] if after else ""), after
        said[k] = (e, g)
    right = {k for k, (e, g) in said.items() if e == g}
    keys = sorted(said)
    for a, b in zip(keys, keys[1:], strict=False):
        if not {a, b} <= right and sorted(said[a][0] + said[b][0]) == sorted(said[a][1] + said[b][1]):
            right |= {a, b}
    return right, set(said) - right


@pytest.mark.tex
def test_the_census_reads_on_the_page_as_the_pdf_prints_it(tmp_path: Path) -> None:
    """Forty-two features a translator of LaTeX gets wrong (macros, counters, conditionals, lists, references, floats, tables, footnotes), each read in the fragment against the compiled PDF's words: at most one may differ, and today that is a custom item label TeX4ht drops."""
    if shutil.which("pdftotext") is None:
        pytest.skip("no pdftotext to read the PDF with")
    q = tmp_path / "q"
    q.mkdir()
    shutil.copy(Path(__file__).with_name("census.tex"), q / "census.tex")
    pdf = compile_document(q, "", "census.tex", q / ".loom/cache/tex/census")
    assert pdf.pdf is not None, pdf.first_error
    res = compile_html(
        q,
        "",
        "census.tex",
        q / ".loom/cache/tex/census/html",
        envs=["theorem", "defn", "proof"],
        seed=q / ".loom/cache/tex/census",
    )
    assert res.html is not None, res.first_error
    text = subprocess.run(
        ["pdftotext", "-layout", str(pdf.pdf), "-"], capture_output=True, text=True, check=True
    ).stdout
    right, wrong = census_score(text, normalise(res.html.read_text(encoding="utf-8")).html)
    assert len(right) + len(wrong) >= 42 and len(wrong) <= 1, sorted(wrong)


UNBALANCED = r"""\documentclass{article}
\usepackage{amsmath,amsthm}
\numberwithin{equation}{section}
\newtheorem{lemma}[equation]{Lemma}
\begin{document}
\section{One}
\begin{lemma}\label{l1}First.\end{lemma}
\begin{equation}\label{bad}
\begin{aligned} a &= \lambda^{c}d^n}\langle e\rangle^{f, \end{aligned}
\end{equation}
\begin{lemma}\label{l2}Second.\end{lemma}
See \ref{l2}.
\end{document}
"""


XR = r"""\documentclass{amsart}
\usepackage{amsthm}
\usepackage{xr-hyper}
\usepackage{hyperref}
\externaldocument[o-]{other}
\newtheorem{lemma}{Lemma}
\begin{document}
\begin{lemma}\label{l1}By Theorem~\ref{o-thm:a} of the other paper.\end{lemma}
\end{document}
"""


@pytest.mark.tex
def test_a_document_reading_another_s_labels_through_xr_makes_html_with_their_numbers(tmp_path: Path) -> None:
    """relloc's `examples.tex`: TeX4ht cannot read an external aux pdflatex wrote, so loom reads its labels, prefixed as xr prefixes them, into the run's own aux, and blanks xr on the stage."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(XR, encoding="utf-8")
    (q / "other.aux").write_text("\\relax\n\\newlabel{thm:a}{{2.3}{5}{Main}{theorem.2.3}{}}\n", encoding="utf-8")
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error
    res = compile_html(
        q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["lemma"], seed=q / ".loom/cache/tex/main"
    )
    assert res.html is not None and res.ok, res.first_error
    n = normalise(res.html.read_text(encoding="utf-8"))
    assert re.search(r'data-label="o-thm:a" data-made="">(?:<span[^>]*>)?2\.3<', n.html), n.html
    # the quilt's own file is untouched: only the stage was blanked
    assert "\\externaldocument[o-]{other}" in (q / "main.tex").read_text(encoding="utf-8")


FIRST = r"""\documentclass{article}
\begin{document}
\section{Zero}%s
\section{One}\label{sec:one}
\begin{equation}\label{eq:a}x=1\end{equation}
\end{document}
"""
SECOND = r"""\documentclass{article}
\usepackage{xr-hyper}
\usepackage{hyperref}
\input{setup}
\begin{document}
See Section~\ref{sec:one} and equation~(\ref{eq:a}).
\end{document}
"""


def _two_documents(tmp_path: Path) -> tuple[Path, str]:
    """A quilt with `first/first.tex` and `second/second.tex`, the second reading the first's numbers through a file it inputs, which names the first's `.aux` in its compile folder by its full path, as relloc's examples do; and that file's text."""
    q = demo(tmp_path)
    (q / "first").mkdir()
    (q / "first/first.tex").write_text(FIRST % "", encoding="utf-8")
    (q / "second").mkdir()
    setup = f"\\externaldocument{{{q / document_build('first/first.tex')}/first}}\n"
    (q / "second/setup.tex").write_text(setup, encoding="utf-8")
    (q / "second/second.tex").write_text(SECOND, encoding="utf-8")
    return q, setup


def _printed(pdf: Path, log: Path) -> str:
    """What the PDF prints, where pdftotext is here to read it; else '' once the log shows every reference resolved."""
    text = log.read_text(encoding="utf-8", errors="replace")
    assert "No file" not in text and not re.search(r"Reference .* undefined", text), text
    if shutil.which("pdftotext") is None:
        return ""
    return subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True).stdout


@pytest.mark.tex
def test_a_document_reads_another_s_numbers_from_its_compile_folder_by_its_full_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """relloc's examples: the second document names the first's `.aux` in its compile folder by its full path, which the fence keeps a run from where it is up, so the compile is given a copy of it and every reference resolves; the person's file is left as it was. latexmk records the copy as a source, and a change to the first document's numbers reaches the second's next compile."""
    q, setup = _two_documents(tmp_path)
    ok("compile", "first/first.tex", cwd=q)
    ok("compile", "second/second.tex", cwd=q)
    out = q / document_build("second/second.tex")
    printed = _printed(out / "second.pdf", out / "second.log")
    assert not printed or "See Section 2 and equation (1)." in printed, printed
    assert (q / "second/setup.tex").read_text(encoding="utf-8") == setup
    copy = f"{EXTERNALS}/{Path(document_build('first/first.tex')).name}/first.aux"
    assert f'"{copy}"' in (out / "second.fdb_latexmk").read_text(encoding="utf-8")
    (q / "first/first.tex").write_text(FIRST % "\\section{Half}", encoding="utf-8")
    ok("compile", "first/first.tex", cwd=q)
    ok("compile", "second/second.tex", cwd=q)
    printed = _printed(out / "second.pdf", out / "second.log")
    assert not printed or "See Section 3 and equation (1)." in printed, printed
    if fence.state() is None:
        # where the fence is up, the same compile given no copy reads no labels: the fence is what the copy answers
        monkeypatch.setattr(runner, "stage_externals", lambda *args: None)
        res = compile_document(q, "second", "second/second.tex", tmp_path / "bare")
        assert res.pdf is not None and len(res.unread) == 1, res.unread


@pytest.mark.tex
def test_an_external_aux_that_does_not_exist_is_said_by_the_compile_and_as_a_problem_until_it_does(
    tmp_path: Path,
) -> None:
    """The second document compiled before the first: xr finds no `.aux` and TeX says only "No file" in the log, so `loom compile` says it first among the warnings, with the document to compile first, and lint has it as a problem on the document until a compile reads it."""
    q, _ = _two_documents(tmp_path)
    said = f"\\externaldocument names {document_build('first/first.tex')}/first.aux, which does not exist, so the references into it print ??; compile first/first.tex first"
    report = json_of("compile", "second/second.tex", "--json", cwd=q)
    assert report["warnings"][0] == said, report

    def unread() -> list[dict]:  # type: ignore[type-arg]
        found = json_of("lint", "--json", cwd=q)["diagnostics"]
        return [d for d in found if d["code"] == "loom:compile-external-unread"]

    (d,) = unread()
    assert (d["severity"], d["class"], d["keys"], d["locations"]) == ("warning", "latex", ["second/second.tex"], [])
    assert d["message"] == f"second/second.tex read no labels from another document: {said}"
    ok("compile", "first/first.tex", cwd=q)
    ok("compile", "second/second.tex", cwd=q)
    assert unread() == []


@pytest.mark.tex
def test_a_display_whose_braces_do_not_balance_is_shown_as_written_and_the_rest_still_reads(tmp_path: Path) -> None:
    """3waveZKnew's case: an extra `}` a later missing one cancels, which pdflatex sets and TeX4ht's MathJax mode cannot read as one argument, so one display used to cost the whole document its page."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(UNBALANCED, encoding="utf-8")
    res = compile_html(q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["lemma", "proof"])
    assert res.html is not None, res.first_error
    assert [(r.file, r.line) for r in res.repaired] == [("main.tex", 8)]
    displays = {str(i): r.tex for i, r in enumerate(res.repaired)}
    n = normalise(res.html.read_text(encoding="utf-8"), displays)
    assert "\\lambda^{c}d^n}\\langle e\\rangle^{f," in html.unescape(n.html)
    # the display still stepped the counter it shares with the lemmas
    assert re.findall(r"Lemma (\d+\.\d+)", n.html) == ["1.1", "1.3"]
    assert re.findall(r'data-label="l2" data-made="">([\d.]+)</a>', n.html) == ["1.3"]
    on_disk = (q / ".loom/cache/tex/main/html/repaired.json").read_text(encoding="utf-8")
    assert '"line": 8' in on_disk


@pytest.mark.tex
def test_loom_compile_html_says_how_much_of_the_page_it_places(tmp_path: Path) -> None:
    """`loom compile --html` writes the page and the fragment rebuilt from it beside the PDF, and counts the nodes stamped against the scan's and the blocks placed in their files, the part's among them."""
    from tests.helpers import json_of

    q = _quilt(tmp_path / "q")
    (q / "config.toml").write_text('[quilt]\nname = "q"\nprefix = "qq"\nmain = "main.tex"\n', encoding="utf-8")
    data = json_of("compile", "main.tex", "--html", "--json", cwd=q)
    made = data["html"]
    html = f"{document_build('main.tex')}/html"
    assert made["made"] and made["outdir"] == f"{html}/", made
    assert (q / html / "main.html").is_file() and (q / html / "fragment.html").is_file()
    assert made["nodes"] == made["nodes_in_document"] == 3, made
    # the part's paragraph, and the master's after the part ends; a block of one word is too short to count
    assert made["blocks"] == made["exact"] == 2 and not made["unplaced"], made


@pytest.mark.tex
def test_a_document_is_read_from_its_html_and_an_edit_since_is_made_again_by_tex(
    tmp_path: Path,
) -> None:
    """The synthetic quilt's document, compiled with `--html` and built: its sections, inclusions, proofs, references and equation anchors are the dialect's around TeX's content, every block it places carries its offsets, and the whole validates; after an edit the page stays, with the edited statement made again by TeX and the lines after it where they now stand."""
    from tests.helpers import exits, ok

    repo = Path(__file__).resolve().parents[3]
    q = tmp_path / "q"
    shutil.copytree(repo / "loom/tests/quilts/synthetic", q)
    ok("compile", "drafting/main.tex", "--html", cwd=q)
    exits(1, "build", cwd=q)  # the synthetic quilt carries its intentional errors
    frag = (q / ".loom/cache/site/fragments/masters/drafting/main.html").read_text(encoding="utf-8")
    assert 'data-from="tex"' in frag
    assert re.findall(r'<section id="([^"]+)"', frag) == ["sy-0100", "sy-0200", "sy-0201", "sy-0300"]
    assert 'class="included" data-key="drafting/nodes/sy-0002.tex" data-file="drafting/nodes/sy-0002.tex"' in frag
    assert re.search(r'<details class="env env-proof"[^>]*data-of="sy-0002"', frag)
    # a reference to an equation names the anchor the equation carries
    eq = re.search(r'<a [^>]*class="ref ref-eq" data-target="([^"]+)"[^>]*href="#([^"]+)"', frag)
    assert eq is not None and f'id="{eq.group(2)}"' in frag
    assert len(re.findall(r'<p data-src="drafting/[^"]+:\d+:\d+"', frag)) >= 10
    # every picture is one the build publishes under svg/: the one TeX drew, and an included graphic
    pictures = re.findall(r'<img src="([^"]+)"', frag)
    assert len(pictures) == 2 and all(
        s.startswith("svg/") and (q / ".loom/cache/site" / s).is_file() for s in pictures
    ), pictures
    # a block's span takes in the citation it ends with, so the citation finds its own command and its postnote; the build makes a stub of the result it names, and the next build's fragment reaches it
    from loom.library.store import read

    exits(1, "build", cwd=q)
    node = (q / ".loom/cache/site/fragments/nodes/sy-000A.html").read_text(encoding="utf-8")
    cite = re.search(r'<span class="cite" data-citekey="Kre99"[^>]*>', node)
    assert cite is not None, node
    assert 'data-tex="\\cite[Theorem 2.1]{Kre99}"' in cite.group(0) and 'data-postnote="Theorem 2.1"' in cite.group(0)
    target = re.search(r'data-target="([^"]+)"', cite.group(0))
    assert re.search(r'data-at="\d+"', cite.group(0)) and target is not None, cite.group(0)
    stub = read(q, target.group(1))
    assert stub is not None and (stub.taxon, stub.number, stub.empty) == ("theorem", "2.1", True)
    assert "Kre99" in (q / ".loom/library/nodes" / f"{stub.source}.node").read_text(encoding="utf-8")
    # the paper formats set the title and heads by the document's class
    assert re.match(r'<h1 [^>]*data-documentclass="amsart"', frag)
    # each formula as the source writes it, which is what a quote copies, and not as TeX4ht writes it back
    sources = "".join(p.read_text(encoding="utf-8") for p in (q / "drafting").rglob("*.tex"))
    formulas = [html.unescape(f) for f in re.findall(r'<span class="math inline">\\\((.*?)\\\)</span>', frag)]
    assert formulas and all(f"${f}$" in sources or f"\\({f}\\)" in sources for f in formulas), [
        f for f in formulas if f"${f}$" not in sources and f"\\({f}\\)" not in sources
    ]
    validator = repo / "docs/specs/tools/validate-dialect.py"
    checked = subprocess.run(
        ["python3", str(validator), str(q / ".loom/cache/site/fragments")], capture_output=True, text=True
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    # an edit since the compile, two lines added above the statement and its title changed: the page stays, the statement is made again
    node = q / "drafting/nodes/sy-0002.tex"
    text = node.read_text(encoding="utf-8").replace("[Orbits]", "[Orbit classes]", 1)
    node.write_text("% added\n% lines\n" + text, encoding="utf-8")
    exits(1, "build", cwd=q)
    frag = (q / ".loom/cache/site/fragments/masters/drafting/main.html").read_text(encoding="utf-8")
    assert 'data-from="tex"' in frag
    lemma = (q / ".loom/cache/site/fragments/nodes/sy-0002.html").read_text(encoding="utf-8")
    assert '<span class="title">(Orbit classes)</span>' in lemma and "<pre" not in lemma
    # its proof, unchanged but two lines down, is the page's, with offsets into the file as it now stands
    shown = re.search(r'<details class="env env-proof"[^>]*data-src="drafting/nodes/sy-0002.tex:(\d+):(\d+)"', lemma)
    now = node.read_text(encoding="utf-8")
    assert shown is not None and now[int(shown.group(1)) :].startswith("\\begin{proof}")


CITED = r"""\documentclass{amsart}
\begin{document}
\section{One}
Logs are exploded \cite[Thm.~2]{Parker: log}.
\begin{thebibliography}{9}
\bibitem[Pa1]{Parker: log} B.~Parker, \emph{Log geometry and exploded manifolds}, 2012.
\end{thebibliography}
\end{document}
"""


@pytest.mark.tex
def test_a_citation_whose_key_holds_a_space_names_its_key(tmp_path: Path) -> None:
    """arXiv 2009.07720 cites `\\cite{Parker: log}`, whose entry TeX4ht anchors as `Parker__log`: the citation names the key the source cites, its command and its note."""
    from tests.helpers import exits, ok

    p = tmp_path / "p"
    p.mkdir()
    (p / "main.tex").write_text(CITED, encoding="utf-8")
    ok("init", str(tmp_path / "q"), "--from", str(p / "main.tex"), "--prefix", "ct", "--yes", cwd=tmp_path)
    q = tmp_path / "q"
    ok("compile", "main/main.tex", "--html", cwd=q)
    exits(0, "build", cwd=q)
    frag = (q / ".loom/cache/site/fragments/masters/main/main.html").read_text(encoding="utf-8")
    cite = re.search(r'<span class="cite"[^>]*>', frag)
    assert cite is not None, frag
    assert 'data-citekey="Parker: log"' in cite.group(0) and 'data-tex="\\cite[Thm.~2]{Parker: log}"' in cite.group(0)
    assert 'data-postnote="Thm.~2"' in cite.group(0), cite.group(0)


DRAWN = r"""\documentclass{amsart}
\usepackage{tikz}
\begin{document}
Before.
\begin{figure}[ht]
\begin{tikzpicture}
\draw[->] (0,0) -- (2,1) node[right] {$z_1$};
\draw (0,0) circle (0.5);
\end{tikzpicture}
\caption{A drawing.}
\end{figure}
\end{document}
"""


@pytest.mark.tex
def test_a_tikz_picture_on_the_page_draws_its_lines(tmp_path: Path) -> None:
    """relloc's `toric-examples.tex` draws its figures in TikZ: pgf draws as dvisvgm reads it, with no Ghostscript, so the picture holds its line, arrow and circle and not its labels alone."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(DRAWN, encoding="utf-8")
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error
    res = compile_html(
        q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["proof"], seed=q / ".loom/cache/tex/main"
    )
    assert res.html is not None, res.first_error
    [picture] = re.findall(r"src='([^']+\.svg)'", res.html.read_text(encoding="utf-8"))
    svg = (res.html.parent / picture).read_text(encoding="utf-8")
    assert len(re.findall(r"<path", re.sub(r"<defs>.*?</defs>", "", svg, flags=re.S))) >= 3, svg


COUNTED = r"""\documentclass{amsart}
\usepackage{amsmath}
\numberwithin{equation}{section}
\begin{document}
\section{One}
\begin{equation}
a = b
\end{equation}
\begin{equation}
c = d \notag
\end{equation}
\begin{equation}
\begin{split} e &= f \\ &= g \end{split} \label{e:split}
\end{equation}
\begin{align}
x &= \begin{cases} 1 \\ 2 \end{cases} \\
y &= z \notag \\
u &= v
\end{align}
\begin{multline}
p \\ q
\end{multline}
See \eqref{e:split}.
\end{document}
"""


@pytest.mark.tex
def test_every_numbered_display_carries_the_numbers_tex_printed_for_its_rows(tmp_path: Path) -> None:
    """relloc's `toric-examples.tex` prints (0.1) for an equation with no `\\label`, which no aux records: loom's configuration writes after each display the number TeX gave each row, '' for one it did not, and the normaliser carries them on the display; an `equation` holding `\\notag` steps nothing, so a later label prints what the PDF prints."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(COUNTED, encoding="utf-8")
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error
    res = compile_html(
        q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["proof"], seed=q / ".loom/cache/tex/main"
    )
    assert res.html is not None, res.first_error
    n = normalise(res.html.read_text(encoding="utf-8")).html
    printed = re.findall(r'<div class="math display"[^>]*?(?: data-printed="([^"]*)")?>', n)
    assert printed == ["1.1", "", "1.2", "1.3||1.4", "1.5"], printed
    assert re.findall(r'data-label="e:split" data-made="">([\d.]+)<', n) == ["1.2"], n


LISTED = r"""\documentclass{amsart}
\makeatletter
\newcommand{\hidefromtoc}[1]{\begingroup\renewcommand{\@tocwrite}[2]{}#1\endgroup}
\makeatother
\begin{document}
\tableofcontents
\section*{Preface}
Words.
\hidefromtoc{\subsection*{Hidden}}
\section{Intro}
Text.
\subsection{Sub}
More.
\addtocontents{toc}{\protect\setcounter{tocdepth}{1}}
\section{Two}
\subsection{Shallow}
End.
\end{document}
"""


@pytest.mark.tex
def test_the_contents_heading_holds_the_contents_the_pdf_prints(tmp_path: Path) -> None:
    """relloc's draft and arXiv 2009.07720 printed the heading "Contents" with nothing under it: TeX4ht fills a table of contents from what its last pass wrote, and a run seeded from the compile takes one pass. A document that prints one takes a second pass while the entries change, and keeps them beside the page for its next run, which takes one. TeX4ht lists what the PDF does not, and its entries are cut to the compile's `.toc`: the contents' own heading, a heading relloc hides with `\\hidefromtoc`, and one at a depth arXiv 2009.07720's `tocdepth` hides on the way."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(LISTED, encoding="utf-8")
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error

    def contents() -> tuple[int, list[str]]:
        res = compile_html(
            q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["proof"], seed=q / ".loom/cache/tex/main"
        )
        assert res.html is not None, res.first_error
        found = re.search(r'<p data-made="">(.*?)</p>', normalise(res.html.read_text(encoding="utf-8")).html, re.S)
        assert found is not None
        return res.passes, [" ".join(line.split()) for line in found.group(1).split("<br>") if line.strip()]

    listed = ["Preface", "1. Intro", "1.1. Sub", "2. Two"]
    assert contents() == (2, listed)
    assert contents() == (1, listed)
    # an edit that leaves the headings be takes one pass, a heading changed two
    (q / "main.tex").write_text(LISTED.replace("Words.", "Words.\\footnote{A note.}"), encoding="utf-8")
    assert contents() == (1, listed)
    (q / "main.tex").write_text(LISTED.replace("{Two}", "{Three}"), encoding="utf-8")
    assert contents() == (2, [*listed[:3], "2. Three"])


APPENDED = r"""\documentclass{amsart}
\begin{document}
\tableofcontents
\section{Intro}
Text.
\appendix
\section{Proofs}
More.
\subsection{Detail}
End.
\end{document}
"""


@pytest.mark.tex
def test_an_appendix_entry_in_the_contents_prints_its_name_as_the_pdf_does(tmp_path: Path) -> None:
    """arXiv 2009.07720's contents printed "A." where its PDF prints "Appendix A.": amsart's `.toc` names the appendix (`\\tocsection {Appendix}{A}{Proofs}`), TeX4ht's own entries only number it. An entry named already, as a pass cut short leaves the file, is named once."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(APPENDED, encoding="utf-8")
    pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
    assert pdf.pdf is not None, pdf.first_error
    res = compile_html(
        q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["proof"], seed=q / ".loom/cache/tex/main"
    )
    assert res.html is not None, res.first_error
    found = re.search(r'<p data-made="">(.*?)</p>', normalise(res.html.read_text(encoding="utf-8")).html, re.S)
    assert found is not None
    lines = [" ".join(line.split()) for line in found.group(1).split("<br>") if line.strip()]
    assert lines == ["1. Intro", "Appendix A. Proofs", "A.1. Detail"], lines
    toc = printed_contents((q / ".loom/cache/tex/main/main.toc").read_text(encoding="utf-8"))
    entries = (q / ".loom/cache/tex/main/html/main.4tc").read_bytes()
    once = _listed(entries, toc)
    assert b"{Appendix A}" in once and _listed(once, toc) == once


NOTED = r"""\documentclass{article}
\usepackage{hyperref}
\begin{document}
A word\footnote{The first note.} and another\footnote{The second.} here.
\end{document}
"""


@pytest.mark.tex
@pytest.mark.parametrize("seeded", [True, False])
def test_each_footnote_prints_its_mark_once_and_its_text_where_the_mark_is(tmp_path: Path, seeded: bool) -> None:
    """arXiv 2009.07720's 35 footnotes printed their marks twice, TeX's at the note's head beside the text's; and a run with no compile behind it, which takes a second pass, sent each note's text to a page of its own, lost."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "main.tex").write_text(NOTED, encoding="utf-8")
    seed = None
    if seeded:
        pdf = compile_document(q, "", "main.tex", q / ".loom/cache/tex/main")
        assert pdf.pdf is not None, pdf.first_error
        seed = q / ".loom/cache/tex/main"
    res = compile_html(q, "", "main.tex", q / ".loom/cache/tex/main/html", envs=["proof"], seed=seed)
    assert res.html is not None, res.first_error
    n = normalise(res.html.read_text(encoding="utf-8")).html
    marks = re.findall(r'<sup class="footnote-mark"[^>]*>(?:<sup>)?(\d)<', n)
    notes = re.findall(r'<span class="footnote" data-n="(\d)">(.*?)</span></span>', n)
    assert marks == ["1", "2"], n
    assert [(k, re.sub(r"<[^>]+>", "", t)) for k, t in notes] == [("1", "The first note."), ("2", "The second.")], n
    assert re.sub(r"<[^>]+>", "", n).split() == "A word1The first note. and another2The second. here.".split(), n
