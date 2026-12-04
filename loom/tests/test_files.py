"""The quilt's files as the viewer lists them, how each opens, and opening one in its own application only where that runs no code."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from loom import files
from loom.tex import Build


def quilt(tmp_path: Path) -> Path:
    q = tmp_path / "q"
    for rel in (
        "draft.tex",
        "preamble.tex",
        "old/draft2.tex",
        "refs.bib",
        "figures/plot.pdf",
        "data/table.xlsx",
        "data/run.ipynb",
        "notes/ideas.md",
        "draft.aux",
        "draft.synctex.gz",
        ".loom/state",
        "node_modules/x/index.js",
        "lean/.lake/build/out.olean",
        "scripts/run.sh",
        "page.html",
    ):
        (q / rel).parent.mkdir(parents=True, exist_ok=True)
        (q / rel).write_text(rel, encoding="utf-8")
    return q


def test_the_listing_leaves_out_dot_names_tools_folders_and_latex_s_own_files(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    (tmp_path / "outside.pdf").write_text("x", encoding="utf-8")
    (q / "away.pdf").symlink_to(tmp_path / "outside.pdf")
    listed = {f["path"]: f["opens"] for f in files.listing(q, "draft.tex", {"draft.tex", "preamble.tex"})}
    assert listed == {
        "draft.tex": "document",
        "preamble.tex": "document",
        "old/draft2.tex": "source",
        "refs.bib": None,
        "figures/plot.pdf": "pdf",
        "data/table.xlsx": "app",
        "data/run.ipynb": "app",
        "notes/ideas.md": "markup",
        "scripts/run.sh": None,
        "page.html": None,
    }
    assert list(listed) == sorted(listed)


def test_latex_s_own_files_are_listed_and_agents_config_files_left_out_as_the_person_says(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    for rel in ("AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"):
        (q / rel).write_text(rel, encoding="utf-8")
    plain = {f["path"] for f in files.listing(q, "draft.tex")}
    assert {"AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"} <= plain and "draft.aux" not in plain
    shown = {f["path"] for f in files.listing(q, "draft.tex", aux=True, agents=False)}
    assert shown == plain - {"AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"} | {"draft.aux", "draft.synctex.gz"}


def test_in_a_git_work_tree_what_git_ignores_is_not_listed(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    (q / ".gitignore").write_text("old/\n*.ipynb\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(q)], check=True)
    paths = [f["path"] for f in files.listing(q, "draft.tex")]
    assert "old/draft2.tex" not in paths and "data/run.ipynb" not in paths
    assert "data/table.xlsx" in paths and "draft.tex" in paths


@pytest.mark.parametrize(
    ("rel", "code"),
    [
        ("data/gone.xlsx", "no-such-file"),
        ("../outside.xlsx", "no-such-file"),
        ("draft.aux", "no-such-file"),
        ("scripts/run.sh", "not-openable"),
        ("page.html", "not-openable"),
        ("data/macro.xlsx", "not-openable"),
    ],
    ids=["not there", "outside", "not listed", "a script", "a web page", "executable"],
)
def test_a_file_opens_in_its_application_only_when_listed_and_inert(tmp_path: Path, rel: str, code: str) -> None:
    q = quilt(tmp_path)
    (tmp_path / "outside.xlsx").write_text("x", encoding="utf-8")
    (q / "data/macro.xlsx").write_text("x", encoding="utf-8")
    os.chmod(q / "data/macro.xlsx", 0o755)
    listed = [f["path"] for f in files.listing(q, "draft.tex")] + ["data/gone.xlsx", "../outside.xlsx"]
    with pytest.raises(files.Refused) as refused:
        files.open_command(q, rel, listed, platform="darwin")
    assert refused.value.code == code


def test_the_command_is_open_on_a_mac_xdg_open_on_linux_and_none_elsewhere(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    listed = [f["path"] for f in files.listing(q, "draft.tex")]
    where = str((q / "data/table.xlsx").resolve())
    assert files.open_command(q, "data/table.xlsx", listed, platform="darwin") == ["open", where]
    assert files.open_command(q, "data/table.xlsx", listed, platform="linux") == ["xdg-open", where]
    with pytest.raises(files.Refused, match="unsupported"):
        files.open_command(q, "data/table.xlsx", listed, platform="win32")


def test_the_files_a_compile_read_come_from_its_fls(tmp_path: Path) -> None:
    """Only the quilt's files, named relative to the stage or by their full path there; TeX's own files and the run's output are not the quilt's."""
    q = tmp_path / "q"
    (q / "paper").mkdir(parents=True)
    build = Build(q, "paper/main.tex")
    assert build.inputs() == set()
    build.out.mkdir(parents=True)
    build.stage.mkdir(parents=True)
    (build.stage / "sections").mkdir()
    lines = [
        f"PWD {build.stage}",
        "INPUT /usr/local/texlive/2026/texmf-dist/tex/latex/base/article.cls",
        "INPUT main.tex",
        "INPUT ./sections/intro.tex",
        f"INPUT {build.stage}/macros.sty",
        f"INPUT {build.out}/main.aux",
        "OUTPUT main.log",
    ]
    (build.out / "main.fls").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert build.inputs() == {"paper/main.tex", "paper/sections/intro.tex", "paper/macros.sty"}
