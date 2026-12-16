"""Where the person is reading in loom's viewer, for an agent to ask: the viewer posts its place to `loom serve`, which holds it in memory alone and forgets it when it stops, and `loom here` asks the server for it.

The server leaves its port in loom's cache, under a name made from the quilt's path (`announce`), so a command finds it without writing into the quilt; it answers only a request addressed to its own name that no other site's page sent. A crop of the region is handed to the agent: written outside the quilt on the shell, or into the folder `loom mcp` names in `HANDOVER`, from which the server returns it as an image and deletes it.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import socket
import struct
import tempfile
import urllib.request
import zlib
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from loom import fence, pdfmap

#: The folder `loom mcp` names to a command it runs, for a file the command hands the agent; its files are the agent's, returned and deleted after the call.
HANDOVER = "LOOM_HANDOVER"
#: The most characters of selected words kept.
SELECTED = 2000
#: Pixels of the crop to a PDF point.
SCALE = 2.0


def key(quilt: Path) -> str:
    """The quilt's name in loom's cache, made from its path."""
    return hashlib.sha256(str(quilt.resolve()).encode()).hexdigest()[:12]


def announce(quilt: Path, port: int) -> Path:
    """Say in loom's cache that this process serves `quilt` on `port`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    port : int
        The port its server is bound to.

    Returns
    -------
    Path
        The file that says so, which `withdraw` removes.
    """
    path = fence.cache_dir() / "serving" / f"{key(quilt)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"quilt": str(quilt.resolve()), "port": port, "pid": os.getpid()}), encoding="utf-8")
    return path


def withdraw(path: Path) -> None:
    """Remove what `announce` wrote, unless another server of the quilt has written over it since."""
    with contextlib.suppress(OSError, ValueError):
        if json.loads(path.read_text(encoding="utf-8")).get("pid") == os.getpid():
            path.unlink()


def ask(quilt: Path, crop: bool = False) -> dict[str, Any] | None:
    """Where the person is reading, as the server of `quilt` answers `/api/here`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    crop : bool, default False
        Ask for the crop too, as base64 PNG under `crop`.

    Returns
    -------
    dict or None
        The server's answer; None where nothing serves the quilt, or what answers on its port serves another.
    """
    try:
        said = json.loads((fence.cache_dir() / "serving" / f"{key(quilt)}.json").read_text(encoding="utf-8"))
        port = int(said["port"])
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
        url = f"http://127.0.0.1:{port}/api/here" + ("?crop=1" if crop else "")
        with urllib.request.urlopen(url, timeout=10) as answer:
            got = json.loads(answer.read())
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return got if isinstance(got, dict) and got.get("quilt") == str(quilt.resolve()) else None


def has_open(quilt: Path) -> tuple[list[str], str | None]:
    """The documents the person has open in tabs, and the one on screen, the pane last used before the one beside it, which may be another file, None for none; nothing open where nothing serves the quilt."""
    got = ask(quilt) or {}
    docs = (got.get("place") or {}).get("view") == "docs"
    return got.get("open", []), (got.get("document") or got.get("beside")) if docs else None


def place(asked: dict[str, Any]) -> dict[str, Any]:
    """The place a viewer posted, keeping only what loom reads, each of its kind.

    `view` is the view on screen, `opened` the file of Docs' tab shown, in the pane last used where two stand side by side, a document or another, or the library's work it holds, by its name and id (None for no tab open), `verbatim` whether its source shows, `v` the version of the document's PDF on screen, `top` and `bottom` the points at the edges of the view (page, and height in PDF points from the page's foot), `selection` selected words on that PDF with a point in them and their box (left, bottom, right, top), and `passage` words selected on a file's page or source, with the file and its first and last lines (the last None for the file's end). Raises ValueError or TypeError on a field of the wrong kind.
    """

    def point(p: Any) -> dict[str, Any] | None:
        return None if p is None else {"page": int(p["page"]), "y": float(p["y"])}

    sel, words = asked.get("selection"), asked.get("passage")
    out = {
        "view": str(asked.get("view", "docs")),
        "opened": None if asked.get("opened") is None else str(asked["opened"]),
        "verbatim": bool(asked.get("verbatim")),
        "v": None if asked.get("v") is None else int(asked["v"]),
        "top": point(asked.get("top")),
        "bottom": point(asked.get("bottom")),
        "selection": None,
        "passage": None,
    }
    if sel is not None:
        box = [float(v) for v in sel["box"]]
        if len(box) != 4:
            raise ValueError("a box has four sides")
        out["selection"] = {**point(sel), "x": float(sel["x"]), "text": str(sel["text"])[:SELECTED], "box": box}  # type: ignore[dict-item]
    if words is not None:
        first, last = words["lines"]
        lines = [int(first), None if last is None else int(last)]
        out["passage"] = {"file": str(words["file"]), "text": str(words["text"])[:SELECTED], "lines": lines}
    return out


def crop(pdf: bytes, page: int, box: tuple[float, float, float, float]) -> bytes | None:
    """A PNG of a region of a PDF's page.

    Parameters
    ----------
    pdf : bytes
        The PDF.
    page : int
        The page, counted from 1.
    box : tuple of float
        Left, bottom, right and top, in PDF points from the page's lower left; clipped to the page.

    Returns
    -------
    bytes or None
        RGB at `SCALE` pixels a point; None where the page is not there or the region holds none of it.
    """
    with pdfmap.PDFIUM:
        try:
            doc = pdfium.PdfDocument(pdf)
        except pdfium.PdfiumError:
            return None
        try:
            if not 1 <= page <= len(doc):
                return None
            p = doc[page - 1]
            w, h = p.get_size()
            left, bottom, right, top = max(0.0, box[0]), max(0.0, box[1]), min(w, box[2]), min(h, box[3])
            if right - left < 1 or top - bottom < 1:
                return None
            bitmap = p.render(scale=SCALE, crop=(left, bottom, w - right, h - top), rev_byteorder=True)
            width, height, stride, n = bitmap.width, bitmap.height, bitmap.stride, bitmap.n_channels
            buffer = bytes(bitmap.buffer)
        finally:
            doc.close()
    if n != 3:
        return None
    rows = b"".join(b"\x00" + buffer[i * stride : i * stride + 3 * width] for i in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b"")


def said(got: dict[str, Any], quilt: Path) -> list[str]:
    """`loom here`'s lines for the server's answer (`ask`), its crop handed over (`hand`)."""
    p, doc = got.get("place"), got.get("document")
    reading = doc if p and p["view"] == "docs" else None
    beside = got.get("beside") if p and p["view"] == "docs" else None
    others = [d for d in got.get("open", []) if d not in (reading, beside)]
    also = [f"On screen beside it: {beside}."] if beside else []
    also += [f"Also open in {'a tab' if len(others) == 1 else 'tabs'}: {', '.join(others)}."] if others else []
    if p is None:
        none = "loom serve is running, but no viewer has said where the person is reading"
        return [f"{none}.", *also] if others else [f"{none}: its page is not open."]
    ago = f" (as the viewer said {p['age']} s ago)" if p["age"] >= 10 else ""
    if p["view"] != "docs":
        return [f"The person is in loom's {p['view'].capitalize()} view, reading no document{ago}.", *also]
    if p["opened"] is None:
        return [f"The person is in loom's Docs view with no file open{ago}.", *also]
    if "page" not in p:
        lines = [
            f"The person has {p['opened']} open in loom's viewer{', as its source' if p['verbatim'] else ''}{ago}."
        ]
        if words := p.get("passage"):
            first, last = words["lines"]
            at = f"{words['file']}:{first}" + (f"–{last}" if last != first else "")
            lines += [f'Selected: "{words["text"]}", on {at}, whose source is:', words["quote"]]
        return lines + also
    seen = "; ".join(f"{s['head']} ({s['file']}:{s['lines'][0]}–{s['lines'][1]})" for s in p["seen"])
    lines = [
        f"The person is reading {doc} in loom's viewer, page {p['page']}{ago}.",
        f"In view: {seen or 'no result or proof'}.",
    ]
    if sel := p.get("selection"):
        on = f", in {sel['head']}" if sel["head"] else ""
        lines.append(f'Selected: "{sel["text"]}"{on}' + (f", whose source is: {sel['quote']}" if sel["quote"] else "."))
    if got.get("crop"):
        path = hand(base64.b64decode(got["crop"]), quilt)
        lines.append("A crop of the region is " + ("attached." if os.environ.get(HANDOVER) else f"at {path}."))
    return lines + also


def hand(png: bytes, quilt: Path) -> Path:
    """Hand a crop to the agent, never in the quilt: into `HANDOVER`'s folder where `loom mcp` names one, else one file per quilt in loom's cache, written over by the next.

    Parameters
    ----------
    png : bytes
        The crop.
    quilt : Path
        The quilt's folder.

    Returns
    -------
    Path
        Where the crop is.
    """
    folder = Path(os.environ.get(HANDOVER) or fence.cache_dir() / "here")
    if folder.resolve().is_relative_to(quilt.resolve()):  # a cache set inside the quilt
        folder = Path(tempfile.gettempdir()) / "loom-here"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{key(quilt)}.png"
    path.write_bytes(png)
    return path
