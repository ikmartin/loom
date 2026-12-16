"""Loom's modes and its orientation, shipped with it and placed in a quilt, on the person's word, as files Claude Code reads: each mode a skill, `.claude/skills/loom-NAME/SKILL.md`, and the orientation a rule every agent starts with, `.claude/rules/loom.md`, or, where the quilt's `[agents] orientation` is `request`, a skill an agent reads when it needs to, `.claude/skills/loom/SKILL.md`, which each mode then has it read first; never both as loom wrote them. So no file of the person's, a root `CLAUDE.md` among them, gets a line of loom's.

A skill is its mode's text (`assets/modes/NAME.md`, its front matter naming and describing it, and a `when_to_use` added here, which starts it only when the person names it), then what every mode shares (`assets/modes/shared.md`), then the definitions of the report's blocks it names, from one catalogue (`assets/modes/blocks.md`); the orientation is `assets/orientation.md`, the size of a CLAUDE.md file. Each carries a digest of what loom wrote, so placing them again brings up to date only a file nobody has edited since; an edited one is the person's, kept as it is, with loom's text written beside it as `SKILL.md.new` or `loom.md.new`.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
from pathlib import Path

from loom import quiltfile, variants

#: The modes loom ships, in the order the person meets them.
NAMES = ("referee", "review", "simplify", "flow", "audit", "question", "quick", "draft", "formalize", "ingest", "tasks")
#: Where Claude Code reads a project's skills, quilt-relative.
SKILLS = Path(".claude") / "skills"
#: Where the modes' texts are shipped.
ASSETS = Path(__file__).parent / "assets" / "modes"
#: Where the orientation is placed, quilt-relative: a rule Claude Code reads in every session in the quilt.
ORIENTATION = Path(".claude") / "rules" / "loom.md"
#: Where it is placed instead, a skill, where an agent is to read it on request.
ON_REQUEST = SKILLS / "loom" / "SKILL.md"
#: What an agent starts with of it there: the skill's description, which says when to read the whole.
_DESCRIBED = 'What an agent working in this folder, a loom quilt, needs to know: loom\'s commands, where findings and proposed edits go, and what is the person\'s alone. Read it before working on the person\'s LaTeX documents or notes, their comments, their suggestions or their library, and when they ask about what they have open or say "this" or "here".'
#: What each mode opens with there.
_FIRST = "First read the skill `/loom`, what every agent in this quilt needs to know, unless you hold it already."
#: The line loom writes at the head of the orientation, the digest of the rest in its place.
_NOTE = "<!-- loom wrote this file ({}); once you edit it, loom leaves it as you left it -->"
_NOTED = re.compile(r"<!-- loom wrote this file \(([0-9a-f]{12})\);.*-->\n")
#: The line loom writes into a skill's front matter, the digest of everything else in the file in its place.
_MARK = "# loom wrote this skill ({}); once you edit it, loom leaves it as you left it"
_MARKED = re.compile(r"# loom wrote this skill \(([0-9a-f]{12})\);.*\n")
#: A block of the catalogue, `- [name] what it holds`.
_BLOCK = re.compile(r"^- \[([a-z-]+)\] ", re.M)
#: When Claude Code may start a mode, written into each skill's front matter, which Claude Code appends to its description in the listing it matches requests against.
_WHEN = "Start it only when the person names it, in their words or as /loom-{}; never because a request resembles what it does. A request that names no mode is done without one."


def skill(name: str, first: bool = False) -> str:
    """One mode as the skill loom places.

    Parameters
    ----------
    name : str
        One of `NAMES`.
    first : bool, default False
        Have the agent read the orientation first, as where it is read on request.

    Returns
    -------
    str
        The mode's text, what every mode shares and the blocks it names, its front matter carrying the digest of the rest and `when_to_use`, which starts it only when the person names it.

    Raises
    ------
    KeyError
        Where the mode's text names a block the catalogue lacks; its front matter and a bracketed name in code, `[ingest]`, name none.
    """
    mode = (ASSETS / f"{name}.md").read_text(encoding="utf-8")
    shared = (ASSETS / "shared.md").read_text(encoding="utf-8")
    catalogue = (ASSETS / "blocks.md").read_text(encoding="utf-8")
    blocks = {m[1]: catalogue[m.start() :].split("\n", 1)[0] for m in _BLOCK.finditer(catalogue)}
    body = mode.split("---\n", 2)[-1]  # the text after the front matter
    named = set(re.findall(r"\[([a-z-]+)\]", re.sub(r"`[^`\n]*`", "", body)))  # a bracketed name in code is no block
    listed = [blocks[b] for b in sorted(named, key=list(blocks).index)] if named <= set(blocks) else None
    if listed is None:
        raise KeyError(f"the {name} mode names blocks the catalogue lacks: {', '.join(sorted(named - set(blocks)))}")
    heading = "## Blocks\n\nWrite each block under a heading with its name in brackets, `## [name]`.\n\n"
    when = f"when_to_use: {json.dumps(_WHEN.format(name))}\n---\n"  # a JSON string is a YAML double-quoted one
    mode = mode.replace("\n---\n", "\n" + when + (f"\n{_FIRST}\n" if first else ""), 1)
    text = f"{mode.rstrip()}\n\n{shared.rstrip()}\n\n{heading}" + "\n".join(listed) + "\n"
    return _marked(text)


def orientation(quilt: Path | None = None) -> str:
    """The orientation as loom places it, a rule or, where `quilt` has it read on request, a skill, listing the variants of `quilt` (`variants.DEFAULTS` for None) with their lines, its first lines carrying the digest of the rest."""
    held = quiltfile.read(quilt).settings["variants"] if quilt is not None else variants.DEFAULTS
    kinds = {"comment": "comments", "suggestion": "suggestions"}
    listed = [f"  - {v['name']}, for {kinds[v['kind']]}{': ' + v['when'] if v['when'] else ''}" for v in held.values()]
    said = "- `--variant NAME`, optional on either, is one of this quilt's variants, which only tell marks apart:\n"
    text = (ASSETS.parent / "orientation.md").read_text(encoding="utf-8")
    text = text.replace("- {variants}\n", said + "\n".join(listed) + "\n" if listed else "")
    if quilt is not None and on_request(quilt):
        return _marked(f"---\nname: loom\ndescription: {json.dumps(_DESCRIBED)}\n---\n\n{text}")
    return _NOTE.format(_digest(text)) + "\n" + text


def on_request(quilt: Path) -> bool:
    """Whether the quilt's agents read the orientation on request."""
    return bool(quiltfile.read(quilt).settings["agents"]["orientation"] == "request")


def placed(quilt: Path) -> bool:
    """Whether the quilt holds the orientation, as a rule or a skill."""
    return (quilt / ORIENTATION).exists() or (quilt / ON_REQUEST).exists()


def orient(quilt: Path) -> str:
    """Bring the orientation placed in `quilt` up to date with its variants and with who gets it, the modes placed there with it, as `place` would; '' where loom has placed none there.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    str
        What `place` says it did with the orientation, or ''.
    """
    if not placed(quilt):
        return ""
    for name in NAMES:
        if (quilt / SKILLS / f"loom-{name}" / "SKILL.md").exists():
            _put(quilt / SKILLS / f"loom-{name}" / "SKILL.md", skill(name, on_request(quilt)), _MARKED)
    return _orient(quilt)


def unreached(quilt: Path) -> list[str]:
    """The files of loom's that who gets the orientation does not reach, the person having edited them, quilt-relative: the rule where it is read on request, the skill where it is not, and a mode that says otherwise than it should whether to read it first."""
    request = on_request(quilt)
    other = ORIENTATION if request else ON_REQUEST
    out = [other.as_posix()] if (quilt / other).exists() else []
    for path in (SKILLS / f"loom-{name}" / "SKILL.md" for name in NAMES):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if (_FIRST in (quilt / path).read_text(encoding="utf-8")) is not request:
                out.append(path.as_posix())
    return out


def place(quilt: Path) -> dict[str, str]:
    """Place loom's modes in the quilt as skills, and its orientation, bringing up to date each that nobody has edited; Claude Code's permission file is made to deny agents what `quilt.toml` does (`quiltfile.claude`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    dict of str to str
        For each mode, and for `orientation`, what was done: `placed` where there was no file, `updated` where loom's earlier text was there unedited, `unchanged` where this text was, and `kept` where the person had edited theirs, loom's then written beside it with `.new` added to its name.
    """
    first = on_request(quilt)
    done = {name: _put(quilt / SKILLS / f"loom-{name}" / "SKILL.md", skill(name, first), _MARKED) for name in NAMES}
    quiltfile.claude(quilt, create=True)
    return done | {"orientation": _orient(quilt)}


def _orient(quilt: Path) -> str:
    """Place the orientation where the quilt has it, a rule or a skill, and take the other out unless the person edited it; say what was done, as `place` does."""
    places = [(quilt / ORIENTATION, _NOTED), (quilt / ON_REQUEST, _MARKED)]
    (path, marked), (other, others) = reversed(places) if on_request(quilt) else places
    done = _put(path, orientation(quilt), marked)
    if other.exists() and _unedited(other.read_text(encoding="utf-8", errors="replace"), others):
        other.unlink()
        with contextlib.suppress(OSError):  # a folder holding something else stays
            other.parent.rmdir()
    return done


def _put(path: Path, text: str, marked: re.Pattern[str]) -> str:
    """Write loom's `text` at `path` unless the file there was edited since loom wrote it, its digest found by `marked`; say what was done, as `place` does."""
    try:
        there = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        there = None
    if there == text:
        return "unchanged"
    if there is not None and not _unedited(there, marked):
        path.with_name(path.name + ".new").write_text(text, encoding="utf-8")
        return "kept"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return "placed" if there is None else "updated"


def _unedited(text: str, marked: re.Pattern[str]) -> bool:
    """Whether a file is as loom wrote it, by the digest `marked` finds in it."""
    mark = marked.search(text)
    return mark is not None and mark[1] == _digest(marked.sub("", text, count=1))


def _marked(text: str) -> str:
    """A skill's text with the line that carries its digest at the head of its front matter."""
    return text.replace("---\n", "---\n" + _MARK.format(_digest(text)) + "\n", 1)


def _digest(text: str) -> str:
    """Twelve hex digits of the text's SHA-256."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]
