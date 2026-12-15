r"""The quilt's documents: each `.tex` file that begins one, none of them the main one; which files each reads, which labels each holds, and which one a file, a label or a command means.

Several documents may hold one label, as successive drafts of one paper do, so what means one of several is settled by the document the person has open (`settled`) and by nothing else: where that does not settle it, whoever asked is told of them all.
"""

from __future__ import annotations

import functools
import os
import re
from collections.abc import Collection, Sequence
from pathlib import Path, PurePosixPath

from loom import files, records, resolve, texreport
from loom.tex import Build, begins

#: A file TeX reads where this stands, in text without its comments.
_READS = re.compile(r"\\(?:input|include|subfile)(?![A-Za-z@])\s*(?:\{([^{}]*)\}|([^\s{}\\%]+))")
_LABEL = re.compile(r"\\label(?![A-Za-z@])\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
_COMMENT = re.compile(r"(?<!\\)%.*")
#: A file and a line in it, as grep gives them.
_PLACE = re.compile(r"(?P<file>.+):\d+")


def listed(quilt: Path, names: Collection[str] | None = None) -> list[str]:
    """The quilt's documents.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    names : collection of str, optional
        The files the viewer lists, where the caller has them; default `files.shown`'s.

    Returns
    -------
    list of str
        Each `.tex` file the viewer lists (`files.shown`) that begins a document (`tex.begins`), quilt-relative and sorted.
    """
    return [f for f in (files.shown(quilt) if names is None else names) if f.endswith(".tex") and begins(quilt / f)]


def compiled(quilt: Path) -> dict[str, Path]:
    """Each document of the quilt with a good compile on this machine, and that compile's folder (`Build.out`)."""
    outs = {d: Build(quilt, d) for d in listed(quilt)}
    return {d: b.out for d, b in outs.items() if b.report.is_file()}


def holds(quilt: Path, rel: str) -> bool:
    """Whether the quilt-relative `rel` is one of the quilt's documents, read from that file alone: a path written as the quilt lists it, leading nowhere outside it."""
    plain = rel.endswith(".tex") and not os.path.isabs(rel) and os.path.normpath(rel) == rel and not files.hidden(rel)
    return plain and (quilt / rel).resolve().is_relative_to(quilt.resolve()) and begins(quilt / rel)


def reads(quilt: Path, document: str) -> set[str]:
    r"""The `.tex` files a document reads, itself among them: those its last good compile read, and those its source names by `\input`, `\include` and `\subfile` as it stands."""
    known = {f for f in Build(quilt, document).inputs() if f.endswith(".tex")} | {document}
    folder, waiting = PurePosixPath(document).parent, list(known)
    while waiting:
        for name in _source(quilt / waiting.pop())[0]:
            rel = os.path.normpath(folder / (name if name.endswith(".tex") else f"{name}.tex"))
            if rel not in known and not rel.startswith("..") and (quilt / rel).is_file():
                known.add(rel)
                waiting.append(rel)
    return known


def labels(quilt: Path, document: str) -> dict[str, str]:
    """Each label a document holds, in its source as it stands or its last good compile, with the head the result it names printed there, '' for none."""
    found = {label: "" for f in reads(quilt, document) for label in _source(quilt / f)[1]}
    return found | _heads(Build(quilt, document).report)


def settled(fit: Collection[str], opened: Collection[str], shown: str | None) -> str | None:
    """The one document meant where those of `fit` could be: the only one, else the one of them the person has open.

    Parameters
    ----------
    fit : collection of str
        The documents a file, a label or a request fits.
    opened : collection of str
        Those the person has open in tabs.
    shown : str or None
        The one on screen, which settles it before any other open; None for none.

    Returns
    -------
    str or None
        None where several fit and the person has none of them open, or several and none on screen.
    """
    if shown in fit:
        return shown
    one = fit if len(fit) == 1 else [d for d in fit if d in opened]
    return next(iter(one)) if len(one) == 1 else None


def fitting(quilt: Path, documents: Sequence[str], query: str, *, sure: bool = True) -> list[str]:
    """Those of `documents` that WHAT, as `loom resolve` takes it, could name something in.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    documents : sequence of str
        The quilt's documents.
    query : str
        A printed head or number, a label, a fingerprint, a section, or `FILE:LINE`.
    sure : bool, default True
        Whether a document never compiled here, whose numbers are not known, is left out where the query is neither a label nor a place; False keeps it beside those that do print what is asked, for a command that files.

    Returns
    -------
    list of str
        For `FILE:LINE`, the file itself where it is a document, else each that reads it; else each that holds it as a label, or whose last good compile prints or holds it.
    """
    if place := _PLACE.fullmatch(query.strip()):
        rel = os.path.normpath(place["file"])
        return [rel] if rel in documents else [d for d in documents if rel in reads(quilt, d)]
    if labelled := [d for d in documents if query.strip() in labels(quilt, d)]:
        return labelled
    found = {d: _finds(quilt, d, query) for d in documents}
    return [d for d in documents if found[d] or (found[d] is None and not sure and any(found.values()))]


def held(quilt: Path, documents: Collection[str]) -> dict[str, dict[str, str]]:
    """Each label of `documents`, with every document that holds it and the head it prints there, '' for none."""
    found: dict[str, dict[str, str]] = {}
    for d in documents:
        for label, head in labels(quilt, d).items():
            found.setdefault(label, {})[d] = head
    return found


def _finds(quilt: Path, document: str, query: str) -> bool | None:
    """Whether `query` names a result, a section or a paragraph of a document, its numbers those of its last good compile; None before one."""
    build = Build(quilt, document)
    at = records.compiled(build.out, document)
    if at is None:
        return None
    now = records.current(quilt, document, build.out, at)
    folder = PurePosixPath(document).parent.as_posix().removeprefix(".")
    return bool(resolve.find(now.results, at.report, query, folder) or resolve.find_prose(now.prose, query, folder))


def _source(path: Path) -> tuple[frozenset[str], frozenset[str]]:
    """The files a `.tex` file names to be read where it stands, as it names them, and its labels; neither from a comment."""
    try:
        st = path.stat()
    except OSError:
        return frozenset(), frozenset()
    return _scanned(path, st.st_mtime_ns, st.st_size)


@functools.lru_cache(maxsize=512)
def _scanned(path: Path, mtime: int, size: int) -> tuple[frozenset[str], frozenset[str]]:
    try:
        text = _COMMENT.sub("", path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return frozenset(), frozenset()
    named = ((m[1] if m[1] is not None else m[2]).strip() for m in _READS.finditer(text))
    return frozenset(n for n in named if n), frozenset(m[1].strip() for m in _LABEL.finditer(text))


def _heads(report: Path) -> dict[str, str]:
    """The head each result's label prints, by the report of a last good compile; none before one."""
    try:
        st = report.stat()
        return _reported(report, st.st_mtime_ns, st.st_size)
    except (OSError, ValueError):
        return {}


@functools.lru_cache(maxsize=32)
def _reported(report: Path, mtime: int, size: int) -> dict[str, str]:
    return {key: r.printed for r in texreport.read(report).results for key in r.labels if r.printed}
