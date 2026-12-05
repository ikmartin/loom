"""What the person asks of an agent in the library, a task in the one task log (`records.TASKS`) with a kind of its own: `digest` a work, or read its `stubs`, the work's reference named in `record`.

Only the asking is recorded, and the dropping (`records.act`); whether a task is done is computed from what it produced (P3): a `digest` once the work has been digested since it was asked, `stubs` once the work holds no stub.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from loom import door, records
from loom.library import store

#: The kinds of task the library asks, with what each asks in the person's words.
KINDS = {"digest": "digest this work", "stubs": "read this work's stubs"}


def ask(quilt: Path, kind: str, work: str, *, by: str, document: str = "") -> str:
    """Ask an agent to digest work `work` or read its stubs; the task's id.

    Raises
    ------
    records.Refused
        `bad-kind`; `no-such-work`; `asked` where an open task asks the same already; `no-stubs` where `stubs` is asked of a work that holds none.
    """
    if kind not in KINDS:
        raise records.Refused("bad-kind", f"a library task is {' or '.join(KINDS)}, not {kind}")
    with door.lock(quilt):
        lib = store.load(quilt)
        ref = lib.nodes.get(work)
        if ref is None or ref.kind != "reference":
            raise records.Refused("no-such-work", f"the library holds no work {work}")
        if any(t.kind == kind and t.record == work for t, _ in standing(quilt) if _ == "open"):
            raise records.Refused("asked", "an agent is asked this already")
        if kind == "stubs" and not any(n.stub for n in lib.of(work)):
            raise records.Refused("no-stubs", f"{store.entry_key(ref.body)} holds no stub to read")
        made = door.draw("t", records.read(quilt).tasks)
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"id": made, "event": "asked", "time": stamp, **records.signed(by), "document": document}
        door.append(quilt / records.TASKS, {**entry, "kind": kind, "record": work})
    return made


def standing(quilt: Path) -> list[tuple[records.Task, str]]:
    """Every library task with how it stands: `open`, `done` or `dropped`, oldest first."""
    lib = store.load(quilt)
    digested = [(e.get("work"), str(e.get("time", ""))) for e in store.events(quilt) if e.get("event") == "digested"]
    out = []
    for t in records.read(quilt).tasks.values():
        if t.kind not in KINDS:
            continue
        done = any(w == t.record and when >= t.time for w, when in digested) if t.kind == "digest" else not any(n.stub for n in lib.of(t.record))  # fmt: skip
        out.append((t, "dropped" if t.dropped else "done" if done else "open"))
    return sorted(out, key=lambda x: x[0].time)
