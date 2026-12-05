"""Comments forgiving, edits exact (`loom.anchoring`): a comment stays on its statement and its quote on the best-matching run of its words; a suggestion holds only where its old text stands exactly once, at its place; and nothing is placed by a guess between two statements."""

from __future__ import annotations

import importlib.util
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest

from anchoring_cases import CASES, Case, doc
from loom.anchoring import Comment, Edit, Placement, Statement, Version, follow, place, place_quote

TOOLS = Path(__file__).resolve().parent / "tools" / "anchoring"


def filed(case: Case) -> tuple[list[Statement], list[Statement], dict[str, Placement]]:
    """A case's two versions, and where its whole comment, quoted comment and edit stand after the change."""
    before, after = doc(*case.before), doc(*case.after)
    on = before[case.on]
    comments = [Comment("whole", on.key)]
    if case.quote:
        at = on.text.index(case.quote)
        comments.append(Comment("quoted", on.key, case.quote, (at, at + len(case.quote))))
    edits = [Edit("edit", on.key, case.edit, "NEW", on.text.index(case.edit))] if case.edit else []
    return before, after, follow(before, after, comments, edits)


def index(after: list[Statement], placed: Placement) -> int | None:
    return next((i for i, s in enumerate(after) if s.key == placed.statement), None)


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_v01s_scenarios_place_each_record_as_the_rules_say(case: Case) -> None:
    _, after, got = filed(case)
    assert index(after, got["whole"]) == case.expect
    if case.quote:
        assert index(after, got["quoted"]) == case.expect
        if case.expect is not None and after[case.expect].text.count(case.quote) == 1:
            span = got["quoted"].span
            assert span is not None and after[case.expect].text[span[0] : span[1]] == case.quote
    if case.edit:
        edit = got["edit"]
        assert (edit.state == "placed") == case.kept, edit
        if case.kept:
            assert case.expect is not None and edit.span is not None
            assert (
                index(after, edit) == case.expect and after[case.expect].text[edit.span[0] : edit.span[1]] == case.edit
            )


@pytest.mark.parametrize("threshold", [0.4, 0.5, 0.6, 0.7])
def test_no_ported_scenario_puts_a_note_on_a_wrong_statement(threshold: float) -> None:
    wrong = []
    for case in CASES:
        before, after = doc(*case.before), doc(*case.after)
        placed = index(after, follow(before, after, [Comment("n", before[case.on].key)], threshold=threshold)["n"])
        if placed is not None and placed not in case.truth:
            wrong.append(case.name)
    assert wrong == []


def outcome(case: Case) -> str:
    if case.expect is None:
        return "lost" if case.truth else "honest"
    return "right" if case.expect in case.truth else "wrong"


def test_against_v01_on_its_scenarios_the_rules_put_none_wrong_and_lose_one_more() -> None:
    """A twin edited is now found (B-6); a statement whose kind changed (C-1) and an empty answer filled in under what was an id (B-1) are now on the list of removed statements."""
    ours, theirs = Counter(map(outcome, CASES)), Counter(c.v01 for c in CASES)
    assert ours["wrong"] == theirs["wrong"] == 0
    assert ours["lost"] == theirs["lost"] + 1
    assert {c.name for c in CASES if outcome(c) != c.v01} == {
        "B-6 twin edited",
        "C-1 kind changed",
        "B-1 empty answer filled",
    }


# ---------------------------------------------------------------- a quote's run


TEXT = "Let $G$ be a finite group acting on a set $X$. Then the number of orbits equals the average number of fixed points of $G$ on $X$."


def run(quote: str, text: str = TEXT, **kw: object) -> str | None:
    span = place_quote(quote, text, **kw)  # type: ignore[arg-type]
    return None if span is None else text[span[0] : span[1]]


def test_a_quote_standing_in_the_text_is_placed_on_its_very_words() -> None:
    assert run("the number of orbits equals") == "the number of orbits equals"


def test_a_quote_standing_twice_is_placed_on_the_one_nearest_its_old_place() -> None:
    later = TEXT.rindex("of $G$")
    assert place_quote("of $G$", TEXT, near=later) == (later, later + len("of $G"))
    assert place_quote("of $G$", TEXT, near=TEXT.index("of $G$") + 1) == (
        TEXT.index("of $G$"),
        TEXT.index("of $G$") + len("of $G"),
    )


def test_a_run_holding_half_the_quotes_tokens_in_order_takes_it_and_one_holding_fewer_does_not() -> None:
    # six tokens, three of them still standing in order
    assert run("the count of orbits is equal") == "the number of orbits equals"[: len("the number of orbits")]
    # six tokens, two of them standing
    assert run("the count of circles is equal") is None


def test_the_threshold_is_the_share_of_the_quotes_tokens_a_run_must_hold() -> None:
    quote = "the count of orbits is equal"
    assert run(quote, threshold=0.5) is not None and run(quote, threshold=0.6) is None


def test_tokens_count_in_order() -> None:
    assert run("equals orbits of number the") is None


def test_control_sequences_and_formula_symbols_count_and_delimiters_and_spacing_do_not() -> None:
    text = r"We have $\sum_{k=1}^{n} (2k-1) = n^2$ by induction."
    assert run(r"\sum_{k=1}^n(2k-1)=n^2", text) == r"\sum_{k=1}^{n} (2k-1) = n^2"
    assert run(r"\prod_{k=1}^{n} k", text) == r"_{k=1}^{n} (2k"
    assert run(r"\alpha \beta \gamma", text) is None


def test_comments_and_labels_are_no_tokens() -> None:
    text = "Every orbit has one point % or two\n\\label{lem:orbit} or two points."
    assert run("has one point or two points", text) == text[text.index("has") : text.index("points.") + len("points")]


def test_a_run_is_at_most_twice_the_quotes_length() -> None:
    spread = "alpha one two three four five six seven beta eight nine ten eleven twelve gamma"
    assert run("alpha beta gamma", spread) is None
    assert run("alpha beta gamma", "alpha one beta two gamma") == "alpha one beta two gamma"


def test_a_note_whose_quote_no_run_matches_marks_its_statement_whole() -> None:
    before = doc(("lemma", "Every widget has a first part that is never empty."))
    after = doc(("lemma", "Every widget has a first part that holds a point."))
    got = follow(before, after, [Comment("n", "lemma:1", "is never empty", (39, 53))])["n"]
    assert (got.state, got.statement, got.span) == ("whole", "lemma:1", None)


# ---------------------------------------------------------------- a suggestion


LEMMA = "Every finite graph with minimum degree three contains an even cycle."


def edit_after(text: str, old: str = "an even cycle", before: str = LEMMA) -> Placement:
    return follow(
        doc(("lemma", before)),
        doc(("lemma", text)),
        edits=[Edit("e", "lemma:1", old, "a cycle of even length", before.index(old))],
    )["e"]


def test_an_edit_whose_old_text_stands_once_at_its_place_is_placed_there_exactly() -> None:
    text = "Every finite graph with minimum degree at least three contains an even cycle."
    got = edit_after(text)
    assert got.state == "placed" and got.span is not None and text[got.span[0] : got.span[1]] == "an even cycle"


@pytest.mark.parametrize(
    "text",
    [
        "Every finite graph with minimum degree three contains a cycle of even length.",
        "Every finite graph with minimum degree three contains an even cycle, and an even cycle through a vertex.",
        "Every finite graph with minimum degree three contains an  even cycle.",
    ],
    ids=["gone", "twice", "respaced"],
)
def test_an_edit_whose_old_text_is_gone_or_stands_twice_is_stale(text: str) -> None:
    got = edit_after(text)
    assert (got.state, got.statement, got.span) == ("stale", "lemma:1", None)


def test_an_edit_whose_old_text_now_stands_once_elsewhere_in_its_statement_is_stale() -> None:
    before = "First we take the closure of A. Later we take its interior."
    after = "First we compute the closure of A. Later we take the closure of B."
    assert edit_after(after, "take the closure", before).state == "stale"


def test_an_edit_of_nothing_but_space_is_never_placed() -> None:
    assert edit_after(LEMMA + " ", " ").state == "stale"


def test_an_edit_whose_offset_does_not_hold_its_old_text_is_never_placed() -> None:
    edit = Edit("e", "lemma:1", "an even cycle", "an odd cycle", 0)
    assert follow(doc(("lemma", LEMMA)), doc(("lemma", LEMMA)), edits=[edit])["e"].state == "stale"


def test_an_edit_on_a_statement_found_by_likeness_is_placed_in_it_and_never_in_a_copy() -> None:
    before = doc(("remark", "We fix notation."), ("lemma", LEMMA), ("remark", "The bound is sharp."))
    after = doc(
        ("remark", "We fix notation."),
        ("lemma", LEMMA.replace("three", "at least three")),
        ("remark", "The bound is sharp."),
        ("lemma", LEMMA),
    )
    got = follow(before, after, edits=[Edit("e", "lemma:1", "an even cycle", "an odd cycle", LEMMA.index("an even"))])[
        "e"
    ]
    assert (got.state, got.statement) == ("placed", "lemma:1")


# ---------------------------------------------------------------- statements


def test_on_an_unchanged_document_every_record_stays_where_it_was() -> None:
    """A-11: whatever its kind, a statement nobody changed keeps its records, quotes and edits in place."""
    parts = [
        ("section", "Setup", "sec:setup"),
        ("para", "We fix notation here and keep it throughout."),
        ("lemma", "Every compact group admits a Haar measure.", "tq-0001"),
        ("proof", "By Weil."),
        ("lemma", LEMMA),
        ("proof", ""),
        ("remark", "The bound is sharp."),
        ("proof", ""),
        ("lemma", LEMMA),
        ("section", "More"),
        ("para", "Further words, said twice."),
        ("para", "Further words, said twice."),
    ]
    version = doc(*parts)
    comments = [Comment(s.key, s.key, s.text[:12], (0, 12)) if s.text else Comment(s.key, s.key) for s in version]
    got = follow(version, doc(*parts), comments)
    assert {k: (p.statement, p.span) for k, p in got.items()} == {n.id: (n.id, n.span) for n in comments}


def test_two_statements_equally_likely_take_none_and_say_so() -> None:
    before = doc(("remark", "We fix notation."), ("lemma", LEMMA), ("lemma", LEMMA), ("remark", "The bound is sharp."))
    after = doc(("remark", "We fix notation."), ("lemma", LEMMA), ("remark", "The bound is sharp."))
    got = follow(before, after, [Comment("a", "lemma:1"), Comment("b", "lemma:2")])
    assert {p.state for p in got.values()} == {"ambiguous"} and {p.statement for p in got.values()} == {None}


def test_a_note_never_moves_to_another_statement_holding_its_quote() -> None:
    before = doc(("lemma", LEMMA), ("lemma", "Every planar graph contains an even cycle or a triangle."))
    after = doc(("lemma", "Every planar graph contains an even cycle or a triangle."))
    got = follow(
        before, after, [Comment("n", "lemma:1", "contains an even cycle", (LEMMA.index("contains"), len(LEMMA) - 1))]
    )["n"]
    assert (got.state, got.statement) == ("removed", None)


FIRST = "We fix a field k and work with finite dimensional vector spaces over k throughout this section."
LAST = "The bound in the lemma above is sharp, as the cycle on four vertices shows."
REWRITTEN = "Rewritten: the argument now runs otherwise, and contains an even cycle stays, with more words after it."


def rewritten(*middle: tuple[str, str]) -> Placement:
    """A quoted comment on the lemma between two remarks, after the lemma's text is rewritten past likeness and `middle` stands between the remarks."""
    before = doc(("remark", FIRST), ("lemma", LEMMA), ("remark", LAST))
    after = doc(("remark", FIRST), *middle, ("remark", LAST))
    at = LEMMA.index("contains an even cycle")
    return follow(before, after, [Comment("n", "lemma:1", "contains an even cycle", (at, at + 22))])["n"]


def test_a_statement_rewritten_past_likeness_is_found_again_by_its_quote_where_it_stood() -> None:
    got = rewritten(("lemma", REWRITTEN))
    at = REWRITTEN.index("contains an even cycle")
    assert (got.state, got.statement, got.span) == ("placed", "lemma:1", (at, at + 22))


def test_a_rewritten_statement_is_not_found_where_two_statements_hold_its_quote_or_none_of_its_kind() -> None:
    assert rewritten(("lemma", REWRITTEN), ("lemma", "Also: it contains an even cycle, said again.")).state == "removed"
    assert rewritten(("remark", REWRITTEN)).state == "removed"


def test_a_rewritten_statement_is_never_found_by_its_quote_in_a_text_another_statement_could_stand_for() -> None:
    injective = "Let f be a linear map of spaces of equal dimension. If f is injective then f is an isomorphism."
    surjective = injective.replace("injective", "surjective")
    before = doc(("remark", FIRST), ("lemma", injective), ("lemma", surjective))
    after = doc(("remark", FIRST), ("lemma", surjective), ("lemma", injective + " Indeed, a co-author added this."))
    at = injective.index("of equal dimension")
    got = follow(before, after, [Comment("n", "lemma:1", "of equal dimension", (at, at + 18))])["n"]
    assert (got.state, got.statement) == ("removed", None)


def test_a_record_on_no_statement_of_the_earlier_version_is_removed() -> None:
    got = follow(
        doc(("lemma", LEMMA)), doc(("lemma", LEMMA)), [Comment("n", "lemma:9")], [Edit("e", "lemma:9", "an", "a", 0)]
    )
    assert {p.state for p in got.values()} == {"removed"}


# ---------------------------------------------------------------- prose, by section and paragraph


SAME = "We recall the definitions we need, with references for each."


def test_a_paragraph_is_looked_for_only_in_its_sections_match() -> None:
    before = doc(("section", "Widgets"), ("para", SAME), ("section", "Gadgets"), ("para", "Gadgets are finite."))
    after = doc(("section", "Gadgets"), ("para", "Gadgets are finite."), ("section", "Sprockets"), ("para", SAME))
    assert follow(before, after, [Comment("n", "para:1")])["n"].state == "removed"


def test_a_paragraph_follows_its_section_when_the_section_moves() -> None:
    widgets = (
        ("section", "Widgets and the involutions they carry"),
        ("para", SAME),
        ("para", "A widget is a finite set with an involution."),
    )
    other = (("section", "Gadgets"), ("para", "Gadgets are finite sets with a marked point."))
    before, after = doc(*widgets, *other), doc(*other, *widgets)
    got = follow(before, after, [Comment("n", "para:2", "a finite set", (12, 24))])["n"]
    assert (got.statement, got.state) == ("para:3", "placed")


def test_prose_before_every_section_is_looked_for_only_there() -> None:
    before = doc(("para", SAME), ("section", "Widgets"), ("para", "Widgets are finite."))
    after = doc(("section", "Widgets"), ("para", "Widgets are finite."), ("para", SAME))
    assert follow(before, after, [Comment("n", "para:1")])["n"].state == "removed"


# ---------------------------------------------------------------- a document's layers: results, their proofs, its prose


GRAPH = "Every finite graph with minimum degree three contains an even cycle."
PATH = "Take a longest path and look at the neighbours of its last vertex."


def test_a_record_on_a_proof_stands_on_the_same_proof_of_the_result_found_for_its_own() -> None:
    before = Version(doc(("lemma", GRAPH, "cycle")), {"lemma:1": [Statement("lemma:1/0", "proof", PATH, 0)]})
    rewritten = "An argument of another kind: count the edges, then the vertices of degree two, along a longest path."
    after = Version(
        doc(("lemma", "A lemma put in above, about trees and their leaves."), ("lemma", GRAPH, "cycle")),
        {"lemma:2": [Statement("lemma:2/0", "proof", rewritten, 0)]},
    )
    at, end = PATH.index("a longest path"), PATH.index("its last vertex")
    comments = [Comment("q", "lemma:1/0", "a longest path", (at, at + 14)), Comment("w", "lemma:1/0")]
    got = place(before, after, comments, [Edit("e", "lemma:1/0", "its last vertex", "its end", end)])
    assert (got["q"].state, got["q"].statement, got["w"].state) == ("placed", "lemma:2/0", "whole")
    assert got["q"].span is not None and rewritten[slice(*got["q"].span)] == "a longest path"
    assert (got["e"].state, got["e"].statement) == ("stale", "lemma:2/0")


def test_a_proof_that_goes_or_whose_result_goes_takes_its_records_to_the_removed_list() -> None:
    second = "A second proof, by induction on the number of vertices of the graph and its edges."
    proofs = [Statement("lemma:1/0", "proof", PATH, 0), Statement("lemma:1/1", "proof", second, 1)]
    before = Version(doc(("lemma", GRAPH, "cycle")), {"lemma:1": proofs})
    one = Version(doc(("lemma", GRAPH, "cycle")), {"lemma:1": [Statement("lemma:1/0", "proof", second, 0)]})
    got = place(before, one, [Comment("a", "lemma:1/0"), Comment("b", "lemma:1/1")])
    assert (got["a"].state, got["b"].state, got["b"].statement) == ("removed", "whole", "lemma:1/0")
    gone = Version(doc(("lemma", "A tree on two or more vertices has a leaf.")))
    assert place(before, gone, [Comment("a", "lemma:1/0")])["a"].state == "removed"


# ---------------------------------------------------------------- the harness, as data


PAPER = r"""\documentclass{article}
\usepackage{amsthm}
\newtheorem{theorem}{Theorem}
\newtheorem{lemma}{Lemma}
\begin{document}
A first paragraph of prose before any section, long enough to be quoted by the harness here.

\section{Widgets}\label{sec:widgets}
A widget is a finite set with an involution, and every statement below is about one fixed widget, its orbits and its points, so that the reader may keep a single example in mind throughout.

\begin{lemma}\label{lem:orbits}
Every orbit of the involution on a finite widget has one or two points and no more than that.
\end{lemma}
\begin{proof}
The involution applied twice is the identity, so an orbit holds a point and its image only.
\end{proof}

\begin{theorem}
The number of fixed points of a finite widget has the same parity as the number of its points.
\end{theorem}
\begin{proof}
Count the points orbit by orbit and use the lemma above for the size of each orbit in turn.
\end{proof}

\begin{lemma}
A widget with no fixed point has an even number of points, since its orbits all have two.
\end{lemma}
\end{document}
"""


@pytest.fixture
def score(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The scoring tool, loaded from the tools directory as it is run."""
    monkeypatch.syspath_prepend(str(TOOLS))
    spec = importlib.util.spec_from_file_location("anchoring_score", TOOLS / "score.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "anchoring_score", module)
    spec.loader.exec_module(module)
    return module


def test_the_harness_replays_v01s_scenarios_on_a_paper_and_places_nothing_wrong(
    score: ModuleType, tmp_path: Path
) -> None:
    (tmp_path / "widgets.tex").write_text(PAPER, encoding="utf-8")
    tally: dict[tuple[float, str], Counter[str]] = {(0.5, s): Counter() for s in [*score.SCENARIOS, *score.LAYERS]}
    score.run_paper(str(tmp_path), [0.5], tally)
    total = sum((tally[0.5, s] for s in score.SCENARIOS), Counter())
    assert total["comment right"] > 100 and total["edit right"] > 30
    assert total["comment wrong"] == total["edit wrong"] == 0
    for layer in score.LAYERS:  # results, proofs and prose, each scored
        assert tally[0.5, layer]["comment right"] > 0 and tally[0.5, layer]["comment wrong"] == 0, layer
