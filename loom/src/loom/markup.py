"""A quilt's Markdown and Org files as the viewer shows them Rendered: a page of HTML rebuilt from an allowlist (`loom.allow`), its mathematics left for MathJax; Verbatim is the file itself.

Markdown renders with markdown-it-py, Org through Emacs's own exporter (`loom.org`). Each block carries `data-line`, the line of the file it begins on, by which the viewer keeps its place between the two. Words and formulas carry `data-at`, where in the file they stand (`loom.places`), by which the viewer files a comment on the source and draws its mark. A list item that begins with a checkbox is drawn with one, which a click checks in the file (`tick`). `macros` reads the quilt's `.sty` files for MathJax.
"""

from __future__ import annotations

import hashlib
import io
import re
import sys
import traceback
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from html import escape
from pathlib import Path, PurePosixPath
from typing import Any

from loom import allow, door, places
from loom.blocks import MARKUP as MARKUP
from loom.blocks import lines as _lines
from loom.blocks import starts

#: A checkbox at the start of a Markdown list item's words, as GitHub reads one.
_TASK = re.compile(r"\[([ xX])\](?=\s|$)")
#: A line whose words begin with a checkbox, after its quote marks, its bullets or numbers and Org's `[@3]`; the group is the box's mark.
_BOX = re.compile(r"\ufeff?(?:[\s>]|[-+*]|\d{1,9}[.)]|[A-Za-z][.)]|\[@(?:\d+|[A-Za-z])\])*\[([ xX-])\](?=\s|$)")


@dataclass
class Page:
    """A rendered file: its `html`, or None with `why` it is shown Verbatim instead (`no-emacs`, `failed`) and Emacs's `message`; `refused` names what the render would have read outside the quilt; `digest` is the file's (`door.digest`), by which `tick` knows it unchanged."""

    html: str | None
    why: str | None = None
    message: str = ""
    refused: list[str] = field(default_factory=list)
    digest: str = ""


def render(quilt: Path, rel: str, listed: Collection[str], heads: dict[str, str] | None = None) -> Page:
    """The quilt's markup file `rel` rendered, its links and images resolved against `listed`, the quilt's files, and its links to results (`loom:LABEL`) against `heads`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        A Markdown or Org file of the quilt, quilt-relative.
    listed : collection of str
        The quilt's files as the viewer lists them.
    heads : dict, optional
        What its document prints for each result's label (`notes.links`); a link to any other is its words. Default none.

    Returns
    -------
    Page
        The page, or why there is none.
    """
    if PurePosixPath(rel).suffix.lower() == ".org":
        from loom import org

        return org.render(quilt, rel, listed, heads or {})
    from loom.notes import links

    text, digest, raw = read(quilt / rel)
    key = box_key(digest)

    def draw(placed: bool) -> str:
        at = starts(raw, rel) if placed else ()
        return allow.clean(links(markdown(text, key, at), heads or {}), rel, listed, key, raw)

    html = drawn(draw, rel)
    return Page(boxes(html, key, text, rel), digest=digest)


def drawn(draw: Callable[[bool], str], rel: str) -> str:
    """The page of `rel` as `draw` makes it, saying where its words stand, or, where that fails, saying nowhere: a fault there costs the filing on them and never the page."""
    try:
        return draw(True)
    except Exception:
        print(f"loom could not say where the words of {rel} stand:\n{traceback.format_exc()}", file=sys.stderr)
        return draw(False)


def read(path: Path) -> tuple[str, str, str]:
    """A markup file's text, as Python reads text and without a byte-order mark, its digest, and its text as it stands, which `data-at` counts in; all of the same bytes."""
    data = path.read_bytes()
    raw = data.decode("utf-8", errors="replace")
    return io.StringIO(raw.removeprefix("\ufeff"), newline=None).read(), door.digest(data), raw


def box_key(made_from: str) -> str:
    """What begins a checkbox's marker in a page rendered from text `made_from` digests: a word that text cannot itself hold, so no page forges a box."""
    return "loombox" + hashlib.sha256(made_from.encode()).hexdigest()


def boxes(html: str, key: str, text: str, rel: str) -> str:
    """The checkbox markers of a cleaned page of `rel`, `KEYsLINEe` with `s` its state (`o` open, `x` checked, `h` half), as checkboxes.

    One a click checks carries its line as `data-box`; Org's half-done one is `data-half`, and one that stands on no such line of `text`, its words another file's, `data-away`.
    """
    lines = _lines(text, rel)

    def box(m: re.Match[str]) -> str:
        n = int(m[2] or 0)
        if not 0 < n <= len(lines) or not _BOX.match(lines[n - 1]):
            how = "data-away"
        else:
            how = "data-half" if m[1] == "h" else f'data-box="{n}"'
        return f'<input type="checkbox" {how}{" checked" if m[1] == "x" else ""}>'

    return re.sub(key + r"([oxh])(\d*)e", box, html)


def tick(quilt: Path, rel: str, listed: Collection[str], digest: str, line: int, checked: bool) -> str:
    """Check or uncheck the box on line `line` of the quilt's markup file `rel`, as the person's act: its mark alone changes, through the one door (`door.mark`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        A Markdown or Org file of the quilt, quilt-relative.
    listed : collection of str
        The quilt's files as the viewer lists them.
    digest : str
        The digest of the file the box was drawn from (`Page.digest`).
    line : int
        The box's line, as the page gives it (`data-box`).
    checked : bool
        Whether to check it.

    Returns
    -------
    str
        The file's digest now.

    Raises
    ------
    door.Changed
        Where the file is no longer the one drawn, or holds no box there.
    door.Refused
        Where the door refuses the write.
    """
    page = render(quilt, rel, listed)
    data = (quilt / rel).read_bytes()
    drawn = f'<input type="checkbox" data-box="{line}"' in (page.html or "")
    if not drawn or not page.digest == digest == door.digest(data):
        raise door.Changed(f"{rel} changed since this page was drawn")
    lines = _lines(data.decode("utf-8", errors="replace"), rel)
    found = _BOX.match(lines[line - 1])
    assert found is not None  # or `boxes` had drawn it as another file's
    at = sum(map(len, lines[: line - 1])) + found.start(1)
    mark = " " if not checked else "X" if rel.lower().endswith(".org") else "x"
    return door.mark(quilt, rel, digest, at, mark)


def parser() -> Any:
    """The Markdown loom reads: CommonMark with tables and raw HTML, a YAML front matter left out, and `$…$`, `$$…$$`, `\\(…\\)`, `\\[…\\]` and a top-level `\\begin{align}` as mathematics."""
    from markdown_it import MarkdownIt
    from mdit_py_plugins.amsmath import amsmath_plugin
    from mdit_py_plugins.dollarmath import dollarmath_plugin
    from mdit_py_plugins.front_matter import front_matter_plugin
    from mdit_py_plugins.texmath import texmath_plugin

    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    md.use(front_matter_plugin).use(dollarmath_plugin, allow_space=False, allow_digits=False, double_inline=True)
    md.use(texmath_plugin, delimiters="brackets").use(amsmath_plugin)
    return md


def markdown(text: str, key: str = "", at: Sequence[int] = ()) -> str:
    """Markdown as HTML, as `parser` reads it, headings given anchors, each block its `data-line`.

    A `$$…$$` inside a paragraph or a list item is a display all the same, set in a span so the paragraph holds it. Given `key`, a list item's `[ ]` or `[x]`, where it begins the item, is the marker `boxes` draws as a checkbox; else it is words. Given `at` too, where each line begins in the file, words, formulas and what is marked up say where they stand there (`places`).
    """
    from mdit_py_plugins.anchors import anchors_plugin

    md = parser().use(anchors_plugin, max_level=6)
    lines = text.split("\n")

    def run(words: str, a: int, b: int) -> str:
        said = escape(words, quote=False)
        return f'<span data-run="{key}{a}-{b}">{said}</span>' if words and b else said

    def inline(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        t = tokens[i]
        if t.type == "math_inline_double":
            return f'<span class="math display"{md.renderer.renderAttrs(t)}>\\[{escape(t.content)}\\]</span>'
        return f'<span class="math"{md.renderer.renderAttrs(t)}>\\({escape(t.content)}\\)</span>'

    def display(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        t = tokens[i]
        body = t.content if t.type == "amsmath" else f"\\[{t.content}\\]"
        begins = re.search(r"\$\$|\\\[|\\begin", lines[t.map[0]]) if at and t.map else None
        if begins:
            ends = t.map[0] + t.content.count("\n") + 1 if t.type == "amsmath" else t.map[1]
            last = max(n for n in range(t.map[0], ends) if n == t.map[0] or lines[n].strip())
            t.attrSet("data-at", f"{key}{at[t.map[0]] + begins.start()}-{at[last] + len(lines[last].rstrip())}")
        return f'<div class="math"{md.renderer.renderAttrs(t)}>{escape(body)}</div>\n'

    for name in ("math_inline", "math_inline_double"):
        md.add_render_rule(name, inline)
    for name in ("math_block", "math_block_label", "math_block_eqno", "amsmath"):
        md.add_render_rule(name, display)

    def words(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        box = tokens[i].meta.get("box", "")
        return str(box) + run(tokens[i].content[len(box) :], *tokens[i].meta.get("at", (0, 0)))

    def code(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        t, marks = tokens[i], len(tokens[i].markup)
        a, b = t.meta.get("at", (0, 0))
        return f"<code{md.renderer.renderAttrs(t)}>{run(t.content, a + marks, b - marks if b else 0)}</code>"

    def block(plain: Any, opens: int) -> Any:
        """Code drawn as `plain` draws it, each line in a run of its own; its first is `opens` lines below the block's."""

        def draw(_: Any, tokens: Sequence[Any], i: int, options: Any, env: Any) -> str:
            t = tokens[i]
            content, t.content = t.content, key
            rows = content.splitlines(keepends=True)
            spots = [places.tail(r, lines[n] + "\n", at[n]) for n, r in enumerate(rows, start=t.map[0] + opens)]
            drawn = [run(r, max(s[0][0], 0), s[-1][1] if s[0][0] >= 0 else 0) for r, s in zip(rows, spots, strict=True)]
            html = str(plain(tokens, i, options, env)).replace(key, "".join(drawn))
            t.content = content
            return html

        return draw

    def checkboxes(state: Any) -> None:
        for item, opened, said in zip(state.tokens, state.tokens[1:], state.tokens[2:], strict=False):
            begins = item.type == "list_item_open" and opened.type == "paragraph_open"
            if begins and (m := _TASK.match(said.content)):
                said.meta["box"] = f"{key}{'o' if m[1] == ' ' else 'x'}{said.map[0] + 1}e"
                said.content = said.meta["box"] + said.content[3:]

    if key:
        md.core.ruler.before("inline", "checkboxes", checkboxes)
    if at:
        places.follow(md, lines, at, key)
        md.add_render_rule("text", words)
        md.add_render_rule("code_inline", code)
        md.add_render_rule("fence", block(md.renderer.fence, 1))
        md.add_render_rule("code_block", block(md.renderer.code_block, 0))
    tokens = md.parse(text)
    for t in tokens:
        if t.map and t.nesting >= 0 and t.type not in ("inline", "front_matter"):
            t.attrSet("data-line", str(t.map[0] + 1))
    return str(md.renderer.render(tokens, md.options, {}))


#: The definitions `macros` reads, one to a line, as the site generator's `macros.py` reads them.
_COMMAND = re.compile(r"\\(?:new|renew|provide)command\*?\s*\{?\\(\w+)\}?\s*(?:\[(\d+)\])?\s*\{(.*)\}\s*$")
_OPERATOR = re.compile(r"\\DeclareMathOperator(\*?)\s*\{\\(\w+)\}\s*\{(.*)\}\s*$")
_DEF = re.compile(r"\\def\s*\\(\w+)\s*\{(.*)\}\s*$")


def macros(quilt: Path, listed: Collection[str]) -> dict[str, str | list[str | int]]:
    """The macros of the quilt's `.sty` files, in path order, a later definition replacing an earlier, as MathJax's `tex.macros` takes them: a body, or a body and its number of arguments.

    `\\newcommand`, `\\renewcommand` and `\\providecommand` with their arguments, `\\DeclareMathOperator` and a `\\def` without arguments, each on a line of its own; anything else is left to TeX.
    """
    found: dict[str, str | list[str | int]] = {}
    for rel in sorted(f for f in listed if f.endswith(".sty")):
        try:
            text = (quilt / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for raw in text.splitlines():
            line = re.sub(r"(?<!\\)%.*", "", raw).strip()
            if m := _COMMAND.match(line):
                found[m[1]] = [m[3], int(m[2])] if m[2] and int(m[2]) else m[3]
            elif m := _OPERATOR.match(line):
                found[m[2]] = f"\\operatorname{'*' if m[1] else ''}{{{m[3]}}}"
            elif m := _DEF.match(line):
                found[m[1]] = m[2]
    return found
