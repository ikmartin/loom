"""A work's macros node, made from its TeX source's preamble (`docs/specs/nodes.md` §8): what typesetting the work's bodies needs, and nothing else.

The preamble is the main file up to `\\begin{document}`. Every item `ALLOWED` names is taken whole, as the source wrote it and in its order; a local `.sty` or `.tex` file it loads is read in its place, a package's between `\\makeatletter` and `\\makeatother`, and a package the source does not hold, or holds in a file over `LOADED_CAP`, stays a `\\usepackage`. A TeX conditional (`\\ifx … \\fi`) is left out whole, and a comment in the node says so, since a definition in it may be one a body needs. Everything else, the class among it, is left out.
"""

from __future__ import annotations

import re
from pathlib import Path

#: What a macros node holds, by command name (§8).
ALLOWED = {"usepackage", "RequirePackage", "PassOptionsToPackage", "usetikzlibrary", "makeatletter", "makeatother"}
ALLOWED |= {"newcommand", "renewcommand", "providecommand", "DeclareRobustCommand", "DeclareMathOperator"}
ALLOWED |= {f"{a}DocumentCommand" for a in ("New", "Renew", "Provide", "Declare")}
ALLOWED |= {"DeclarePairedDelimiter", "DeclarePairedDelimiterX", "DeclarePairedDelimiterXPP"}
ALLOWED |= {"newenvironment", "renewenvironment", "def", "gdef", "edef", "xdef", "let", "definecolor", "colorlet"}
ALLOWED |= {"newcounter", "numberwithin", "newlength", "newif", "crefname", "Crefname", "newcolumntype"}
ALLOWED |= {"DeclareMathAlphabet", "SetMathAlphabet", "DeclareSymbolFont", "DeclareMathSymbol", "DeclareMathAccent"}
ALLOWED |= {"DeclareFontFamily", "DeclareFontShape", "DeclareUnicodeCharacter", "mathchardef", "chardef"}
ALLOWED |= {"newtoks", "newdimen", "newskip", "newcount", "newtheoremstyle", "tikzset", "tikzcdset", "pgfplotsset"}
ALLOWED |= {"SelectTips", "xymatrixcolsep", "xymatrixrowsep", "allowdisplaybreaks", "AtBeginDocument"}
#: How many braced arguments, or control sequences in their place, an item of these takes; others take all that follow on its line.
ARITY = {"newcommand": 2, "renewcommand": 2, "providecommand": 2, "DeclareRobustCommand": 2, "newenvironment": 3}
ARITY |= {"renewenvironment": 3, "DeclareMathOperator": 2, "let": 2, "newif": 1, "newcounter": 1, "newlength": 1}
ARITY |= {f"{a}DocumentCommand": 3 for a in ("New", "Renew", "Provide", "Declare")}
ARITY |= {"makeatletter": 0, "makeatother": 0, "allowdisplaybreaks": 0, "usepackage": 1, "RequirePackage": 1}
ARITY |= dict.fromkeys(("newtoks", "newdimen", "newskip", "newcount"), 1)
_DEFS = ("def", "gdef", "edef", "xdef")
_PREFIXES = ("long", "protected", "global", "outer")
#: The largest local file read in its place; a larger one is no file of definitions.
LOADED_CAP = 1024 * 1024
DEPTH = 8
_CS = re.compile(r"\\([A-Za-z@]+|.)", re.S)


def preamble(main: Path) -> str:
    """The main file's text up to its `\\begin{document}` outside a comment; '' where it opens no document."""
    text = main.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\\begin\s*\{document\}", _blank(text))
    return text[: m.start()] if m else ""


def items(text: str, folder: Path, depth: int = 0, seen: set[Path] | None = None) -> list[str]:
    """The items of preamble text `text` a macros node may hold, each as written, with the files of `folder` it loads read in their places, and a comment for each conditional left out."""
    seen = set() if seen is None else seen
    clean, out, i = _blank(text), [], 0
    flags = {f"{n}{v}" for n in re.findall(r"\\newif\s*\\if([A-Za-z@]+)", clean) for v in ("true", "false")}
    while i < len(clean):
        if clean[i] == "{":
            i = _group(clean, i)
            continue
        m = _CS.match(clean, i) if clean[i] == "\\" else None
        if m is None:
            i += 1
            continue
        start, name, j = i, m[1], m.end()
        while name in _PREFIXES and (n := _CS.match(clean, _space(clean, j))):
            name, j = n[1], n.end()
        if name.startswith("if") and name not in ALLOWED:
            i = _fi(clean, j)
            out.append(f"% left out: \\{name} … \\fi, a conditional, which a macros node does not keep")
            continue
        if name not in ALLOWED and name not in flags and name not in ("input", "include"):
            i = j
            continue
        if name in ("input", "include"):
            i = _arguments(clean, j, "usepackage")
            path = _local(folder, clean[j:i].strip(" {}"), (".tex", ""))
            if path is not None and path not in seen and depth < DEPTH:
                seen.add(path)
                out += items(path.read_text(encoding="utf-8", errors="replace"), folder, depth + 1, seen)
            continue
        i = _arguments(clean, j, name)
        loaded = re.fullmatch(r"\\(?:usepackage|RequirePackage)\s*(\[[^\]]*\])?\s*\{([^{}]*)\}", clean[start:i].strip())
        if loaded:
            out += _loads(loaded[2], loaded[1] or "", folder, depth, seen)
        else:
            out.append(text[start:i].strip())
    return out


def _loads(names: str, options: str, folder: Path, depth: int, seen: set[Path]) -> list[str]:
    """A package load: each package the source holds read in its place, the rest kept as one `\\usepackage`, before what those define."""
    kept, inlined = [], []
    for name in (n.strip() for n in names.split(",") if n.strip()):
        path = _local(folder, name, (".sty",))
        if path is None or depth >= DEPTH:
            kept.append(name)
        elif path not in seen:
            seen.add(path)
            inner = items(path.read_text(encoding="utf-8", errors="replace"), folder, depth + 1, seen)
            inlined += ["\\makeatletter", *inner, "\\makeatother"] if inner else []
    return ([f"\\usepackage{options}{{{','.join(kept)}}}"] if kept else []) + inlined


def _local(folder: Path, name: str, suffixes: tuple[str, ...]) -> Path | None:
    """The file of the source a load names, inside it and no larger than `LOADED_CAP`; None for none."""
    for suffix in suffixes:
        path = (folder / (name + suffix)).resolve()
        if path.is_file() and path.is_relative_to(folder.resolve()) and path.stat().st_size <= LOADED_CAP:
            return path
    return None


def _arguments(text: str, at: int, name: str) -> int:
    """Where an item's arguments end: a `\\def`'s name, parameters and body; `ARITY`'s braced groups or control sequences, with any star or [option]; else every group and option that follows on its line."""
    if name in _DEFS:
        at = _space(text, at)
        m = _CS.match(text, at)
        brace = text.find("{", m.end() if m else at)
        return _group(text, brace) if brace >= 0 else len(text)
    if name in ("mathchardef", "chardef"):
        return text.find("\n", at) % (len(text) + 1)
    want, got = ARITY.get(name), 0
    while want is None or got < want:
        j = _space(text, at, lines=want is not None)
        if j < len(text) and text[j] in "*=":
            at = j + 1
        elif j < len(text) and text[j] == "[":
            at = text.find("]", j) + 1 or len(text)
        elif j < len(text) and text[j] == "{":
            at, got = _group(text, j), got + 1
        elif want is not None and (m := _CS.match(text, j)):
            at, got = m.end(), got + 1
        else:
            break
    return at


def _group(text: str, at: int) -> int:
    """Where the group opened at `at` ends, past its closing brace."""
    depth, i = 0, at
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        depth += (text[i] == "{") - (text[i] == "}")
        i += 1
        if depth == 0:
            return i
    return len(text)


def _fi(text: str, at: int) -> int:
    """Past the `\\fi` closing a conditional whose `\\if…` ends at `at`."""
    depth = 1
    for m in _CS.finditer(text, at):
        depth += m[1].startswith("if") - (m[1] == "fi")
        if depth == 0:
            return m.end()
    return len(text)


def _space(text: str, at: int, lines: bool = True) -> int:
    """Past the spaces at `at`; across one line break, never a blank line, where `lines`."""
    m = re.compile(r"[ \t]*(?:\n[ \t]*(?!\n))?" if lines else r"[ \t]*").match(text, at)
    return m.end() if m else at


def _blank(text: str) -> str:
    """`text` with each comment blanked to spaces, its offsets kept."""
    return re.sub(r"\\.|%[^\n]*", lambda m: m[0] if m[0][0] == "\\" else " " * len(m[0]), text, flags=re.S)
