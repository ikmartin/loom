"""Displays set for the viewer's typesetter: numbered from the aux, labels gone, references their numbers."""

from __future__ import annotations

from loom.render.mathset import set_display
from loom.tex.aux import AuxNumber


def test_a_label_holding_braces_numbers_its_display_and_leaves_no_brace_behind() -> None:
    """arXiv 2009.07720 labels an equation `Eqn: morphism to LL_{N/S}`: the whole label names the display and its number, and the display's TeX keeps no stray brace of it."""
    numbers = {"Eqn: to LL_{N/S}": AuxNumber("4.10", 79), "Def: Q_{a b}^vee": AuxNumber("2.21", 37)}
    shown = set_display(
        "\\begin{equation}\\label{Eqn: to LL_{N/S}}\nx \\to y\n\\end{equation}", "equation", numbers, {}
    )
    assert (shown.label, shown.number) == ("Eqn: to LL_{N/S}", "4.10")
    assert shown.tex == "\\[\\tag{4.10}x \\to y\\]", shown.tex
    shown = set_display(
        "\\begin{equation*}\na = b \\eqref{Def: Q_{a b}^vee}\n\\end{equation*}", "equation*", numbers, {}
    )
    assert shown.tex == "\\[a = b \\text{(2.21)}\\]", shown.tex


def test_a_display_with_no_label_shows_the_number_tex_printed_for_each_row() -> None:
    """relloc's `toric-examples.tex` numbers an equation (0.1) with no `\\label`, which no aux records: the number TeX printed on the page rides on its `\\tag`, row by row in an `align`, where a row's label still wins and a row TeX did not number, or a `\\\\` inside a `cases`, takes none."""
    numbers = {"eq:b": AuxNumber("1.3", 2)}
    shown = set_display("\\begin{equation}\na = b\n\\end{equation}", "equation", numbers, {}, ["0.1"])
    assert shown.tex == "\\[\\tag{0.1}a = b\\]", shown.tex
    assert set_display("\\begin{equation}\na\n\\end{equation}", "equation", numbers, {}).tex == "\\[a\\]"
    assert set_display("\\begin{equation*}\na\n\\end{equation*}", "equation*", numbers, {}, ["0.1"]).tex == "\\[a\\]"
    raw = (
        "\\begin{align}\nx &= \\begin{cases} 1 \\\\ 2 \\end{cases} \\\\\ny &= z \\notag \\\\\n"
        "u &= v \\label{eq:b}\\\\\nw &= 0\n\\end{align}"
    )
    tex = set_display(raw, "align", numbers, {}, ["1.1", "", "9.9", "1.4"]).tex
    assert tex == (
        "\\begin{align*}x &= \\begin{cases} 1 \\\\ 2 \\end{cases}\\tag{1.1}\\\\y &= z \\notag\\\\"
        "u &= v\\tag{1.3}\\\\w &= 0\\tag{1.4}\\end{align*}"
    ), tex
    shown = set_display("\\begin{multline}\na \\\\\nb\n\\end{multline}", "multline", numbers, {}, ["2.1"])
    assert shown.tex.count("\\tag{2.1}") == 1, shown.tex
