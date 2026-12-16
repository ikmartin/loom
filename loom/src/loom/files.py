"""A quilt's files as the viewer lists them, and opening one in its own application on the person's click.

Listed: every file git does not ignore, each repository in the quilt asked by its own git, else every file; never one under a name that starts with a dot or in a tool's folder, and, as the person's settings say, not one LaTeX writes beside a document for its next run, nor an agent's config file. Each says how the viewer opens it (`opens`): a document as its PDF; a `.tex` file documents read, in the one of them the person has open, at its place (`read_by`); any other `.tex` file as its source alone; a Markdown or Org file as its page; an HTML file running, as a widget; a PDF in loom's reader; a notebook, spreadsheet, office document, image or recording in its own application; anything else not yet.
"""

from __future__ import annotations

import contextlib
import os
import posixpath
import re
import subprocess
import sys
from collections.abc import Collection, Mapping
from pathlib import Path, PurePosixPath
from typing import Literal, NamedTuple, NotRequired, TypedDict

from loom.markup import MARKUP
from loom.widgets import SUFFIXES

#: Tools' folders, left out by name at any depth, as a folder whose name starts with a dot is.
TOOL_DIRS = frozenset({"node_modules", "__pycache__"})
#: What LaTeX writes beside a document for its own next run, which the tree leaves out unless the person shows it; a document's PDF is not one.
LATEX_AUX = re.compile(
    r"\.(?:aux|log|out|toc|lof|lot|loa|bbl|blg|bcf|run\.xml|fls|fdb_latexmk|synctex|synctex\.gz|synctex\(busy\)|nav|snm|vrb|xdv|dvi|idx|ind|ilg|glo|gls|glg|ist|acn|acr|alg|thm|brf|spl|ptc|maf|mtc\d*|nlo|nls|xref|4ct|4tc|lg|tmp|auxlock)$|-blx\.bib$",
    re.I,
)
#: The files an agent's app reads its instructions from, by name wherever they stand, which the tree leaves out where the person hides them; the rest of an agent's config (`.claude/`, `.mcp.json`) starts with a dot and is never listed.
AGENT_CONFIG = frozenset({"AGENTS.md", "AGENT.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md"})
#: What opens in its own application on the person's click: documents, never a file that may run code (no script, no web page, no SVG).
IN_APP = frozenset(
    {".ipynb", ".csv", ".xlsx", ".xls", ".ods", ".docx", ".odt", ".pptx", ".key", ".numbers", ".pages"}
    | {".epub", ".djvu", ".apkg", ".colpkg"}
    | {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".mp4", ".mov", ".mp3", ".m4a", ".wav"}
)


class Listed(TypedDict):
    """A listed file: its quilt-relative `path`, how the viewer `opens` it (`opens`), and, for a `.tex` file documents read, those documents (`read_by`)."""

    path: str
    opens: str | None
    read_by: NotRequired[list[str]]


class Bare(TypedDict):
    """A folder with no file listed in it: its quilt-relative `path`, and whether it is `empty` or holds only what is not listed."""

    path: str
    empty: bool


class Landing(TypedDict):
    """The file a quilt is set to open on: its quilt-relative `path`, and `why` no tab shows it, None where one does: it is `missing`, `outside` the quilt, `hidden` from the file tree, or of a `kind` no tab shows."""

    path: str
    why: Literal["missing", "outside", "hidden", "kind"] | None


class Refused(Exception):
    """Why a file will not open in its application: `code` is `unsupported`, `no-such-file` or `not-openable`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def hidden(rel: str) -> bool:
    """Whether the quilt-relative `rel` is never listed: under a name that starts with a dot, or in a tool's folder."""
    return any(p.startswith(".") or p in TOOL_DIRS for p in rel.split("/"))


class Found(NamedTuple):
    """What a look at the quilt found: its `files`, sorted; its `folders`, each with whether it holds nothing at all; what git has it leave out, `ignored` (`_ignored`); and the `rules` it read that from, each repository and each `.gitignore` by its time."""

    files: list[str]
    folders: dict[str, bool]
    ignored: set[str]
    rules: dict[str, int]


def walk(quilt: Path, ignored: set[str] | None = None) -> Found:
    """Every file and folder of `quilt` not `hidden`, quilt-relative, less what git ignores: each repository in it, at any depth, is asked by its own git.

    A repository inside that the one around it ignores is listed all the same, since ignoring it is how the two are kept apart; any other folder git ignores is not entered, so a repository deeper in one stays out, as does a linked worktree of a repository in the quilt, a second copy of it. A linked folder is not entered either, and a link that leads out of the quilt is left out. Given `ignored`, an earlier look's, no git is asked, so an idle server starts none; look again without it where that differs.
    """
    root, known = os.path.realpath(quilt), ignored is not None
    found = Found([], {}, set(ignored or ()), {})
    for folder, dirs, names in os.walk(quilt):
        at = Path(folder).relative_to(quilt).as_posix().removeprefix(".")
        under = f"{at}/" if at else ""
        if under and ".git" in names and _second(Path(folder), root):
            dirs.clear()
            continue
        if ".git" in dirs or ".git" in names:
            found.rules[f"{under}.git"] = 0
        if ".gitignore" in names:
            with contextlib.suppress(OSError):
                found.rules[f"{under}.gitignore"] = os.stat(f"{folder}/.gitignore").st_mtime_ns
        if not known and (not under or f"{under}.git" in found.rules):
            told = _ignored(quilt, under)
            if told is not None:
                found.ignored.discard(at)
                found.ignored.update(told)
        if at in found.ignored:  # a broken repository, or the quilt itself, in what the repository around it ignores
            dirs.clear()
            continue
        if under:
            found.folders[at] = not dirs and not names
        dirs[:] = [
            d
            for d in dirs
            if not hidden(d) and (under + d not in found.ignored or os.path.lexists(f"{folder}/{d}/.git"))
        ]
        for name in names:
            rel = under + name
            if hidden(name) or rel in found.ignored:
                continue
            if os.path.islink(quilt / rel) and not Path(os.path.realpath(quilt / rel)).is_relative_to(root):
                continue
            found.files.append(rel)
    found.files.sort()
    return found


def _second(folder: Path, root: str) -> bool:
    """Whether `folder`, whose `.git` is a file, is a linked worktree of a repository kept under `root`; git marks one by a `commondir` in the folder that file names."""
    try:
        named = (folder / ".git").read_text(encoding="utf-8", errors="replace").removeprefix("gitdir:").strip()
    except OSError:
        return False
    held = Path(os.path.realpath(folder / named))
    return held.is_relative_to(root) and (held / "commondir").is_file()


def _ignored(quilt: Path, under: str) -> set[str] | None:
    """What git ignores in the repository at `under` (`''` or `folder/`), quilt-relative, a folder ignored whole as itself alone; None where git is missing or cannot read it.

    Git names a folder holding only ignored files too, before those files: that one is not ignored itself. `core.fsmonitor` is a program a repository's own config may name, so it is off.
    """
    ask = ["git", "-c", "core.fsmonitor=false", "-C", str(quilt / under), "ls-files", "-z", "--others", "--ignored"]
    try:
        done = subprocess.run([*ask, "--exclude-standard", "--directory"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    names = sorted("" if n == "./" else n for n in os.fsdecode(done.stdout).split("\0")[:-1])
    return {
        (under + n).rstrip("/")
        for n, after in zip(names, [*names, None][1:], strict=True)
        if (n and not n.endswith("/")) or after is None or not after.startswith(n)
    }


def shown(quilt: Path) -> list[str]:
    """The files the viewer lists, quilt-relative and sorted (`walk`)."""
    return walk(quilt).files


def bare(found: Found, listed: Collection[str]) -> list[Bare]:
    """Each folder of `found` holding none of the `listed` files at any depth, with whether it is empty or holds only what is not listed."""
    holding = {f[:i] for f in listed for i, c in enumerate(f) if c == "/"}
    return [Bare(path=d, empty=empty) for d, empty in sorted(found.folders.items()) if d not in holding]


def opens(rel: str, documents: Mapping[str, Collection[str]]) -> str | None:
    """How the viewer opens the quilt's file `rel`, the quilt's documents given each with the files it reads: `document`, `part` (a `.tex` file documents read), `source`, `markup`, `widget`, `pdf`, `app` or None."""
    suffix = PurePosixPath(rel).suffix.lower()
    if rel in documents:
        return "document"
    if suffix == ".tex":
        return "part" if any(rel in read for read in documents.values()) else "source"
    if suffix in MARKUP:
        return "markup"
    if suffix in SUFFIXES:
        return "widget"
    if suffix == ".pdf":
        return "pdf"
    return "app" if suffix in IN_APP else None


def listing(
    names: Collection[str], documents: Mapping[str, Collection[str]], *, aux: bool = False, agents: bool = True
) -> list[Listed]:
    """Each listed file, by its quilt-relative `path`, with how the viewer `opens` it.

    Parameters
    ----------
    names : collection of str
        The files the viewer lists (`shown`).
    documents : mapping of str to collection of str
        The quilt's documents, each with the files it reads (`documents.reads`).
    aux : bool, default False
        Whether LaTeX's files for its next run are listed (`LATEX_AUX`).
    agents : bool, default True
        Whether an agent's config files are listed (`AGENT_CONFIG`).

    Returns
    -------
    list of Listed
    """

    def kept(rel: str) -> bool:
        name = rel.rpartition("/")[2]
        return (aux or not LATEX_AUX.search(name)) and (agents or name not in AGENT_CONFIG)

    out = [Listed(path=f, opens=opens(f, documents)) for f in names if kept(f)]
    for f in out:
        if f["opens"] == "part":
            f["read_by"] = [d for d, read in documents.items() if f["path"] in read]
    return out


def landing(quilt: Path, named: str, listed: Collection[Listed]) -> Landing | None:
    """The file `named` by `[viewer] open_on`, against the files the viewer lists; None where it names none.

    Only the page reads it, to choose the tab a quilt opens on: no command, count or search does.
    """
    if not named.strip():
        return None
    rel, opens = posixpath.normpath(named.strip()), {f["path"]: f["opens"] for f in listed}
    if opens.get(rel) not in (None, "app"):
        return Landing(path=rel, why=None)
    path, root = quilt / rel, os.path.realpath(quilt)
    if rel.startswith(("/", "~/")) or not Path(os.path.realpath(path)).is_relative_to(root):
        return Landing(path=rel, why="outside")
    if not path.exists():
        return Landing(path=rel, why="missing")
    return Landing(path=rel, why="kind" if rel in opens or path.is_dir() else "hidden")


def open_command(quilt: Path, rel: str, listed: Collection[str], platform: str = sys.platform) -> list[str]:
    """The command that opens the listed file `rel` of `quilt` in its own application, or `Refused`.

    Only a file of a kind in `IN_APP` with no executable bit opens, so a click never runs code: an agent can write a file into the quilt, but not make the person's click execute it.
    """
    darwin = platform == "darwin"
    if not darwin and not platform.startswith("linux"):
        raise Refused("unsupported")
    path = (quilt / rel).resolve()
    if rel not in listed or not path.is_relative_to(quilt.resolve()) or not path.is_file():
        raise Refused("no-such-file")
    if PurePosixPath(rel).suffix.lower() not in IN_APP or path.stat().st_mode & 0o111:
        raise Refused("not-openable")
    return ["open", str(path)] if darwin else ["xdg-open", str(path)]


def launch(argv: list[str]) -> None:
    """Start `argv` apart from the server, its output discarded; the person sees the application, not loom."""
    subprocess.Popen(
        argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
    )
