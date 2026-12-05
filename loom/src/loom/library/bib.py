"""BibTeX entries, read from a bibliography's text: each entry's type, key and fields, and the entry standing alone, as a reference's body holds it (`docs/specs/nodes.md` §7).

An entry is kept as the file writes it, unless it names an `@string` abbreviation, which is then written out in an entry loom sets down afresh; a month's abbreviation (`jan` to `dec`), which BibTeX's styles define, is left. `@comment` and `@preamble` are passed over, and an entry that does not read is left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


@dataclass(frozen=True)
class Entry:
    """One entry: its type and key as written, its fields by lower-case name with their values written out, and `text`, the entry standing alone."""

    type: str
    key: str
    fields: dict[str, str] = field(default_factory=dict)
    text: str = ""


def read(text: str) -> list[Entry]:
    """Every entry of a bibliography, in order.

    Parameters
    ----------
    text : str
        The `.bib` file's text.

    Returns
    -------
    list of Entry
    """
    strings: dict[str, str] = {}
    out: list[Entry] = []
    at = 0
    while (start := text.find("@", at)) >= 0:
        m = re.compile(r"@\s*(\w+)\s*([{(])").match(text, start)
        if m is None:
            at = start + 1
            continue
        kind = m[1]
        end = _closing(text, m.end() - 1, m[2])
        at = end + 1 if end > 0 else len(text)
        inner = text[m.end() : end] if end > 0 else ""
        if kind.lower() in ("comment", "preamble") or end < 0:
            continue
        if kind.lower() == "string":
            name, _, value = inner.partition("=")
            strings[name.strip().lower()] = _value(value, strings)[0]
            continue
        key, comma, rest = inner.partition(",")
        if not comma or not re.fullmatch(r"[^\s{}(),=\"#%'~\\]+", key.strip()):
            continue
        fields: dict[str, str] = {}
        named = False
        for name, value in _fields(rest):
            fields[name.lower()], used = _value(value, strings)
            named |= used
        raw = text[start : end + 1]
        if named:
            lines = [f"  {name} = {{{value}}}," for name, value in fields.items()]
            raw = "\n".join([f"@{kind}{{{key.strip()},", *lines, "}"])
        out.append(Entry(kind.lower(), key.strip(), fields, raw + "\n"))
    return out


def arxiv(entry: Entry) -> str:
    """The arXiv number an entry states, with its version where it names one (`2401.01234v2`, `math/0601001`); '' for none.

    Read from `eprint` where `archiveprefix` or `eprinttype` is arXiv or the number is shaped as one, from an `arxiv` field, or from an arxiv.org address or an `arXiv:` in its `journal`, `note` or `url`.
    """
    f = entry.fields
    number = r"(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)"
    if (eprint := f.get("eprint", "").strip()) and (
        "arxiv" in (f.get("archiveprefix", "") + f.get("eprinttype", "")).lower() or re.fullmatch(number, eprint)
    ):
        return eprint.removeprefix("arXiv:")
    for name in ("arxiv", "journal", "note", "url", "howpublished"):
        if m := re.search(rf"(?:arxiv\.org/(?:abs|pdf)/|arXiv:\s*|^){number}", f.get(name, ""), re.I):
            return m[1]
    return ""


def year(entry: Entry) -> str:
    """The year an entry states: its `year`, else the year of biblatex's `date`; '' for neither."""
    return entry.fields.get("year") or entry.fields.get("date", "")[:4]


def _closing(text: str, at: int, open_: str) -> int:
    """Where the bracket opened at `at` closes, braces balanced inside; -1 where it never does."""
    depth = 0
    for i in range(at + 1, len(text)):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            if depth == 0:
                return i if open_ == "{" else -1
            depth -= 1
        elif c == ")" and open_ == "(" and depth == 0:
            return i
    return -1


def _fields(rest: str) -> list[tuple[str, str]]:
    """The `name = value` pairs of an entry's body after its key, each value as written."""
    out, at = [], 0
    while m := re.compile(r"\s*,?\s*([\w:.-]+)\s*=\s*").match(rest, at):
        depth, i, quoted = 0, m.end(), False
        while i < len(rest) and (depth or quoted or rest[i] != ","):
            c = rest[i]
            depth += (c == "{") - (c == "}")
            quoted ^= c == '"' and depth == 0
            i += 1
        out.append((m[1], rest[m.end() : i].strip()))
        at = i
    return out


def _value(value: str, strings: dict[str, str]) -> tuple[str, bool]:
    """A field's value written out: its braced, quoted, numeric and abbreviated parts joined at a `#` outside braces; and whether it named an `@string`."""
    parts, used, depth, start = [], False, 0, 0
    value = value.strip()
    for i, c in enumerate(value + "#"):
        depth += (c == "{") - (c == "}")
        if c != "#" or depth:
            continue
        part, start = value[start:i].strip(), i + 1
        if part[:1] in ("{", '"'):
            parts.append(part[1:-1])
        elif part.lower() in strings:
            parts.append(strings[part.lower()])
            used = True
        else:
            parts.append(part)
    return "".join(parts), used
