"""The quilt's files as the viewer lists them, how each opens, and opening one in its own application only where that runs no code."""

from __future__ import annotations

import os
import subprocess
import tracemalloc
from pathlib import Path

import pytest

from loom import documents, files, notes, person, quiltfile
from loom.tex import Build

#: The quilt's document, with the files it reads.
DRAFT = {"draft.tex": {"draft.tex", "preamble.tex"}}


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
    listed = {f["path"]: f["opens"] for f in files.listing(files.shown(q), DRAFT)}
    assert listed == {
        "draft.tex": "document",
        "preamble.tex": "part",
        "old/draft2.tex": "source",
        "refs.bib": "text",
        "figures/plot.pdf": "pdf",
        "data/table.xlsx": "app",
        "data/run.ipynb": "app",
        "notes/ideas.md": "markup",
        "scripts/run.sh": "text",
        "page.html": "widget",
    }
    assert list(listed) == sorted(listed)
    drafts = {**DRAFT, "old/draft2.tex": {"old/draft2.tex", "preamble.tex"}}
    assert {f["path"]: f["read_by"] for f in files.listing(files.shown(q), drafts) if "read_by" in f} == {
        "preamble.tex": ["draft.tex", "old/draft2.tex"]
    }


def test_latex_s_own_files_are_listed_and_agents_config_files_left_out_as_the_person_says(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    for rel in ("AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"):
        (q / rel).write_text(rel, encoding="utf-8")
    plain = {f["path"] for f in files.listing(files.shown(q), DRAFT)}
    assert {"AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"} <= plain and "draft.aux" not in plain
    shown = {f["path"] for f in files.listing(files.shown(q), DRAFT, aux=True, agents=False)}
    assert shown == plain - {"AGENTS.md", "notes/CLAUDE.md", "notes/GEMINI.md"} | {"draft.aux", "draft.synctex.gz"}


def test_in_a_git_work_tree_what_git_ignores_is_not_listed(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    (q / ".gitignore").write_text("old/\n*.ipynb\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(q)], check=True)
    paths = [f["path"] for f in files.listing(files.shown(q), DRAFT)]
    assert "old/draft2.tex" not in paths and "data/run.ipynb" not in paths
    assert "data/table.xlsx" in paths and "draft.tex" in paths


def _git(at: Path, *args: str) -> None:
    """git at `at`, with no configuration but the repository's: HOME is the test's own (`conftest`), and the machine's file is not read."""
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}
    who = ["-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "protocol.file.allow=always"]
    subprocess.run(["git", *who, "-C", str(at), *args], check=True, capture_output=True, env=env)


def _put(q: Path, held: dict[str, str]) -> None:
    for rel, text in held.items():
        (q / rel).parent.mkdir(parents=True, exist_ok=True)
        (q / rel).write_text(text, encoding="utf-8")


def test_what_the_quilt_s_files_ignore_names_is_never_entered_listed_a_note_or_a_document(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    doc = "\\documentclass{article}\\begin{document}x\\end{document}\n"
    _put(q, {"dev/vmaker/docs/a.md": "# A", "dev/paper.tex": doc, "notes/sim/out.md": "# Out", "notes/kept.md": "# Kept", "runs/a.csv": "1", "docs/runs/b.csv": "2", "sim.log.md": "x"})  # fmt: skip
    _git(q / "dev/vmaker", "init")  # a repository in a folder loom leaves out stays out
    (q / "quilt.toml").write_text('[files]\nignore = ["/dev/", "notes/sim/", "runs/", "*.log.md"]\n', encoding="utf-8")
    found = files.walk(q)
    assert not [
        f for f in found.files if f.startswith(("dev/", "notes/sim/", "runs/", "docs/runs/")) or f == "sim.log.md"
    ]
    assert not [d for d in found.folders if d.startswith(("dev", "notes/sim", "runs", "docs/runs"))]
    assert {"notes/kept.md", "draft.tex", "notes/ideas.md"} <= set(found.files)
    assert [n.path for n in notes.index(q, found.files)] == ["notes/ideas.md", "notes/kept.md"]
    assert "dev/paper.tex" not in documents.listed(q)
    assert not documents.holds(q, "dev/paper.tex") and files.left(q, "dev/paper.tex")
    (q / "quilt.toml").write_text("", encoding="utf-8")  # with no list, loom enters it again
    assert documents.holds(q, "dev/paper.tex") and documents.listed(q) == ["dev/paper.tex"]
    assert "notes/sim/out.md" in files.walk(q).files
    with pytest.raises(person.Refused):
        quiltfile.save(q, {"files": {"ignore": ["../elsewhere/"]}})


@pytest.mark.parametrize("repository", [True, False], ids=["a repository", "not one"])
def test_each_repository_in_the_quilt_is_listed_as_its_own_git_lists_it(tmp_path: Path, repository: bool) -> None:
    """At the top, three folders down, and one inside that; what each ignores is not listed, and neither a repository under a dot name nor a folder one ignores is ever entered."""
    q = tmp_path / "q"
    inner = {"trading": "*.log\n", "a/b/rec": "data/\n", "a/b/rec/lib/deep": "out/\n", ".claude/worktrees/w": ""}
    for at, rules in inner.items():
        _put(q, {f"{at}/.gitignore": rules, f"{at}/kept.md": "", f"{at}/x.log": "", f"{at}/data/d.bin": "", f"{at}/out/o": ""})  # fmt: skip
    _put(q, {"draft.tex": "", "a/b/x.log": ""})
    for at in [*inner, *([""] if repository else [])]:
        _git(q / at, "init", "-q")
    _git(q / "trading", "add", "-f", "x.log")  # one git tracks is listed, whatever the rules say
    found = files.walk(q)
    assert found.files == [
        "a/b/rec/kept.md",
        "a/b/rec/lib/deep/data/d.bin",
        "a/b/rec/lib/deep/kept.md",
        "a/b/rec/lib/deep/x.log",
        "a/b/rec/out/o",
        "a/b/rec/x.log",
        "a/b/x.log",
        "draft.tex",
        "trading/data/d.bin",
        "trading/kept.md",
        "trading/out/o",
        "trading/x.log",
    ]
    assert "a/b/rec/data" not in found.folders and "a/b/rec/lib/deep/out" not in found.folders


def test_a_repository_the_quilt_s_git_ignores_is_listed_and_so_is_a_submodule(tmp_path: Path) -> None:
    """Ignoring a repository is the ordinary way to keep it and the quilt's own apart, so one an ignore rule names, at any depth, is listed by its own git. An ignored folder that is no repository stays out, whatever is deeper in it, and so does one whose `.git` is broken."""
    q, other = tmp_path / "q", tmp_path / "other"
    _put(other, {".gitignore": "*.bin\n", "lib.sty": ""})
    _git(other, "init", "-q")
    _git(other, "add", ".")
    _git(other, "commit", "-qm", "one")
    _put(q, {".gitignore": "/trading/\nvendor/\nrec/\nbroken*/\nnode_modules/\n.venv/\n", "draft.tex": ""})
    inside = ("trading", "a/b/rec", "vendor/repo", "node_modules/m", ".venv")
    for at in inside:
        _put(q, {f"{at}/.gitignore": "*.log\n", f"{at}/kept.md": "", f"{at}/x.log": ""})
    _put(q, {"broken1/.git": "gitdir: /nowhere\n", "broken1/a.md": "", "broken2/a.md": ""})
    (q / "broken2/.git").mkdir()
    for at in ("", *inside):
        _git(q / at, "init", "-q")
    _git(q, "submodule", "add", "-q", str(other), "sub")
    _put(q, {"sub/big.bin": "", "sub/new.md": ""})
    assert (q / "sub/.git").is_file()
    found = files.walk(q)
    assert found.files == ["a/b/rec/kept.md", "draft.tex", "sub/lib.sty", "sub/new.md", "trading/kept.md"]
    assert set(found.folders) == {"a", "a/b", "a/b/rec", "sub", "trading"}
    assert files.walk(q, found.ignored) == found


@pytest.mark.parametrize("ignored", [True, False], ids=["ignored", "not ignored"])
def test_a_repository_s_linked_worktrees_are_not_listed_beside_it(tmp_path: Path, ignored: bool) -> None:
    """Each is a second copy of a repository the quilt lists; one whose repository is outside the quilt is the only copy there, and is listed."""
    q, away = tmp_path / "q", tmp_path / "away"
    _put(q, {".gitignore": "trading/\n" if ignored else "", "draft.tex": "", "trading/kept.md": ""})
    _put(away, {"a.md": ""})
    for repo in (q, q / "trading", away):
        _git(repo, "init", "-q")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "one")
    for i, at in enumerate((".claude/worktrees/one", "two", "../three", str(tmp_path / "four"))):
        _git(q / "trading", "worktree", "add", "-q", "-b", f"w{i}", at)
    _git(away, "worktree", "add", "-q", "-b", "w", str(q / "paper"))
    found = files.walk(q)
    assert found.files == ["draft.tex", "paper/a.md", "trading/kept.md"]
    assert found.folders == {"paper": False, "trading": False} and files.walk(q, found.ignored) == found


@pytest.mark.parametrize("repository", [True, False], ids=["a repository", "not one"])
def test_a_folder_with_no_file_listed_is_named_and_empty_only_where_it_is(tmp_path: Path, repository: bool) -> None:
    q = tmp_path / "q"
    _put(q, {"draft.tex": "", "seen/x.md": "", "dots/.keep": "", "aux/x.aux": "", "rec/.gitignore": "*.log\nout/\n"})
    _put(q, {"rec/logs/deep/a.log": "", "rec/out/o": "", ".hid/x": "", "node_modules/x": "", "only/__pycache__/x": ""})
    for at in ("empty/nested", "rec/none"):
        (q / at).mkdir(parents=True)
    _git(q / "rec", "init", "-q")
    if repository:
        _git(q, "init", "-q")
    (q / "linked").symlink_to(tmp_path)
    found = files.walk(q)
    paths = [f["path"] for f in files.listing(found.files, DRAFT)]
    assert paths == ["draft.tex", "seen/x.md"]
    assert {d["path"]: d["empty"] for d in files.bare(found, paths)} == {
        "aux": False,
        "dots": False,
        "empty": False,
        "empty/nested": True,
        "only": False,
        "rec": False,
        "rec/logs": False,
        "rec/logs/deep": False,
        "rec/none": True,
    }


def test_a_broken_repository_inside_is_listed_by_the_rules_around_it(tmp_path: Path) -> None:
    q = tmp_path / "q"
    _put(q, {".gitignore": "*.log\n", "file/.git": "gitdir: /nowhere\n", "file/a.md": "", "file/a.log": ""})
    _put(q, {"folder/a.md": "", "folder/a.log": ""})
    (q / "folder/.git").mkdir()
    _git(q, "init", "-q")
    assert files.shown(q) == ["file/a.md", "folder/a.md"]


def test_with_no_git_every_file_is_listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    q = tmp_path / "q"
    _put(q, {"in/.gitignore": "*.log\n", "in/a.log": "", "b.md": ""})
    _git(q / "in", "init", "-q")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert files.shown(q) == ["b.md", "in/a.log"]


def test_a_quilt_in_a_folder_the_repository_around_it_ignores_lists_nothing(tmp_path: Path) -> None:
    _put(tmp_path, {".gitignore": "q/\n", "q/a.md": "", "q/b/c.md": ""})
    _git(tmp_path, "init", "-q")
    assert files.walk(tmp_path / "q")[:2] == ([], {})


def test_a_repository_inside_neither_reaches_outside_the_quilt_nor_runs_a_program(tmp_path: Path) -> None:
    """One whose config names a work tree elsewhere, links that lead out, and one whose config names a file monitor."""
    q, away, ran = tmp_path / "q", tmp_path / "away", tmp_path / "ran"
    _put(away, {"secret.md": ""})
    _put(q, {"in/mine.md": "", "mon/a.md": ""})
    for at in ("in", "mon"):
        _git(q / at, "init", "-q")
    _git(q / "in", "config", "core.worktree", str(away))
    (q / "in/out.md").symlink_to(away / "secret.md")
    (q / "in/away").symlink_to(away)
    program = tmp_path / "monitor"
    program.write_text(f"#!/bin/sh\ntouch '{ran}'\n", encoding="utf-8")
    program.chmod(0o755)
    _git(q / "mon", "add", ".")
    _git(q / "mon", "config", "core.fsmonitor", str(program))
    assert files.shown(q) == ["in/mine.md", "mon/a.md"] and "in/away" not in files.walk(q).folders
    assert not ran.exists()


def test_a_look_given_what_git_ignored_before_starts_no_git_and_differs_when_a_rule_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    q = tmp_path / "q"
    _put(q, {".gitignore": "data/\n", "a.md": "", "data/d.bin": ""})
    _git(q, "init", "-q")
    first = files.walk(q)
    monkeypatch.setattr(files, "_ignored", lambda *_: pytest.fail("asked git"))
    assert files.walk(q, first.ignored) == first
    (q / "new").mkdir()
    assert files.walk(q, first.ignored).folders == {"new": True}
    (q / "new").rmdir()
    (q / ".gitignore").write_text("", encoding="utf-8")
    os.utime(q / ".gitignore", ns=(1, 1))
    assert files.walk(q, first.ignored) != first


@pytest.mark.parametrize(
    ("rel", "code"),
    [
        ("data/gone.xlsx", "no-such-file"),
        ("../outside.xlsx", "no-such-file"),
        ("draft.aux", "no-such-file"),
        ("data/macro.xlsx", "not-openable"),
        ("data/blob.bin", "not-openable"),
        ("data/notes.xyz", "not-openable"),
    ],
    ids=["not there", "outside", "not listed", "executable", "binary", "unknown kind"],
)
def test_a_file_opens_outside_loom_only_when_listed_and_inert(tmp_path: Path, rel: str, code: str) -> None:
    q = quilt(tmp_path)
    (tmp_path / "outside.xlsx").write_text("x", encoding="utf-8")
    (q / "data/macro.xlsx").write_text("x", encoding="utf-8")
    os.chmod(q / "data/macro.xlsx", 0o755)
    (q / "data/blob.bin").write_bytes(b"\0\1\2")
    opens = {f["path"]: f["opens"] for f in files.listing(files.shown(q), DRAFT)} | {"data/gone.xlsx": "app", "../outside.xlsx": "app", "data/notes.xyz": "unknown"}  # fmt: skip
    (q / "data/notes.xyz").write_text("x", encoding="utf-8")
    with pytest.raises(files.Refused) as refused:
        files.open_command(q, rel, opens, platform="darwin")
    assert refused.value.code == code


def test_text_opens_in_the_persons_editor_and_never_in_a_default_application(tmp_path: Path) -> None:
    """A script, a web page and a source file are handed to an editor as data: the editor's command is split with no shell, `{path}` replaced inside its argument or the path added last, else a Mac's text editor, and elsewhere nothing."""
    q = quilt(tmp_path)
    opens = {f["path"]: f["opens"] for f in files.listing(files.shown(q), DRAFT)}
    where = str((q / "scripts/run.sh").resolve())
    assert files.open_command(q, "scripts/run.sh", opens, platform="darwin") == ["open", "-t", where]
    assert files.open_command(q, "scripts/run.sh", opens, platform="darwin", editor="emacsclient -n") == ["emacsclient", "-n", where]  # fmt: skip
    assert files.open_command(q, "scripts/run.sh", opens, platform="linux", editor="emacs +1 --eval='x' {path}") == ["emacs", "+1", "--eval=x", where]  # fmt: skip
    assert files.open_command(q, "scripts/run.sh", opens, platform="linux", editor="ed -p{path}!") == ["ed", f"-p{where}!"]  # fmt: skip
    assert files.open_command(q, "page.html", opens, platform="darwin", editor="vi")[0] == "vi"
    assert files.open_command(q, "draft.tex", opens, platform="linux", editor="vi")[-1] == str((q / "draft.tex").resolve())  # fmt: skip
    with pytest.raises(files.Refused, match="no-editor"):
        files.open_command(q, "scripts/run.sh", opens, platform="linux")
    with pytest.raises(files.Refused, match="bad-command"):
        files.open_command(q, "scripts/run.sh", opens, platform="linux", editor="vi 'unclosed")


@pytest.mark.parametrize(
    ("named", "path", "why"),
    [
        ("page.html", "page.html", None),
        (" ./notes//ideas.md ", "notes/ideas.md", None),
        ("draft.tex", "draft.tex", None),
        ("figures/plot.pdf", "figures/plot.pdf", None),
        ("gone.html", "gone.html", "missing"),
        ("../outside.html", "../outside.html", "outside"),
        ("/page.html", "/page.html", "outside"),
        ("out.html", "out.html", "outside"),
        (".loom/state", ".loom/state", "hidden"),
        ("draft.aux", "draft.aux", "hidden"),
        ("data/table.xlsx", "data/table.xlsx", "kind"),
        ("refs.bib", "refs.bib", None),
        ("data/out.bin", "data/out.bin", "kind"),
        ("notes", "notes", "kind"),
    ],
)
def test_the_file_a_quilt_opens_on_is_one_a_tab_shows_or_says_why_not(
    tmp_path: Path, named: str, path: str, why: str | None
) -> None:
    q = quilt(tmp_path)
    (tmp_path / "outside.html").write_text("x", encoding="utf-8")
    (q / "out.html").symlink_to(tmp_path / "outside.html")
    (q / "data/out.bin").write_bytes(b"\x7fELF\0")
    listed = files.listing(files.shown(q), DRAFT)
    assert files.landing(q, named, listed) == {"path": path, "why": why}
    assert files.landing(q, " ", listed) is None


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        (b"", ""),
        (b"\xef\xbb\xbfa = 1\r\nb = 2\r\n", "a = 1\nb = 2\n"),
        ("é".encode() * files.HEAD, "é" * files.HEAD),
        (b"x" + "é".encode() * files.HEAD, "x" + "é" * files.HEAD),
        ("Möbius\n".encode("latin-1"), "M\ufffdbius\n"),
        (b"\x1b[31mred\x1b[0m\x0c\n", "\x1b[31mred\x1b[0m\x0c\n"),
        (b"abc\0def", None),
        (b"\x01\x02\xff\xfe", None),
    ],
    ids=["empty", "a byte-order mark and CRLF", "UTF-8", "a character cut", "Latin-1", "colours", "a NUL", "bytes"],
)
def test_what_is_text_is_told_from_the_file(tmp_path: Path, raw: bytes, shown: str | None) -> None:
    (tmp_path / "f").write_bytes(raw)
    assert files.is_text(tmp_path / "f") == (shown is not None)
    assert files.beginning(tmp_path / "f") == (None if shown is None else (shown, None))


def test_a_long_file_is_read_only_at_its_beginning_by_bytes_or_by_lines(tmp_path: Path) -> None:
    log, width = tmp_path / "run.log", len("line\n")
    log.write_bytes(b"line\n" * files.LINES)
    assert files.beginning(log) == ("line\n" * (files.LINES - 1) + "line", None)
    log.write_bytes(b"line\n" * (files.LINES + 1))
    assert files.beginning(log) == ("line\n" * (files.LINES - 1) + "line", width * (files.LINES + 1))
    # one line of 50 MB, a character of it cut where the beginning ends
    log.write_bytes(b"x" + "é".encode() * 25_000_000)
    tracemalloc.start()
    got = files.beginning(log)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert got == ("x" + "é" * (files.MOST // 2 - 1), 50_000_001)
    assert peak < 10 * files.MOST


def test_the_files_of_a_folder_that_are_not_text_are_named(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    for rel in ("top.bin", "data/in.bin", "other/in.bin"):
        (q / rel).parent.mkdir(exist_ok=True)
        (q / rel).write_bytes(b"\0")
    listed = {f["path"]: f["opens"] for f in files.listing(files.shown(q), DRAFT)}
    assert files.unshown(q, listed, ["."]) == ["top.bin"]
    assert files.unshown(q, listed, [".", "data"]) == ["data/in.bin", "top.bin"]


def test_a_link_is_listed_only_where_its_file_is_and_a_pipe_never(tmp_path: Path) -> None:
    q = tmp_path / "q"
    _put(q, {".gitignore": "out/\nkey.md\n", "key.md": "", "out/a.pdf": "", "z/kept.md": "", ".env": "", "in/.gitignore": "b.png\n", "in/b.png": ""})  # fmt: skip
    for at in ("", "in"):
        _git(q / at, "init", "-q")
    for name, to in {"a.pdf": "out/a.pdf", "b.png": "in/b.png", "c.md": "key.md", "d.txt": ".env", "e.md": "z/kept.md", "f.md": "e.md", "g.md": "gone.md"}.items():  # fmt: skip
        (q / name).symlink_to(to)
    for name in ("pipe.png", "pipe.tex"):
        os.mkfifo(q / name)
    assert files.shown(q) == ["e.md", "f.md", "z/kept.md"]


def test_the_command_is_open_on_a_mac_xdg_open_on_linux_and_none_elsewhere(tmp_path: Path) -> None:
    q = quilt(tmp_path)
    listed = {f["path"]: f["opens"] for f in files.listing(files.shown(q), DRAFT)}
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
