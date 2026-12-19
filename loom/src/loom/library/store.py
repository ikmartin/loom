"""The library's folder, `.loom/library/`: its nodes, one file each (`node`), the documents of its works kept by hash, and its log, appended under the door's lock and never rewritten, which says how and by whom each node was written.

A write is of one node or several at once, checked as a whole against the library, and placed whole: every file is written beside its place before any takes it. An id is minted once, one past the largest seen under the quilt's prefix in the nodes' names and in loom's logs (`seen`), so an id written down anywhere loom keeps is never given again.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, quiltfile, records
from loom.library import node
from loom.library.node import Node

ROOT = Path(".loom") / "library"
NODES = ROOT / "nodes"
DOCUMENTS = ROOT / "documents"
#: The library's log, quilt-relative: `wrote` (nodes written, by hash), `removed` (a work taken out, by its id), `digested` and `fetched` (a work's), `set-aside` and `set-aside-taken-back` (a found PDF Not this set aside for a work, and Decided taking that back), one JSON line each.
LOG = ROOT / "log.jsonl"
#: The works agents propose and the person's decisions on them (`proposals`).
PROPOSALS = ROOT / "proposals.jsonl"
#: The prefix of the library's ids where the quilt names none: `[library] prefix` in `quilt.toml`.
PREFIX = "q"
_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


@dataclass
class Library:
    """The library as its files stand: each readable node and its hash by id, and each file that did not read, said."""

    nodes: dict[str, Node]
    hashes: dict[str, str]
    problems: list[str]

    def reference(self, key: str) -> Node | None:
        """The reference whose BibTeX entry has key `key`, compared ignoring case as BibTeX compares them; None for none."""
        return next((n for n in self.works() if entry_key(n.body).casefold() == key.casefold()), None)

    def works(self) -> list[Node]:
        """The references, in their ids' order."""
        return [n for i, n in sorted(self.nodes.items()) if n.kind == node.REFERENCE]

    def of(self, work: str) -> list[Node]:
        """The statements and proofs read from `work`, in their ids' order."""
        return [n for i, n in sorted(self.nodes.items()) if n.source == work]


def entry_key(body: str) -> str:
    """The key of the BibTeX entry a reference's body holds; '' where it holds none."""
    m = re.match(r"\s*@\w+\s*[{(]\s*([^,\s]+)\s*,", body)
    return m[1] if m else ""


def load(quilt: Path) -> Library:
    """The library's nodes as their files stand now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    Library
        Only the files named `<id>.tex` directly in the nodes folder are read; one that fails a check reading it takes is a problem, and no node.
    """
    out = Library({}, {}, [])
    folder = quilt / NODES
    for path in sorted(folder.glob(f"*{node.SUFFIX}")) if folder.is_dir() else []:
        if path.name.startswith("."):
            continue
        data = path.read_bytes()
        try:
            n = node.parse(data, path.name)
        except node.Unreadable as why:
            out.problems.append(str(why))
            continue
        out.nodes[n.id], out.hashes[n.id] = n, node.digest(data)
    return out


def prefix(quilt: Path) -> str:
    """The prefix the library's ids are minted under: `[library] prefix` in the quilt's `quilt.toml` (`quiltfile`) where it names one of letters and digits, else `PREFIX`."""
    return str(quiltfile.read(quilt).settings["library"]["prefix"]) or PREFIX


def events(quilt: Path, log: Path = LOG) -> list[dict[str, Any]]:
    """The library's log, or another of its folder, each line that reads as a JSON object, in order."""
    out = []
    with contextlib.suppress(FileNotFoundError):
        for line in door.lines(quilt / log):
            with contextlib.suppress(ValueError):
                if isinstance(e := json.loads(line), dict):
                    out.append(e)
    return out


def written(quilt: Path) -> dict[str, tuple[str, str]]:
    """Each node's last write by loom, by id: the hash it wrote and how (`gathered`, `added`, `corrected`, `stub`, `extracted`, `attached`). A node whose file still has that hash is loom's own, which loom may write again."""
    out: dict[str, tuple[str, str]] = {}
    for e in events(quilt):
        if e.get("event") == "wrote":
            out.update((i, (h, str(e.get("how", "")))) for i, h in e.get("nodes", {}).items())
    return out


def added(quilt: Path) -> set[str]:
    """The works the person added by hand (`added`) whose entry no bibliography has taken over since (`gathered`), whoever corrected them."""
    out: set[str] = set()
    for e in events(quilt):
        if e.get("event") == "wrote" and e.get("how") in ("added", "gathered"):
            (out.update if e["how"] == "added" else out.difference_update)(e.get("nodes", {}))
    return out


def kept(quilt: Path) -> dict[str, str]:
    """The entry the person gave each work added by hand that a bibliography has taken over, while it has it."""
    out: dict[str, str] = {}
    for e in events(quilt):
        if e.get("how") == "added":
            out = {i: body for i, body in out.items() if i not in e.get("nodes", {})}
        out.update(e.get("kept", {}))
    return out


def rekeyed(quilt: Path, lib: Library) -> list[dict[str, str]]:
    """The works added by hand whose key a bibliography's entry for another work took, which still have the one loom gave: `id`, `was` and `key`."""
    moved = {i: k for e in events(quilt) for i, k in e.get("rekeyed", {}).items()}
    return [{"id": i, "was": was, "key": key} for i, (was, key) in moved.items() if i in lib.nodes and entry_key(lib.nodes[i].body) == key]  # fmt: skip


def log(quilt: Path, event: str, by: str, **fields: Any) -> None:
    """Append one event to the library's log, under the door's lock."""
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with door.lock(quilt):
        door.append(quilt / LOG, {"event": event, "time": stamp, **records.signed(by), **fields})


def write(quilt: Path, nodes: list[Node], *, how: str, by: str, **fields: Any) -> Library:
    """Write `nodes` at once, each in place of the node of its id or as a new one, and log it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    nodes : list of Node
        What to write; each is checked against the library with all of them in it (`node.problems`), so nodes that point at each other go in together.
    how : str
        How they were made, as the log says it.
    by : str
        Who wrote them.
    **fields
        What else the log's `wrote` event says.

    Returns
    -------
    Library
        The library after the write.

    Raises
    ------
    records.Refused
        `node` where a node fails a check; nothing is written.
    """
    with door.lock(quilt):
        lib = load(quilt)
        after = {**lib.nodes, **{n.id: n for n in nodes}}
        if len({i.casefold() for i in after}) != len(after):
            raise records.Refused("node", "two nodes' ids are equal ignoring case")
        failed = [p for n in nodes for p in node.problems(n, after)]
        if failed:
            raise records.Refused("node", "; ".join(failed))
        folder = quilt / NODES
        folder.mkdir(parents=True, exist_ok=True)
        placed: dict[str, str] = {}
        temps: list[tuple[Path, Path]] = []
        try:
            for n in nodes:
                data = node.dump(n)
                tmp = folder / f".{n.id}.{secrets.token_hex(4)}{door.TEMP}"
                tmp.write_bytes(data)
                temps.append((tmp, folder / f"{n.id}{node.SUFFIX}"))
                placed[n.id] = node.digest(data)
            for tmp, path in temps:
                os.replace(tmp, path)
        finally:
            for tmp, _ in temps:
                tmp.unlink(missing_ok=True)
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"event": "wrote", "time": stamp, **records.signed(by), "how": how, "nodes": placed, **fields}
        door.append(quilt / LOG, entry)
        return load(quilt)


def remove(quilt: Path, work: str, *, by: str) -> None:
    """Take the reference `work` out of the library, with its documents that no other names, and log it; whether it may go is the caller's to check, holding the lock."""
    with door.lock(quilt):
        lib = load(quilt)
        ref = lib.nodes[work]
        (quilt / NODES / f"{work}{node.SUFFIX}").unlink()
        for key, suffix in (("pdf", ".pdf"), ("tex", ".tar")):
            held = getattr(ref, key)
            if held and not any(getattr(n, key) == held for n in lib.nodes.values() if n.id != work):
                document(quilt, held, suffix).unlink(missing_ok=True)
        log(quilt, "removed", by, work=work)


def seen(quilt: Path, lib: Library) -> str:
    """Every text an id may stand in: the nodes' names, the library's logs and what each task is on, joined; never a run's words, which are a page's."""
    texts = [
        *lib.nodes,
        *lib.problems,
        *(t.record for t in records.read(quilt).tasks.values() if t.kind != records.RUN),
    ]
    for log_ in sorted((quilt / ROOT).glob("*.jsonl")):
        with contextlib.suppress(OSError):
            texts.append(log_.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(texts)


def mint(quilt: Path, lib: Library, n: int = 1, taken: str = "") -> list[str]:
    """`n` new stems, each one past the largest four-character local part under the quilt's prefix in `seen` and `taken`; the caller holds the lock from here to the write."""
    pre = prefix(quilt)
    found = re.findall(rf"(?<![A-Za-z0-9]){re.escape(pre)}-([0-9A-Z]{{4}})(?![0-9A-Z])", seen(quilt, lib) + taken)
    top = max((int(x, 36) for x in found), default=0)
    if top + n >= 36**4:
        raise records.Refused("ids", f"every id under the prefix {pre} has been given")
    return [f"{pre}-{_base36(top + k, 4)}" for k in range(1, n + 1)]


def mint_proof(quilt: Path, lib: Library, statement: str, taken: str = "") -> str:
    """A new proof of `statement`, one past the largest proof number under it in `seen` and `taken`, `00` for the first."""
    found = re.findall(rf"(?<![A-Za-z0-9]){re.escape(statement)}-proof([0-9A-Z]{{2}})", seen(quilt, lib) + taken)
    return f"{statement}-proof{_base36(max((int(x, 36) for x in found), default=-1) + 1, 2)}"


def keep(quilt: Path, data: bytes, suffix: str) -> str:
    """Keep a work's document by its hash, `<hex>.pdf` or `<hex>.tar`, unless it is kept already; its hash."""
    made = node.digest(data)
    path = document(quilt, made, suffix)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}{door.TEMP}")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    return made


def document(quilt: Path, hash: str, suffix: str) -> Path:
    """Where the document of hash `hash` is kept, whether or not it is."""
    return quilt / DOCUMENTS / f"{hash.removeprefix('sha256:')}{suffix}"


def _base36(value: int, width: int) -> str:
    out = ""
    while value:
        value, rem = divmod(value, 36)
        out = _DIGITS[rem] + out
    return out.rjust(width, "0")
