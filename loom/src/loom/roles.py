"""The quilt's roles, the files of `.claude/agents/`, and the one line in each that says whether it starts with loom's orientation, changed only on the person's click in Settings (`tick`) and through the door (`loom.door`).

Where every agent but some is oriented, a role left out holds `omitClaudeMd: true`, with which Claude Code starts it without the rules and the person's own instructions; where it is read on request, a role that starts with it names `loom` in its `skills` (`KEYS`). Claude Code reads both from the file's front matter, the lines between its first two `---`, which loom reads line by line and only where it is certain to read them as Claude Code does (`_front`); any other file is listed with why and never written.

Loom knows its own lines by a record committed with the quilt (`RECORD`), each with the line it stands in place of, and not by a mark in the file: where a description holds an unquoted `: `, Claude Code takes a comment after `omitClaudeMd: true` for part of the value. A line changed since is the person's, but for the `loom` in a list they went on editing, which alone is taken out. Where the record does not read, loom changes nothing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loom import door, person, quiltfile

#: Where Claude Code reads a project's roles, and loom's record of the lines it wrote there, quilt-relative.
AGENTS = Path(".claude") / "agents"
RECORD = Path(".loom") / "roles.json"
#: The key of a role's file each choice of `[agents] orientation` changes.
KEYS = {"except": "omitClaudeMd", "request": "skills"}
#: A key at the head of its line, with the space after its colon.
_KEY = re.compile(r"([A-Za-z_][\w-]*)[ \t]*:(?:[ \t]+|$)")
#: A skill's name, bare or quoted, and a comment after a value.
_NAME = r"""(?:"[\w.:/@-]+"|'[\w.:/@-]+'|[\w.:/@-]+)"""
_COMMENT = r"(?:[ \t]+#.*)?[ \t]*"
#: A change of a file's text: from where, to where, and what stands there after.
Splice = tuple[int, int, str]


class Unread(Exception):
    """Why loom cannot read a role's file for certain, in the person's words."""


class _NoRole(Unread):
    """Why Claude Code takes a file for no role."""


@dataclass(frozen=True)
class _Front:
    """A role's file read: its text, its line ending, where its front matter's closing `---` stands, and from where to where each key's lines run."""

    text: str
    eol: str
    end: int
    keys: dict[str, tuple[int, int]]

    def value(self, key: str) -> tuple[int, str]:
        """Where `key`'s value starts and that value, to the end of its line."""
        at, _ = self.keys[key]
        line = self.text[at : self.text.index("\n", at)].rstrip("\r")
        found = _KEY.match(line)
        assert found is not None
        return at + found.end(), line[found.end() :]


def listed(quilt: Path) -> list[dict[str, Any]]:
    """Each role of the quilt as Settings lists it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    list of dict
        By path: `path`, `name`, the file's `digest`, which `tick` takes, whether the role starts with the orientation (`on`), the line that says so (`line`, '' for none) and what a click would make it (`click`), `stale`, a line loom wrote for another choice that still stands, and `mute`, where its tools leave out `Skill`, without which Claude Code shows a role no skill; or, for a file loom cannot read for certain, its `path`, its `name`, the file's, `why`, the `line` loom wrote that still heads one of its lines, and `out`, where it may opt out of the orientation. A README that is no role is passed over.
    """
    choice = _choice(quilt)
    try:
        record = _record(quilt)
    except door.Refused:  # which refuses a switch, and says why
        record = {}
    out: list[dict[str, Any]] = []
    for path in _files(quilt):
        rel = path.relative_to(quilt).as_posix()
        wrote = record.get(rel, {})
        try:
            data, front = _read(quilt, rel)
            key = KEYS.get(choice, KEYS["except"])
            held, splice = _click(front, key, wrote.get(key))
            line, click = _lines(front.text, splice)
            others = [(k, _ours(front, k, wrote[k])) for k in wrote if k != KEYS.get(choice)]
        except Unread as no:
            if path.stem.lower() != "readme":
                text = path.read_bytes().decode("utf-8", "replace") if path.is_file() else ""
                left = [e["now"] for e in wrote.values() if any(x.startswith(e["now"]) for x in text.splitlines())]
                may = bool(left) or (KEYS["except"] in text and not isinstance(no, _NoRole))
                out.append({"path": rel, "name": path.stem, "why": str(no), "line": "".join(left[:1]), "out": may})
            continue
        stale = next((_lines(front.text, s)[0] for _, s in others if s), "")
        name = _plain(front.value("name")[1])
        on = held is (key == KEYS["request"])
        out.append({"path": rel, "name": name, "digest": door.digest(data), "on": on, "line": line, "click": click, "stale": stale, "mute": _mute(front), "why": ""})  # fmt: skip
    return out


def tick(quilt: Path, rel: str, was: str, on: bool) -> None:
    """Have the role in `rel` start with loom's orientation or not, changing the one line of its file that says so under the quilt's choice.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        The role's file, quilt-relative, as `listed` gives it.
    was : str
        The digest of the file the click was made on.
    on : bool
        Whether it starts with the orientation.

    Raises
    ------
    door.Changed
        Where the file is no longer the one `was` digests.
    door.Refused
        Where `rel` is no role of the quilt, loom cannot read it or its own record for certain or write it, or the quilt orients every agent; nothing is written.
    """
    with door.lock(quilt):
        key = KEYS.get(_choice(quilt))
        if key is None:
            raise door.Refused("every agent starts with loom's orientation here, so there is nothing to choose")
        if quilt / rel not in _files(quilt):
            raise door.Refused(f"{rel} is not a role of this quilt")
        try:
            data, front = _read(quilt, rel)
            if door.digest(data) != was:
                raise door.Changed(f"{rel} changed since it was listed here, so loom left it; it is listed now as it stands")  # fmt: skip
            record = _record(quilt)
            wrote = record.get(rel, {}).pop(key, None)
            held, splice = _click(front, key, wrote)
        except Unread as no:
            raise door.Refused(f"{rel} is left as it is: {no}") from None
        if held is (on is (key == KEYS["request"])):
            return
        line, now = _lines(front.text, splice)
        if not held:
            record.setdefault(rel, {})[key] = {"was": line, "now": now}
        _write(quilt, rel, was, splice, record)


def back(quilt: Path) -> None:
    """Take back every line loom wrote in a role's file for a choice the quilt no longer makes, each put back as it was; one it cannot take back now stays in the record, and `listed` says it is there."""
    with door.lock(quilt):
        keep = KEYS.get(_choice(quilt))
        for rel, wrote in _record(quilt).items():
            for key in (k for k in wrote if k != keep):
                record = _record(quilt)
                entry = record[rel].pop(key)
                try:
                    data, front = _read(quilt, rel)
                    _write(quilt, rel, door.digest(data), _ours(front, key, entry), record)
                except (Unread, door.Refused, OSError):
                    continue


def ready(quilt: Path) -> None:
    """Refuse, with `door.Refused`, where loom's record of its lines does not read, so that a change of the choice could not take them back."""
    _record(quilt)


def _files(quilt: Path) -> list[Path]:
    """The files that may be the quilt's roles, by path, without Emacs's lock links."""
    return sorted(p for p in (quilt / AGENTS).rglob("*.md") if not p.is_dir() and not p.name.startswith(".#"))


def _choice(quilt: Path) -> str:
    """The quilt's `[agents] orientation`."""
    return str(quiltfile.read(quilt).settings["agents"]["orientation"])


def _read(quilt: Path, rel: str) -> tuple[bytes, _Front]:
    """The bytes of the role's file `rel` and its front matter; `Unread` where loom would not write it either."""
    path = quilt / rel
    if not path.resolve().is_relative_to(quilt.resolve()):
        raise Unread("it is a link to a file outside this quilt")
    try:
        data = path.read_bytes()
        return data, _front(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise Unread("it is not UTF-8 text") from None
    except OSError as no:
        raise Unread(f"it does not open ({no.strerror})") from None


def _front(text: str) -> _Front:
    """The front matter of a role's text, where every line of it is a key with its value, a line of the key above it, a comment or blank.

    `Unread` otherwise, and where Claude Code would end it sooner: at a `---` within a line.
    """
    start = 1 if text.startswith("﻿") else 0
    found = re.compile(r"---[ \t]*(\r?\n)(.*?)^---[ \t]*\r?$", re.S | re.M).match(text, start)
    if found is None:
        raise Unread("it does not open with settings between two lines of ---")
    if "---" in found[2]:
        raise Unread("its settings hold --- before the line that ends them, where Claude Code stops reading them")
    keys: dict[str, tuple[int, int]] = {}
    last, at = "", found.start(2)
    for whole in re.findall(r"[^\n]*\n", found[2]):
        line, key = whole.rstrip("\r\n"), _KEY.match(whole.rstrip("\r\n"))
        if key is not None:
            value = line[key.end() :]
            if key[1] in keys:
                raise Unread(f"it sets {key[1]} twice")
            if value[:1] in ("'", '"') and value.count(value[0]) < 2:
                raise Unread(f"the quotation {key[1]} opens does not close on its line")
            last = key[1]
            keys[last] = (at, at)
        elif line.strip() and not line.startswith("#") and (not last or not re.match(r" |-(?: |$)", line)):
            raise Unread(f"loom cannot read its line “{line.strip()[:60]}”")
        at += len(whole)
        if last and line.strip() and not line.startswith("#"):
            keys[last] = (keys[last][0], at)
    front = _Front(text, found[1], found.end(2), keys)
    if not keys.get("name") or not _plain(front.value("name")[1]):
        raise _NoRole("it gives no name, so Claude Code takes it for no role")
    at, stop = keys.get("description", (0, 0))
    if not stop or not (_plain(front.value("description")[1]) + text[text.index("\n", at) : stop]).strip():
        raise _NoRole("it gives no description, so Claude Code takes it for no role")
    return front


def _plain(value: str) -> str:
    """A value without its quotes and the comment after it."""
    return re.sub(r"""^["']|["']?[ \t]*(?:(?:^|[ \t])#.*)?$""", "", value)


def _mute(front: _Front) -> bool:
    """Whether the role's tools certainly leave out `Skill`: `tools` names neither it nor every tool, or `disallowedTools` names it."""

    def said(key: str) -> str:
        at, stop = front.keys[key]
        return re.sub(r"(?:^|(?<=\s))#.*", "", front.text[at:stop].split(":", 1)[1])

    if "disallowedTools" in front.keys and re.search(r"\bSkill\b", said("disallowedTools")):
        return True
    return "tools" in front.keys and not re.search(
        r"\bSkill\b|(?<![^\s\[,\"'])\*(?![^\s\],\"'])|^\s*[&!|>{]", said("tools")
    )


def _click(front: _Front, key: str, wrote: dict[str, str] | None) -> tuple[bool, Splice]:
    """Whether the role's file holds what `key` would say (`omitClaudeMd: true`, or `loom` among its skills), and the change a click makes: taken out, as it was before loom where loom wrote it (`wrote`), or put in."""
    held, splice = (_omits if key == KEYS["except"] else _skills)(front)
    return held, (_ours(front, key, wrote) if held and wrote else None) or splice


def _ours(front: _Front, key: str, wrote: dict[str, str]) -> Splice | None:
    """The change that takes out what loom wrote for `key`, putting back the line it stands in place of; None where the person has changed or removed it since, `Unread` where loom cannot tell."""
    held, splice = (_omits if key == KEYS["except"] else _skills)(front)
    at, stop = front.keys.get(key, (0, 0))
    for whole in re.findall(r"[^\n]*\n", front.text[at:stop]):
        line = whole.rstrip("\r\n")
        if line == wrote["now"]:
            return at, at + len(line if wrote["was"] else whole), wrote["was"]
        at += len(whole)
    return splice if held and key == KEYS["request"] else None


def _omits(front: _Front) -> tuple[bool, Splice]:
    """Whether `omitClaudeMd` is true, and the change that makes it the other."""
    key = KEYS["except"]
    if key not in front.keys:
        return False, (front.end, front.end, f"{key}: true{front.eol}")
    at, stop = front.keys[key]
    found = re.fullmatch(rf"""(["']?)([Tt]rue|[Ff]alse)\1({_COMMENT})""", front.value(key)[1])
    if found is None or front.text.count("\n", at, stop) > 1:
        raise Unread(f"its {key} is neither true nor false")
    if found[2].lower() == "false":
        return False, (at, stop, f"{key}: true{front.eol}")
    if found[3].strip():
        raise Unread(f"a comment follows its {key}: true, which Claude Code does not always read past")
    return True, (at, stop, "")


def _skills(front: _Front) -> tuple[bool, Splice]:
    """Whether `skills` names `loom`, in a list on its line, in brackets or not, or one skill a line beneath; and the change that takes it out or puts it last."""
    key = KEYS["request"]
    if key not in front.keys:
        return False, (front.end, front.end, f"{key}: [loom]{front.eol}")
    text, (at, stop) = front.text, front.keys[key]
    start, value = front.value(key)
    beneath = text[text.index("\n", at) + 1 : stop]
    unread = Unread(f"loom cannot read its list of {key}")
    if re.fullmatch(r"(?:#.*)?[ \t]*", value):  # one a line beneath, or none
        first, spans = stop - len(beneath), []
        for whole in re.findall(r"[^\n]*\n", beneath):
            item = re.fullmatch(rf"([ ]*-[ ]+)({_NAME}){_COMMENT}\r?\n", whole)
            if item:
                note = whole.find("#")  # a comment after the skill stays, on a line of its own
                span = (first, first + len(whole)) if note < 0 else (first + whole.index("-"), first + note)
                spans.append((item[2].strip("\"'"), item[1], *span))
            elif whole.strip() and not whole.lstrip(" ").startswith("#"):
                raise unread
            first += len(whole)
        if len({dash.index("-") for _, dash, _, _ in spans}) > 1:
            raise unread
        mine = [(a, b) for name, _, a, b in spans if name == "loom"]
        if len(mine) > 1:
            raise Unread("its skills name loom twice")
        dash = spans[-1][1] if spans else "  - "
        return bool(mine), (*mine[0], "") if mine else (stop, stop, f"{dash}loom{front.eol}")
    listed = re.fullmatch(rf"(\[[ \t]*)?((?:{_NAME}(?:[ \t]*,[ \t]*{_NAME})*)?)([ \t]*,?[ \t]*\])?{_COMMENT}", value)
    if listed is None or bool(listed[1]) != bool(listed[3]) or beneath.strip():
        raise unread
    first = start + listed.start(2)
    names = [(n[0].strip("\"'"), first + n.start(), first + n.end()) for n in re.finditer(_NAME, listed[2])]
    i = next((i for i, n in enumerate(names) if n[0] == "loom"), None)
    if not listed[1] and re.search("[\"']", listed[2]) and (len(names) > 1 or i is None):
        raise unread  # a quotation beside a comma is no list unless in brackets
    if i is None:
        return False, (names[-1][2], names[-1][2], ", loom") if names else (first, first, "loom")
    if [n[0] for n in names].count("loom") > 1:
        raise Unread("its skills name loom twice")
    if len(names) == 1:
        return True, (names[0][1], names[0][2], "") if "#" in value else (at, stop, "")
    return True, (names[i - 1][2], names[i][2], "") if i else (names[0][1], names[1][1], "")


def _lines(text: str, splice: Splice) -> tuple[str, str]:
    """The line a change is in, before it and after, '' where there is none."""

    def line(text: str, at: int, stop: int) -> str:
        start = text.rfind("\n", 0, at) + 1
        if start == stop:
            return ""
        return text[start : text.index("\n", stop - (text[stop - 1] == "\n"))].rstrip("\r")

    at, stop, new = splice
    return line(text, at, stop), line(text[:at] + new + text[stop:], at, at + len(new))


def _record(quilt: Path) -> dict[str, dict[str, dict[str, str]]]:
    """Loom's record: by role's file and key, the line loom wrote (`now`) and the one it stands in place of (`was`); empty where there is none, `door.Refused` where it does not read."""
    try:
        held = json.loads((quilt / RECORD).read_text(encoding="utf-8"))
        return {r: {k: {"was": str(e["was"]), "now": str(e["now"])} for k, e in w.items()} for r, w in held.items()}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as no:
        raise door.Refused(f"{RECORD.as_posix()}, where loom keeps which lines it wrote in your roles' files, does not read ({no}); mend it, or take it back from git, and choose again") from None  # fmt: skip


def _write(quilt: Path, rel: str, was: str, splice: Splice | None, record: dict[str, dict[str, dict[str, str]]]) -> None:  # fmt: skip
    """Keep `record`, a role to a line, then change the role's file, the record put back where the door refuses; with no `splice`, the record alone."""
    path = quilt / RECORD
    before = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = [f"{json.dumps(r, ensure_ascii=False)}: {json.dumps(w, ensure_ascii=False)}" for r, w in sorted(record.items()) if w]  # fmt: skip
    after = "{\n" + ",\n".join(lines) + "\n}\n" if lines else "{}\n"
    if after != before:
        person.put(path, before, after)
    try:
        if splice:
            door.change(quilt, rel, was, *splice, "role")
    except (door.Refused, OSError):
        person.put(path, after, before or "{}\n")
        raise
