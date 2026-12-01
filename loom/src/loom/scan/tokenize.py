"""A restricted LaTeX tokenizer over comment-blanked text.

Yields commands, environment begin/end, groups, math delimiters, verbatim spans, and text runs with character offsets. It is not a TeX interpreter: it recognises surface forms and leaves the rest as text. Brace matching crosses newlines, so a citation or package list split over lines is one group.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field

from loom.scan.memo import Memo

VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "comment", "filecontents", "filecontents*"}
MATH_SINGLE = {"(": "\\(", ")": "\\)", "[": "\\[", "]": "\\]"}

_SPECIAL = re.compile(
    r"\\begin\s*\{([^}]*)\}"  # 1 begin
    r"|\\end\s*\{([^}]*)\}"  # 2 end
    r"|\\verb\*?(\S)"  # 3 verb
    r"|\\([A-Za-z@]+\*?)"  # 4 command
    r"|\\(.)"  # 5 escaped char
    r"|(\$\$|\$)"  # 6 dollars
    r"|([{}\[\]])",  # 7 group delimiters
    re.S,
)


@dataclass(frozen=True, slots=True)
class Tok:
    kind: str  # cmd begin end verb verbatim math open close bopen bclose text
    start: int
    end: int
    value: str


#: The commands an outline keeps: those naming a file the text reads, which with the environment boundaries is all anything reads of a whole file's tokens.
OUTLINE_CMDS = frozenset(
    {
        "input",
        "include",
        "nest",
        "usepackage",
        "RequirePackage",
        "documentclass",
        "LoadClass",
        "bibliography",
        "addbibresource",
        "bibliographystyle",
        "includegraphics",
    }
)

#: Below this length an outline is made again rather than looked up: a cache of every paragraph's would churn.
CACHED_FROM = 4096


def tokenize(text: str) -> list[Tok]:
    """Every token of the text, in order, made afresh; `outline` is the part of a whole file's that is read."""
    return _tokenize(text)


def outline(text: str) -> tuple[Tok, ...]:
    """The text's `begin` and `end` tokens and its commands among `OUTLINE_CMDS`, in order, as `tokenize` finds them: about one token in a hundred of a mathematical text.

    A long text's is remembered while it is in use (`memo.Memo`), since a served quilt scans every file again on every change and most files have not changed.
    """
    return _outline(text) if len(text) < CACHED_FROM else _outlines(text)


def commands(text: str, names: Collection[str]) -> Iterator[Tok]:
    """The text's `cmd` tokens naming one of `names`, in order; each name must be one of `OUTLINE_CMDS`."""
    unkept = set(names) - OUTLINE_CMDS
    if unkept:
        raise ValueError(f"an outline keeps no {', '.join(sorted(unkept))}")
    return (t for t in outline(text) if t.kind == "cmd" and t.value in names)


def _tokenize(text: str) -> list[Tok]:
    toks: list[Tok] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = _SPECIAL.search(text, pos)
        if m is None:
            toks.append(Tok("text", pos, n, text[pos:n]))
            break
        if m.start() > pos:
            toks.append(Tok("text", pos, m.start(), text[pos : m.start()]))
        if m.group(1) is not None:
            env = m.group(1).strip()
            toks.append(Tok("begin", m.start(), m.end(), env))
            pos = m.end()
            if env in VERBATIM_ENVS:
                close = re.compile(r"\\end\s*\{" + re.escape(env) + r"\}")
                cm = close.search(text, pos)
                stop = cm.start() if cm else n
                toks.append(Tok("verbatim", pos, stop, text[pos:stop]))
                if cm:
                    toks.append(Tok("end", cm.start(), cm.end(), env))
                    pos = cm.end()
                else:
                    pos = n
            continue
        if m.group(2) is not None:
            toks.append(Tok("end", m.start(), m.end(), m.group(2).strip()))
        elif m.group(3) is not None:
            delim = m.group(3)
            stop = text.find(delim, m.end())
            stop = n if stop < 0 else stop + 1
            toks.append(Tok("verb", m.start(), stop, text[m.end() : stop - 1]))
            pos = stop
            continue
        elif m.group(4) is not None:
            toks.append(Tok("cmd", m.start(), m.end(), m.group(4)))
        elif m.group(5) is not None:
            ch = m.group(5)
            if ch in MATH_SINGLE:
                toks.append(Tok("math", m.start(), m.end(), MATH_SINGLE[ch]))
            else:
                toks.append(Tok("cmd", m.start(), m.end(), ch))
        elif m.group(6) is not None:
            toks.append(Tok("math", m.start(), m.end(), m.group(6)))
        else:
            ch = m.group(7)
            kind = {"{": "open", "}": "close", "[": "bopen", "]": "bclose"}[ch]
            toks.append(Tok(kind, m.start(), m.end(), ch))
        pos = m.end()
    return toks


#: What an outline stops at: `_SPECIAL`'s begin, end and `\verb`, a kept command whole, and an escaped backslash, which is all of the rest that moves where `_tokenize` reads the next token from.
_OUTLINE = re.compile(
    r"\\begin\s*\{([^}]*)\}"  # 1 begin
    r"|\\end\s*\{([^}]*)\}"  # 2 end
    r"|\\verb\*?(\S)"  # 3 verb
    r"|\\(" + "|".join(sorted(OUTLINE_CMDS, key=len, reverse=True)) + r")(?![A-Za-z@*])"  # 4 a kept command
    r"|\\\\",  # an escaped backslash
    re.S,
)


def _outline(text: str) -> tuple[Tok, ...]:
    """`_tokenize`'s begin, end and kept command tokens, found without making the others: a mathematical text's commands, groups and dollars are most of its tokens."""
    toks: list[Tok] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = _OUTLINE.search(text, pos)
        if m is None:
            break
        pos = m.end()
        if m.group(1) is not None:
            env = m.group(1).strip()
            toks.append(Tok("begin", m.start(), m.end(), env))
            if env in VERBATIM_ENVS:
                cm = re.compile(r"\\end\s*\{" + re.escape(env) + r"\}").search(text, pos)
                if cm is None:
                    break
                toks.append(Tok("end", cm.start(), cm.end(), env))
                pos = cm.end()
        elif m.group(2) is not None:
            toks.append(Tok("end", m.start(), m.end(), m.group(2).strip()))
        elif m.group(3) is not None:
            stop = text.find(m.group(3), m.end())
            pos = n if stop < 0 else stop + 1
        elif m.group(4) is not None:
            toks.append(Tok("cmd", m.start(), m.end(), m.group(4)))
    return tuple(toks)


_outlines: Memo[str, tuple[Tok, ...]] = Memo(_outline)


def match_group(text: str, pos: int, open_ch: str = "{", close_ch: str = "}") -> int:
    """Given text[pos] == open_ch, return the offset just past the matching close_ch; escaped delimiters and inner braces are honoured. Returns -1 if unbalanced."""
    if pos >= len(text) or text[pos] != open_ch:
        return -1
    depth = 0
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{" and open_ch != "{":
            j = match_group(text, i, "{", "}")
            i = j if j > 0 else i + 1
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def skip_space(text: str, pos: int, allow_newline: bool = True) -> int:
    n = len(text)
    while pos < n and text[pos] in " \t\n":
        if text[pos] == "\n" and not allow_newline:
            break
        pos += 1
    return pos


def read_optional(text: str, pos: int) -> tuple[str | None, int, int, int]:
    """Read an optional [..] argument at pos (after whitespace without a blank line). Returns (content, content_start, content_end, next_pos)."""
    p = skip_space(text, pos)
    if text[pos:p].count("\n") > 1:
        return None, pos, pos, pos
    if p < len(text) and text[p] == "[":
        q = match_group(text, p, "[", "]")
        if q > 0:
            return text[p + 1 : q - 1], p + 1, q - 1, q
    return None, pos, pos, pos


def read_mandatory(text: str, pos: int) -> tuple[str | None, int, int, int]:
    """Read a mandatory {..} argument at pos (after whitespace). Returns (content, content_start, content_end, next_pos); a single token without braces counts too."""
    p = skip_space(text, pos)
    if p < len(text) and text[p] == "{":
        q = match_group(text, p, "{", "}")
        if q > 0:
            return text[p + 1 : q - 1], p + 1, q - 1, q
        return None, pos, pos, pos
    if p < len(text) and text[p] == "\\":
        m = re.match(r"\\[A-Za-z@]+\*?|\\.", text[p:])
        if m:
            return m.group(0), p, p + len(m.group(0)), p + len(m.group(0))
    if p < len(text) and not text[p].isspace():
        return text[p], p, p + 1, p + 1
    return None, pos, pos, pos


def read_args(text: str, pos: int, spec: str) -> tuple[list[str | None], list[tuple[int, int]], int]:
    """Read arguments after a command per spec: 'o' optional, 'm' mandatory. Returns values, (start,end) spans, next position."""
    values: list[str | None] = []
    spans: list[tuple[int, int]] = []
    for kind in spec:
        if kind == "o":
            v, s, e, pos = read_optional(text, pos)
        else:
            v, s, e, pos = read_mandatory(text, pos)
        values.append(v)
        spans.append((s, e))
    return values, spans, pos


def env_tree(text: str, start: int = 0) -> tuple[list[EnvNode], list[tuple[str, int, str]]]:
    """Nest every environment in the text from `start` on, offsets in the whole text. Returns top-level environments and a list of problems (kind, offset, env).

    `start` reads a document's body from the outline of its whole text, which is remembered once (`outline`), not from a copy of the body remembered beside it.
    """
    roots: list[EnvNode] = []
    stack: list[EnvNode] = []
    problems: list[tuple[str, int, str]] = []
    for t in outline(text):
        if t.start < start:
            continue
        if t.kind == "begin":
            optarg, s, e, body = read_optional(text, t.end)
            node = EnvNode(t.value, t.start, -1, body, -1, optarg, (s, e) if optarg is not None else None)
            if stack:
                stack[-1].children.append(node)
                node.parent = stack[-1]
            else:
                roots.append(node)
            stack.append(node)
        elif t.kind == "end":
            if stack and stack[-1].name == t.value:
                node = stack.pop()
                node.body_end = t.start
                node.end = t.end
            else:
                idx = next((i for i in range(len(stack) - 1, -1, -1) if stack[i].name == t.value), None)
                if idx is None:
                    problems.append(("end-without-begin", t.start, t.value))
                else:
                    for orphan in stack[idx + 1 :]:
                        problems.append(("unclosed", orphan.start, orphan.name))
                        orphan.body_end = t.start
                        orphan.end = t.start
                    node = stack[idx]
                    del stack[idx:]
                    node.body_end = t.start
                    node.end = t.end
    for orphan in stack:
        problems.append(("unclosed", orphan.start, orphan.name))
        orphan.body_end = len(text)
        orphan.end = len(text)
    return roots, problems


@dataclass
class EnvNode:
    name: str
    start: int
    end: int
    body_start: int
    body_end: int
    optarg: str | None
    optarg_span: tuple[int, int] | None
    children: list[EnvNode] = field(default_factory=list)
    parent: EnvNode | None = None

    def walk(self) -> Iterator[EnvNode]:
        yield self
        for c in self.children:
            yield from c.walk()
