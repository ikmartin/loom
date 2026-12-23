"""A clean LaTeX copy needs no Loom, keeps ordinary references and never replaces its source or another file."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import needs_tex
from loom.cli import main
from loom.deloom import strip

PAPER = r"""\documentclass{article}
\usepackage{amsmath, loom, amsthm}
% !LOOM tags: draft
\providecommand{\uses}[1]{}
\newcommand\lean[1]{}
\def\incomplete#1{}
\providecommand{\leanok}{}
\newtheorem{lemma}{Lemma}
\begin{document}
\begin{lemma}\label{rl-0001}\label{lem:one}
Every integer is an integer.\lean{Integer.self}\leanok
\end{lemma}
\begin{proof}
  \uses{a, {b, c}}
By definition.\incomplete{A hidden {nested} remark.}
\end{proof}
See Lemma~\ref{rl-0001}, also \ref{lem:one}.
\end{document}
"""


def test_tags_macros_and_definitions_go_but_labels_and_references_stay() -> None:
    plain = strip(PAPER)
    assert r"\usepackage{amsmath,amsthm}" in plain
    assert "!LOOM" not in plain
    assert not any("\\" + macro in plain for macro in ("uses", "lean", "incomplete"))
    assert r"\begin{lemma}\label{rl-0001}\label{lem:one}" in plain
    assert r"See Lemma~\ref{rl-0001}, also \ref{lem:one}." in plain
    assert "By definition.\n" in plain and "nested" not in plain
    assert strip(plain) == plain


@pytest.mark.parametrize(
    "env", ["verbatim", "verbatim*", "Verbatim", "lstlisting", "minted", "comment", "filecontents*"]
)
def test_literal_examples_and_ordinary_comments_are_preserved(env: str) -> None:
    literal = (
        "% A comment about \\uses{x} and \\lean{X}.\n"
        f"\\begin{{{env}}}\n% !LOOM example\n\\usepackage{{loom}}\n\\uses{{x}}\n\\end{{{env}}}\n"
        "\\verb|\\lean{x}| and \\verb*+% !LOOM example+\n"
        "\\lstinline!\\uses{x}!\n"
        "\\\\uses{x} and \\usesExtra{x}\n"
    )
    assert strip(literal) == literal
    assert strip(literal + "\\uses{gone}\n") == literal


def test_plain_macro_block_and_multiline_arguments() -> None:
    source = (
        "% !LOOM begin loom-macros\n"
        "\\providecommand{\\nest}[1]{\\input{#1}}\n"
        "% !LOOM end loom-macros\n"
        "\\RequirePackage[option]{loom}\n"
        "\\newcommand{\\ordinary}[1]{#1}\n"
        "\\uses % a comment in an argument\n{one, {two}, \\{three\\}}\n"
        "Text. % !LOOM tags: done\n"
    )
    assert strip(source) == "\\newcommand{\\ordinary}[1]{#1}\nText. \n"


def test_removed_macros_do_not_join_control_words_and_nested_directives_are_removed_once() -> None:
    assert strip(r"$\alpha\uses{x}y$") == r"$\alpha{}y$"
    assert strip("\\uses{a, % !LOOM tags: hidden\nb}\nAfter.\n") == "After.\n"
    assert strip("\\providecommand{\\uses}[1]{% !LOOM hidden\n}\nAfter.\n") == "After.\n"
    assert strip(r"\newcommand{\ordinary}[1]{#1\uses{x}}") == r"\newcommand{\ordinary}[1]{#1}"


@pytest.mark.parametrize("alias", ["--to", "--output", "-o"])
def test_command_works_outside_a_quilt_and_preserves_source_bytes(tmp_path: Path, alias: str) -> None:
    source, target = tmp_path / "draft.tex", tmp_path / "plain.tex"
    before = PAPER.replace("\n", "\r\n").encode()
    source.write_bytes(before)
    result = CliRunner().invoke(main, ["deloom", str(source), alias, str(target)])
    assert result.exit_code == 0, result.output
    assert source.read_bytes() == before
    assert target.read_bytes() == strip(before.decode()).encode()
    assert b"\r\n" in target.read_bytes() and b"\n" not in target.read_bytes().replace(b"\r\n", b"")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["draft.tex", "plain.tex"]


@pytest.mark.parametrize("how", ["source", "existing", "symlink", "hardlink"])
def test_an_output_never_overwrites_an_existing_file(tmp_path: Path, how: str) -> None:
    source, target = tmp_path / "draft.tex", tmp_path / "plain.tex"
    source.write_text(PAPER)
    if how == "source":
        target = source
    elif how == "existing":
        target.write_text("The author's other draft.")
    elif how == "symlink":
        target.symlink_to(source)
    else:
        target.hardlink_to(source)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    result = CliRunner().invoke(main, ["deloom", str(source), "--to", str(target)])
    assert result.exit_code == (2 if how in {"source", "symlink"} else 1)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("\\uses{unclosed", "closed brace"),
        ("\\lean", "closed brace"),
        ("\\nest{node}", "expand legacy"),
        ("% !LOOM begin loom-macros\n", "end marker"),
    ],
)
def test_an_incomplete_export_writes_nothing(tmp_path: Path, source: str, reason: str) -> None:
    path, target = tmp_path / "draft.tex", tmp_path / "plain.tex"
    path.write_text("% ordinary comment\n" + source)
    result = CliRunner().invoke(main, ["deloom", str(path), "--to", str(target)])
    assert result.exit_code == 1 and "line 2" in result.output and reason in result.output
    assert not target.exists()


@needs_tex
def test_cleaned_source_compiles_without_loom_and_keeps_cross_references(tmp_path: Path) -> None:
    (tmp_path / "plain.tex").write_text(strip(PAPER))
    done = subprocess.run(
        [
            "latexmk",
            "-norc",
            "-pdf",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-pdflatex=pdflatex -no-shell-escape %O %S",
            "plain.tex",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert (tmp_path / "plain.pdf").is_file()
    aux = (tmp_path / "plain.aux").read_text()
    assert r"\newlabel{rl-0001}{{1}{1}" in aux and r"\newlabel{lem:one}{{1}{1}" in aux
    assert "undefined references" not in (tmp_path / "plain.log").read_text()
