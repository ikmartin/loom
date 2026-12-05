"""The person's confirmations of a library node, each pinned by hash (decision 17), in a log of the library's own, appended under the door's lock and never rewritten.

Two kinds. `lean`: the Lean declarations the person names state what the node states; it pins the node's hash, the hash of every node its statement uses, in turn, and each declaration's statement as Lean's latest check read it, the project's definitions it names folded in, so a change to any of them stales it. `matches`: a node an agent transcribed from a work's pages matches the paper; it pins the node's hash. A node loom extracted from TeX source, as it wrote it, matches on its own, and takes no `matches`. How a node stands is computed whenever it is read (P3); a newer confirmation of a node and kind supersedes the older, and one withdrawn is read no more.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, lean, records
from loom.library import node, store

#: The log of the person's confirmations of nodes, quilt-relative.
LOG = store.ROOT / "confirmations.jsonl"
KINDS = ("lean", "matches")


@dataclass(frozen=True)
class Confirmation:
    """A confirmation: its kind, the node and the hash of its file then, the nodes its statement used (`uses`) and the Lean declarations (`lean`), each by its hash then."""

    id: str
    kind: str
    time: str
    by: str
    node: str
    hash: str
    uses: dict[str, str] = field(default_factory=dict)
    lean: dict[str, str] = field(default_factory=dict)
    name: str = ""


@dataclass(frozen=True)
class Standing:
    """How one kind stands on a node: `state` is `extracted` (matches, as loom extracted it from TeX source), `unconfirmed`, `confirmed` or `stale`; `changed` says what changed since the confirmation."""

    state: str
    confirmation: Confirmation | None = None
    changed: tuple[str, ...] = ()


def read(quilt: Path) -> list[Confirmation]:
    """The confirmations standing, oldest first; a line that does not read, or withdraws none, is passed over."""
    out: dict[str, Confirmation] = {}
    try:
        lines = (quilt / LOG).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        try:
            e = json.loads(line)
            if e["event"] == "withdrawn":
                out.pop(e["id"], None)
            elif e["event"] == "confirmed" and e["kind"] in KINDS and re.fullmatch(r"nc-[a-z2-7]{8}", e["id"]):
                fields = ("id", "kind", "time", "by", "node", "hash", "uses", "lean")
                out[e["id"]] = Confirmation(**{k: e[k] for k in fields}, name=str(e.get(records.NAME, "")))
        except (ValueError, KeyError, TypeError):
            continue
    return list(out.values())


def confirm(quilt: Path, id: str, kind: str, *, by: str, decls: tuple[str, ...] = ()) -> Confirmation:
    """Record the person's confirmation of node `id`, as it and what it pins stand now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    id : str
        A statement's or a proof's id.
    kind : str
        `lean` or `matches`.
    by : str
        Who confirms.
    decls : tuple of str, default ()
        For `lean`, the declarations that state the node.

    Returns
    -------
    Confirmation
        As appended to the log.

    Raises
    ------
    records.Refused
        `no-such-node`; `stub`, a node with no text; `extracted`, `matches` asked of a node loom extracted from TeX source; `no-lean` where `lean` names no declaration; `unread` where Lean's latest check has not read one.
    """
    if kind not in KINDS:
        raise records.Refused("bad-kind", f"a confirmation is lean or matches, not {kind}")
    with door.lock(quilt):
        lib = store.load(quilt)
        n = lib.nodes.get(id)
        if n is None or n.kind not in (node.STATEMENT, node.PROOF):
            raise records.Refused("no-such-node", f"the library holds no statement or proof {id}")
        if not n.body.strip():
            raise records.Refused("stub", f"{id} is a stub, whose text has not been read")
        if kind == "matches" and store.written(quilt).get(id) == (lib.hashes[id], "extracted"):
            raise records.Refused(
                "extracted", f"{id} was extracted from its work's TeX source, so it matches on its own"
            )
        pins: dict[str, Any] = {"uses": {}, "lean": {}}
        if kind == "lean":
            if not decls:
                raise records.Refused("no-lean", "name the Lean declarations that state it")
            rows = _rows(quilt)
            if unread := [d for d in decls if d not in rows]:
                raise records.Refused("unread", f"Lean's latest check has not read {', '.join(unread)}")
            pins = {"uses": _closure(lib, id), "lean": {d: rows[d] for d in decls}}
        made = door.draw("nc", {c.id for c in read(quilt)})
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"id": made, "event": "confirmed", "kind": kind, "time": stamp, **records.signed(by)}
        door.append(quilt / LOG, {**entry, "node": id, "hash": lib.hashes[id], **pins})
    return next(c for c in read(quilt) if c.id == made)


def withdraw(quilt: Path, id: str, *, by: str) -> None:
    """Take back confirmation `id`; refused (`no-such-record`) where none stands."""
    with door.lock(quilt):
        if id not in {c.id for c in read(quilt)}:
            raise records.Refused("no-such-record", "loom holds no such confirmation of a node")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / LOG, {"id": id, "event": "withdrawn", "time": stamp, **records.signed(by)})


def standing(quilt: Path, lib: store.Library, id: str) -> dict[str, Standing]:
    """How each kind of confirmation stands on node `id` now, computed afresh (P3).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    lib : store.Library
        The library as it stands.
    id : str
        The node.

    Returns
    -------
    dict of str to Standing
        By kind; stale names each part changed: the node, a node it uses, a declaration.
    """
    latest = {c.kind: c for c in read(quilt) if c.node == id}
    out: dict[str, Standing] = {}
    extracted = store.written(quilt).get(id) == (lib.hashes.get(id), "extracted")
    for kind in KINDS:
        c = latest.get(kind)
        if kind == "matches" and extracted:
            out[kind] = Standing("extracted", c)
            continue
        if c is None:
            out[kind] = Standing("unconfirmed")
            continue
        changed = [f"{id} itself"] if lib.hashes.get(id) != c.hash else []
        if kind == "lean":
            now, rows = _closure(lib, id), _rows(quilt)
            changed += [f"{u}, which it uses" for u in sorted(set(c.uses) | set(now)) if now.get(u) != c.uses.get(u)]
            changed += [f"the Lean {d}" for d, h in c.lean.items() if rows.get(d) != h]
        out[kind] = Standing("stale" if changed else "confirmed", c, tuple(changed))
    return out


def _closure(lib: store.Library, id: str) -> dict[str, str]:
    """The nodes a node's text uses, and those their statements use in turn, each by its hash."""
    out: dict[str, str] = {}
    due = list(lib.nodes[id].uses) if id in lib.nodes else []
    while due:
        u = due.pop()
        if u not in out and u in lib.nodes:
            out[u] = lib.hashes[u]
            due += lib.nodes[u].uses if lib.nodes[u].kind == node.STATEMENT else ()
    return out


def _rows(quilt: Path) -> dict[str, str]:
    """Each declaration Lean's latest check read, by name, with its statement's hash, the definitions it names folded in."""
    if not (quilt / lean.LEAN).is_dir():
        return {}
    return {r["name"]: str(r["statement"]) for r in lean.latest(quilt, built=True) if "statement" in r}
