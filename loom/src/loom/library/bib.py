"""BibTeX entries, read from a bibliography's text: each entry's type, key and fields, and the entry standing alone, as a reference's body holds it (`docs/specs/nodes.md` §7).

An entry is kept as the file writes it, unless it names an `@string` abbreviation, which is then written out in an entry loom sets down afresh; a month's abbreviation (`jan` to `dec`), which BibTeX's styles define, is left. `@comment` and `@preamble` are passed over, and an entry that does not read is left out, one whose braces never close up to the next line that begins an entry.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
#: How a DOI that arXiv mints for one of its numbers begins.
MINTED = "10.48550/arxiv."
_BEGINS = re.compile(r"(?m)^[ \t]*@\s*\w+\s*[{(]")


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
    return [e for _, e in pieces(text) if e is not None]


def pieces(text: str) -> Iterator[tuple[str, Entry | None]]:
    """A text holding entries, piece by piece in order: each entry as written with it read, one that does not read with None, and each stretch of other text with None; `@comment`, `@preamble` and `@string` are passed over."""
    strings: dict[str, str] = {}
    at = 0
    for m in re.finditer(r"@\s*(\w+)\s*([{(])", text):
        start = m.start()
        if start < at:  # inside the entry before
            continue
        if text[at:start].strip():
            yield text[at:start].strip(), None
        kind = m[1]
        end = _closing(text, m.end() - 1, m[2])
        if end < 0:  # the next line that begins an entry is taken to begin one
            after = _BEGINS.search(text, m.end())
            end = (after.start() if after else len(text)) - 1
            at = end + 1
            if kind.lower() not in ("comment", "preamble"):
                yield text[start:at].strip(), None
            continue
        at = end + 1
        inner = text[m.end() : end]
        if kind.lower() in ("comment", "preamble"):
            continue
        if kind.lower() == "string":
            name, _, value = inner.partition("=")
            strings[name.strip().lower()] = _value(value, strings)[0]
            continue
        key, comma, rest = inner.partition(",")
        if not comma or not re.fullmatch(r"[^\s{}(),=\"#%'~\\]+", key.strip()):
            yield text[start : end + 1], None
            continue
        fields: dict[str, str] = {}
        named = False
        for name, value, _ in _fields(rest):
            fields[name.lower()], used = _value(value, strings)
            named |= used
        raw = text[start : end + 1]
        if named:
            raw = write(kind, key.strip(), fields).rstrip("\n")
        yield raw, Entry(kind.lower(), key.strip(), fields, raw + "\n")
    if text[at:].strip():
        yield text[at:].strip(), None


def decoded(data: bytes) -> str:
    """A `.bib` file's text: UTF-8, or Windows' Latin letters where it is not."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def write(kind: str, key: str, fields: dict[str, str]) -> str:
    """An entry loom sets down, its fields in the order given, one a line."""
    return "\n".join([f"@{kind}{{{key},", *(f"  {name} = {{{value}}}," for name, value in fields.items()), "}"]) + "\n"


def rekey(entry: str, key: str) -> str:
    """An entry's text with `key` as its key."""
    return re.sub(r"^(\s*@\s*\w+\s*[{(]\s*)[^,\s]+", lambda m: f"{m[1]}{key}", entry, count=1)


def free(key: str, taken: set[str]) -> str:
    """`key`, or where it is one of `taken`, lower case, the first of `a` to `z`, then `2`, `3` and on, after it that is not."""
    ends: list[str] = ["", *"abcdefghijklmnopqrstuvwxyz", *map(str, range(2, len(taken) + 3))]
    return next(f"{key}{x}" for x in ends if (key + x).casefold() not in taken)


def having(entry: str, fields: dict[str, str]) -> str:
    """An entry's text with `fields`, which it leaves out or empty, set at its end."""
    text = entry.rstrip()
    for name in fields:
        text = re.sub(rf"(?i)(?<=,)\s*{name}\s*=\s*(?:\{{\s*\}}|\"\s*\")\s*,?", "", text, count=1)
    head = text[:-1].rstrip()
    said = "".join(f"\n  {name} = {{{value}}}," for name, value in fields.items())
    return f"{head}{'' if head.endswith(',') else ','}{said}\n{text[-1]}\n" if fields else entry


def put(entry: str, fields: dict[str, str]) -> str:
    """An entry's text with each of `fields`, by lower-case name, as given: its value in the place of the one it has, at the end where it has none, and the field taken out where that is ''; every other as written."""
    head = re.match(r"\s*@\s*\w+\s*[{(][^,]*,", entry)
    if head is None:
        return entry
    whole, left = entry.rstrip(), {k: v for k, v in fields.items() if v}
    rest = whole[head.end() : -1]
    for name, value, (at, begins, end) in reversed(_fields(rest)):
        if (said := fields.get(name.lower())) is None:
            continue
        left.pop(name.lower(), None)
        if said:
            rest = rest[:begins] + f"{{{said}}}" + rest[begins + len(value) :]
        else:  # with the space before it and the comma after
            rest = rest[:at].rstrip() + rest[end + (rest[end : end + 1] == ",") :]
    return having(f"{head[0]}{rest}{whole[-1]}\n", left)


def ids(entry: Entry) -> dict[str, str]:
    """What an entry states of which work it is, to compare two entries by: its `arxiv` number, without its version or an old one's subject class, and its `doi`, lower case; a DOI arXiv itself mints is the number."""
    doi = re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", entry.fields.get("doi", "").strip(), flags=re.I
    ).lower()
    number = arxiv(entry) or (doi.removeprefix(MINTED) if doi.startswith(MINTED) else "")
    plain = re.sub(r"v\d+$|(?<=[a-z])\.[a-z]{2}(?=/)", "", number.strip().lower())
    return {k: v for k, v in (("arxiv", plain), ("doi", "" if doi.startswith(MINTED) else doi)) if v}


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


def _fields(rest: str) -> list[tuple[str, str, tuple[int, int, int]]]:
    """The `name = value` pairs of an entry's body after its key, each value as written, with where the name, the value and what follows it begin."""
    out, at = [], 0
    while m := re.compile(r"\s*,?\s*([\w:.-]+)\s*=\s*").match(rest, at):
        depth, i, quoted = 0, m.end(), False
        while i < len(rest) and (depth or quoted or rest[i] != ","):
            c = rest[i]
            depth += (c == "{") - (c == "}")
            quoted ^= c == '"' and depth == 0
            i += 1
        out.append((m[1], rest[m.end() : i].strip(), (m.start(1), m.end(), i)))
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
