"""Label insertion for `loom id` and `loom import`: a `\\label{<prefix>-<local>}` on every theorem-like environment and sectioning command that has no id, allocated in document order."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from loom.scan.labels import base36_decode, base36_encode
from loom.scan.scan import ScanResult
from loom.scan.tokenize import read_args

SECTION_LEVELS = {
    "part": -1,
    "chapter": 0,
    "section": 1,
    "subsection": 2,
    "subsubsection": 3,
    "paragraph": 4,
    "subparagraph": 5,
}


@dataclass(frozen=True)
class Insertion:
    file: str
    offset: int
    text: str
    key: str
    line: int


def plan_insertions(
    result: ScanResult, files: list[str], prefix: str, first_local: str, sections: bool = True, all_levels: bool = False
) -> list[Insertion]:
    """Insertions for `files` in order, allocating ids from `first_local` upward."""
    asm = result.assembly
    counter = base36_decode(first_local)
    out: list[Insertion] = []
    max_level = 5 if all_levels else 3
    for file in files:
        src = result.files[file]
        candidates: list[tuple[int, str, str]] = []  # (offset, key, kind)
        fe = asm.envs.get(file)
        if fe:
            for env in fe.theorem_envs:
                key = asm.key_of_env(file, env)
                node = asm.nodes.get(key or "")
                # a definition demoted because another file defines its id too (`conflict_of`) has an id, and gains no second one
                if node is None or node.id or node.conflict_of:
                    continue
                candidates.append((env.body_start, node.key, "env"))
        if sections:
            for node in asm.nodes.values():
                if node.kind != "section" or node.file != file or node.id or node.conflict_of or node.level is None:
                    continue
                m = re.match(
                    r"\\(part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\*?\s*",
                    src.clean[node.start :],
                )
                if not m or SECTION_LEVELS[m.group(1)] > max_level:
                    continue
                _, _, after = read_args(src.clean, node.start + m.end(), "om")
                # directly after the heading's arguments, ahead of any existing label, so the id is the first label
                candidates.append((after, node.key, "section"))
        for offset, key, _kind in sorted(candidates):
            from loom.section_drafts import metadata

            new_id = f"{prefix}-{base36_encode(counter)}" + metadata(result, file).get("suffix", "")
            counter += 1
            out.append(Insertion(file, offset, f"\\label{{{new_id}}}", key, src.line_of(offset)))
    return out


def apply_insertions(text: str, insertions: list[Insertion]) -> str:
    out = text
    for ins in sorted(insertions, key=lambda i: i.offset, reverse=True):
        out = out[: ins.offset] + ins.text + out[ins.offset :]
    return out


def unified_diff(before: str, after: str, path: str) -> str:
    """One file's change as every patch loom prints writes it: `--- a/PATH` and `+++ b/PATH`, which `git apply` and `patch -p1` take as they are."""
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}"
        )
    )


#: A hunk's head as difflib writes it, the first line of each side's range in groups 1 and 2.
_HUNK = re.compile(r"^@@ -(\d+)((?:,\d+)? \+)(\d+)((?:,\d+)? @@)")


def stretch_diff(before: str, after: str, path: str, context: int = 3) -> str:
    """`unified_diff` for a change to one stretch of a long file, a suggested edit's: the matcher is given only the lines between those both texts share at either end, and `context` lines either side.

    A whole file of ten thousand lines took the matcher 20 ms, which a build paid once for every suggestion waiting on it.
    """
    a, b = before.splitlines(keepends=True), after.splitlines(keepends=True)
    n = min(len(a), len(b))
    lo = 0
    while lo < n and a[lo] == b[lo]:
        lo += 1
    hi = 0
    while hi < n - lo and a[len(a) - 1 - hi] == b[len(b) - 1 - hi]:
        hi += 1
    start = max(0, lo - context)
    a_end, b_end = min(len(a), len(a) - hi + context), min(len(b), len(b) - hi + context)
    lines = difflib.unified_diff(a[start:a_end], b[start:b_end], fromfile=f"a/{path}", tofile=f"b/{path}", n=context)
    shift = lambda m: f"@@ -{int(m[1]) + start}{m[2]}{int(m[3]) + start}{m[4]}"  # noqa: E731
    return "".join(_HUNK.sub(shift, line) if line.startswith("@@") else line for line in lines)
