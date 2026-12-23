"""Remove Loom's annotations from one LaTeX source, preserving ordinary LaTeX and literal examples."""

from __future__ import annotations

import re

from loom import markup

_TOKEN = re.compile(r"\\[A-Za-z@]+|\\.|%[^\r\n]*", re.S)
_DIRECTIVE = re.compile(r"%\s*!LOOM\b")
_END_BLOCK = re.compile(r"^[ \t]*%[ \t]*!LOOM end loom-macros[^\r\n]*(?:\r?\n|$)", re.M)
_LITERAL = {
    "verbatim",
    "verbatim*",
    "Verbatim",
    "Verbatim*",
    "lstlisting",
    "minted",
    "comment",
    "filecontents",
    "filecontents*",
}
_ARGUMENTS = {"uses", "lean", "incomplete"}
_MACROS = _ARGUMENTS | {"leanok", "nest"}
_GONE = "\x00"


def strip(text: str) -> str:
    r"""Take Loom's marks out of a single LaTeX source.

    Parameters
    ----------
    text : str
        The source, with any local definitions of Loom's macros.

    Returns
    -------
    str
        Source without `% !LOOM` directives, Loom's macro block, the `loom` package, or uses and definitions of `\uses`, `\lean`, `\leanok` and the legacy `\incomplete`. Labels, references, ordinary comments and literal examples stay as written. File inclusions are left as written; legacy `\nest` refuses because removing it would lose its included text or change its headings.

    Raises
    ------
    ValueError
        A Loom argument or macro block is unclosed, or a legacy `\nest` needs expansion.
    """
    clean, edits = _mask(text)
    definitions = {d.start: d for d in markup.defined(clean)}
    at = 0
    while m := _TOKEN.search(clean, at):
        at = m.end()
        name = m[0][1:]
        if d := definitions.get(m.start()):
            if d.name in _MACROS:
                edits.append((d.start, d.end, _GONE))
                at = d.end
            else:
                at = d.named  # a definition's target is not a use of a macro
            continue
        if name in {"usepackage", "RequirePackage"}:
            start = _space(clean, at)
            if start < len(clean) and clean[start] == "[":
                option = clean.find("]", start + 1)
                if option < 0:
                    continue
                start = _space(clean, option + 1)
            end = markup._group(clean, start)
            if end < 0:
                continue
            names = [n.strip() for n in clean[start + 1 : end - 1].split(",")]
            if "loom" in names:
                rest = [n for n in names if n != "loom"]
                edits.append((start + 1, end - 1, ",".join(rest)) if rest else (m.start(), end, _GONE))
            at = end
        elif name in _ARGUMENTS or name == "nest":
            start = _space(clean, at)
            end = markup._group(clean, start)
            if end < 0:
                raise ValueError(f"line {_line(text, m.start())}: \\{name} needs a closed brace argument")
            if name == "nest":
                raise ValueError(f"line {_line(text, m.start())}: expand legacy \\nest inclusions before delooming")
            edits.append((m.start(), end, _GONE))
            at = end
        elif name == "leanok":
            edits.append((m.start(), at, _GONE))
    parts: list[str] = []
    at = 0
    for a, b, replacement in sorted(edits, key=lambda edit: (edit[0], -edit[1])):
        if a < at:  # a directive inside a removed argument or definition is already gone
            continue
        parts.extend((text[at:a], replacement))
        at = b
    parts.append(text[at:])
    text = "".join(parts)
    text = re.sub(r"(\\[A-Za-z@]+)\x00+([A-Za-z@])", r"\1{}\2", text)
    return "".join(
        line.replace(_GONE, "")
        for line in text.splitlines(keepends=True)
        if not (_GONE in line and not line.replace(_GONE, "").strip())
    )


def _mask(text: str) -> tuple[str, list[tuple[int, int, str]]]:
    """Blank comments and literal regions at the same offsets, collecting removals of Loom directives."""
    parts: list[str] = []
    edits: list[tuple[int, int, str]] = []
    at = copied = 0
    while m := _TOKEN.search(text, at):
        start, end = m.span()
        if m[0].startswith("%"):
            if _DIRECTIVE.match(m[0]):
                if re.match(r"%\s*!LOOM begin loom-macros\s*$", m[0]):
                    closing = _END_BLOCK.search(text, end)
                    if closing is None:
                        raise ValueError(f"line {_line(text, start)}: Loom's macro block has no end marker")
                    end = closing.end()
                edits.append((start, end, _GONE))
        elif m[0] in {r"\verb", r"\lstinline"}:
            delimiter = end + (end < len(text) and text[end] == "*")
            if delimiter >= len(text) or text[delimiter].isspace():
                at = end
                continue
            closing_at = text.find(text[delimiter], delimiter + 1)
            end = closing_at + 1 if closing_at >= 0 else len(text)
        elif m[0] == r"\begin":
            begin = _space(text, end)
            finish = markup._group(text, begin)
            env = text[begin + 1 : finish - 1] if finish > 0 else ""
            if env not in _LITERAL:
                at = end
                continue
            closing_env = re.search(r"\\end\s*\{" + re.escape(env) + r"\}", text[finish:])
            end = finish + closing_env.end() if closing_env else len(text)
        else:
            at = end
            continue
        parts.extend((text[copied:start], re.sub(r"[^\r\n]", " ", text[start:end])))
        copied = end
        at = end
    parts.append(text[copied:])
    return "".join(parts), edits


def _space(text: str, at: int) -> int:
    """Skip whitespace, including comments already blanked by `_mask`."""
    while at < len(text) and text[at].isspace():
        at += 1
    return at


def _line(text: str, at: int) -> int:
    """The source line containing an offset."""
    return text.count("\n", 0, at) + 1
