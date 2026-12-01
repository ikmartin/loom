"""What a read computes, kept while nothing it read has changed: the same scan object the publisher keeps while it is current, and the same bytes of each file it names.

Review's and the Web's reads compute their rows from the scan, the logs, the manifest and the Lean files the records name; a read after one that changed none of them answers from what that one computed. A scan made afresh for each call (no publisher) is a new object, so nothing is kept for it.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")

#: For each quilt and kind of read: the file states it was computed under, the scan it read, and what it computed.
_KEPT: dict[tuple[str, str], tuple[tuple[Any, ...], Any, Any]] = {}
#: Held by the call computing each quilt's kind of read, so a second that arrives meanwhile waits for it (`kept`); `_GUARD` makes each lock once.
_MAKING: dict[tuple[str, str], threading.RLock] = {}
_GUARD = threading.Lock()


def stamps(paths: Iterable[Path]) -> tuple[Any, ...]:
    """Each file's inode, size and time, None for one that is absent: what tells a file changed without reading it."""
    out: list[Any] = []
    for path in paths:
        try:
            st = os.stat(path)
        except OSError:
            out.append((str(path), None))
            continue
        out.append((str(path), st.st_ino, st.st_size, st.st_mtime_ns))
    return tuple(out)


def kept(
    root: Path,
    what: str,
    scan: Any,
    paths: Callable[[], Iterable[Path]],
    make: Callable[[], T],
    also: Callable[[], Any] | None = None,
) -> T:
    """`make()`, or what it returned last for this quilt and `what` while `scan` is the same object, no file of `paths()` changed and `also()` answers as it did.

    Parameters
    ----------
    root : Path
        The quilt.
    what : str
        Which read's work this is; one value per kind of result.
    scan : ScanResult
        The scan the work reads; kept by identity, so a fresh scan computes anew.
    paths : callable
        The files the work reads, asked again on each call so that a record naming a new file is seen.
    make : callable
        Computes the work.
    also : callable, optional
        Anything else the work rests on that is not a file's state, such as the library index's generation (`library_mark`).

    Returns
    -------
    object
        What `make` returned, now or under the same scan and files.
    """
    key = (str(root.resolve()), what)
    with _GUARD:
        making = _MAKING.setdefault(key, threading.RLock())
    # one call at a time for each quilt and kind: requests that arrive together, as an open Review's do, wait for the first and take what it made
    with making:
        marks = (stamps(paths()), also() if also is not None else None)
        held = _KEPT.get(key)
        if held is not None and held[1] is scan and held[0] == marks:
            return held[2]  # type: ignore[no-any-return]
        value = make()
        # the files as they stood before `make` read them: one changed while it ran is seen as changed next time
        _KEPT[key] = (marks, scan, value)
        return value


def forget(root: Path, what: str) -> None:
    """Drop what `kept` holds for this quilt and `what`, so the next call computes it anew."""
    _KEPT.pop((str(root.resolve()), what), None)


def read_files(root: Path, *, nodes: bool = True) -> list[Path]:
    """What a read of Review or the Web rests on beside the scan: the evidence, asks, annotations and edits logs, the published manifest, every Lean file a record names, and, with `nodes`, the library's folder of nodes with each node file in it; a read that takes the library from the index rests on its generation instead (`library_mark`)."""
    from loom.evidence.log import replay
    from loom.library.store import folder
    from loom.paths import ANNOTATION_LOG, ASK_LOG, EDIT_LOG, EVIDENCE_LOG, MANIFEST

    lean = {path for r in replay(root).of_kind("lean") for path in dict(r.get("files", {}))}
    logs = [EVIDENCE_LOG, ASK_LOG, ANNOTATION_LOG, EDIT_LOG, MANIFEST]
    read = [*(root / p for p in logs), *(root / p for p in sorted(lean))]
    if not nodes:
        return read
    there = folder(root)
    try:
        each = sorted(p for p in there.iterdir() if p.name.endswith(".node"))
    except OSError:
        each = []
    return [*read, there, *each]


def library_mark(root: Path) -> Any:
    """What a read that takes the library from the index rests on: the index's generation once it is brought up to date (`NodeIndex.open`), which moves whenever a node it holds changes; where the index cannot be opened, every node file's state, as the read then reads the files."""
    import sqlite3

    from loom.library.index import IndexUnavailable, NodeIndex
    from loom.library.store import folder

    try:
        with NodeIndex.open(root) as index:
            return index.generation()
    except (IndexUnavailable, sqlite3.Error, OSError):
        there = folder(root)
        try:
            each = sorted(p for p in there.iterdir() if p.name.endswith(".node"))
        except OSError:
            each = []
        return stamps([there, *each])
