"""Ledger, snapshots, and selectors as units."""

from __future__ import annotations

from pathlib import Path

import pytest

from loom.records.ledger import AcceptRow, append_rows, latest_rows, read_ledger
from loom.records.selectors import Selector, find_quote, make_selector, project, resolve_selector
from loom.records.snapshots import read_snapshot, write_snapshot


def test_ledger_append_only_and_latest_row_wins(tmp_path: Path) -> None:
    r1 = AcceptRow(
        "rl-0004", "A", "2026-09-16T14:02:11Z", "sha256:1", "sha256:p", "drafting/main.tex", {"rl-0002": "sha256:2"}
    )
    append_rows(tmp_path, [r1])
    text = (tmp_path / ".loom" / "records" / "state.toml").read_text()
    assert text.startswith("# .loom/records/state.toml -- written by `loom accept`. Do not edit.\nschema = 1\n")
    assert '[[accept]]\nkey = "rl-0004"' in text and '[accept.closure]\n"rl-0002" = "sha256:2"' in text
    r2 = AcceptRow("rl-0004", "B", "2026-09-17T00:00:00Z", "sha256:9", "sha256:p", "drafting/main.tex", {})
    append_rows(tmp_path, [r2])
    rows = read_ledger(tmp_path)
    assert [r.author for r in rows] == ["A", "B"] and rows[0].closure == {"rl-0002": "sha256:2"}
    assert latest_rows(rows)["rl-0004"].text == "sha256:9"
    assert (tmp_path / ".loom" / "records" / "state.toml").read_text().count("[[accept]]") == 2


def test_snapshots_content_addressed_never_overwritten(tmp_path: Path) -> None:
    hist = tmp_path / ".loom" / "records" / "history"
    h1, w1 = write_snapshot(tmp_path, "a\n\n\n b  \n", hist)
    h2, w2 = write_snapshot(tmp_path, "a\n\n b\n", hist)
    assert h1 == h2 and w1 and not w2
    p = tmp_path / ".loom" / "records" / "history" / "texts" / (h1.split(":")[1] + ".tex")
    assert p.read_text() == "a\n\n b\n"
    p.write_text("tampered")
    write_snapshot(tmp_path, "a\n\n b\n", hist)
    assert p.read_text() == "tampered"  # never overwritten
    assert read_snapshot(tmp_path, h1, hist) == "tampered" and read_snapshot(tmp_path, "sha256:nope", hist) is None


def test_selector_resolution_unique_by_context_and_detached() -> None:
    text = "Let x be open. Then the inclusion is open by rigidity, and the inclusion is open again."
    sel = make_selector(text, "be open")
    assert sel.exact == "be open" and sel.prefix == "Let x " and sel.suffix.startswith(". Then")
    with pytest.raises(ValueError):
        make_selector(text, "inclusion is open")
    assert resolve_selector(text, sel) == (text.index("be open"), text.index("be open") + 7)
    ambiguous = Selector("inclusion is open", "and the ", " again")
    span = resolve_selector(text, ambiguous)
    assert span is not None and text[span[0] :].startswith("inclusion is open again")
    assert resolve_selector(text, Selector("vanished text")) is None
    assert resolve_selector("a  b\nc", Selector("a b c")) == (0, 6)
    assert find_quote("x  y", "x y") == [(0, 4)]


def test_a_quote_selected_on_the_page_finds_its_source() -> None:
    """A reader's selection brings math as `$tex$` and emphasis as plain words; the source says `\\(c\\)` and `\\emph{widget}`. The span found is still the source's, so the recorded quote is the source slice."""
    own = r"Let $\quiv$ be a quiver whose underlying graph has \(c\) connected components. A \emph{widget}~is a pair."
    [(a, b)] = find_quote(own, "underlying graph has $c$ connected")
    assert own[a:b] == r"underlying graph has \(c\) connected"
    [(a, b)] = find_quote(own, "A widget is a pair")
    assert own[a:b] == r"A \emph{widget}~is a pair"
    assert make_selector(own, "A widget is").exact == r"A \emph{widget}~is"
    assert find_quote(own, "a pear") == []


def test_a_selection_is_found_as_the_page_prints_it() -> None:
    """The 0.14 study (F5): the page prints `Ehrhart’s` and `[2, Theorem 3.2]`; the viewer quotes the second as its command, and the first must be found as printed."""
    src = "by Theorem~\\ref{sh-0009}. Ehrhart's theorem in the form of \\cite[Theorem 3.2]{Bellamy19} applies -- as ``stated''."
    quote = "by Theorem \\ref{sh-0009}. Ehrhart’s theorem in the form of \\cite[Theorem 3.2]{Bellamy19} applies – as “stated”."
    [(a, b)] = find_quote(src, quote)
    assert (a, b) == (0, len(src))
    assert make_selector(src, quote).exact == src
    # a quote typed from the source still matches, as before
    assert find_quote(src, "Ehrhart's theorem") == [
        (src.index("Ehrhart"), src.index("Ehrhart") + len("Ehrhart's theorem"))
    ]


def test_symbols_print_and_layout_commands_read_as_nothing() -> None:
    """The page prints `\\S` as §, and `\\noindent`, `\\vspace{..}` and `\\label{..}` as nothing; a selection carrying what the page shows still finds the source, and the span is the source's."""
    src = "\\noindent As in (\\S~3)\\label{x} we go\\vspace{2pt} on."
    [(a, b)] = find_quote(src, "As in (§ 3) we go on.")
    assert src[a:b] == "As in (\\S~3)\\label{x} we go\\vspace{2pt} on."
    assert project("\\noindent\\textbf{Problem 1:}")[0] == "Problem 1:"
    # the group after an argument-less layout command is no argument, and prints its words
    assert project("\\noindent{Convention (Gysin maps)} If")[0] == "Convention (Gysin maps) If"
    assert project("\\{x\\} \\& y")[0] == "{x} & y"  # an escaped brace is a character, not a group


def test_the_quotes_on_one_text_read_it_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every annotation on a block is placed in the same text: it is read as printed once, however many quotes are looked for in it, and the spans are the source's as before."""
    import loom.records.selectors as selectors

    own = "Let \\(q\\) be a \\emph{widget}~and " + " ".join(f"w{i}'s part" for i in range(40)) + "."
    read: list[str] = []
    real = selectors.project

    def counted(text: str) -> tuple[str, list[tuple[int, int]]]:
        read.append(text)
        return real(text)

    monkeypatch.setattr(selectors, "project", counted)
    for i in range(40):
        [(a, b)] = find_quote(own, f"w{i}’s part")
        assert own[a:b] == f"w{i}'s part"
    assert read.count(own) == 1


def test_an_accent_is_read_as_the_letter_it_prints() -> None:
    """A paragraph of 2009.07720 selected whole was refused: the page prints `étale` and `Argüz` where the source writes `\\'etale` and `Arg\\"uz`."""
    src = "is log \\'etale, by H\\\"ulya Arg\\\"{u}z, a gar\\c con and \\'\\i ndice."
    [(a, b)] = find_quote(src, "is log étale, by Hülya Argüz, a garçon and índice.")
    assert (a, b) == (0, len(src))
    assert project("\\'{e}\\`a\\^o\\~n\\=a\\.z\\u g\\v s\\H o\\k a\\r a")[0] == "éàôñāżğšőąå"
    # a command that only starts with an accent's letter is no accent
    assert project("\\under \\cdot \\vec \\Hom")[0] == "\\under \\cdot \\vec \\Hom"


def test_a_straight_double_quote_reads_as_the_closing_quote_tex_prints() -> None:
    src = 'what we called ``pre-nodal" log structures'
    assert find_quote(src, "what we called “pre-nodal” log structures") == [(0, len(src))]


def test_a_bare_group_and_the_spacing_round_it_print_nothing() -> None:
    """A source that keeps revisions in bare groups, `{we have $x$}`: the page prints the words alone."""
    src = "away from $0$, {we have $s=t$}. {Note that} it holds."
    [(a, b)] = find_quote(src, "away from $0$, we have $s=t$. Note that it holds.")
    assert src[a:b] == src


def test_a_footnote_is_read_where_its_mark_stands() -> None:
    """The page draws a footnote's words after its mark; the viewer leaves the mark out of a selection, and the spacing round the words is the page's."""
    src = "as in \\cite{a}.\\footnote{In \\cite{b}, maps are\nshown.} These models\nexist."
    [(a, b)] = find_quote(src, "as in \\cite{a}. In \\cite{b}, maps are shown. These models exist.")
    assert (a, b) == (0, len(src))


def test_a_comment_and_a_line_break_print_nothing_but_space() -> None:
    src = "records target data.\\\\[1ex]\n%\n\\textsc{Step~2. Lifting.}\nAccording % not printed\n to it"
    [(a, b)] = find_quote(src, "records target data. Step 2. Lifting. According to it")
    assert (a, b) == (0, len(src))
    assert project("a\\\\b\\\\*[2pt]c")[0] == "a b c"


def test_a_display_drawn_otherwise_or_as_a_picture_is_left_out_last() -> None:
    """An `equation` is quoted as `$$\\tag{2.1}…$$`, and a diagram drawn as a picture is not quoted at all; the words round them still find the paragraph."""
    src = (
        "such that\n\\begin{equation}\n\\label{e}\nx=y\n\\end{equation}\nholds. There is a diagram\n"
        "\\[\n\\xymatrix{A \\ar[r] & B}\n\\]\nwith all squares Cartesian.\\\\[1ex] Then $$z$$ ends."
    )
    quote = "such that $$\\tag{2.1}x=y$$ holds. There is a diagram with all squares Cartesian. Then $$z$$ ends."
    [(a, b)] = find_quote(src, quote)
    assert (a, b) == (0, len(src))
    # a display stands for a display, never for words, and the words round it must hold
    assert find_quote(src, "holds. $$q$$ There is") == []
    assert find_quote(src, "such that $$x=y$$ fails.") == []


def test_a_bibliography_entry_reads_as_the_page_prints_it() -> None:
    src = "\\bibitem[AC]{AC} D.~Abramovich: \\newblock \\emph{Stable maps}, \\href{https://arxiv.org/abs/1}{arXiv:1} and \\url{http://x.org/a_b}."
    [(a, b)] = find_quote(src, "[AC] D. Abramovich: Stable maps, arXiv:1 and http://x.org/a_b.")
    assert (a, b) == (0, len(src))


def test_an_address_reads_as_its_words() -> None:
    """amsart prints each author's address after the last section; the source writes it in the front matter, the document's own text."""
    src = "\\author{A. Author}\n\\address{\\tiny Department of Mathematics, The Univ.\\ of X,\\\\\n1 Road, USA}\n\\email{a@example.org}\n"
    [(a, b)] = find_quote(src, "Department of Mathematics, The Univ. of X, 1 Road, USA")
    assert src[a:b].startswith("Department") and src[a:b].endswith("USA")
