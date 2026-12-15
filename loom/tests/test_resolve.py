"""`loom resolve`: a result found by what an agent has in hand, with what it uses and what uses it.

The finding and the answer are tested on small sources against reports written by hand; the command on `texreport/amsart.tex` compiled as `loom serve` compiles it, in an isolated TeX tree; the real papers, where a copy is at hand (`test_texreport.paper`), against what their PDFs print.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import needs_tex
from loom import resolve, texreport, texsource
from loom.cli import main
from loom.tex import Build
from loom.texreport import Label, Report
from loom.texreport import Result as Reported
from pdf_heads import printed
from test_records import Quilt
from test_texreport import DOCS, PAPERS, PDFLATEX, compile_tex, fresh, paper

needs_pdflatex = pytest.mark.skipif(PDFLATEX is None, reason="pdflatex is not installed")

SOURCE = (
    "\\begin{document}\n"  # 1
    "\\begin{lemma}[Key]\\label{a}A, by \\cite{k}.\\end{lemma}\n"  # 2
    "\\begin{proof}By \\ref{eq:t} and \\cite{k, m}.\\end{proof}\n"  # 3
    "\\begin{theorem}\\label{t}\n  \\begin{equation}\\label{eq:t} x \\end{equation}\n  By \\uses{a}.\n\\end{theorem}\n"  # 4-7
    "\\begin{remark}Note \\cref{a}.\\end{remark}\n"  # 8
    "\\begin{remark}Another.\\end{remark}\n"  # 9
    "\\begin{proof}[Proof of Lemma~\\ref{a}]Again by \\ref{t}.\\end{proof}\n"  # 10
    "\\end{document}\n"
)


def document(tmp_path: Path) -> tuple[list[texsource.Result], Report]:
    """SOURCE read against a report of its last good compile: Lemma 1 (Key), Theorem 1, two unnumbered remarks, and `eq:t` in the theorem."""
    (tmp_path / "main.tex").write_text(SOURCE)
    heads = [
        ("lemma", "Lemma", "1", 2),
        ("theorem", "Theorem", "1", 4),
        ("remark", "Remark", "", 8),
        ("remark", "Remark", "", 9),
    ]
    results = [
        Reported(i, 0, env, "main.tex", line, name=name, number=n) for i, (env, name, n, line) in enumerate(heads, 1)
    ]
    results[0].note = "Key"
    rep = Report(["lemma", "theorem", "remark"], results, [], {"eq:t": Label("eq:t", "1", 2, "main.tex", 5)})
    return texsource.read(tmp_path / "main.tex", rep), rep


def test_a_result_is_found_by_its_head_its_number_a_label_its_fingerprint_or_a_line_in_it(tmp_path: Path) -> None:
    results, rep = document(tmp_path)
    lemma, theorem, first, second = results
    for query in [
        "Lemma 1",
        "lemma~1",
        "Lemma 1 (Key).",
        " Lemma 1. ",
        "lem 1",
        "a",
        lemma.fingerprint,
        "main.tex:2",
        "main.tex:3",
        "main.tex:10",
    ]:
        assert resolve.find(results, rep, query) == [lemma], query
    for query in ["Theorem 1", "t", "eq:t", "main.tex:6"]:
        assert resolve.find(results, rep, query) == [theorem], query
    assert resolve.find(results, rep, "sub/main.tex:2", "sub") == resolve.find(results, rep, "./main.tex:2") == [lemma]
    assert resolve.find(results, rep, second.fingerprint) == [second]


def test_a_query_naming_several_results_finds_each_and_one_naming_none_finds_none(tmp_path: Path) -> None:
    results, rep = document(tmp_path)
    lemma, theorem, first, second = results
    assert resolve.find(results, rep, "1") == [lemma, theorem]
    assert resolve.find(results, rep, "Remark") == [first, second]
    for query in ["Lemma 2", "lem 2", "thm 1", "b", "main.tex:1", "main.tex:11", "other.tex:2", ""]:
        assert resolve.find(results, rep, query) == [], query


def test_what_a_result_uses_in_its_statement_and_proofs_and_what_uses_it_are_listed(tmp_path: Path) -> None:
    results, rep = document(tmp_path)
    lemma, theorem, first, _ = results
    assert resolve.describe(lemma, results, rep, tmp_path) == "\n".join(
        [
            "Lemma 1 (Key), main.tex lines 2–2",
            "  label a",
            "  proof main.tex lines 3–3",
            "  proof main.tex lines 10–10",
            "  compiled: as the last good compile read it",
            "",
            "\\begin{lemma}[Key]\\label{a}A, by \\cite{k}.\\end{lemma}",
            "",
            "Uses 1 result:",
            "  Theorem 1  in the proof  t",
            "Cites 2 works:",
            "  in the statement and proof  k",
            "  in the proof                m",
            "Used by 2 results:",
            "  Theorem 1  t",
            "  Remark",
        ]
    )
    said = resolve.describe(first, results, rep, tmp_path).split("\n")
    assert said[-4:] == ["Uses 1 result:", "  Lemma 1 (Key)  a", "Cites no work.", "Used by no result."]


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    """A quilt holding `amsart.tex`, compiled as `loom serve` compiles it on a save."""
    q = fresh(DOCS / "amsart.tex", tmp_path / "q", "amsart")
    assert Build(q, "amsart.tex").compile().ok
    return q


def run(q: Path, *words: str) -> tuple[int, str, str]:
    done = CliRunner().invoke(main, ["resolve", "--quilt", str(q), *words])
    return done.exit_code, done.stdout, done.stderr


@needs_tex
def test_loom_resolve_answers_from_the_last_good_compile_and_the_source_as_it_stands(quilt: Path) -> None:
    code, out, _ = run(quilt, "Theorem", "A")
    assert code == 0 and out.startswith("Theorem A, amsart.tex lines 41–43\n  label thm:A\n  compiled: as the last")
    assert "\\begin{named}{Theorem~A}\\label{thm:A}\n" in out and out.endswith("Used by no result.\n")
    assert "Uses 1 result:\n  Lemma 1.2 (Key $|x|$ bound)  lem:b\nCites no work.\n" in out
    text = (quilt / "amsart.tex").read_text()
    (quilt / "amsart.tex").write_text(text.replace("A wrapped theorem", "A wrapped theorem, edited"))
    code, out, _ = run(quilt, "thm:A")
    assert code == 0 and "  changed since the last good compile, whose number it keeps\n" in out
    assert "A wrapped theorem, edited" in out
    (quilt / "amsart.tex").write_text(text.replace("A wrapped theorem", "\\nosuchmacro A wrapped theorem"))
    assert not Build(quilt, "amsart.tex").compile().ok
    code, out, _ = run(quilt, "Theorem", "A")
    assert code == 0 and "  changed since the last good compile" in out and "\\nosuchmacro A wrapped" in out


@needs_tex
def test_loom_resolve_refuses_a_query_naming_several_results_or_none_and_names_what_to_ask(quilt: Path) -> None:
    code, _, err = run(quilt, "Remark")
    assert code == 2 and err.startswith("'Remark' names 2 results of amsart.tex; ask again with one of these:\n")
    asks = [line.split("loom resolve ")[1] for line in err.splitlines()[1:]]
    assert asks == ["amsart.tex:44", "amsart.tex:51"]
    assert [run(quilt, ask)[1].split("\n")[0] for ask in asks] == [
        "Remark, amsart.tex lines 44–46",
        "Remark, amsart.tex lines 51–51",
    ]
    assert run(quilt, f"{quilt}/amsart.tex:51")[1] == run(quilt, "amsart.tex:51")[1] != ""
    code, out, err = run(quilt, "Lemma", "9.9")
    assert (code, out) == (2, "") and err.startswith("'Lemma 9.9' names no result or section of amsart.tex")


@needs_tex
def test_loom_resolve_takes_the_head_a_paper_naming_its_theorems_by_macros_prints(tmp_path: Path) -> None:
    q = fresh(DOCS / "lyx.tex", tmp_path / "q", "lyx")
    assert Build(q, "lyx.tex").compile().ok
    code, out, _ = run(q, "Lemma 2.1")
    assert code == 0 and out.startswith("Lemma 2.1, lyx.tex lines 33–35\n  label lem:key\n")
    assert "Uses 1 result:\n  Theorem 1.1  thm:main\n" in out


def test_loom_resolve_without_a_compile_says_to_serve_the_quilt_and_writes_nothing(
    tmp_path: Path, isolated_home: Path
) -> None:
    q = fresh(DOCS / "amsart.tex", tmp_path / "q", "amsart")
    code, _, err = run(q, "Theorem", "A")
    assert (
        code == 1
        and err
        == "Error: no compile of amsart.tex has reported its results yet: loom serve compiles it while the person has it open in the viewer\n"
    )
    assert not any(isolated_home.iterdir()) and sorted(p.name for p in q.iterdir()) == ["amsart.tex"]


@needs_pdflatex
@pytest.mark.parametrize("name", list(PAPERS))
def test_on_a_real_paper_every_result_the_pdf_prints_resolves(name: str, tmp_path: Path) -> None:
    source = paper(name)
    if source is None:
        pytest.skip(f"no copy of {name}")
    main_file, by_hand = PAPERS[name]
    stem = main_file.removesuffix(".tex")
    folder = fresh(source, tmp_path / name, stem)
    compile_tex(folder, stem, runs=2)
    rep = texreport.read(folder / f"{stem}.loom")
    results = texsource.read(folder / main_file, rep)
    heads = Counter(head for _, head, _ in printed(folder / f"{stem}.pdf") if head not in by_hand)
    found = {head: resolve.find(results, rep, head) for head in heads}
    assert heads and {head: len(named) for head, named in found.items()} == heads
    for head, named in found.items():
        for r in named:
            assert r.report is not None and r.report.printed == head
            ask = r.label if heads[head] > 1 and r.label else f"{r.file}:{r.begin}" if heads[head] > 1 else head
            assert resolve.find(results, rep, ask) == [r], ask


def test_the_preamble_is_a_unit_of_prose_after_the_body_s_named_the_preamble(tmp_path: Path) -> None:
    q = Quilt(tmp_path, "\\documentclass{article}\n% \\begin{document}\n\\begin{document}\nWords before any section.\n\\end{document}\n")  # fmt: skip
    prose = q.now().prose
    assert [g.text for g in prose.paragraphs][0] == "Words before any section."
    *_, last = prose.paragraphs
    assert texsource.preamble(last.text) and (last.begin, last.end, last.section) == (1, 3, -1)
    assert last.text.endswith("% \\begin{document}\n\\begin{document}")
    assert resolve.named(q.now().unit(f"p{len(prose.paragraphs) - 1}")) == "the preamble"  # type: ignore[arg-type]
    assert resolve.named(q.now().unit("p0")) == "the front matter"  # type: ignore[arg-type]
