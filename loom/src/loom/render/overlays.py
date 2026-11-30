"""Figures that write labels over a graphic, drawn whole by TeX: an included file that places a graphic in a `picture` and its labels over it, as xfig's `.pspdftex` and Inkscape's `.pdf_tex` do.

TeX4ht draws each `picture` apart through dvisvgm, the graphic's in a box of no size and the labels' beside it, and dvisvgm draws a graphic only through Ghostscript, so a page shows the labels alone. Each such file is drawn here as the PDF draws it: the document's engine sets each on a page of its own, cropped to it by `preview`, under the owning document's preamble, and `pdftocairo` makes each page an SVG. Cached beside the snippets by everything it is drawn from, the graphics it includes among them.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from loom import own
from loom.paths import under
from loom.render.assets import resolve_graphic
from loom.render.uses import used
from loom.scan.source import blank_comments
from loom.tex.runner import compile_document

#: Part of every key.
VERSION = "1"
#: The document a run compiles, written beside the owning document so its local files resolve.
NAME = "loom-overlays"
#: A graphic placed inside a `picture`: what an overlay figure's file does first.
_OVERLAY = re.compile(r"\\begin\s*\{picture\}.*?\\includegraphics", re.S)
_GRAPHICS = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
#: A name `\input` reads as written.
_PLAIN = re.compile(r"[\w./+-]+")


def is_overlay(root: Path, rel: str) -> bool:
    """Whether the included file `rel` (quilt-relative) places a graphic inside a `picture`; a `.tex` file is text, and never drawn."""
    if rel.endswith(".tex") or not _PLAIN.fullmatch(rel) or ".." in rel.split("/"):
        return False
    try:
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return _OVERLAY.search(blank_comments(text)) is not None


def _key(root: Path, base: str, preamble: str, engine: str, rel: str) -> str:
    """What a drawing is made from: the file, the graphics it includes, the preamble, the engine and where it is read."""
    data = (root / rel).read_bytes()
    h = hashlib.sha256(json.dumps([VERSION, engine, base, preamble, rel]).encode())
    h.update(data)
    for name in _GRAPHICS.findall(blank_comments(data.decode("utf-8", errors="replace"))):
        found = resolve_graphic(root, name, base)
        h.update(found.read_bytes() if found is not None else name.encode())
    return h.hexdigest()[:24]


def draw(
    root: Path,
    base: str,
    preamble: str,
    files: list[str],
    cache_dir: Path,
    *,
    engine: str = "pdflatex",
    tex: bool = True,
) -> list[Path | None]:
    """Each of `files`, quilt-relative overlay figures, drawn as an SVG under `preamble`, from the cache where it was drawn before.

    Parameters
    ----------
    root : Path
        The quilt root.
    base : str
        The owning document's directory, quilt-relative, where the files and their graphics resolve.
    preamble : str
        The owning document's text before `\\begin{document}`, its `\\documentclass` included.
    files : list of str
        The files, as `is_overlay` takes them.
    cache_dir : Path
        Where each drawing is kept, `<key>.overlay.svg`, or that TeX drew none, `<key>.overlay.failed`.
    engine : str, default 'pdflatex'
    tex : bool, default True
        False reads the cache and runs nothing.

    Returns
    -------
    list of Path or None
        Each file's SVG, in order; None where none was drawn, and the page keeps what TeX4ht drew.
    """
    keys = [_key(root, base, preamble, engine, rel) for rel in files]
    todo = {
        k: rel
        for k, rel in zip(keys, files, strict=True)
        if not (cache_dir / f"{k}.overlay.svg").is_file() and not (cache_dir / f"{k}.overlay.failed").is_file()
    }
    pdftocairo = shutil.which("pdftocairo")
    if todo and tex and pdftocairo is not None:
        _run(root, base, preamble, todo, cache_dir, engine, pdftocairo)
    out: list[Path | None] = []
    for k in keys:
        made, failed = cache_dir / f"{k}.overlay.svg", cache_dir / f"{k}.overlay.failed"
        used(*(p for p in (made, failed) if p.is_file()))
        out.append(made if made.is_file() else None)
    return out


def _run(
    root: Path, base: str, preamble: str, todo: dict[str, str], cache_dir: Path, engine: str, pdftocairo: str
) -> None:
    """One compile of every file in `todo`, a page to each, and each page an SVG; a compile that makes no page for each file remembers them all as failed."""
    body = "".join(
        f"\\begin{{preview}}\\input{{{Path(rel).relative_to(base).as_posix() if base else rel}}}\\end{{preview}}\n"
        for rel in todo.values()
    )
    doc = f"{preamble}\n\\usepackage[active,tightpage]{{preview}}\n\\begin{{document}}\n{body}\\end{{document}}\n"
    name = under(base, f"{NAME}.tex")
    own.mkdir(cache_dir)
    with tempfile.TemporaryDirectory(prefix="loom-overlays-") as tmp:
        res = compile_document(
            root, base, name, Path(tmp), engine, halt_on_error=False, timeout=300, overlay={name: doc.encode()}
        )
        pages = _pages(res.pdf) if res.pdf is not None else 0
        for i, k in enumerate(todo, start=1):
            made = Path(tmp) / f"{k}.svg"
            if pages == len(todo):
                subprocess.run(
                    [pdftocairo, "-svg", "-f", str(i), "-l", str(i), str(res.pdf), str(made)],
                    capture_output=True,
                    check=False,
                )
            if made.is_file() and made.stat().st_size:
                own.copyfile(made, cache_dir / f"{k}.overlay.svg")
            elif not res.stopped and res.returncode != 124:
                # a run out of time or stopped says nothing of the figure, and is not remembered
                said = res.first_error or f"{pages} pages for {len(todo)} figures"
                own.write_text(cache_dir / f"{k}.overlay.failed", said)


def _pages(pdf: Path) -> int:
    """How many pages `pdf` has, by `pdfinfo`; 0 where it cannot say."""
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo is None:
        return 0
    said = subprocess.run([pdfinfo, str(pdf)], capture_output=True, text=True, errors="replace", check=False).stdout
    m = re.search(r"^Pages:\s+(\d+)", said, re.M)
    return int(m.group(1)) if m else 0
