"""v0.1's anchoring scenarios as data: each a document before and after one change, the statement a note and an edit were filed on, where they belong now, and where v0.1 left them.

Ported from `v0.1:loom/tests/unit/records/test_anchoring_cases.py` (the review's A-1 to D-4), `test_label_keys.py` (K) and `test_locate.py` (L). Each version is a list of parts in reading order, keyed by place (`lemma:2`) as v0.1 keyed an unlabelled block, so that a key taken by another statement is in the data. A prose part (`para`) sits in the section before it. Loom's ids (`tq-0007`) become labels, since v0.2 writes none into a source. Left out, with no v0.2 counterpart: acceptances, a note's documents and listings, records written before `context`, and C-3, whose id was given to an unrelated remark elsewhere.

`truth` is the indices in `after` the note may rightly be on: one, or two where the two histories that leave this text differ, or none where its statement is gone or which one it is cannot be told. `v01` is where v0.1 left it, judged by `truth`: `right`, `wrong`, `lost` (on none while its statement stands) or `honest` (on none, rightly). `expect` is the index the rules put it on at the default threshold, None for none; `kept` says whether the edit on `edit` can still be kept there.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from loom.anchoring import Statement

Part = tuple[str, ...]


def doc(*parts: Part) -> list[Statement]:
    """A version from (env, text[, label]) parts in reading order, keyed by place; a `para` sits in the section before it."""
    out: list[Statement] = []
    seen: Counter[str] = Counter()
    section = ""
    for i, (env, text, *label) in enumerate(parts):
        seen[env] += 1
        key = f"{env}:{seen[env]}"
        section = key if env == "section" else section
        out.append(Statement(key, env, text, i, label[0] if label else "", section if env == "para" else ""))
    return out


@dataclass(frozen=True)
class Case:
    """One scenario: `before` changed to `after`, a whole note (and a quoted one, and an edit on `edit`) filed on `before[on]`."""

    name: str
    before: tuple[Part, ...]
    after: tuple[Part, ...]
    on: int
    truth: tuple[int, ...]
    v01: str
    expect: int | None
    quote: str = ""
    edit: str = ""
    kept: bool = False


def lemma(text: str, label: str = "") -> Part:
    return ("lemma", text, label)


def proof(text: str = "") -> Part:
    return ("proof", text)


def remark(text: str) -> Part:
    return ("remark", text)


EVEN = "Every finite graph with minimum degree three contains an even cycle."
EVEN2 = "Every finite graph with minimum degree at least three contains an even cycle."
EVEN3 = "Every finite graph with minimum degree at least three contains an even cycle through a given vertex."
HAAR = "Every compact group admits a Haar measure."
BW = "Every bounded sequence of reals has a convergent subsequence."
INJ = "Let f be a morphism of finite dimensional vector spaces over k of equal dimension. If f is injective then f is an isomorphism."
SUR = "Let f be a morphism of finite dimensional vector spaces over k of equal dimension. If f is surjective then f is an isomorphism."
SPHERE = "Every compact orientable surface is a sphere with handles."
CHI = "A closed orientable two-manifold of Euler characteristic chi is homeomorphic to the connected sum of 1 - chi/2 tori."
NOTATION, SHARP, CLOSES = remark("We fix notation."), remark("The bound is sharp."), remark("This closes the section.")
FIELD, BOTH = remark("We fix a field k throughout."), remark("Both fail in infinite dimension.")
EQ = "For every n we have\n\\begin{equation}\\label{eq:sum}\n  \\sum_{k=1}^{n} (2k-1) = n^2\n\\end{equation}\nby induction."
EQ2 = "For every positive integer n we have\n\\begin{equation}\\label{eq:sum}\n  \\sum_{k=1}^{n} (2k-1) = n^2\n\\end{equation}\nby induction on n."
INTRO, PROOFS = (
    (("section", "Introduction"), ("para", "We state our main theorem.")),
    (("section", "Proofs"), ("para", "We prove the main theorem.")),
)
WIDGET = "Every widget has a first part that is never empty."
WPROOF = "By the definition of a widget, its first part holds a point."
GADGETS = "An unlabelled lemma about gadgets which stays as it is."
FINITE = "Each gadget meets every widget in a finite set by Lemma~\\ref{lem:first}:\n\\begin{equation}\\label{eq:finite}\n|G \\cap W| < \\infty\n\\end{equation}"
NOTES: tuple[Part, ...] = (
    ("section", "Labelled"),
    lemma(WIDGET, "lem:first"),
    proof(WPROOF),
    lemma(GADGETS),
    ("theorem", FINITE, "thm:second"),
)
CONSIDERED = "Neither of these is proved. The conjecture owes a proof and appears among the blockers until it is proved or refuted; the question owes nothing."
OUTLINE: tuple[Part, ...] = (
    ("section", "Outline"),
    ("para", "We describe the questions this project asks."),
    ("section", "What is being considered"),
    ("para", CONSIDERED),
)
CLOSURE = "First we take the closure of A in the plane. Later we take its interior in the line."
CLOSURE2 = "First we compute the closure of A in the plane. Later we take the closure of B in the line."
KEMPE = "Induct on vertices: a vertex of degree at most five exists, remove it, colour the rest, and recolour along a Kempe chain."
KEMPE2 = "Induct on vertices: a vertex of degree at most five exists, delete it, colour the rest, and swap colours along a Kempe chain."
SECTION_MAIN = "We prove the classification of compact surfaces by cutting along curves."


CASES: tuple[Case, ...] = (
    # A-5 `empty_proofs`: a deleted statement's empty proof takes no other empty proof
    Case(
        "A-5 empty proofs",
        (
            lemma("Every finite group of odd order is solvable."),
            proof(),
            ("proposition", "Every planar graph is four colourable."),
            proof(),
            remark("The constants above are not sharp."),
        ),
        (lemma("Every finite group of odd order is solvable."), proof(), remark("The constants above are not sharp.")),
        3,
        (),
        "honest",
        None,
    ),
    # A-2 `renamed_file_twin_elsewhere`: the proof grows past recognition; an identical proof elsewhere takes nothing
    Case(
        "A-2 twin elsewhere",
        (
            lemma("Every compact metric space is separable."),
            proof("Obvious."),
            ("theorem", "Every bounded harmonic function on the plane is constant."),
            proof("Obvious."),
        ),
        (
            lemma("Every compact metric space is separable."),
            proof("Obvious."),
            ("theorem", "Every bounded harmonic function on the plane is constant."),
            proof("Obvious. Indeed, apply the mean value property on large discs."),
        ),
        3,
        (3,),
        "lost",
        None,
        edit="Obvious.",
    ),
    # A-2 `renamed_file_backup_copy`: a backup is in no document, so TeX reports only the edited lemma
    Case(
        "A-2 backup",
        (NOTATION, lemma(EVEN)),
        (NOTATION, lemma(EVEN2)),
        1,
        (1,),
        "right",
        1,
        quote="contains an even cycle",
    ),
    # A-3 `swap_and_edit`: Z moved into X's slot and X, touched, to the end
    Case(
        "A-3 swap and edit",
        (lemma(HAAR), lemma(EVEN), remark("The bound in the lemma above is attained."), CLOSES, lemma(BW)),
        (lemma(HAAR), lemma(BW), remark("The bound in the lemma above is attained."), CLOSES, lemma(EVEN2)),
        1,
        (4,),
        "right",
        4,
        quote="contains an even cycle",
    ),
    # A-3 `delete_and_move_in`
    Case(
        "A-3 delete and move in",
        (lemma(HAAR), lemma(EVEN), remark("The bound in the lemma above is attained."), CLOSES, lemma(BW)),
        (lemma(HAAR), lemma(BW), remark("The bound in the lemma above is attained."), CLOSES),
        1,
        (),
        "honest",
        None,
    ),
    # A-4 `copy_then_edit_original`: and the edit is kept into the original
    Case(
        "A-4 copy then edit",
        (NOTATION, lemma(EVEN), SHARP),
        (NOTATION, lemma(EVEN3), SHARP, lemma(EVEN)),
        1,
        (1,),
        "right",
        1,
        quote="contains an even cycle",
        edit="an even cycle",
        kept=True,
    ),
    # A-4 `copy_then_edit_original_region`: a note on the equation is on its statement
    Case(
        "A-4 equation",
        (NOTATION, lemma(EQ), SHARP),
        (NOTATION, lemma(EQ2), SHARP, lemma(EQ)),
        1,
        (1,),
        "right",
        1,
        quote="\\sum_{k=1}^{n} (2k-1) = n^2",
    ),
    # A-6 `parallel_statements`
    Case("A-6 parallel", (FIELD, lemma(INJ), lemma(SUR), BOTH), (FIELD, lemma(SUR), BOTH), 1, (), "honest", None),
    # A-7 `quoted_edit_fallback`
    Case(
        "A-7 quoted edit",
        (
            lemma("The sum of the first n odd numbers is a square."),
            proof("By induction on n, adding the next odd number."),
            lemma("Every tree on n vertices has n-1 edges."),
            proof("By induction on n, removing a leaf."),
        ),
        (lemma("Every tree on n vertices has n-1 edges."), proof("By induction on n, removing a leaf.")),
        1,
        (),
        "honest",
        None,
        edit="By induction on n",
    ),
    # A-8 `section_label_moved`: the label given to a new section; the note's paragraph stays in the section it was in
    Case(
        "A-8 section label moved",
        (
            ("section", "Preliminaries", "sec:prelim"),
            ("para", "Background on simplicial complexes."),
            ("section", "Main results", "sec:main"),
            ("para", "We prove the classification of compact surfaces."),
        ),
        (
            ("section", "Preliminaries", "sec:prelim"),
            ("para", "Background on simplicial complexes."),
            ("section", "Main results"),
            ("para", "We prove the classification of compact surfaces."),
            ("section", "The main theorem", "sec:main"),
            ("para", "Here we state the new bound on the genus."),
        ),
        3,
        (3,),
        "right",
        3,
    ),
    # A-12 `block_moved_to_other_file`
    Case(
        "A-12 moved",
        (NOTATION, lemma(EVEN), remark("Further remarks.")),
        (NOTATION, remark("Further remarks."), lemma(EVEN)),
        1,
        (2,),
        "right",
        2,
    ),
    # A-9 `gone_mark`: the next lemma takes the deleted one's key
    Case(
        "A-9 gone",
        (lemma(HAAR), lemma(EVEN), lemma("Every bounded sequence of reals with a finite limit is Cauchy.")),
        (lemma(HAAR), lemma("Every bounded sequence of reals with a finite limit is Cauchy.")),
        1,
        (),
        "honest",
        None,
        quote="contains an even cycle",
    ),
    # A-1 `edit_moves`, A-10: a lemma put in above the note's
    Case(
        "A-1 put in above",
        (lemma(HAAR), lemma(EVEN)),
        (lemma(HAAR), lemma("Every planar graph is five colourable, by a counting argument."), lemma(EVEN)),
        1,
        (2,),
        "right",
        2,
        quote="contains an even cycle",
    ),
    Case(
        "A-10 deleted beside",
        (lemma(HAAR), lemma(EVEN), lemma("Every bounded sequence of reals with a finite limit is Cauchy.")),
        (lemma(HAAR), lemma("Every planar graph is five colourable, by a counting argument."), lemma(EVEN)),
        2,
        (),
        "honest",
        None,
    ),
    # B-1 `id_empty_answers`: the answer filled in; v0.1 kept it by its id, and v0.2 has no ids
    Case(
        "B-1 empty answer filled",
        (
            lemma("Exercise: show that every tree is bipartite.", "tq-0001"),
            proof(),
            lemma("Exercise: show that K5 is not planar.", "tq-0003"),
            proof(),
        ),
        (
            lemma("Exercise: show that every tree is bipartite.", "tq-0001"),
            proof(),
            lemma("Exercise: show that K5 is not planar.", "tq-0003"),
            proof("Suppose K5 were planar."),
        ),
        3,
        (3,),
        "right",
        None,
    ),
    # B-2 `id_rewritten_copy_elsewhere`: rewritten under its label beside a verbatim restatement
    Case(
        "B-2 restated before",
        (*INTRO, ("theorem", SPHERE), *PROOFS, ("theorem", SPHERE, "tq-0007")),
        (*INTRO, ("theorem", SPHERE), *PROOFS, ("theorem", CHI, "tq-0007")),
        5,
        (5,),
        "right",
        5,
    ),
    Case(
        "B-2 restated after",
        (*INTRO, *PROOFS, ("theorem", SPHERE, "tq-0007")),
        (*INTRO, ("theorem", SPHERE), *PROOFS, ("theorem", CHI, "tq-0007")),
        4,
        (5,),
        "right",
        5,
    ),
    # B-3 `id_second_proof_takes_key`: the first proof deleted, the second takes its place
    Case(
        "B-3 second proof alike",
        (("theorem", "Every planar graph is five colourable.", "tq-0007"), proof(KEMPE), proof(KEMPE2)),
        (("theorem", "Every planar graph is five colourable.", "tq-0007"), proof(KEMPE2)),
        1,
        (),
        "honest",
        None,
    ),
    Case(
        "B-3 second proof different",
        (
            ("theorem", "Every planar graph is five colourable.", "tq-0007"),
            proof(KEMPE),
            proof("Use the discharging method with charges six minus degree on every vertex."),
        ),
        (
            ("theorem", "Every planar graph is five colourable.", "tq-0007"),
            proof("Use the discharging method with charges six minus degree on every vertex."),
        ),
        1,
        (),
        "honest",
        None,
    ),
    # B-4 against D-2: a look-alike put in beside the section, the label moved onto it; a copy put above and the section edited leaves the same text
    Case(
        "B-4 label to a look-alike",
        (
            ("section", "Preliminaries", "sec:pre"),
            ("para", "Background on simplicial complexes and their homology."),
            ("section", "Main results", "sec:main"),
            ("para", SECTION_MAIN),
        ),
        (
            ("section", "Preliminaries", "sec:pre"),
            ("para", "Background on simplicial complexes and their homology."),
            ("section", "Main results"),
            ("para", SECTION_MAIN),
            ("section", "Main results, revisited", "sec:main"),
            ("para", "We prove the classification of compact surfaces by cutting along arcs."),
        ),
        3,
        (3, 5),
        "right",
        3,
    ),
    # B-5 `four_words_elsewhere`: a short proof's words given to an unrelated proof
    *(
        Case(
            f"B-5 short words: {words}",
            (
                lemma("The sum of the first n odd numbers is a square."),
                proof(words),
                lemma("Every tree on n vertices has n-1 edges."),
                proof("Remove a leaf and use induction on the number of vertices."),
                lemma("Every connected graph has a spanning tree."),
                proof("Take a minimal connected spanning subgraph; it has no cycle."),
                lemma("A graph is bipartite iff it has no odd cycle."),
                proof("Two-colour by parity of distance."),
            ),
            (
                lemma("Every tree on n vertices has n-1 edges."),
                proof("Remove a leaf and use induction on the number of vertices."),
                lemma("Every connected graph has a spanning tree."),
                proof(words),
                lemma("A graph is bipartite iff it has no odd cycle."),
                proof("Two-colour by parity of distance."),
            ),
            1,
            (),
            "honest",
            None,
        )
        for words in ("By induction on n.", "By induction, clearly.")
    ),
    # B-6 `old_rename`: the second of two identical theorems edited; v0.1 without context could not tell
    Case(
        "B-6 twin edited",
        (("theorem", SPHERE), ("theorem", SPHERE)),
        (("theorem", SPHERE), ("theorem", "Every compact orientable surface is a sphere with some handles attached.")),
        1,
        (1,),
        "lost",
        1,
    ),
    # the second review's replacement: its words stand once in the statement, but elsewhere
    Case("replacement elsewhere", (lemma(CLOSURE),), (lemma(CLOSURE2),), 0, (0,), "right", 0, edit="take the closure"),
    # B-8 `places.py`: an edit on a deleted lemma
    Case("B-8 edit on deleted", (lemma(EVEN), lemma(BW)), (lemma(BW),), 0, (), "honest", None, edit="an even cycle"),
    # C-1 `twin_inherits_key`
    Case(
        "C-1 twin inherits",
        (lemma(EVEN), remark("This is used in Section 4."), remark("We now turn to colourings."), lemma(EVEN)),
        (remark("This is used in Section 4."), remark("We now turn to colourings."), lemma(EVEN)),
        0,
        (),
        "honest",
        None,
    ),
    # C-1 `parallel_with_proof`
    Case(
        "C-1 parallel with proof",
        (FIELD, lemma(INJ), proof("By rank-nullity the image has full dimension."), lemma(SUR), BOTH),
        (FIELD, lemma(SUR), BOTH),
        1,
        (),
        "honest",
        None,
    ),
    # C-1, the generator's kind change: a proposition stated twice becomes a remark where it stands
    Case(
        "C-1 kind changed",
        (
            lemma(HAAR),
            ("proposition", "Every planar graph has a vertex of degree at most five."),
            lemma(BW),
            lemma(EVEN),
            ("proposition", "Every planar graph has a vertex of degree at most five."),
            lemma("Every tree on n vertices has n-1 edges."),
        ),
        (
            lemma(HAAR),
            remark("Every planar graph has a vertex of degree at most five."),
            lemma(BW),
            lemma(EVEN),
            ("proposition", "Every planar graph has a vertex of degree at most five."),
            lemma("Every tree on n vertices has n-1 edges."),
        ),
        1,
        (1,),
        "right",
        None,
    ),
    # C-4 `id_rewritten_old_text_pasted`, with and without a remark put in above
    *(
        Case(
            f"C-4 old words pasted{', a remark above' if above else ''}",
            (*INTRO, *PROOFS, ("theorem", SPHERE, "tq-0007")),
            (
                *INTRO,
                ("theorem", SPHERE),
                *PROOFS,
                *((remark("The next theorem is classical."),) if above else ()),
                ("theorem", CHI, "tq-0007"),
            ),
            4,
            (6 if above else 5,),
            "right",
            6 if above else 5,
        )
        for above in (False, True)
    ),
    # C-5 `input_commented_out`: the appendix read by no document; the restatement in the introduction takes nothing
    *(
        Case(
            f"C-5 input commented out{' (labelled)' if label else ''}",
            (
                *INTRO,
                ("theorem", SPHERE),
                ("section", "Appendix"),
                ("para", "The proof of the main theorem."),
                ("theorem", SPHERE, label),
                proof("Triangulate and cut along curves."),
            ),
            (*INTRO, ("theorem", SPHERE)),
            5,
            (),
            "honest",
            None,
        )
        for label in ("", "tq-0007")
    ),
    # a label moved onto the next lemma: the note follows its lemma
    Case(
        "label moved to the next",
        (NOTATION, lemma(EVEN, "tq-0009"), lemma(BW), SHARP),
        (NOTATION, lemma(EVEN), lemma(BW, "tq-0009"), SHARP),
        1,
        (1,),
        "right",
        1,
    ),
    # a lemma restated right after itself, one of the two deleted: which cannot be told
    *(
        Case(
            f"twin beside, {gone} deleted",
            (NOTATION, lemma(EVEN), lemma(EVEN), SHARP),
            (NOTATION, lemma(EVEN), SHARP),
            1,
            (),
            "honest",
            None,
        )
        for gone in ("twin", "statement")
    ),
    # the lemma and both its neighbours deleted, a restatement far below
    Case(
        "twin far below",
        (NOTATION, lemma(EVEN), SHARP, lemma(BW), CLOSES, lemma(EVEN)),
        (lemma(BW), CLOSES, lemma(EVEN)),
        1,
        (),
        "honest",
        None,
    ),
    # D-1 `label_between_lookalikes`
    Case(
        "D-1 label to a look-alike",
        (FIELD, lemma(INJ, "tq-0003"), lemma(SUR), BOTH),
        (FIELD, lemma(INJ), lemma(SUR, "tq-0003"), BOTH),
        1,
        (1,),
        "right",
        1,
    ),
    # D-2 `id_copy_beside_then_edit`
    *(
        Case(
            f"D-2 copy {where} then edit",
            (
                FIELD,
                lemma("Every planar graph is five colourable by an easy induction on vertices."),
                lemma(EVEN, "tq-0004"),
                lemma("Every bounded sequence of reals has a convergent subsequence by bisection."),
                BOTH,
            ),
            (
                FIELD,
                lemma("Every planar graph is five colourable by an easy induction on vertices."),
                *(
                    (lemma(EVEN3, "tq-0004"), lemma(EVEN))
                    if where == "below"
                    else (lemma(EVEN), lemma(EVEN3, "tq-0004"))
                ),
                lemma("Every bounded sequence of reals has a convergent subsequence by bisection."),
                BOTH,
            ),
            2,
            (2 if where == "below" else 3,),
            "right",
            2 if where == "below" else 3,
            edit="an even cycle",
            kept=True,
        )
        for where in ("below", "above")
    ),
    # D-4: a proposition and its empty proof deleted, its copy right after them stays
    Case(
        "D-4 copy after",
        (
            FIELD,
            lemma("Every planar graph is five colourable by an easy induction on vertices."),
            proof("Remove a vertex of degree at most five and colour the rest."),
            ("proposition", EVEN),
            proof(),
            ("proposition", EVEN),
        ),
        (
            remark("A remark a co-author put in above."),
            FIELD,
            lemma("Every planar graph is five colourable by an easy induction on vertices."),
            proof("Remove a vertex of degree at most five and colour the rest."),
            ("proposition", EVEN),
        ),
        3,
        (),
        "honest",
        None,
    ),
    # C-1's shortcut: a moved statement with a look-alike recorded beside it
    Case(
        "moved beside a look-alike",
        (FIELD, ("proposition", INJ), BOTH, lemma(SUR), CLOSES),
        (FIELD, BOTH, lemma(SUR), CLOSES, ("proposition", INJ)),
        1,
        (4,),
        "right",
        4,
    ),
    # K: label keys
    Case(
        "K a label added",
        NOTES,
        (NOTES[0], NOTES[1], NOTES[2], lemma(GADGETS, "lem:gadgets"), NOTES[4]),
        3,
        (3,),
        "right",
        3,
        quote="stays as it is",
        edit="stays as it is",
        kept=True,
    ),
    Case(
        "K label renamed",
        NOTES,
        (
            NOTES[0],
            lemma(WIDGET, "lem:primary"),
            NOTES[2],
            NOTES[3],
            ("theorem", FINITE.replace("lem:first", "lem:primary")),
        ),
        1,
        (1,),
        "right",
        1,
        quote="never empty",
    ),
    Case(
        "K label deleted, a note on its equation",
        NOTES,
        (
            NOTES[0],
            lemma(WIDGET, "lem:primary"),
            NOTES[2],
            NOTES[3],
            ("theorem", FINITE.replace("lem:first", "lem:primary")),
        ),
        4,
        (4,),
        "right",
        4,
        quote="|G \\cap W| < \\infty",
    ),
    Case(
        "K label given to a new result",
        NOTES,
        (NOTES[0], NOTES[2], NOTES[3], lemma("A different result that took over the label.", "lem:first"), NOTES[4]),
        1,
        (),
        "honest",
        None,
        quote="never empty",
    ),
    Case(
        "K labelled proof moved and edited",
        NOTES,
        (NOTES[0], NOTES[3], NOTES[4], NOTES[1], proof(WPROOF.replace("holds a point.", "holds a point, at least."))),
        2,
        (4,),
        "right",
        4,
        quote="holds a point",
    ),
    Case(
        "K label defined twice",
        NOTES,
        (NOTES[0], lemma(WIDGET.replace("is never", "is not"), "lem:first"), *NOTES[2:], NOTES[1]),
        1,
        (1,),
        "right",
        1,
    ),
    Case("K a second label", NOTES, (NOTES[0], lemma(WIDGET, "dm-0099"), *NOTES[2:]), 1, (1,), "right", 1),
    Case(
        "K the proof's statement loses its label",
        NOTES,
        (NOTES[0], lemma(WIDGET), NOTES[2], lemma(GADGETS, "lem:first"), NOTES[4]),
        2,
        (2,),
        "right",
        2,
        quote="holds a point",
    ),
    Case(
        "K label repeated just above",
        NOTES,
        (NOTES[0], lemma("Another lemma under the same label.", "lem:first"), *NOTES[1:]),
        1,
        (2,),
        "right",
        2,
        quote="never empty",
    ),
    # L: test_locate
    Case(
        "L section put in above, paragraph touched",
        OUTLINE,
        (
            *OUTLINE[:2],
            ("section", "Notation"),
            ("para", "A word on notation."),
            OUTLINE[2],
            ("para", CONSIDERED.replace("nothing.", "nothing at all.")),
        ),
        3,
        (5,),
        "right",
        5,
        quote="Neither of these is proved.",
    ),
    Case(
        "L paragraph rewritten past recognition",
        OUTLINE,
        (*OUTLINE[:3], ("para", "Two loose ends, recorded so they are not forgotten.")),
        3,
        (3,),
        "lost",
        None,
    ),
    Case(
        "L two empty answers",
        (("section*", "One"), proof(), ("section*", "Two"), proof()),
        (("section*", "Zero"), proof(), ("section*", "One"), proof(), ("section*", "Two"), proof()),
        3,
        (5,),
        "right",
        5,
    ),
)
