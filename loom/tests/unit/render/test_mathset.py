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
