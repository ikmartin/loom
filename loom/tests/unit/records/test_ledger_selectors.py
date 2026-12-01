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
