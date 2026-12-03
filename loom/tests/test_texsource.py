"""The light source reader (`loom.texsource`): each result of the current source, matched to the last good compile's report.

The reader's own reading is tested on small sources against reports written by hand. The edits are tested on `texreport/amsart.tex` compiled with the hooks in an isolated TeX tree, as V005's tests compile, each compile in a copy of the person's folder that becomes the last good one only when TeX reports no error; the real papers, read the same way, where a copy is at hand (`test_texreport.paper`). Those that compile skip without pdflatex.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from loom import texreport, texsource
from loom.texreport import Report
from loom.texreport import Result as Reported
from test_texreport import DOCS, PAPERS, PDFLATEX, compile_tex, fresh, paper

needs_pdflatex = pytest.mark.skipif(PDFLATEX is None, reason="pdflatex is not installed")


def write(folder: Path, files: dict[str, str]) -> Path:
    """The files written into `folder`; the first is the main file, returned."""
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder / next(iter(files))


def reported(*results: tuple[str, str, int, str]) -> Report:
    """A report holding (env, file, begin line, number) results, numbered in order."""
    out = [Reported(i, 0, env, file, line, number=number) for i, (env, file, line, number) in enumerate(results, 1)]
    return Report(sorted({r.env for r in out}), out, [], {})


def test_without_a_report_no_environment_is_known_to_be_a_result(tmp_path: Path) -> None:
    main = write(tmp_path, {"main.tex": "\\begin{document}\n\\begin{lemma}A.\\end{lemma}\n\\end{document}\n"})
    assert texsource.read(main, None) == []


def test_inputs_and_includes_are_followed_from_the_documents_folder_after_begin_document(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\newcommand{\\x}{\\begin{lemma}In a definition.\\end{lemma}}\n\\input{pre.tex}\n"
            "\\begin{document}\n% \\begin{lemma}Commented out.\\end{lemma}\n\\input xy\n\\input{chap/one}\n"
            "\\include{chap/two}\n\\end{document}\n\\begin{lemma}After the end.\\end{lemma}\n",
            "pre.tex": "\\begin{lemma}In the preamble.\\end{lemma}\n",
            "chap/one.tex": "\\begin{lemma}\\label{one}\n  One.\n\\end{lemma}\n",
            "chap/two.tex": "Text.\n\\begin{theorem}Two, as \\input{chap/three} says.\\end{theorem}\n",
            "chap/three.tex": "\\begin{lemma}Three.\\end{lemma}",
        },
    )
    rep = reported(
        ("lemma", "chap/one.tex", 1, "1"), ("theorem", "chap/two.tex", 2, "2"), ("lemma", "chap/three.tex", 1, "3")
    )
    got = texsource.read(main, rep)
    assert [(r.env, r.file, r.begin, r.end, r.text, r.number, r.state) for r in got] == [
        ("lemma", "chap/one.tex", 1, 3, "\\label{one}\n  One.\n", "1", "compiled"),
        ("theorem", "chap/two.tex", 2, 2, "Two, as \\input{chap/three} says.", "2", "compiled"),
        ("lemma", "chap/three.tex", 1, 1, "Three.", "3", "compiled"),
    ]
    text = (tmp_path / "chap/one.tex").read_text()
    assert text[got[0].span[0] : got[0].span[1]] == got[0].text and got[0].label == "one"


def test_labels_name_the_result_and_mentions_are_its_own(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\begin{document}\n\\begin{lemma}[Key]{\\label{lem:b}}% \\label{commented}\n"
            "  By \\cref{thm:a}, \\Cref{x} and \\cite[p.~3]{knuth, lamport}\\todo[inline]{say {why}}\\uses{lem:a}\\lean{A.b}\n"
            "  \\begin{equation}\\label{eq:ab} a = b \\end{equation}\n  \\begin{enumerate}\\item\\label{it:one} one\\end{enumerate}\n"
            "  \\begin{claim}\\label{cl}By \\ref{eq:ab}.\\end{claim} so \\eqref{eq:ab} and \\pageref{lem:b}.\n\\end{lemma}\n"
            "\\end{document}\n",
        },
    )
    got = texsource.read(main, reported(("lemma", "main.tex", 2, "1"), ("claim", "main.tex", 6, "2")))
    lemma, claim = got
    assert (lemma.labels, claim.labels) == (("lem:b",), ("cl",))
    assert [(m.kind, m.keys, m.text) for m in lemma.mentions] == [
        ("xref", ("thm:a",), ""),
        ("xref", ("x",), ""),
        ("cite", ("knuth", "lamport"), ""),
        ("todo", (), "say {why}"),
        ("uses", ("lem:a",), ""),
        ("lean", ("A.b",), ""),
        ("ref", ("eq:ab",), ""),
        ("pageref", ("lem:b",), ""),
    ]
    assert [(m.kind, main.read_text()[slice(*m.span)]) for m in claim.mentions] == [("ref", "\\ref{eq:ab}")]


def test_a_wrapper_is_learnt_from_the_report_and_an_environment_merely_beside_a_result_is_not(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\begin{document}\n\\begin{named}{Theorem~A}\\label{thm:A}\n  Wrapped.\n\\end{named}\n"
            "\\mythm{x}\\begin{equation} x \\end{equation}\n\\begin{equation} y \\end{equation}\n\\end{document}\n",
        },
    )
    rep = reported(("namedthm", "main.tex", 2, "A"), ("theorem", "main.tex", 5, "1"))
    assert [(r.env, r.label, r.number) for r in texsource.read(main, rep)] == [("namedthm", "thm:A", "A")]


def test_an_environment_left_open_mid_edit_is_no_result_and_the_rest_still_read(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\begin{document}\n\\begin{lemma}\\label{a}A.\\end{lemma}\n\\begin{lemma}Being written\n"
            "\\begin{theorem}\\label{t}T.\\end{theorem}\n\\end{proof}\n\\end{document}\n",
        },
    )
    rep = reported(("lemma", "main.tex", 2, "1"), ("theorem", "main.tex", 4, "2"))
    assert [(r.label, r.state) for r in texsource.read(main, rep)] == [("a", "compiled"), ("t", "compiled")]


def test_a_proof_belongs_to_the_result_its_option_names_else_to_the_one_it_follows(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\begin{document}\n\\begin{lemma}\\label{a}A.\\end{lemma}\n% a comment\n"
            "\\begin{proof}By \\ref{b}.\\end{proof}\n\\begin{proof}Again, \\cite{k}.\\end{proof}\n"
            "\\begin{theorem}\\label{b}B.\\begin{proof}Inside, \\ref{x}.\\end{proof}\\end{theorem}\nProse.\n"
            "\\begin{proof}Not after a result.\\end{proof}\n"
            "\\begin{proof}[Proof of Lemma~\\ref{a}]By \\uses{b}.\\end{proof}\n\\end{document}\n",
        },
    )
    lemma, theorem = texsource.read(main, reported(("lemma", "main.tex", 2, "1"), ("theorem", "main.tex", 6, "2")))
    assert [(p.begin, [(m.kind, m.keys) for m in p.mentions]) for p in lemma.proofs] == [
        (4, [("ref", ("b",))]),
        (5, [("cite", ("k",))]),
        (9, [("uses", ("b",))]),
    ]
    assert theorem.proofs == () and [m.keys for m in theorem.mentions] == [("x",)]
    text = main.read_text()
    assert text[slice(*lemma.proofs[0].span)] == "By \\ref{b}." and lemma.proofs[0].file == "main.tex"


def test_a_fingerprint_names_a_text_whatever_its_spacing(tmp_path: Path) -> None:
    main = write(
        tmp_path,
        {
            "main.tex": "\\begin{document}\n\\begin{remark}One  two\n three.\\end{remark}\n\\begin{remark}One two three.\\end{remark}\n\\begin{remark}Four.\\end{remark}\n\\end{document}\n"
        },
    )
    rep = reported(("remark", "main.tex", 2, ""), ("remark", "main.tex", 4, ""), ("remark", "main.tex", 5, ""))
    a, b, c = texsource.read(main, rep)
    assert a.fingerprint == b.fingerprint != c.fingerprint and re.fullmatch("[0-9a-f]{12}", c.fingerprint)


@needs_pdflatex
def test_prose_is_read_in_paragraphs_outside_every_result_under_the_headings_tex_ran(tmp_path: Path) -> None:
    folder = fresh(DOCS / "sections.tex", tmp_path / "src", "sections")
    compile_tex(folder, "sections", runs=2)
    main, rep = folder / "sections.tex", texreport.read(folder / "sections.loom")
    prose = texsource.prose(main, rep, texsource.read(main, rep))
    assert [(h.name, h.number, h.title, h.label, h.line) for h in prose.headings] == [
        ("section", "1", "First", "sec:first", 6),
        ("subsection", "1.1", "Inner", "", 8),
        ("paragraph", "", "Aside", "", 13),
        ("section", "", "Unnumbered", "", 14),
        ("section", "2", "Second", "", 20),
        ("section", "A", "Extra", "", 22),
    ]
    *paragraphs, preamble = prose.paragraphs
    assert texsource.preamble(preamble.text) and (preamble.section, preamble.begin) == (-1, 1)
    assert preamble.text == main.read_text()[: preamble.span[1]] and preamble.text.endswith("\\begin{document}")
    assert not any(texsource.preamble(g.text) for g in paragraphs)
    assert [(g.text, g.section, g.begin) for g in paragraphs] == [
        ("Words before any section.", -1, 4),
        ("Prose of the first section.", 0, 7),
        ("Prose of the inner subsection.", 1, 9),  # the theorem after it is no prose
        ("A run-in heading, unnumbered.", 2, 13),
        ("Prose of an unnumbered section.", 3, 15),  # \iffalse and \appendix print nothing
        ("Prose of the appendix.", 5, 23),
    ]
    # since the last compile, a section written above keeps no number, and the rest keep theirs
    edited = fresh(main, tmp_path / "now", "sections") / "sections.tex"
    edited.write_text(main.read_text().replace("Words before", "\\section{New}\nWords before"))
    now = texsource.prose(edited, rep, texsource.read(edited, rep, folder), folder)
    assert [(h.title, h.number) for h in now.headings][:3] == [("New", ""), ("First", "1"), ("Inner", "1.1")]
    assert now.paragraphs[0].section == 0 and now.paragraphs[0].text == "Words before any section."


class Document:
    """A copy of `amsart.tex` being edited in `src`, and `good`, the copy the last good compile ran in, holding its report."""

    def __init__(self, tmp: Path) -> None:
        self.tmp, self.src, self.good, self.runs = tmp, fresh(DOCS / "amsart.tex", tmp / "src", "amsart"), tmp, 0
        assert self.compile()

    def compile(self) -> bool:
        """Compile a copy of `src` twice; it becomes the last good one only if TeX reported no error."""
        self.runs += 1
        run = self.tmp / f"run{self.runs}"
        shutil.copytree(self.src, run)
        compile_tex(run, "amsart", runs=2)
        ok = re.search(r"^! ", (run / "amsart.log").read_text(errors="replace"), re.M) is None
        self.good = run if ok else self.good
        return ok

    def edit(self, old: str, new: str) -> None:
        text = (self.src / "amsart.tex").read_text()
        assert text.count(old) == 1
        (self.src / "amsart.tex").write_text(text.replace(old, new))

    def read(self) -> dict[str, texsource.Result]:
        """The current source's results, by their first label or their first words."""
        rep = texreport.read(self.good / "amsart.loom")
        return {
            r.label or (r.text.split() or [""])[0]: r for r in texsource.read(self.src / "amsart.tex", rep, self.good)
        }


def numbers(results: dict[str, texsource.Result]) -> dict[str, tuple[str, str]]:
    return {key: (r.state, r.number) for key, r in results.items()}


@needs_pdflatex
def test_on_an_unedited_copy_every_result_is_the_one_reported_and_what_tex_skipped_is_left_out(tmp_path: Path) -> None:
    doc = Document(tmp_path)
    rep = texreport.read(doc.good / "amsart.loom")
    got = texsource.read(doc.good / "amsart.tex", rep)
    assert [r.report for r in got] == rep.results and {r.state for r in got} == {"compiled"}
    assert [r.labels for r in got] == [tuple(r.labels) for r in rep.results]
    assert "lem:hidden" not in doc.read()  # \iffalse'd: the reader finds it, the report does not
    doc.edit("  Hidden.\n", "  Hidden, and edited.\n")
    assert "lem:hidden" not in doc.read()


@needs_pdflatex
def test_a_lemma_inserted_above_shows_unconfirmed_and_the_rest_keep_their_numbers_until_a_compile(
    tmp_path: Path,
) -> None:
    doc = Document(tmp_path)
    doc.edit("\\section{One}\n", "\\section{One}\n\\begin{lemma}\\label{lem:new}\n  Inserted above.\n\\end{lemma}\n")
    got = numbers(doc.read())
    assert got["lem:new"] == ("unconfirmed", "")
    assert (got["thm:a"], got["lem:b"], got["An"]) == (("compiled", "1.1"), ("compiled", "1.2"), ("compiled", ""))
    assert doc.compile()
    got = numbers(doc.read())
    assert (got["lem:new"], got["thm:a"], got["lem:b"]) == (
        ("compiled", "1.1"),
        ("compiled", "1.2"),
        ("compiled", "1.3"),
    )


@needs_pdflatex
def test_a_renamed_label_is_matched_by_its_text_and_the_result_shows_changed(tmp_path: Path) -> None:
    doc = Document(tmp_path)
    doc.edit("\\label{thm:a}", "\\label{thm:first}")
    got = doc.read()
    assert "thm:a" not in got and numbers(got)["thm:first"] == ("changed", "1.1")
    assert got["thm:first"].report is not None and got["thm:first"].report.labels == ["thm:a"]
    assert {r.state for key, r in got.items() if key != "thm:first"} == {"compiled"}
    assert doc.compile() and numbers(doc.read())["thm:first"] == ("compiled", "1.1")


@needs_pdflatex
def test_a_new_result_is_unconfirmed_until_a_compile_reports_it(tmp_path: Path) -> None:
    doc = Document(tmp_path)
    doc.edit(
        "\\begin{thebibliography}",
        "\\begin{theorem}\\label{thm:new}\n  Written since.\n\\end{theorem}\n\\begin{thebibliography}",
    )
    got = doc.read()
    assert numbers(got)["thm:new"] == ("unconfirmed", "") and got["thm:new"].report is None
    assert got["thm:new"].text == "\\label{thm:new}\n  Written since.\n"
    assert doc.compile() and numbers(doc.read())["thm:new"] == ("compiled", "2.2")


@needs_pdflatex
def test_after_a_compile_that_fails_the_last_good_report_still_answers_and_blocks_nothing(tmp_path: Path) -> None:
    doc = Document(tmp_path)
    doc.edit("  By \\lemref", "  Hence, by \\lemref")
    doc.edit(
        "\\begin{remark}\\end{remark}\n",
        "\\begin{remark}\\end{remark}\n\\begin{lemma}\\label{lem:broken}\n  \\nosuchmacro\n\\end{lemma}\n",
    )
    good = doc.good
    assert not doc.compile() and doc.good == good
    got = numbers(doc.read())
    assert (got["lem:b"], got["lem:broken"], got["thm:a"]) == (
        ("changed", "1.2"),
        ("unconfirmed", ""),
        ("compiled", "1.1"),
    )
    doc.edit("  \\nosuchmacro\n", "  Mended.\n")
    assert doc.compile()
    got = numbers(doc.read())
    assert (got["lem:b"], got["lem:broken"]) == (("compiled", "1.2"), ("compiled", "2.2"))


@needs_pdflatex
@pytest.mark.parametrize("name", list(PAPERS))
def test_on_a_real_paper_every_reported_result_is_read_and_an_edit_moves_only_what_it_touched(
    name: str, tmp_path: Path
) -> None:
    source = paper(name)
    if source is None:
        pytest.skip(f"no copy of {name}")
    stem = PAPERS[name][0].removesuffix(".tex")
    good = fresh(source, tmp_path / name, stem)
    compile_tex(good, stem, runs=2)
    rep = texreport.read(good / f"{stem}.loom")
    got = texsource.read(good / f"{stem}.tex", rep)
    assert [r.report for r in got] == rep.results and {r.state for r in got} == {"compiled"}
    assert [r.labels for r in got] == [tuple(r.labels) for r in rep.results]
    # a result inserted above the first labelled one in the main file, whose label is renamed; above its first, where none is labelled
    main = [r for r in rep.results if r.file == f"{stem}.tex"]
    first = next((r for r in main if r.labels), main[0])
    edited = tmp_path / "edited"
    shutil.copytree(good, edited)
    lines = (edited / f"{stem}.tex").read_text().split("\n")
    lines.insert(first.begin - 1, f"\\begin{{{first.env}}}\nWritten since.\n\\end{{{first.env}}}")
    text = "\n".join(lines)
    if first.labels:
        text = re.sub(r"\\label\{" + re.escape(first.labels[0]) + r"\}", r"\\label{renamed}", text, count=1)
    (edited / f"{stem}.tex").write_text(text)
    after = texsource.read(edited / f"{stem}.tex", rep, good)
    was = next(r.text for r in got if r.report is first)
    changed = [("changed", was.replace(first.labels[0], "renamed", 1))] if first.labels else []
    assert [(r.state, r.text) for r in after if r.state != "compiled"] == [
        ("unconfirmed", "\nWritten since.\n"),
        *changed,
    ]
    assert len(after) == len(got) + 1 and sum(r.report is first for r in after) == 1
