"""A quilt's main document is found from its source, staged apart from the person's folder, and compiled with latexmk: a failed save keeps the last good PDF and says TeX's own error with its file and line."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import needs_tex
from loom import fence, tex, texreport
from loom.tex import Build, NoMainDocument, first_error, main_document

DOC = "\\documentclass{article}\n\\begin{document}\n%s\n\\end{document}\n"


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_the_main_document_is_the_one_tex_file_that_begins_a_document(tmp_path: Path) -> None:
    """A preamble with `\\documentclass` and no `\\begin{document}`, a commented-out class and a hidden folder's document are not candidates."""
    q = _write(
        tmp_path,
        {
            "paper/draft.tex": "\\input{preamble}\n" + DOC % "x",
            "paper/preamble.tex": "\\documentclass{amsart}\n",
            "notes.tex": "% \\documentclass{article}\n% \\begin{document}\nx\n",
            ".old/main.tex": DOC % "x",
        },
    )
    assert main_document(q) == "paper/draft.tex"


@pytest.mark.parametrize("files", [{}, {"a.tex": DOC % "a", "b/c.tex": DOC % "c"}], ids=["none", "two"])
def test_no_main_document_or_two_is_refused_with_the_candidates(tmp_path: Path, files: dict[str, str]) -> None:
    with pytest.raises(NoMainDocument) as caught:
        main_document(_write(tmp_path, files))
    assert caught.value.found == sorted(files)


def test_the_stage_mirrors_the_document_s_folder_and_nothing_else(tmp_path: Path) -> None:
    """Build products from the person's editor and hidden folders stay out, a `.bbl` stays where no `.bib` is, a link inside the quilt is copied as what it reaches, a link out of the quilt or into a hidden folder is left out, and a file removed from the folder leaves the stage; the folder itself is never written."""
    q = _write(
        tmp_path / "q",
        {
            "paper/main.tex": DOC % "x",
            "paper/main.aux": "stale",
            "paper/main.bbl": "kept",
            "paper/fig/a.pdf": "%PDF",
            "paper/.git/config": "secret",
            "shared/macros.sty": "\\relax",
            ".loom/kept.txt": "secret",
        },
    )
    _write(tmp_path, {"outside.tex": "secret"})
    (q / "paper/macros.sty").symlink_to("../shared/macros.sty")
    (q / "paper/out.tex").symlink_to(tmp_path / "outside.tex")
    (q / "paper/kept.txt").symlink_to("../.loom/kept.txt")
    before = sorted(p.as_posix() for p in (q / "paper").rglob("*"))
    b = Build(q, "paper/main.tex")
    b.sync()
    staged = sorted(p.relative_to(b.stage).as_posix() for p in b.stage.rglob("*") if p.is_file())
    assert staged == ["fig/a.pdf", "macros.sty", "main.bbl", "main.tex"]
    assert not (b.stage / "macros.sty").is_symlink() and (b.stage / "macros.sty").read_text() == "\\relax"
    (q / "paper/fig/a.pdf").unlink()
    (q / "paper/main.tex").write_text(DOC % "y", encoding="utf-8")
    b.sync()
    assert not (b.stage / "fig/a.pdf").exists() and "y" in (b.stage / "main.tex").read_text()
    assert sorted(p.as_posix() for p in (q / "paper").rglob("*")) == [x for x in before if not x.endswith("a.pdf")]
    _write(q, {"paper/refs.bib": "@misc{a}"})
    assert "main.bbl" not in b.files()


def test_the_build_lives_in_loom_s_cache_apart_for_each_document(tmp_path: Path, isolated_home: Path) -> None:
    a, b = Build(tmp_path, "a/main.tex"), Build(tmp_path, "b/main.tex")
    assert a.folder.parent == isolated_home / ".cache/loom/builds" and a.folder != b.folder
    assert a.folder.name.startswith("main-") and a.pdf == a.folder / "out/main.pdf"


LOG = """\
(./main.tex
LaTeX2e <2023-11-01>
./main.tex:3: a line a document wrote that only looks like an error
(/usr/local/texlive/2024/texmf-dist/tex/latex/base/size10.clo)
%s
"""


@pytest.mark.parametrize(
    ("error", "file", "line", "message"),
    [
        (
            "./main.tex:7: Undefined control sequence.\nl.7 Some \\foo\n            bar\nThe control sequence at the end of the top line",
            "paper/main.tex",
            7,
            "Undefined control sequence.\nl.7 Some \\foo\n            bar",
        ),
        (
            "./sections/one.tex:2: LaTeX Error: Environment lemmma undefined.\n\nSee the LaTeX manual or LaTeX Companion for explanation.\nType  H <return>  for immediate help.\n ...\n\nl.2 \\begin{lemmma}\n\nYour command was ignored.",
            "paper/sections/one.tex",
            2,
            "LaTeX Error: Environment lemmma undefined.\nl.2 \\begin{lemmma}",
        ),
        (
            "/usr/local/texlive/2024/texmf-dist/tex/latex/amsmath/amsmath.sty:12: Missing $ inserted.\n<inserted text> \n                $",
            "amsmath.sty",
            12,
            "Missing $ inserted.\n<inserted text> \n                $",
        ),
        ("! Emergency stop.\n<*> main.tex\n", None, None, "Emergency stop.\n<*> main.tex"),
        (
            './main.tex:4: Package fontspec Error: \n(fontspec)                The font "Fancy" cannot be found; this\n(fontspec)                may be but usually is not a fontspec bug.\n\nFor immediate help type H <return>.\n ...                                              \n\nl.4 \\setmainfont{Fancy}\n',
            "paper/main.tex",
            4,
            'Package fontspec Error: The font "Fancy" cannot be found; this may be but usually is not a fontspec bug.\nl.4 \\setmainfont{Fancy}',
        ),
    ],
    ids=["control sequence", "latex error in an input", "in a package", "no file", "a package's lines after it"],
)
def test_the_first_error_is_tex_s_own_message_with_its_file_and_line(
    tmp_path: Path, error: str, file: str | None, line: int | None, message: str
) -> None:
    """TeX's error line and its context, without the help text; a line a document wrote that only looks like an error is not one; a file in the stage is named quilt-relative, any other by its name."""
    said = first_error(LOG % error, "", tmp_path, "paper/main.tex")
    assert (said.message, said.file, said.line) == (message, file, line)


def test_with_no_error_in_the_log_latexmk_s_summary_is_said(tmp_path: Path) -> None:
    said = "Latexmk: blah\nCollected error summary (may duplicate other messages):\n  biber: Command for 'biber' gave return code 2\n"
    assert first_error("", said, tmp_path, "main.tex").message == "biber: Command for 'biber' gave return code 2"
    assert first_error("", "a\nlast words\n\n", tmp_path, "main.tex").message == "last words"


@needs_tex
def test_a_broken_save_keeps_the_last_good_pdf_and_says_tex_s_error(tmp_path: Path) -> None:
    """A good compile makes the PDF; a broken one fails with TeX's message, file and line and leaves the PDF and aux as they were; a mended one compiles again. The document's folder gains nothing."""
    q = _write(tmp_path / "q", {"main.tex": DOC % "\\section{One}\\label{s} See \\ref{s}."})
    b = Build(q, "main.tex")
    first = b.compile()
    assert first.ok and first.new_pdf, first.message
    good, aux = b.pdf.read_bytes(), (b.out / "main.aux").read_bytes()
    _write(q, {"main.tex": DOC % "\\section{One}\n\\undefinedmacro"})
    broken = b.compile()
    assert not broken.ok and not broken.new_pdf
    assert broken.message.startswith("Undefined control sequence.\nl.4 \\undefinedmacro") and broken.file == "main.tex"
    assert broken.line == 4
    assert b.pdf.read_bytes() == good and (b.out / "main.aux").read_bytes() == aux
    _write(q, {"main.tex": DOC % "\\section{Two}"})
    mended = b.compile()
    assert mended.ok and mended.new_pdf and b.pdf.read_bytes() != good
    assert sorted(os.listdir(q)) == ["main.tex"]


@needs_tex
def test_a_compile_reports_the_document_s_results_beside_its_pdf(tmp_path: Path) -> None:
    """The compile runs with loom's report hooks, fenced where the fence is up, so the last good PDF has TeX's report beside it, its results numbered and placed as printed; the document's folder gains nothing."""
    body = "\\newtheorem{lemma}{Lemma}\n\\begin{document}\n\\begin{lemma}\\label{one}\nOne.\n\\end{lemma}\n\\end{document}\n"
    q = _write(tmp_path / "q", {"main.tex": "\\documentclass{article}\n" + body})
    b = Build(q, "main.tex")
    done = b.compile()
    assert done.ok, done.message
    [lemma] = texreport.read(b.report).results
    assert (lemma.printed, lemma.labels, lemma.begin, lemma.end) == ("Lemma 1", ["one"], 4, 6)
    assert lemma.start is not None and lemma.start.page == 1
    assert fence.state() is not None or "texreport.tex" in (b.out / "main.log").read_text(errors="replace")
    assert sorted(os.listdir(q)) == ["main.tex"]


@needs_tex
def test_a_save_that_changes_nothing_makes_no_new_pdf(tmp_path: Path) -> None:
    q = _write(tmp_path / "q", {"main.tex": DOC % "x"})
    b = Build(q, "main.tex")
    assert b.compile().new_pdf
    os.utime(q / "main.tex")
    again = b.compile()
    assert again.ok and not again.new_pdf


@needs_tex
@pytest.mark.skipif(shutil.which("xelatex") is None, reason="no xelatex on PATH")
def test_the_engine_quilt_toml_names_compiles_the_next_save_afresh_and_a_tex_program_line_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change of `[tex] engine` compiles the document again with that engine, from nothing, since one engine's aux can mislead another; the document's own `% !TEX program` line wins over it."""
    seen: list[list[str]] = []
    real = tex.subprocess.Popen

    def popen(cmd: list[str], *args: object, **kwargs: object) -> subprocess.Popen[str]:
        seen.append(list(cmd))
        return real(cmd, *args, **kwargs)  # type: ignore[call-overload,no-any-return]

    monkeypatch.setattr(tex.subprocess, "Popen", popen)
    q = _write(tmp_path / "q", {"main.tex": DOC % "x"})
    b = Build(q, "main.tex")
    assert b.compile().ok and "-pdf" in seen[-1]
    (q / "quilt.toml").write_text('[tex]\nengine = "xelatex"\n', encoding="utf-8")
    assert b.compile().new_pdf and "-xelatex" in seen[-1]
    assert (b.out / tex.ENGINE).read_text(encoding="utf-8") == "xelatex"
    (q / "main.tex").write_text("% !TEX program = pdflatex\n" + DOC % "x", encoding="utf-8")
    assert b.compile().ok and "-pdf" in seen[-1]


@needs_tex
def test_a_compile_stopped_from_another_thread_says_so_and_keeps_the_last_pdf(tmp_path: Path) -> None:
    import threading

    q = _write(tmp_path / "q", {"main.tex": DOC % "x"})
    b = Build(q, "main.tex")
    assert b.compile().ok
    good = b.pdf.read_bytes()
    _write(q, {"main.tex": DOC % "\\loop\\iftrue\\repeat"})
    timer = threading.Timer(1.0, b.stop)
    timer.start()
    stopped = b.compile()
    timer.join()
    assert not stopped.ok and stopped.message == "the compile was stopped" and b.pdf.read_bytes() == good


@needs_tex
def test_a_compile_keeps_the_tex_files_it_read_and_a_failed_one_leaves_them(tmp_path: Path) -> None:
    q = _write(
        tmp_path / "q", {"main.tex": DOC % "\\input{part}", "part.tex": "Good.", "sub/x.tex": "x", "fig.txt": "f"}
    )
    b = Build(q, "main.tex")
    assert b.compile().ok
    kept = {p.relative_to(b.sources).as_posix() for p in b.sources.rglob("*") if p.is_file()}
    assert kept == {"main.tex", "part.tex", "sub/x.tex"} and (b.sources / "part.tex").read_text() == "Good."
    _write(q, {"part.tex": "\\undefinedmacro"})
    assert not b.compile().ok and (b.sources / "part.tex").read_text() == "Good."


def test_a_compile_that_cannot_start_latexmk_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    q = _write(tmp_path / "q", {"main.tex": DOC % "x"})
    monkeypatch.setattr(tex.shutil, "which", lambda *a, **k: str(tmp_path / "no-latexmk"))
    monkeypatch.setattr(tex.fence, "state", lambda: "absent")
    said = Build(q, "main.tex").compile()
    assert not said.ok and said.message.startswith("latexmk could not start")
