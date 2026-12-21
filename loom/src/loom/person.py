"""The person's own settings, on their computer for every quilt: `config.toml` in loom's folder of `$XDG_CONFIG_HOME`, else of `~/.config`, read and written by `loom serve` for the viewer's Settings and read by any command.

Each setting is a key of a table (`DEFAULTS`); one the file does not hold is its default, and one it holds of the wrong kind is its default too, said as a problem. Settings writes one key at a time, line by line (`write`, which the quilt's `quilt.toml` is written by too), so the person's comments, order and other tables survive: a key's value in place, a new line at the end of its table, or a new table at the end of the file; a layout that edit would misread (a dotted key, an inline table, a string over several lines) is refused rather than rewritten. A file that is a link is written where it leads.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loom import coauthors

#: Every setting, by its table and key, with its default.
DEFAULTS: dict[str, dict[str, Any]] = {
    "author": {"name": ""},
    "appearance": {"theme": "auto", "typeface": "serif", "size": "medium", "width": "medium", "dark_pages": False},
    "files": {"hide_aux": True, "hide_agent_config": False, "editor": ""},
    "reader": {"leader": "Ctrl-l", "marks": True, "zoom": "fit", "review_copy": "in place"},
    "library": {"fetch": True, "doi": True, "folder": "", "widget_internet": False},
    "notes": {"command": ""},
}
#: The values a setting may take, where they are few.
CHOICES: dict[tuple[str, str], tuple[str, ...]] = {
    ("appearance", "theme"): ("auto", "light", "dark"),
    ("appearance", "typeface"): ("serif", "sans"),
    ("appearance", "size"): ("small", "medium", "large"),
    ("appearance", "width"): ("narrow", "medium", "wide"),
    ("reader", "review_copy"): ("in place", "beside"),
}
#: The reader's zoom, smallest and largest, as the viewer bounds it; else `fit`.
ZOOM = (0.25, 5.0)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
#: A leader as the viewer writes it: Ctrl, Alt, ⌘ and Shift in that order, one of the first three at least, then a key by its letter, digit or mark in lower case, else by its code (`F5`, `ArrowLeft`).
_LEADER = re.compile(
    r"(?=(?:Ctrl|Alt|⌘)-)(?:Ctrl-)?(?:Alt-)?(?:⌘-)?(?:Shift-)?(?:[a-z0-9;',./\\\[\]=`-]|Space|[A-Z]\w+)"
)
#: A value on one line: a basic or literal string, or a bare word or number.
_SCALAR = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'[^\'\n]*\'|[^\s#]+')
_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'[^\'\n]*\'')
_TABLE = re.compile(r"(?m)^[ \t]*\[")
_WRITING = threading.Lock()


class Refused(Exception):
    """A change loom will not write, in the person's words; nothing was written."""


@dataclass(frozen=True)
class Read:
    """The person's settings, each table's keys filled in from `DEFAULTS`, and what of the file loom passed over: each by the table it concerns ('' for the file whole) and in the person's words."""

    settings: dict[str, dict[str, Any]]
    problems: list[tuple[str, str]]


_READ: dict[Path, tuple[tuple[int, int] | None, Read]] = {}


def path() -> Path:
    """The person's config file, which need not exist."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = (Path(base) if base else Path.home() / ".config") / "loom"
    if handle := coauthors.scope():
        root = root / "authors" / handle
    return root / "config.toml"


def shown() -> str:
    """`path` as the person reads it: under their home folder as `~/…`."""
    p, home = path(), Path.home()
    return f"~/{p.relative_to(home).as_posix()}" if p.is_relative_to(home) else str(p)


def stamp() -> tuple[int, int] | None:
    """The file's time and size, a change in which is a change of the settings; None where there is none."""
    try:
        st = path().stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def why_not(table: str, key: str, value: Any) -> str | None:
    """Why `value` cannot be `table.key`, said after its name; None where it can."""
    if key not in DEFAULTS.get(table, {}):
        return "is no setting of loom's"
    if (table, key) == ("reader", "zoom"):
        number = type(value) in (int, float) and ZOOM[0] <= value <= ZOOM[1]
        return None if value == "fit" or number else f'is "fit" or a zoom from {ZOOM[0]} to {ZOOM[1]:g}'
    default, choices = DEFAULTS[table][key], CHOICES.get((table, key))
    if type(value) is not type(default):
        return "is true or false" if isinstance(default, bool) else "is a string"
    if choices and value not in choices:
        return f"is one of {', '.join(json.dumps(c) for c in choices)}"
    if isinstance(value, str) and _CONTROL.search(value):
        return "holds no control character"
    if (table, key) == ("reader", "leader") and not _LEADER.fullmatch(value):
        return 'is a chord holding Ctrl, Alt or ⌘, as Settings writes it, such as "Ctrl-l"'
    return None


def read() -> Read:
    """The person's settings as their file holds them now, read again only when it changes.

    Returns
    -------
    Read
        Every setting, a default where the file holds none or holds one loom cannot use, which `problems` names; a file that does not read as TOML gives the defaults and says so.
    """
    p, now = path(), stamp()
    problems: list[tuple[str, str]]
    kept = _READ.get(p)
    if kept is not None and kept[0] == now:
        return kept[1]
    settings, problems = copy.deepcopy(DEFAULTS), []
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8")) if now is not None else {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
        data = {}
        problems.append(("", f"{shown()} does not read ({unread}); loom uses its defaults and writes nothing there"))
    for table, keys in DEFAULTS.items():
        held = data.get(table, {})
        if not isinstance(held, dict):
            problems.append((table, f"{table} is not a table; ignored"))
            continue
        for key in (k for k in keys if k in held):
            why = why_not(table, key, held[key])
            if why:
                problems.append((table, f"{table}.{key} {why}; ignored"))
            else:
                settings[table][key] = held[key]
    out = Read(settings, problems)
    _READ[p] = (now, out)
    return out


def name() -> str:
    """The person's name, `[author] name`; '' where they have not given one."""
    member = coauthors.current.get()
    return member.name if member else str(read().settings["author"]["name"]).strip()


def save(changes: dict[str, dict[str, Any]]) -> Read:
    """Write `changes` into the person's config file, every other line of it as it was.

    Parameters
    ----------
    changes : dict
        `{table: {key: value}}`, each a setting of `DEFAULTS` and a value `why_not` allows; a name is kept without the spaces around it.

    Returns
    -------
    Read
        The settings as the file now holds them.

    Raises
    ------
    Refused
        A setting loom has not, a value it cannot be, or a file whose layout the edit would misread; nothing is written.
    """
    if isinstance(changes.get("notes"), dict) and "command" in changes["notes"]:
        raise Refused(
            "the new-note command is set only once you choose Set in the dialog loom opens (`notes.set_command`)"
        )
    if isinstance(changes.get("files"), dict) and "editor" in changes["files"]:
        raise Refused("the editor command is set only once you choose Set in the dialog loom opens (`editor.set_command`)")  # fmt: skip
    named = changes.get("author")
    if isinstance(named, dict) and isinstance(named.get("name"), str):
        changes = {**changes, "author": {**named, "name": named["name"].strip()}}
    write(path(), changes, why_not, shown())
    return read()


def write(
    file: Path, changes: dict[str, dict[str, Any]], check: Callable[[str, str, Any], str | None], said: str
) -> None:
    """Write `changes` into the TOML file `file` line by line, every other line of it as it was.

    Parameters
    ----------
    file : Path
        The file, which need not exist; one that is a link is written where it leads, with its mode kept.
    changes : dict
        `{table: {key: value}}`: strings, booleans, numbers or lists of strings.
    check : callable
        `check(table, key, value)`: why the value cannot be, said after `table.key`, or None where it can.
    said : str
        The file as the person reads it, in what a refusal says.

    Raises
    ------
    Refused
        A value `check` refuses, a file that does not read, or one laid out so the edit would misread it (a dotted key, an inline table, a string over several lines); nothing is written.
    """
    with _WRITING:
        p = Path(os.path.realpath(file))
        try:
            original = p.read_text(encoding="utf-8") if p.exists() else ""
            expected = tomllib.loads(original)
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
            raise Refused(f"{said} does not read ({unread}); fix it, and Settings can change it again") from None
        text = original
        for table, keys in changes.items():
            if not isinstance(keys, dict) or not isinstance(expected.setdefault(table, {}), dict):
                raise Refused(f"{table} is not a table of settings")
            for key, value in keys.items():
                why = check(table, key, value)
                if why:
                    raise Refused(f"{table}.{key} {why}")
                text, expected[table][key] = edit(text, table, key, value), value
        try:
            same = tomllib.loads(text) == expected
        except tomllib.TOMLDecodeError:
            same = False
        if not same:
            raise Refused(f"{said} is laid out so loom cannot change it line by line; change it there")
        put(p, original, text)


def put(p: Path, original: str, text: str) -> None:
    """Write `text` over a TOML file through a temporary file and a rename, as `write` and `variants.save` do.

    Parameters
    ----------
    p : Path
        The file's real path, links followed.
    original : str
        What it held, '' where it did not exist; its mode is kept where it did.
    text : str
        What it holds after.
    """
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=p.parent, prefix=f".{p.stem}.", suffix=p.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        if original:
            os.chmod(temporary, p.stat().st_mode & 0o777)
        os.replace(temporary, p)
    finally:
        Path(temporary).unlink(missing_ok=True)


def edit(text: str, table: str, key: str, value: Any) -> str:
    """`text` with `table.key` set to `value`: its value in place, else a line at the end of its table, else a new table at the end.

    A value in place is a string or word on one line, or an array, its trailing comment kept; an array over several lines, one entry a line, keeps its lines and their comments, an entry it loses taking its line and one it gains a line of its own at its end (`_entries`). The caller parses the result, as `write` does, so a layout this misreads is refused there.

    Parameters
    ----------
    text : str
        A TOML file's text.
    table : str
        The table, as its head names it: `reader`, or `variants.revision`.
    key : str
        The key in it.
    value : Any
        A string, boolean, number or list of strings.

    Returns
    -------
    str
        The text edited.
    """
    said = json.dumps(value, ensure_ascii=False)
    head = re.search(rf"(?m)^[ \t]*\[[ \t]*{re.escape(table)}[ \t]*\][ \t]*(?:#.*)?$", text)
    if head is None:
        return (text.rstrip() + "\n\n" if text.strip() else "") + f"[{table}]\n{key} = {said}\n"
    after = _TABLE.search(text, head.end())
    end = after.start() if after else len(text)
    found = re.compile(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=[ \t]*").search(text, head.end(), end)
    stop = _end(text, found.end()) if found else -1
    if found and stop > 0:
        kept = _entries(text[found.end() : stop], value) if isinstance(value, list) else None
        edited = text[: found.end()] + (kept or said) + text[stop:]
        try:
            right = tomllib.loads(edited).get(table, {}).get(key) == value
        except tomllib.TOMLDecodeError:
            right = False
        return edited if right or kept is None else text[: found.end()] + said + text[stop:]
    cut = head.end() + len(text[head.end() : end].rstrip())
    out = f"{text[:cut]}\n{key} = {said}{text[cut:]}"
    return out if out.endswith("\n") else out + "\n"


def _entries(array: str, value: list[Any]) -> str | None:
    """`array`, written over several lines with one entry a line, made `value` line by line: each entry `value` drops loses its line, each it adds after the rest gains one of its own before the bracket, every other line and comment kept.

    None where the array is on one line, a line holds two entries, or `value` reorders what it keeps; `edit` then writes the array whole.
    """
    lines = array.split("\n")
    entry = re.compile(rf"([ \t]*)({_STRING.pattern})([ \t]*,?)([ \t]*#.*)?")
    if len(lines) < 3 or not re.fullmatch(r"\[[ \t]*(#.*)?", lines[0]) or not re.fullmatch(r"[ \t]*\]", lines[-1]):
        return None
    at: dict[Any, int] = {}
    for i, line in enumerate(lines[1:-1], 1):
        m = entry.fullmatch(line)
        if m:
            at[tomllib.loads(f"v = {m[2]}")["v"]] = i
        elif line.strip() and not line.strip().startswith("#"):
            return None
    kept = [v for v in at if v in value]
    if len(at) != sum(1 for line in lines[1:-1] if entry.fullmatch(line)) or value[: len(kept)] != kept:
        return None
    gone = {at[v] for v in at if v not in value}
    out = [line for i, line in enumerate(lines) if i not in gone]
    added = value[len(kept) :]
    shown = [m for line in out if (m := entry.fullmatch(line))]
    if added and shown and "," not in shown[-1][3]:  # the last entry kept gains the comma a new one needs
        last = shown[-1]
        out[out.index(last[0])] = f"{last[1]}{last[2]},{last[3]}{last[4] or ''}"
    indent = shown[0][1] if shown else "  "
    return "\n".join(out[:-1] + [f"{indent}{json.dumps(v, ensure_ascii=False)}," for v in added] + out[-1:])


def _end(text: str, i: int) -> int:
    """The index past the value that starts at `i`: an array to its closing bracket, past the strings and comments inside it, else a string or a word on its line; -1 where none closes."""
    if not text.startswith("[", i):
        found = _SCALAR.match(text, i)
        return found.end() if found else -1
    depth, j = 0, i
    while j < len(text):
        string = _STRING.match(text, j)
        if string:
            j = string.end()
        elif text[j] == "#":
            nl = text.find("\n", j)
            j = len(text) if nl < 0 else nl
        else:
            depth += {"[": 1, "]": -1}.get(text[j], 0)
            j += 1
            if depth == 0:
                return j
    return -1
