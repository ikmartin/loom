"""A quilt's Markdown and Org files as the viewer shows them Rendered: a page of HTML rebuilt from an allowlist (`loom.allow`), its mathematics left for MathJax; Verbatim is the file itself.

Markdown renders with markdown-it-py, Org through Emacs's own exporter (`loom.org`). Each block carries `data-line`, the line of the file it begins on, by which the viewer keeps its place between the two. `macros` reads the quilt's `.sty` files for MathJax.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from html import escape
from pathlib import Path, PurePosixPath
from typing import Any

from loom import allow

#: The files that render to a page.
MARKUP = frozenset({".md", ".markdown", ".org"})


@dataclass
class Page:
    """A rendered file: its `html`, or None with `why` it is shown Verbatim instead (`no-emacs`, `failed`) and Emacs's `message`; `refused` names what the render would have read outside the quilt."""

    html: str | None
    why: str | None = None
    message: str = ""
    refused: list[str] = field(default_factory=list)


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
        What the last good compile prints for each result's label; a link to any other is its words. Default none.

    Returns
    -------
    Page
        The page, or why there is none.
    """
    if PurePosixPath(rel).suffix.lower() == ".org":
        from loom import org

        return org.render(quilt, rel, listed, heads or {})
    from loom.notes import links

    text = (quilt / rel).read_text(encoding="utf-8", errors="replace")
    return Page(allow.clean(links(markdown(text), heads or {}), rel, listed))


def markdown(text: str) -> str:
    """Markdown as HTML: CommonMark with tables, a YAML front matter left out, `$…$`, `$$…$$`, `\\(…\\)`, `\\[…\\]` and a top-level `\\begin{align}` kept as mathematics, headings given anchors, each block its `data-line`.

    A `$$…$$` inside a paragraph or a list item is a display all the same, set in a span so the paragraph holds it.
    """
    from markdown_it import MarkdownIt
    from mdit_py_plugins.amsmath import amsmath_plugin
    from mdit_py_plugins.anchors import anchors_plugin
    from mdit_py_plugins.dollarmath import dollarmath_plugin
    from mdit_py_plugins.front_matter import front_matter_plugin
    from mdit_py_plugins.texmath import texmath_plugin

    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    md.use(front_matter_plugin).use(dollarmath_plugin, allow_space=False, allow_digits=False, double_inline=True)
    md.use(texmath_plugin, delimiters="brackets").use(amsmath_plugin).use(anchors_plugin, max_level=6)

    def inline(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        if tokens[i].type == "math_inline_double":
            return f'<span class="math display">\\[{escape(tokens[i].content)}\\]</span>'
        return f'<span class="math">\\({escape(tokens[i].content)}\\)</span>'

    def display(_: Any, tokens: Sequence[Any], i: int, *__: Any) -> str:
        t = tokens[i]
        body = t.content if t.type == "amsmath" else f"\\[{t.content}\\]"
        return f'<div class="math"{_line(t)}>{escape(body)}</div>\n'

    for name in ("math_inline", "math_inline_double"):
        md.add_render_rule(name, inline)
    for name in ("math_block", "math_block_label", "math_block_eqno", "amsmath"):
        md.add_render_rule(name, display)
    tokens = md.parse(text)
    for t in tokens:
        if t.map and t.nesting >= 0 and t.type not in ("inline", "front_matter"):
            t.attrSet("data-line", str(t.map[0] + 1))
    return str(md.renderer.render(tokens, md.options, {}))


def _line(token: Any) -> str:
    return f' data-line="{token.map[0] + 1}"' if token.map else ""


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
