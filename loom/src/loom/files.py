"""A quilt's files as the viewer lists them, and opening one in its own application on the person's click.

Listed: every file git does not ignore, where the quilt is in a git work tree, else every file; never one under a name that starts with a dot or in a tool's folder, and, as the person's settings say, not one LaTeX writes beside a document for its next run, nor an agent's config file. Each says how the viewer opens it (`opens`): the document, and a `.tex` file its last good compile read, as the document's PDF; any other `.tex` file as its source alone; a Markdown or Org file as its page; a PDF in loom's reader; a notebook, spreadsheet, office document, image or recording in its own application; anything else not yet.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path, PurePosixPath
from typing import TypedDict

from loom.markup import MARKUP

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
    """A listed file: its quilt-relative `path` and how the viewer `opens` it (`opens`)."""

    path: str
    opens: str | None


class Refused(Exception):
    """Why a file will not open in its application: `code` is `unsupported`, `no-such-file` or `not-openable`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def hidden(rel: str) -> bool:
    """Whether the quilt-relative `rel` is never listed: under a name that starts with a dot, or in a tool's folder."""
    return any(p.startswith(".") or p in TOOL_DIRS for p in rel.split("/"))


def walk(quilt: Path) -> list[str]:
    """Every file of `quilt` not `hidden`, quilt-relative and sorted, not asking git; a link that leads out of the quilt is left out."""
    root = quilt.resolve()
    found = []
    for folder, dirs, names in os.walk(quilt):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in TOOL_DIRS]
        for name in names:
            path = Path(folder) / name
            rel = path.relative_to(quilt).as_posix()
            if not hidden(rel) and path.resolve().is_relative_to(root):
                found.append(rel)
    return sorted(found)


def shown(quilt: Path) -> list[str]:
    """The files the viewer lists: `walk`'s, less what the quilt's git ignores where the quilt is in a git work tree."""
    files = walk(quilt)
    try:
        done = subprocess.run(
            ["git", "-C", str(quilt), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return files
    if done.returncode != 0:  # not a work tree, or no git
        return files
    kept = set(done.stdout.decode("utf-8", errors="replace").split("\0"))
    return [f for f in files if f in kept]


def opens(rel: str, document: str | None, read: Collection[str]) -> str | None:
    """How the viewer opens the quilt's file `rel`, the quilt's document being `document` (None where it has none) and `read` the files its last good compile read: `document`, `source`, `markup`, `pdf`, `app` or None."""
    suffix = PurePosixPath(rel).suffix.lower()
    if rel == document or (suffix == ".tex" and rel in read):
        return "document"
    if suffix == ".tex":
        return "source"
    if suffix in MARKUP:
        return "markup"
    if suffix == ".pdf":
        return "pdf"
    return "app" if suffix in IN_APP else None


def listing(
    quilt: Path, document: str | None, read: Collection[str] = (), *, aux: bool = False, agents: bool = True
) -> list[Listed]:
    """Each listed file of `quilt`, by its quilt-relative `path`, with how the viewer `opens` it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str or None
        The quilt's document, None where it has none.
    read : collection of str, default ()
        The files its last good compile read, which open as the document.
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

    return [Listed(path=f, opens=opens(f, document, read)) for f in shown(quilt) if kept(f)]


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
