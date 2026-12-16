"""The one door into a person's file: Keep writes a suggestion's new text in place of its old, an undo takes one Keep back out, a click on a checkbox changes its mark, and a tick in Settings the one line of a role's file that says whether it starts with loom's orientation (`loom.roles`).

Every act holds the one lock all loom processes take (`LOCK`), settles any act cut short before it, and journals itself, the bytes it replaces among it, before it writes (`JOURNAL`, this machine's alone and never committed). It writes the file whole: a temporary file beside it, the file read once more and the act refused if it changed meanwhile, a rename. Loom keeps no versions, git does; the journal undoes each Keep once, where the text it wrote and the `CONTEXT` lines either side still stand in the file once, as that Keep left them.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

#: Loom's folder in the quilt for what only this machine reads, ignored by git.
LOCAL = Path(".loom") / "local"
#: The journal of acts, one JSON line for each step, quilt-relative.
JOURNAL = LOCAL / "journal.jsonl"
#: The lock every act and every append to a log takes, quilt-relative.
LOCK = LOCAL / "lock"
#: Lines either side of what a Keep wrote that must stand as it left them for its undo to find it.
CONTEXT = 2
#: The suffix of the file an act writes beside the one it replaces.
TEMP = ".loom-tmp"

#: The quilts whose lock this thread holds.
_held = threading.local()


class Refused(Exception):
    """An act loom will not do, and why, in the person's words; nothing was written."""


class Changed(Refused):
    """The file is no longer the one the act was asked on."""


@dataclass(frozen=True)
class Act:
    """One act in the journal: a `keep` of `record`, an `undo` of the Keep `undoes`, or, of no record, the `mark` of a checkbox or the line of a `role`.

    `old` stood at offset `at` of `file`'s text, characters of the text `before` digests, and `new` stands there in the text `after` digests; `start` and `context` are where a Keep's context begins in that text and the context itself. `state` is `begun` until the file is written (`done`) or not (`abandoned`); `undone` names the undo that took a Keep out.
    """

    act: str
    kind: str
    record: str
    file: str
    at: int
    old: str
    new: str
    before: str
    after: str
    start: int = 0
    context: str = ""
    undoes: str = ""
    state: str = "begun"
    undone: str = ""


@contextlib.contextmanager
def lock(quilt: Path) -> Iterator[None]:
    """Hold the quilt's one lock, across processes and threads, until the block ends; a thread holding it already holds it on."""
    key = str(quilt.resolve())
    held: set[str] = _held.__dict__.setdefault("quilts", set())
    if key in held:
        yield
        return
    folder = quilt / LOCAL
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / ".gitignore").exists():
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")
    with open(quilt / LOCK, "a+b") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        held.add(key)
        try:
            yield
        finally:
            held.discard(key)
            fcntl.flock(f, fcntl.LOCK_UN)


def draw(prefix: str, taken: set[str] | dict[str, Any]) -> str:
    """An id: `prefix`, a dash and eight characters drawn at random, none of `taken`; the caller holds the lock from reading `taken` to writing the id."""
    while True:
        made = f"{prefix}-{base64.b32encode(secrets.token_bytes(5)).decode().lower()}"
        if made not in taken:
            return made


def keep(quilt: Path, rel: str, at: int, old: str, new: str, record: str) -> str:
    """Write `new` in place of `old` at character `at` of the quilt's file `rel`, journalled first.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        The file, quilt-relative.
    at : int
        Where `old` stands in the file's text, in characters.
    old : str
        The text to replace, exactly as the file holds it.
    new : str
        Its replacement; its line breaks take the file's own where the file's are CRLF.
    record : str
        The suggestion kept, named in the journal.

    Returns
    -------
    str
        The act's id, which `undo` takes.

    Raises
    ------
    Refused
        Where the edit says nothing, the file lies outside the quilt or is not UTF-8, the file no longer holds `old` at `at`, or it changed while loom wrote it.
    """
    with lock(quilt):
        _settle(quilt)
        path = _inside(quilt, rel)
        data = path.read_bytes()
        text = _text(data, rel)
        if not old or new == old:
            raise Refused("the suggestion says nothing: its old text is empty or its new text is the same")
        if at < 0 or text[at : at + len(old)] != old:
            raise Refused(f"{rel} no longer holds the old text at its place")
        if text.count("\r\n") * 2 > text.count("\n"):
            new = re.sub(r"\r\n|\n", "\r\n", new)
        after = text[:at] + new + text[at + len(old) :]
        start, ctx = context(after, at, at + len(new))
        act = Act(draw("k", _acts(quilt)), "keep", record, rel, at, old, new, "", "", start, ctx)
        return _act(quilt, path, data, after, act)


def undo(quilt: Path, act: str) -> str:
    """Take the Keep `act` back out: put back the text it replaced, where the text it wrote and the lines beside it still stand once as it left them.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    act : str
        The Keep's id, as `keep` returned it.

    Returns
    -------
    str
        The undo's own id.

    Raises
    ------
    Refused
        Where there is no such Keep, it was undone already, or the file changed at it or beside it since, or now holds what it wrote twice.
    """
    with lock(quilt):
        _settle(quilt)
        acts = _acts(quilt)
        kept = acts.get(act)
        if kept is None or kept.kind != "keep" or kept.state != "done":
            raise Refused("loom's journal holds no such Keep to undo")
        if kept.undone:
            raise Refused("this Keep was already undone")
        path = _inside(quilt, kept.file)
        data = path.read_bytes()
        text = _text(data, kept.file)
        found = stands(text, kept.context)
        if len(found) != 1:
            why = "now holds what it wrote twice" if found else "changed at the Keep or the lines beside it since"
            raise Refused(f"{kept.file} {why}; undo it in your editor")
        at = found[0] + kept.at - kept.start
        after = text[:at] + kept.old + text[at + len(kept.new) :]
        made = Act(draw("u", acts), "undo", kept.record, kept.file, at, kept.new, kept.old, "", "", undoes=kept.act)
        return _act(quilt, path, data, after, made)


def mark(quilt: Path, rel: str, was: str, at: int, new: str) -> str:
    """Write the one character `new` at character `at` of the quilt's file `rel`, a checkbox's mark, as `change` does; returns the file's digest now."""
    return change(quilt, rel, was, at, at + 1, new, "mark")


def change(quilt: Path, rel: str, was: str, at: int, stop: int, new: str, kind: str) -> str:
    """Write `new` in place of characters `at` to `stop` of the quilt's file `rel`, journalled first; every other byte stays.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        The file, quilt-relative.
    was : str
        The digest of the file the act was asked on (`digest`).
    at : int
        Where the change starts in the file's text, in characters.
    stop : int
        Where it ends.
    new : str
        The text to write there.
    kind : str
        The act's kind in the journal, `mark` or `role`.

    Returns
    -------
    str
        The file's digest now.

    Raises
    ------
    Changed
        Where the file is no longer the one `was` digests.
    Refused
        Where the file lies outside the quilt, is not UTF-8 or is read-only, or it changed while loom wrote it.
    """
    with lock(quilt):
        _settle(quilt)
        path = _inside(quilt, rel)
        data = path.read_bytes()
        if digest(data) != was:
            raise Changed(f"{rel} changed since this page was drawn")
        text = _text(data, rel)
        if not os.access(path, os.W_OK):
            raise Refused(f"{rel} is read-only")
        after = text[:at] + new + text[stop:]
        if after != text:
            _act(quilt, path, data, after, Act(draw(kind[0], _acts(quilt)), kind, "", rel, at, text[at:stop], new, "", ""))  # fmt: skip
        return digest(after.encode("utf-8"))


def acts(quilt: Path) -> list[Act]:
    """The journal's acts in the order they began, each in the state its last step left it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    list of Act
        Empty where nothing was ever kept.
    """
    return list(_acts(quilt).values())


def settle(quilt: Path) -> list[Act]:
    """Settle every act cut short, under the lock: `done` where its file holds what it wrote, else `abandoned`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    list of Act
        The acts settled, in their new state.
    """
    with lock(quilt):
        return _settle(quilt)


def context(text: str, at: int, end: int) -> tuple[int, str]:
    """Where a Keep's context begins in the text it left, and the context: the lines holding `at` to `end`, and `CONTEXT` lines either side where the file has them."""
    start = text.rfind("\n", 0, at) + 1
    for _ in range(CONTEXT):
        start = text.rfind("\n", 0, start - 1) + 1 if start else 0
    stop = end
    for _ in range(CONTEXT + 1):
        nl = text.find("\n", stop)
        stop = len(text) if nl < 0 else nl + 1
    return start, text[start:stop]


def stands(text: str, ctx: str) -> list[int]:
    """Each offset where `ctx` stands in `text` as whole lines: beginning a line, and ending one or the text."""
    out, i = [], text.find(ctx)
    while i >= 0 and ctx:
        if (i == 0 or text[i - 1] == "\n") and (ctx.endswith("\n") or i + len(ctx) == len(text)):
            out.append(i)
        i = text.find(ctx, i + 1)
    return out


def _act(quilt: Path, path: Path, data: bytes, after: str, act: Act) -> str:
    """Journal `act` with the digests either side, write the file, and journal how it ended."""
    act = replace(act, before=digest(data), after=digest(after.encode("utf-8")))
    entry = {"step": "begin", **{k: v for k, v in vars(act).items() if k not in ("state", "undone")}}
    append(quilt / JOURNAL, entry)
    try:
        _write(path, data, after.encode("utf-8"), act.file)
    except Refused:
        append(quilt / JOURNAL, {"act": act.act, "step": "abandoned"})
        raise
    append(quilt / JOURNAL, {"act": act.act, "step": "done"})
    return act.act


def _settle(quilt: Path) -> list[Act]:
    """`settle`, the caller holding the lock; stray temporary files of acts cut short are removed."""
    out = []
    for act in _acts(quilt).values():
        if act.state != "begun":
            continue
        path = _inside(quilt, act.file)
        for stray in path.parent.glob(f".{path.name}.*{TEMP}"):
            stray.unlink(missing_ok=True)
        done = path.is_file() and digest(path.read_bytes()) == act.after
        append(quilt / JOURNAL, {"act": act.act, "step": "done" if done else "abandoned"})
        out.append(replace(act, state="done" if done else "abandoned"))
    return out


def _acts(quilt: Path) -> dict[str, Act]:
    """The journal replayed, by act id; a line that does not read, which only an append cut short leaves, is passed over."""
    out: dict[str, Act] = {}
    try:
        held = lines(quilt / JOURNAL)
    except FileNotFoundError:
        return out
    for line in held:
        try:
            entry = json.loads(line)
            step, name = entry.pop("step"), entry["act"]
            if step == "begin":
                out[name] = Act(**entry)
            elif name in out:
                out[name] = replace(out[name], state=step)
        except (ValueError, KeyError, TypeError):
            continue
    for act in list(out.values()):
        if act.kind == "undo" and act.state == "done" and act.undoes in out:
            out[act.undoes] = replace(out[act.undoes], undone=act.act)
    return out


def append(path: Path, entry: dict[str, Any]) -> None:
    """Append one JSON line to `path`, the journal or a log, and flush it to the disk, after a line break where an append cut short left none; the caller holds the lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        torn = f.seek(0, os.SEEK_END) > 0 and f.seek(-1, os.SEEK_END) >= 0 and f.read(1) != b"\n"
        f.write((b"\n" if torn else b"") + json.dumps(entry, ensure_ascii=False).encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def lines(path: Path) -> list[str]:
    """The lines of a log `append` writes, or of the journal, broken at line feeds alone; FileNotFoundError where there is none.

    Not `splitlines`, which breaks at U+2028, U+0085 and their like, which a person's or an agent's words may hold and JSON writes as they are.
    """
    held = path.read_bytes().decode("utf-8").split("\n")
    return held if held[-1] else held[:-1]


def _write(path: Path, was: bytes, data: bytes, rel: str) -> None:
    """Replace `path` with `data` whole, through a temporary file beside it, keeping its mode and its extended attributes; refused where it no longer holds `was`."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}{TEMP}")
    try:
        with open(tmp, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _attributes(path, tmp)
        os.chmod(tmp, path.stat().st_mode & 0o7777)
        if path.read_bytes() != was:
            raise Changed(f"{rel} changed while loom wrote it; nothing was written")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


def _attributes(path: Path, tmp: Path) -> None:
    """Copy `path`'s extended attributes, Finder tags among them, to `tmp`.

    One the system will not copy is left, and fails no write. Not `COPYFILE_METADATA`, which would give the new file the old one's time, so nothing watching it would see the change.
    """
    with contextlib.suppress(OSError, AttributeError):
        if sys.platform == "darwin":
            ctypes.CDLL(None).copyfile(os.fsencode(path), os.fsencode(tmp), None, 1 << 2)  # COPYFILE_XATTR
        elif sys.platform == "linux":
            for name in os.listxattr(path):
                with contextlib.suppress(OSError):
                    os.setxattr(tmp, name, os.getxattr(path, name))


def _inside(quilt: Path, rel: str) -> Path:
    """The file `rel` names, as a real path inside the quilt; refused where it, or a link on the way to it, leads outside."""
    root = quilt.resolve()
    path = (root / rel).resolve()
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not path.is_relative_to(root):
        raise Refused(f"{rel} lies outside the quilt; loom writes only inside it")
    if not path.is_file():
        raise Refused(f"{rel} is not a file in the quilt")
    return path


def _text(data: bytes, rel: str) -> str:
    """The file's text; refused where it is not UTF-8, since a splice could break a character."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{rel} is not UTF-8 text; loom changes only UTF-8 files") from None


def digest(data: bytes) -> str:
    """A file's digest, as the journal and a rendered page name it."""
    return "sha256:" + hashlib.sha256(data).hexdigest()
