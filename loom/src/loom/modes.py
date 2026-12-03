"""Loom's modes, shipped with it and placed in a quilt, on the person's word, as skills Claude Code reads: `.claude/skills/loom-NAME/SKILL.md`.

A skill is its mode's text (`assets/modes/NAME.md`, its front matter naming and describing it), then what every mode shares (`assets/modes/shared.md`), then the definitions of the report's blocks it names, from one catalogue (`assets/modes/blocks.md`). Its front matter carries a digest of what loom wrote, so placing the modes again brings up to date only a skill nobody has edited since; an edited one is the person's, kept as it is, with loom's text written beside it as `SKILL.md.new`.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

#: The modes loom ships, in the order the person meets them.
NAMES = ("referee", "review", "simplify", "flow", "audit", "question", "quick", "draft", "ingest", "tasks")
#: Where Claude Code reads a project's skills, quilt-relative.
SKILLS = Path(".claude") / "skills"
#: Where the modes' texts are shipped.
ASSETS = Path(__file__).parent / "assets" / "modes"
#: The line loom writes into a skill's front matter, the digest of everything else in the file in its place.
_MARK = "# loom wrote this skill ({}); once you edit it, loom leaves it as you left it"
_MARKED = re.compile(r"# loom wrote this skill \(([0-9a-f]{12})\);.*\n")
#: A block of the catalogue, `- [name] what it holds`.
_BLOCK = re.compile(r"^- \[([a-z-]+)\] ", re.M)


def skill(name: str) -> str:
    """One mode as the skill loom places.

    Parameters
    ----------
    name : str
        One of `NAMES`.

    Returns
    -------
    str
        The mode's text, what every mode shares and the blocks it names, its front matter carrying the digest of the rest.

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
    text = f"{mode.rstrip()}\n\n{shared.rstrip()}\n\n{heading}" + "\n".join(listed) + "\n"
    return text.replace("---\n", "---\n" + _MARK.format(_digest(text)) + "\n", 1)


def place(quilt: Path) -> dict[str, str]:
    """Place loom's modes in the quilt as skills, bringing up to date each that nobody has edited.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    dict of str to str
        For each mode, what was done: `placed` where it had no skill, `updated` where loom's earlier text was there unedited, `unchanged` where this text was, and `kept` where the person had edited theirs, loom's then written beside it as `SKILL.md.new`.
    """
    done = {}
    for name in NAMES:
        path, text = quilt / SKILLS / f"loom-{name}" / "SKILL.md", skill(name)
        try:
            there = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            there = None
        if there == text:
            done[name] = "unchanged"
            continue
        mark = _MARKED.search(there or "")
        if there is not None and (mark is None or mark[1] != _digest(_MARKED.sub("", there, count=1))):
            path.with_name("SKILL.md.new").write_text(text, encoding="utf-8")
            done[name] = "kept"
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        done[name] = "placed" if there is None else "updated"
    return done


def _digest(text: str) -> str:
    """Twelve hex digits of the text's SHA-256."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]
