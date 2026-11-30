"""Moved files: a mapping previewed, a file located by hand in the system's dialog, a move followed in every link and record as one act, and that act undone (`loom.moves`)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from loom.render.endpoints.base import ApiError, Handler, _scan, _str, plain


def _refused(exc: Exception) -> ApiError:
    from loom.moves import MoveRefused

    if isinstance(exc, MoveRefused):
        return ApiError(exc.code, exc.message, status=exc.status)
    from loom.writes import WriteRefused

    assert isinstance(exc, WriteRefused)
    return ApiError(exc.code, exc.message, status=exc.status)


def _person(root: Path, body: dict[str, Any]) -> tuple[str, str]:
    """The person's annotator kind and name; `author-only` (403) for a declared agent, since following a move writes the person's files."""
    from loom.cli.review import _annotator
    from loom.errors import ContentError, EnvError
    from loom.identity import is_agent
    from loom.render.endpoints.base import refusal
    from loom.scan.quilt import reviewer_identity

    if is_agent(_str(body, "author") or reviewer_identity(root)[0]):
        raise ApiError("author-only", "An agent reads and annotates; only the author follows a moved file", status=403)
    try:
        return _annotator(root, _str(body, "author"), sniff=False)
    except (EnvError, ContentError) as exc:
        raise refusal(exc) from exc


def _preview(move: Any) -> dict[str, Any]:
    return {"ok": True, "result": f"{move.old} moved to {move.new}", "move": {**move.fields(), "body": move.body()}}


def _move_plan(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`move-plan`: what following `old` to `new` would change, a file lifted to the folder its siblings follow; writes nothing."""
    from loom.moves import MoveRefused, plan

    old = _str(body, "old", required=True) or ""
    new = _str(body, "new", required=True) or ""
    try:
        return _preview(plan(_scan(root), old, new))
    except MoveRefused as exc:
        raise _refused(exc) from exc


def chosen_file(prompt: str) -> Path | None:
    """The file the person picks in the system's file dialog; None when they cancel."""
    from loom.app.server import choose_file

    return choose_file(prompt)


def _move_locate(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`move-locate`: the system's file dialog, on the person's click, asking where `old` is now; the move the file chosen gives, previewed, or `{cancelled: true}`."""
    from loom.moves import MoveRefused, plan

    old = _str(body, "old", required=True) or ""
    _person(root, body)
    chosen = chosen_file(f"Where is {old} now?")
    if chosen is None:
        return {"ok": True, "cancelled": True}
    real = os.path.realpath(root)
    picked = os.path.realpath(chosen)
    if not picked.startswith(real + os.sep):
        raise ApiError("outside-quilt", "that file is not in this quilt, so nothing names it", status=409)
    try:
        return _preview(plan(_scan(root), old, Path(os.path.relpath(picked, real)).as_posix()))
    except MoveRefused as exc:
        raise _refused(exc) from exc


def _move_apply(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`move-apply`: follow `old` to `new` in every link and record that names the old place, and with `notes` set `[notes] dir` to it where it named the old folder, as one act; answers the act's id, which `move-undo` takes."""
    from loom.moves import MoveRefused, apply
    from loom.writes import WriteRefused

    writer = _person(root, body)
    old = _str(body, "old", required=True) or ""
    new = _str(body, "new", required=True) or ""
    notes = body.get("notes", False)
    if not isinstance(notes, bool):
        raise ApiError("bad-field", "notes is true or false")
    try:
        done = apply(_scan(root), old, new, notes=notes, writer=writer)
    except (MoveRefused, WriteRefused) as exc:
        raise _refused(exc) from exc
    return {
        "ok": True,
        "result": f"followed {old} to {new}: {done.links} links in {done.files} files, {done.records} records",
        "act": done.act,
        "links": done.links,
        "files": done.files,
        "records": done.records,
        "notes": done.notes,
    }


def _move_undo(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`move-undo`: put back what the move `act` wrote, in one act; refused whole (`other-quilt`) unless `quilt` names this quilt."""
    from loom.machine import quilt_id
    from loom.moves import MoveRefused, undo
    from loom.writes import WriteRefused

    writer = _person(root, body)
    act = _str(body, "act", required=True) or ""
    named = body.get("quilt")
    if named != quilt_id(root):
        why = "another quilt" if named is not None else "a quilt the undo does not name"
        raise ApiError("other-quilt", f"that move was followed in {why}, so nothing was undone", status=409)
    quilt = _scan(root).quilt
    try:
        done = undo(quilt.root, quilt.history_dir, act, writer=writer)
    except (MoveRefused, WriteRefused) as exc:
        raise _refused(exc) from exc
    return {
        "ok": True,
        "result": f"put back {done.files} files and {done.records} records",
        "files": done.files,
        "records": done.records,
    }


HANDLERS: dict[str, Handler] = {
    "move-plan": plain(_move_plan),
    "move-locate": plain(_move_locate),
    "move-apply": plain(_move_apply),
    "move-undo": plain(_move_undo),
}
#: Of these, the ones that answer and change nothing the manifest shows.
READS: tuple[str, ...] = ("move-plan", "move-locate")
#: The ones the publisher does not rebuild after.
NO_REBUILD: tuple[str, ...] = READS
#: The ones that change records alone.
RECORD_WRITES: tuple[str, ...] = ()
#: The ones run outside the publication's lock: the dialog waits on the person.
OWN_LOCK: tuple[str, ...] = ("move-locate",)
