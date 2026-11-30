"""Notes: New note at the person's click, which runs their own command or writes a Markdown note, the command itself, which only they set (`loom.notes`), and the notes folder chosen in the system's dialog."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from loom.render.endpoints.base import ApiError, Handler, _str, plain


def _refused(exc: Exception) -> ApiError:
    from loom.notes import NoteRefused
    from loom.writes import WriteRefused

    if isinstance(exc, NoteRefused):
        status = {"author-only": 403, "bad-field": 400, "bad-command": 400, "no-dialog": 501}.get(exc.code, 409)
        return ApiError(exc.code, exc.message, status=status)
    assert isinstance(exc, WriteRefused)
    return ApiError(exc.code, exc.message, status=exc.status)


def _new_note(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`new-note`: run the person's command on `link`, the quoted words and a name for the place, or write a Markdown note and open it when none is set; refused to an agent."""
    from loom.notes import NoteRefused, request, run
    from loom.writes import WriteRefused

    link = _str(body, "link", required=True) or ""
    try:
        req = request(root, link, _str(body, "quote") or "", _str(body, "title") or "")
        done = run(root, req, actor=_str(body, "author"))
    except (NoteRefused, WriteRefused) as exc:
        raise _refused(exc) from exc
    if done.how == "wrote":
        return {"ok": True, "result": f"wrote {done.path}", "how": "wrote", "path": done.path}
    return {"ok": True, "result": "ran your new-note command", "how": "ran", "said": done.said}


def _notes_settings(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`notes-settings`: the person's new-note command for this quilt, saved first when `command` is sent ('' removes it) and, when new or changed, only once the person confirms it in loom's dialog (`notes.set_command`); refused to an agent, which neither reads nor sets it here."""
    from loom.identity import agents_act
    from loom.notes import NoteRefused, command_for, commands_path, set_command

    author = _str(body, "author")
    if agents_act(author):
        raise ApiError("author-only", "An agent never reads or sets the command loom runs at your click", status=403)
    try:
        if "command" in body:
            command = body.get("command")
            if not isinstance(command, str):
                raise ApiError("bad-field", "command must be a string")
            set_command(root, command, actor=author)
        return {"ok": True, "result": "notes settings", "command": command_for(root), "kept": str(commands_path())}
    except NoteRefused as exc:
        raise _refused(exc) from exc


def _notes_choose(root: Path, body: dict[str, Any]) -> dict[str, Any]:
    """`notes-choose`: the system's folder dialog, on the person's click, opened in the notes folder; answers the folder chosen, quilt-relative, for Settings › Notes to save as `[notes] dir` (`settings-save`), or `{cancelled: true}`. Refused to a declared agent, as `settings-save` is, and for a folder outside the quilt, the quilt's own folder, or one the viewer hides: a note's links are quilt links."""
    from loom.app.server import choose_folder
    from loom.files import Shown
    from loom.identity import is_agent
    from loom.scan.quilt import load_quilt, reviewer_identity

    if is_agent(_str(body, "author") or reviewer_identity(root)[0]):
        raise ApiError(
            "author-only", "An agent reads and annotates; only the author chooses the notes folder", status=403
        )
    quilt = load_quilt(root)
    chosen = choose_folder("Choose the folder new notes go in", root / quilt.config.notes_dir)
    if chosen is None:
        return {"ok": True, "cancelled": True}
    here, there = root.resolve(), chosen.resolve()
    if not there.is_relative_to(here):
        raise ApiError("outside-quilt", f"{chosen} is outside this quilt; a note's links are quilt links", status=409)
    rel = there.relative_to(here).as_posix()
    if rel == ".":
        raise ApiError(
            "quilt-itself", "the notes folder is a folder inside the quilt, not the quilt itself", status=409
        )
    if not Shown.of(quilt).is_shown(rel):
        raise ApiError("hidden", f"{rel} is hidden from the viewer: choose a folder it shows", status=403)
    return {"ok": True, "result": f"chose {rel}", "folder": rel}


HANDLERS: dict[str, Handler] = {
    "new-note": plain(_new_note),
    "notes-settings": plain(_notes_settings),
    "notes-choose": plain(_notes_choose),
}
#: Of these, the ones that answer and change nothing the manifest shows: the command is the person's and never in the manifest, and the folder chosen waits for `settings-save`.
READS: tuple[str, ...] = ("notes-settings", "notes-choose")
#: The ones the publisher does not rebuild after: New note's file, the stub or the one the person's editor makes, reaches the manifest through the watcher, as any file the person saves does.
NO_REBUILD: tuple[str, ...] = (*READS, "new-note")
#: The ones run outside the publication's lock: the command and the dialogs may take seconds to answer, and the stub is written through the door, which takes its own.
OWN_LOCK: tuple[str, ...] = ("new-note", "notes-settings", "notes-choose")
#: The ones that change records alone.
RECORD_WRITES: tuple[str, ...] = ()
