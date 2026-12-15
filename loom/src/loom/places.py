"""Where the words of a rendered Markdown or Org page stand in its file, so a comment or a suggestion made on the page is filed on the source: certain, or not said.

A renderer says what it knows as it writes. A formula, or what is marked up, carries `data-at="KEYs-e"`, the characters of the file it was made from; a run of plain words stands in a span with `data-run="KEYs-e"`; and what was taken from another file carries `KEY~`. `KEY` is the page's own word (`markup.box_key`), which no file can hold, so a page cannot forge a place. `loom.allow` checks them as it rebuilds the page, and writes a run's words as spans that carry `data-at="s"`, each character standing one for one from `s`, or `data-at="s-e"`, taken whole, where what is shown is not what is written: a quotation mark set by Org, an escaped pipe, a dash (`trace`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

#: What a page shows for what a file writes, each the only one it may be: Org's smart quotes, dashes, dots and soft hyphen, and a table's escaped pipe.
_SHOWN = {
    **dict.fromkeys("“”„«»", ('"',)),
    **dict.fromkeys("‘’", ("'",)),
    "—": ("---",),
    "–": ("--",),
    "…": ("...",),
    "­": ("\\-",),
    "|": ("\\|",),
}
#: What stands before a table's first cell when the row opens with a pipe: the marks of the quotes and items it is in.
_OPENS = re.compile(r"(?:[\s>]|[-+*]\s|\d{1,9}[.)]\s)*")

#: A piece of a run: its words, and where in the file they begin and end, the end None where each character stands for itself and the beginning None where it stands for nothing there.
Piece = tuple[str, int | None, int | None]


def trace(shown: str, source: str, a: int, b: int) -> list[Piece] | None:
    """A run of words as a page shows it, matched to the characters `a` to `b` of `source` it was made from.

    Parameters
    ----------
    shown : str
        The run as the page shows it.
    source : str
        The file's text.
    a, b : int
        Where in `source` the run was made from.

    Returns
    -------
    list of Piece or None
        The run cut where what it shows differs from what is written: white space for white space, a mark for what Org or a table writes it as. None where anything else differs, or words of the source are not shown.
    """
    out: list[Piece] = []
    i, j = 0, a
    start: tuple[int, int] | None = None

    def close() -> None:
        nonlocal start
        if start is not None:
            out.append((shown[start[0] : i], start[1], None))
        start = None

    while i < len(shown):
        here = source[j] if j < b else ""
        said = next((w for w in _SHOWN.get(shown[i], ()) if source.startswith(w, j) and j + len(w) <= b), "")
        if shown[i].isspace():
            n, m = i, j
            while n < len(shown) and shown[n].isspace():
                n += 1
            while m < b and source[m].isspace():
                m += 1
            if shown[i:n] != source[j:m]:
                if m == j and 0 < i and n < len(shown):
                    return None
                close()
                out.append((shown[i:n], j if m > j else None, m if m > j else None))
            else:
                start = start or (i, j)
            i, j = n, m
        elif here == shown[i]:
            start = start or (i, j)
            i, j = i + 1, j + 1
        elif said:
            close()
            out.append((shown[i], j, j + len(said)))
            i, j = i + 1, j + len(said)
        elif here.isspace() and (i == 0 or shown[i - 1] == "\n"):  # an indentation the page leaves out
            close()
            j += 1
        elif here == "," and source[j + 1 : j + 2] in ("*", "#", ",") and source[a:j].rpartition("\n")[2].strip() == "":
            close()  # Org's escape at the start of a line of code
            j += 1
        else:
            return None
    close()
    return out if not source[j:b].strip() else None


def follow(md: Any, lines: list[str], at: Sequence[int], key: str) -> None:
    """Have the Markdown parser `md` say where in the file each inline token stands.

    Each inline rule's tokens stand from where the rule began to where it ended, plain text from where it was first put by; `at` says where each of `lines` begins in the file. A token whose content cannot be matched to its line says nothing. Words keep theirs as `meta["at"]`, the rest carry it as `data-at`.
    """

    def said(rule: Any) -> Any:
        def ruled(state: Any, silent: bool) -> bool:
            begun, n = state.pos, len(state.tokens)
            ok = bool(rule(state, silent))
            run = begun
            for t in state.tokens[n:] if ok and not silent else []:
                if "at" in t.meta:
                    continue
                t.meta["at"] = (begun, state.pos)
                if t.type == "text":  # an emphasis rule's marks, a token each, or a bare link's words
                    found = state.src.find(t.content, run, state.pos)
                    t.meta["at"] = (found, found + len(t.content)) if found >= 0 else (begun, state.pos)
                    run = max(run, found + len(t.content))
            return ok

        return ruled

    def watched(state: Any, _: bool) -> bool:
        """The first inline rule, which takes nothing: has a new `state` note where its plain text begins."""
        if not hasattr(state, "put"):
            state.put = 0
            append, push = state.append_pending, state.pushPending

            def appended(text: str) -> None:
                state.put = state.put if state.pending else state.pos
                append(text)

            def pushed() -> Any:
                t = push()
                t.meta["at"] = (state.put, state.put + len(t.content))
                return t

            state.append_pending, state.pushPending = appended, pushed
        return False

    for rule in md.inline.ruler.__rules__:
        rule.fn = said(rule.fn)
    md.inline.ruler.before("text", "watched", watched)
    md.inline.ruler2.disable("fragments_join")

    def placed(state: Any) -> None:
        cell, row = 0, False
        for t in state.tokens:
            if t.type == "tr_open":
                cell = 0
            elif t.type == "inline":
                spots = _cell(t.content, lines, at, t.map[0], cell) if row else _content(t, lines, at)
                cell += row
                _say(t.children or [], spots, t.meta.get("box", ""), key)
            row = t.type in ("th_open", "td_open")

    md.core.ruler.at("text_join", placed)


def _say(tokens: list[Any], spots: list[tuple[int, int]], box: str, key: str) -> None:
    """Give a paragraph's inline tokens their places in the file, `spots` those of each character of its content; what is marked up stands from its opening mark to the end of its closing one."""
    opened: list[Any] = []
    last: Any = tokens[0] if tokens else None
    for t in tokens:
        a, b = t.meta.pop("at", (0, 0))
        plain = t.type == "text"
        t.type = "text" if t.type == "text_special" else t.type
        if t.nesting > 0:
            opened.append((t, a))
            continue
        if t.nesting < 0 and opened:
            t, a = opened.pop()
            wide = t.type == "strong_open"  # whose other mark is a token emptied beside it
            a, b = a - wide, b + wide
        if box and t.content.startswith(box):
            t.meta["box"], a = box, a + len(box)
        empty = t.type == "text" and not t.content  # a mark the emphasis took
        if empty or not 0 <= a < b <= len(spots) or -1 in (spots[a][0], spots[b - 1][0]):
            continue
        if t.type in ("text", "code_inline"):
            t.meta["at"] = (spots[a][0], spots[b - 1][1])
        if plain and last.type == "text" and last.meta.get("at", (0, 0))[1] == spots[a][0]:
            last.content, last.meta["at"] = last.content + t.content, (last.meta["at"][0], spots[b - 1][1])
            t.content, t = "", last  # one run, however many tokens it was read as
        last = t if plain else last
        if t.type != "text":
            t.attrSet("data-at", f"{key}{spots[a][0]}-{spots[b - 1][1]}")


def tail(shown: str, line: str, begins: int) -> list[tuple[int, int]]:
    """Where each character of `shown`, the end of `line` as a container leaves it, stands in the file; (-1, -1) for an indentation written out from a tab, and for all of it where it is not that end."""
    words = shown.lstrip()
    padded = len(shown) - len(words)
    line = line.rstrip() if words == words.rstrip() else line
    if not line.endswith(words):
        return [(-1, -1)] * len(shown)
    lead = line[: len(line) - len(words)]
    same = len(lead) - len(lead.rstrip()) >= padded and lead.endswith(shown[:padded])
    at = begins + len(lead)
    return [(at + n, at + n + 1) if n >= 0 or same else (-1, -1) for n in range(-padded, len(words))]


def _content(t: Any, lines: list[str], at: Sequence[int]) -> list[tuple[int, int]]:
    """Where each character of an inline token's content stands in the file, line by line."""
    box = t.meta.get("box", "")
    rows = ("[ ]" + t.content[len(box) :] if box else t.content).split("\n")
    out: list[tuple[int, int]] = []
    for n, shown in enumerate(rows, start=t.map[0]):
        line = lines[n]
        if box and n == t.map[0]:
            line = re.sub(r"\[[xX]\]", "[ ]", line, count=1)
        if not line.rstrip().endswith(shown.strip()):
            line = re.sub(r"[ \t]+#+[ \t]*$", "", line)  # a heading's closing marks
        out += [*tail(shown, line, at[n]), (-1, -1)]
    return [(-1, -1)] * len(box) + out[3:-1] if box else out[:-1]


def _cell(shown: str, lines: list[str], at: Sequence[int], n: int, cell: int) -> list[tuple[int, int]]:
    """Where each character of a table's cell stands in the file: its row cut at its pipes, but for one a backslash escapes, as markdown-it-py cuts it."""
    line, begins = lines[n], at[n]
    cells: list[list[tuple[str, int, int]]] = [[]]
    for i, c in enumerate(line):
        if c == "|" and line[i - 1 : i] == "\\":
            cells[-1][-1] = ("|", begins + i - 1, begins + i + 1)
        elif c == "|":
            cells.append([])
        else:
            cells[-1].append((c, begins + i, begins + i + 1))
    if _OPENS.fullmatch("".join(c for c, *_ in cells[0])):
        del cells[0]
    words = cells[cell] if cell < len(cells) else []
    while words and words[-1][0].isspace():
        words.pop()
    if not shown or "".join(c for c, *_ in words[-len(shown) :]) != shown:
        return [(-1, -1)] * len(shown)
    return [(a, b) for _, a, b in words[-len(shown) :]]
