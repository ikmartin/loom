"""Loom's modes and its orientation, shipped with it and placed in a quilt, on the person's word, as files each client ticked in `[agents] clients` reads. For Claude Code: each mode a skill, `.claude/skills/loom-NAME/SKILL.md`, and the orientation a rule every agent starts with, `.claude/rules/loom.md`, or, where the quilt's `[agents] orientation` is `request`, a skill an agent reads when it needs to, `.claude/skills/loom/SKILL.md`, which each mode then has it read first; never both as loom wrote them. For Codex, which has no rules: the modes as skills in `.agents/skills/`, the orientation a skill there too, and, unless it is read on request, a block between loom's marks in `AGENTS.md`, which every Codex session starts with, saying that loom's rules bind and where to read them; that block is the one line of loom's in a file of the person's, written through the door (`loom.door`), every other byte kept.

A skill is its mode's text (`assets/modes/NAME.md`, its front matter naming and describing it, and a `when_to_use` added here, which starts it only when the person names it), then what every mode shares (`assets/modes/shared.md`), then the definitions of the report's blocks it names, from one catalogue (`assets/modes/blocks.md`); the orientation is `assets/orientation.md`, the size of a CLAUDE.md file. Each carries a digest of what loom wrote, so placing them again, as `loom add-modes` and each start of the server do, brings up to date only a file nobody has edited since; an edited one is the person's, kept as it is, with loom's text written beside it as `SKILL.md.new` or `loom.md.new`.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
from pathlib import Path

from loom import door, quiltfile, variants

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
#: Where Codex reads a project's skills, quilt-relative, and its orientation there, always a skill.
CODEX_SKILLS = Path(".agents") / "skills"
CODEX_ORIENTATION = CODEX_SKILLS / "loom" / "SKILL.md"
#: The file every Codex session in the quilt starts with, and the marks around loom's block in it, the first carrying the block's digest.
AGENTS = "AGENTS.md"
_BEGIN = "<!-- loom wrote the lines up to its end mark ({}); it rewrites them as quilt.toml changes, and leaves them once you edit them -->"
_BEGUN = re.compile(
    r"<!-- loom wrote the lines up to its end mark \(([0-9a-f]{12})\);[^\n]*-->\n(.*?)<!-- loom's lines end -->\n?",
    re.S,
)
_END = "<!-- loom's lines end -->"
#: What each client calls a skill by, and the variable by which loom knows its shells (`cli.AGENT_MARKERS`).
_CALLED = {"claude": "/", "codex": "$"}
_MARKER = {"claude": "CLAUDECODE", "codex": "CODEX_THREAD_ID"}
#: What enforces the deny in each client, said in the orientation's rules.
_HELD = {
    "claude": "Claude Code refuses those writes by loom's rules in `.claude/settings.json`, a script only with its sandbox on.",
    "codex": "Codex refuses those writes by loom's profile in `.codex/config.toml` once the person trusts this project; started with `--sandbox` or in full access, nothing does, and the rule rests on you.",
}
#: What the orientation, and Codex's block in `AGENTS.md`, say of `[agents] scope` where it names files (`quiltfile.scope`), the patterns in its place.
_SCOPED = "Loom's rules bind work on the files under {} (patterns as in `.gitignore`), which are the person's text. Elsewhere this folder is a plain repository, where of these rules only the places no agent writes, below, still hold.\n\n"
_SCOPED_BLOCK = "- Loom's rules bind work on the files under {} (patterns as in `.gitignore`), the person's text; elsewhere this folder is a plain repository, where only the places above that no agent writes still hold.\n"
#: What each mode opens with there; `_READ` is how loom finds it in a mode.
_READ = "what every agent in this quilt needs to know, unless you hold it already."
_FIRST = "First read the skill `{}loom`, " + _READ
#: The line loom writes at the head of the orientation, the digest of the rest in its place.
_NOTE = "<!-- loom wrote this file ({}); once you edit it, loom leaves it as you left it -->"
_NOTED = re.compile(r"<!-- loom wrote this file \(([0-9a-f]{12})\);.*-->\n")
#: The line loom writes into a skill's front matter, the digest of everything else in the file in its place.
_MARK = "# loom wrote this skill ({}); once you edit it, loom leaves it as you left it"
_MARKED = re.compile(r"# loom wrote this skill \(([0-9a-f]{12})\);.*\n")
#: A block of the catalogue, `- [name] what it holds`.
_BLOCK = re.compile(r"^- \[([a-z-]+)\] ", re.M)
#: When Claude Code may start a mode, written into each skill's front matter, which Claude Code appends to its description in the listing it matches requests against.
_WHEN = "Start it only when the person names it, in their words or as {}; never because a request resembles what it does. A request that names no mode is done without one."


def skill(name: str, first: bool = False, client: str = "claude") -> str:
    """One mode as the skill loom places.

    Parameters
    ----------
    name : str
        One of `NAMES`.
    first : bool, default False
        Have the agent read the orientation first, as where it is read on request.
    client : str, default 'claude'
        One of `quiltfile.CLIENTS`. Codex reads no `when_to_use`, so for it that line ends the description.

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
    said = _WHEN.format(f"{_CALLED[client]}loom-{name}")
    when = f"when_to_use: {json.dumps(said)}\n---\n"  # a JSON string is a YAML double-quoted one
    if client == "codex":
        mode = re.sub(r"^description: (.*)$", lambda m: f"description: {json.dumps(json.loads(m[1]) + ' ' + said)}", mode, count=1, flags=re.M)  # fmt: skip
        when = "---\n"
    mode = mode.replace("\n---\n", "\n" + when + (f"\n{_FIRST.format(_CALLED[client])}\n" if first else ""), 1)
    text = f"{mode.rstrip()}\n\n{shared.rstrip()}\n\n{heading}" + "\n".join(listed) + "\n"
    return _marked(text)


def orientation(quilt: Path | None = None, client: str = "claude") -> str:
    """The orientation as loom places it for `client`, a rule or, where `quilt` has it read on request or for Codex, a skill, listing the variants of `quilt` (`variants.DEFAULTS` for None) with their lines and saying what enforces its rules in that client, its first lines carrying the digest of the rest.

    Where `[agents] scope` names files, the text says its rules bind there alone, and the rule's front matter scopes it to them (`paths:`, `quiltfile.globs`), the digest's line after it; with none, the rule has no front matter.
    """
    read = quiltfile.read(quilt) if quilt is not None else None
    held = read.settings["variants"] if read is not None else variants.DEFAULTS
    scoped = quiltfile.scope(read) if read is not None else []
    kinds = {"comment": "comments", "suggestion": "suggestions"}
    listed = [f"  - {v['name']}, for {kinds[v['kind']]}{': ' + v['when'] if v['when'] else ''}" for v in held.values()]
    said = "- `--variant NAME`, optional on either, is one of this quilt's variants, which only tell marks apart:\n"
    text = (ASSETS.parent / "orientation.md").read_text(encoding="utf-8")
    text = text.replace("{scope}", _SCOPED.format(_named(scoped)) if scoped else "")
    text = text.replace("- {variants}\n", said + "\n".join(listed) + "\n" if listed else "")
    text = (
        text.replace("{held}", _HELD[client]).replace("{marker}", _MARKER[client]).replace("{called}", _CALLED[client])
    )
    if client == "codex" or quilt is not None and on_request(quilt):
        return _marked(f"---\nname: loom\ndescription: {json.dumps(_DESCRIBED)}\n---\n\n{text}")
    paths = "".join(f"  - {json.dumps(g)}\n" for p in scoped for g in quiltfile.globs(p))
    front = f"---\npaths:\n{paths}---\n" if scoped else ""  # a JSON string is a YAML double-quoted one
    return front + _NOTE.format(_digest(front + text)) + "\n" + text


def _named(scoped: list[quiltfile.Pattern]) -> str:
    """The patterns of `[agents] scope` as the orientation names them, each as code."""
    return ", ".join(f"`{p.text}`" for p in scoped)


def on_request(quilt: Path) -> bool:
    """Whether the quilt's agents read the orientation on request."""
    return bool(quiltfile.read(quilt).settings["agents"]["orientation"] == "request")


def placed(quilt: Path, client: str | None = None) -> bool:
    """Whether the quilt holds the orientation for `client`, as a rule or a skill; for any client where None."""
    held = {"claude": (ORIENTATION, ON_REQUEST), "codex": (CODEX_ORIENTATION,)}
    return any((quilt / p).exists() for c, paths in held.items() if client in (None, c) for p in paths)


def orient(quilt: Path) -> dict[str, str]:
    """Follow this loom and `quilt.toml` where loom has placed the orientation for some client: for each client ticked, bring the orientation and the modes placed with it up to date with loom's templates, the variants, the deny and who gets it, placing every file a client just ticked lacks; for each not ticked, take back what loom wrote for it and nobody edited.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    dict of str to str
        By client, what `place` says it did with the orientation, or `taken back`; empty where loom has placed it for none.
    """
    if not placed(quilt):
        return {}
    ticked, out = quiltfile.clients(quilt), {}
    for client in quiltfile.CLIENTS:
        if client not in ticked:
            if _take_back(quilt, client):
                out[client] = "taken back"
            continue
        new = not placed(quilt, client)
        for name in NAMES:
            at = quilt / _skills(client) / f"loom-{name}" / "SKILL.md"
            if new or at.exists():
                _put(at, skill(name, on_request(quilt), client), _MARKED)
        out[client] = _orient(quilt) if client == "claude" else _orient_codex(quilt)
    return out


def unreached(quilt: Path) -> list[str]:
    """The files of loom's that who gets the orientation does not reach, the person having edited them, quilt-relative: the rule where it is read on request, the skill where it is not, and a mode that says otherwise than it should whether to read it first."""
    request = on_request(quilt)
    other = ORIENTATION if request else ON_REQUEST
    out = [other.as_posix()] if (quilt / other).exists() else []
    for path in (SKILLS / f"loom-{name}" / "SKILL.md" for name in NAMES):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if (_READ in (quilt / path).read_text(encoding="utf-8")) is not request:
                out.append(path.as_posix())
    return out


def place(quilt: Path) -> dict[str, dict[str, str]]:
    """Place loom's modes in the quilt as skills, and its orientation, for each client ticked, bringing up to date each that nobody has edited, and take back what loom wrote for a client not ticked; each client's permission file is made to deny agents what `quilt.toml` does (`quiltfile.held`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    dict of str to dict of str to str
        By client ticked, for each mode, and for `orientation`, what was done: `placed` where there was no file, `updated` where loom's earlier text was there unedited, `unchanged` where this text was, and `kept` where the person had edited theirs, loom's then written beside it with `.new` added to its name (for Codex's block in `AGENTS.md`, left as it is).
    """
    first, out = on_request(quilt), {}
    for client in quiltfile.CLIENTS:
        if client not in quiltfile.clients(quilt):
            _take_back(quilt, client)
            continue
        done = {n: _put(quilt / _skills(client) / f"loom-{n}" / "SKILL.md", skill(n, first, client), _MARKED) for n in NAMES}  # fmt: skip
        out[client] = done | {"orientation": _orient(quilt) if client == "claude" else _orient_codex(quilt)}
    quiltfile.held(quilt, create=True)
    return out


def _skills(client: str) -> Path:
    """Where `client` reads a project's skills, quilt-relative."""
    return SKILLS if client == "claude" else CODEX_SKILLS


def _orient_codex(quilt: Path) -> str:
    """Place Codex's orientation, a skill, and loom's block in `AGENTS.md` unless it is read on request; say what was done with the skill, or `kept` where the block was edited, as `place` does."""
    done = _put(quilt / CODEX_ORIENTATION, orientation(quilt, "codex"), _MARKED)
    return "kept" if _agents(quilt, None if on_request(quilt) else block(quilt)) == "kept" else done


def block(quilt: Path) -> str:
    """Loom's block in `AGENTS.md`: what loom is, that its rules bind, where to read them, and the places no agent writes, as `quilt.toml` has them now, between loom's marks."""
    read = quiltfile.read(quilt)
    deny, scoped = read.settings["agents"]["deny"], quiltfile.scope(read)
    named = f", nor {', '.join(f'`{d}`' for d in deny)} (patterns as in `.gitignore`)" if deny else ""
    inner = (
        "## This folder is a loom quilt\n\n"
        "The person reads its documents in loom's viewer, each `.tex` document as its PDF with comments and suggestions on its words, and works with agents through loom's commands. "
        f"Loom's rules bind every agent here: they are rules, not advice. Before you work on the person's documents, notes, comments, suggestions or library, read the skill `loom` (`{CODEX_ORIENTATION.as_posix()}`).\n\n"
        f"- Never write `quilt.toml`, nor under `.loom/` outside your own folder in `.loom/agents/`{named}. Those are the person's alone; propose a change with `loom suggest`. {_HELD['codex']}\n"
        + (_SCOPED_BLOCK.format(_named(scoped)) if scoped else "")
        + f"- Keeping or discarding a suggestion, resolving the person's comments and confirming a result's Lean are the person's, in loom's viewer; loom refuses an agent every command but its own, knowing Codex by `{_MARKER['codex']}`.\n"
        "- Loom's modes are skills, `$loom-referee` and the rest, started only when the person names one.\n"
    )
    return _BEGIN.format(_digest(inner)) + "\n" + inner + _END + "\n"


def _agents(quilt: Path, text: str | None) -> str:
    """Write loom's block `text` in `AGENTS.md`, or take it back where None, through the door, every other byte as it was; a file loom made that holds only its block goes with it. Say what was done, as `place` does, or `kept` where the block was edited."""
    try:
        return _agents_in(quilt, text)
    except (
        door.Refused,
        UnicodeDecodeError,
        OSError,
    ):  # a file loom cannot read or write as text is the person's to mend
        return "kept"


def _agents_in(quilt: Path, text: str | None) -> str:
    """`_agents`, a file loom cannot read or write raising."""
    path = quilt / AGENTS
    there = path.read_bytes().decode("utf-8") if path.is_file() else None  # as the door reads it, line endings and all
    found = _BEGUN.search(there) if there is not None else None
    if found and found[1] != _digest(found[2]):
        return "kept"
    if there is None:
        if text:
            path.write_text(text, encoding="utf-8")
        return "placed" if text else "unchanged"
    if found and found[0] == text:
        return "unchanged"
    if found is None and not text:
        return "unchanged"
    if found and not text and there.strip() == found[0].strip():
        path.unlink()
        return "updated"
    start, stop = (found.start(), found.end()) if found else (len(there), len(there))
    if found and not text and there[:start].endswith("\n\n"):
        start -= 1  # the blank line loom put before its block
    new = text or ""
    if not found and there:
        new = ("\n" if there.endswith("\n") else "\n\n") + new
    door.change(quilt, AGENTS, door.digest(there.encode("utf-8")), start, stop, new, "agents")
    return "updated" if found else "placed"


def _take_back(quilt: Path, client: str) -> bool:
    """Take back what loom wrote for `client` and nobody edited since: its modes, its orientation and, for Codex, the block in `AGENTS.md`; whether anything went."""
    paths = [(_skills(client) / f"loom-{n}" / "SKILL.md", _MARKED) for n in NAMES]
    paths += [(ORIENTATION, _NOTED), (ON_REQUEST, _MARKED)] if client == "claude" else [(CODEX_ORIENTATION, _MARKED)]
    gone = False
    for rel, marked in paths:
        path = quilt / rel
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if _unedited(path.read_text(encoding="utf-8"), marked):
                path.unlink()
                gone = True
                for folder in path.relative_to(quilt).parents[
                    :-1
                ]:  # up to the client's own folder; one holding something else stays
                    with contextlib.suppress(OSError):
                        (quilt / folder).rmdir()
    if client == "codex":
        gone = _agents(quilt, None) == "updated" or gone
    return gone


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
