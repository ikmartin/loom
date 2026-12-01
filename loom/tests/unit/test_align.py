"""Rendered words placed in their LaTeX source (plan 0.29.2): the words a reader sees, mathematics as a gap, and the occurrence nearest where the renderer said it began."""

from __future__ import annotations

from loom.tex.align import Source, rendered_words, source_words

SRC = r"""\section{Widgets}\label{sec:w}
A \emph{widget} has a fixed point $x \in X$, by \cite[Theorem~4]{Arden24}; see~\eqref{eq:a}.
\begin{align}
  a &= b \label{eq:a}
\end{align}
The ﬁxed point is unique. % not this
\begin{lemma}[Uniqueness]
A widget has a fixed point.
\end{lemma}
"""


def test_a_reader_s_words_leave_out_names_mathematics_and_what_prints_no_words() -> None:
    words = [w.text for w in source_words(SRC.replace("% not this", "          "))]
    # a citation, `\cite[Theorem~4]{Arden24}`, is what TeX makes of a key and a note, as the rendering marks it
    said = "widgets a widget has a fixed point by see the fixed point is unique uniqueness a widget has a fixed point"
    assert words == said.split()


def test_rendered_words_fold_ligatures_and_case_and_drop_numbers() -> None:
    assert rendered_words("The ﬁxed Point 4.1 (2) is “unique”.") == ["the", "fixed", "point", "is", "unique"]


def test_a_run_of_words_is_placed_at_the_occurrence_nearest_its_hint() -> None:
    src = Source(SRC)
    first, second = SRC.index(r"A \emph{widget} has"), SRC.rindex("A widget has")
    early = src.place(rendered_words("A widget has a fixed point"), 0)
    late = src.place(rendered_words("A widget has a fixed point"), second)
    assert early is not None and early.exact and early.start == first
    assert SRC[early.start : early.end] == r"A \emph{widget} has a fixed point"
    assert late is not None and late.exact and late.start == second
    assert SRC[late.start : late.end] == "A widget has a fixed point"


def test_a_source_holds_its_words_as_a_few_blocks_not_an_object_each() -> None:
    """A served quilt keeps a library work's index for as long as its scan: one text a distinct word, offsets in arrays, the same places as the words read."""
    from array import array

    src = Source(SRC)
    words = source_words(SRC)
    assert src.texts == [w.text for w in words]
    assert list(src.starts) == [w.start for w in words] and list(src.ends) == [w.end for w in words]
    assert isinstance(src.starts, array) and isinstance(src.ends, array)
    assert all(isinstance(at, array) for at in src.at.values())
    # every "a" is the one object: a word read twice is not held twice
    assert len({id(t) for t in src.texts}) == len(set(src.texts))
    assert list(src.at["widget"]) == [i for i, w in enumerate(words) if w.text == "widget"]


def test_words_that_differ_a_little_are_placed_near_and_too_much_not_at_all() -> None:
    src = Source(SRC)
    near = src.place(rendered_words("The fixed point is surely unique"), 0)
    assert near is not None and not near.exact and SRC[near.start : near.end].startswith("The ﬁxed point")
    assert src.place(rendered_words("Nothing here was ever written"), 0) is None


def test_a_run_of_words_is_placed_by_index_nearest_where_it_was() -> None:
    """`place_run`, which a mark on a PDF is found again with as well as a block in its source: the whole run nearest the index given, else a cluster of four words in five, else nothing."""
    from loom.tex.align import place_run, run_positions

    texts = "a b c d e f g h a b c d".split()
    assert place_run(texts, ["a", "b", "c"], 0) == (0, 2, True)
    assert place_run(texts, ["a", "b", "c"], 9) == (8, 10, True)
    # one word of five changed: placed, not whole, and each word mapped where it stands
    texts = "the median order of a weighted digraph is defined here".split()
    got = place_run(texts, "median order of an weighted".split(), 2)
    assert got == (1, 5, False)
    assert run_positions(texts, "median order of an weighted".split(), 1, 5) == [1, 2, 3, 4, 5]
    # a word dropped from the text maps to the word after it
    assert run_positions(texts, "order of x a".split(), 2, 4) == [2, 3, 4, 4]
    assert place_run(texts, "nothing like this at all".split(), 2) is None


def test_a_title_s_pdf_string_prints_no_words() -> None:
    """arXiv 2009.07720 titles a subsection `Gluing punctured maps to \\texorpdfstring{$\\cX/B$}{cX/B}`: TeX prints the formula, a gap, and the PDF's bookmark only, so the title's words are what the heading shows and it opens its section."""
    title = r"Gluing punctured maps to \texorpdfstring{$\cX/B$}{cX/B} at last"
    words = source_words(title)
    assert (
        [w.text for w in words]
        == rendered_words("Gluing punctured maps to  at last")
        == [
            "gluing",
            "punctured",
            "maps",
            "to",
            "at",
            "last",
        ]
    )
    assert title[words[-1].start : words[-1].end] == "last"
