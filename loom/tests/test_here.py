"""Where the person is reading (`loom.here`, `/api/here`, `loom here`): the viewer's place, held by the server in memory alone, read back against the last good compile by the heads the PDF prints, the selected words with their source and a crop handed outside the quilt; and refused to another site's page and to a name rebound to this machine.

The compile is test_pdfmap's, written by hand: a one-page PDF whose lines stand where its report places two lemmas.
"""

# ruff: noqa: F811 -- out, a fixture of test_pdfmap, is imported and then named by the tests that take it
from __future__ import annotations

import http.client
import json
import struct
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import serving
from loom import here
from loom.cli import main
from loom.serve import listen
from test_pdfmap import Served, out, selected  # noqa: F401 -- out is a fixture
from test_serve import _post


def _get(port: int, path: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}", **(headers or {})})
    res = conn.getresponse()
    got = res.status, res.read()
    conn.close()
    return got


@pytest.fixture
def served(out: Path) -> Iterator[tuple[Path, int]]:
    """The quilt of `out` served on a free port, announced as `loom serve` announces it."""
    session = serving(Served(out), poll=0.05, look=0.05)
    session.start()
    server = listen(session, out, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    announced = here.announce(out.parent / "quilt", server.server_address[1])
    try:
        yield out.parent / "quilt", server.server_address[1]
    finally:
        here.withdraw(announced)
        server.shutdown()
        server.server_close()
        session.stop()


def _place(port: int, place: dict[str, object]) -> int:
    """Post a place as the one viewer, whose documents on screen go with it; the status."""
    own, shown = f"http://127.0.0.1:{port}", "&shown=main.tex" if place.get("opened") == "main.tex" else ""
    assert (
        _get(
            port, f"/api/state?viewer=v&said=9&open=main.tex{shown}", {"Sec-Fetch-Site": "same-origin", "Origin": own}
        )[0]
        == 200
    )
    return _post(port, "/api/here", json.dumps({**place, "viewer": "v"}).encode(), own)[0]


def said(quilt: Path, **env: str) -> tuple[int, list[str], str]:
    done = CliRunner(env=env).invoke(main, ["here", "--quilt", str(quilt)])
    return done.exit_code, done.stdout.splitlines(), done.stderr


def size(png: bytes) -> tuple[int, int]:
    """A PNG's width and height in pixels, each to the nearest four, since TeX's scaled points round the text block's edges."""
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and png[12:16] == b"IHDR"
    width, height = struct.unpack(">II", png[16:24])
    return 4 * round(width / 4), 4 * round(height / 4)


def test_the_viewer_s_place_is_read_back_by_name_with_its_selection_s_source_and_a_crop_outside_the_quilt(
    served: tuple[Path, int],
    out: Path,
    isolated_home: Path,
    tmp_path: Path,
) -> None:
    quilt, port = served
    assert said(quilt)[:2] == (0, ["loom serve is running, but no viewer has said where the person is reading.", "Also open in a tab: main.tex."])  # fmt: skip
    x, y, text = selected(out, "an even", "cycle", "contains")
    sel = {"page": 1, "x": x, "y": y, "text": text, "box": [72, 684, 140, 696]}
    place = {
        "view": "docs",
        "opened": "main.tex",
        "v": 1,
        "top": {"page": 1, "y": 710},
        "bottom": {"page": 1, "y": 670},
        "selection": sel,
    }
    assert _place(port, place) == 204
    code, lines, _ = said(quilt)
    assert code == 0 and lines[:3] == [
        "The person is reading main.tex in loom's viewer, page 1.",
        "In view: Lemma 1 (main.tex:5–7).",
        'Selected: "an even cycle", in Lemma 1, whose source is: an even cycle',
    ]
    crop = Path(lines[3].removeprefix("A crop of the region is at ").removesuffix("."))
    assert size(crop.read_bytes()) == (
        2 * (468 + 24),
        2 * (12 + 48),
    )  # the text block's width, the selection's lines and a margin
    assert not crop.resolve().is_relative_to(quilt) and sorted(p.name for p in quilt.iterdir()) == ["main.tex"]

    handover = tmp_path / "handover"
    code, lines, _ = said(quilt, **{here.HANDOVER: str(handover)})  # as loom mcp runs it
    assert lines[3] == "A crop of the region is attached." and [p.suffix for p in handover.iterdir()] == [".png"]

    lower = {
        "view": "docs",
        "opened": "main.tex",
        "v": 1,
        "top": {"page": 1, "y": 690},
        "bottom": {"page": 2, "y": 700},
        "selection": None,
    }
    assert _place(port, lower) == 204
    code, lines, _ = said(quilt)
    assert lines[1] == "In view: Lemma 1 (main.tex:5–7); Lemma 2 (main.tex:8–12)." and len(lines) == 3
    assert size(Path(lines[2].removeprefix("A crop of the region is at ").removesuffix(".")).read_bytes()) == (2 * 612, 2 * 560)  # fmt: skip
    for view, words in (
        ({"view": "review"}, "The person is in loom's Review view, reading no document."),
        ({"view": "docs", "opened": "notes/a.md"}, "The person has notes/a.md open in loom's viewer."),
        (
            {"view": "docs", "opened": "Smith 2024 (q-0001-ref in the library)"},
            "The person has Smith 2024 (q-0001-ref in the library) open in loom's viewer.",
        ),  # fmt: skip
        ({"view": "docs"}, "The person is in loom's Docs view with no file open."),
    ):
        assert _place(port, view) == 204
        assert said(quilt)[1] == [words, "Also open in a tab: main.tex."]
    assert not any(b"an even cycle" in p.read_bytes() for p in isolated_home.rglob("*") if p.is_file())


def test_words_selected_on_a_note_s_page_or_source_are_said_with_its_file_and_the_lines_they_stand_on(
    served: tuple[Path, int],
) -> None:
    quilt, port = served
    (quilt / "notes").mkdir()
    (quilt / "notes" / "a.md").write_text(
        "# A note\n\nLet $x^2 = y$ hold,\nfor every $y$.\n\n\nNext.\n", encoding="utf-8"
    )
    (quilt / ".secret.txt").write_text("not served\n", encoding="utf-8")
    (quilt / "run.py").write_bytes(b"a = 1\r\n\x0c\r\nb = 2\r\n")
    # the page's paragraph, from its line up to the line before the next block
    rendered = {"file": "notes/a.md", "text": "Let x2=y hold, for", "lines": [3, 6]}
    place = {"view": "docs", "opened": "notes/a.md", "passage": rendered}
    assert _place(port, place) == 204
    assert said(quilt)[:2] == (
        0,
        [
            "The person has notes/a.md open in loom's viewer.",
            'Selected: "Let x2=y hold, for", on notes/a.md:3–4, whose source is:',
            "Let $x^2 = y$ hold,",
            "for every $y$.",
            "Also open in a tab: main.tex.",
        ],
    )
    verbatim = {**place, "verbatim": True, "passage": {"file": "notes/a.md", "text": "Next.", "lines": [7, None]}}
    assert _place(port, verbatim) == 204
    assert said(quilt)[1][1:] == [
        'Selected: "Next.", on notes/a.md:7, whose source is:',
        "Next.",
        "Also open in a tab: main.tex.",
    ]
    # any text file's, its lines counted as the viewer numbers them, a form feed ending none
    code = {**place, "verbatim": True, "passage": {"file": "run.py", "text": "b", "lines": [3, 3]}}
    assert _place(port, code) == 204
    assert said(quilt)[1][1:3] == ['Selected: "b", on run.py:3, whose source is:', "b = 2"]
    unlisted = {**place, "passage": {"file": ".secret.txt", "text": "not", "lines": [1, 1]}}
    assert _place(port, unlisted) == 204
    assert said(quilt)[1] == ["The person has notes/a.md open in loom's viewer.", "Also open in a tab: main.tex."]


def test_another_site_s_page_and_a_rebound_name_neither_read_nor_set_the_place(served: tuple[Path, int]) -> None:
    quilt, port = served
    own = f"http://127.0.0.1:{port}"
    place = {
        "view": "docs",
        "opened": "main.tex",
        "v": 1,
        "top": {"page": 1, "y": 710},
        "bottom": None,
        "selection": None,
    }
    assert _place(port, place) == 204
    assert json.loads(_get(port, "/api/here")[1])["place"]["page"] == 1  # a command, which sends neither header
    assert _get(port, "/api/here", {"Sec-Fetch-Site": "same-origin", "Origin": own})[0] == 200  # the viewer's own page
    for headers in (
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site", "Origin": "http://localhost:3000"},
        {"Origin": "http://attacker.example"},
        {"Host": "attacker.example"},
    ):
        assert _get(port, "/api/here?crop=1", headers)[0] == 403, headers
    moved = json.dumps({**place, "top": {"page": 1, "y": 600}}).encode()
    for origin, site in ((None, None), ("http://attacker.example", "cross-site"), (own, "same-site")):
        assert _post(port, "/api/here", moved, origin, site=site)[0] == 403
    assert _post(port, "/api/here", json.dumps({"top": {"page": "one"}}).encode(), own)[0] == 400
    assert json.loads(_get(port, "/api/here")[1])["place"]["page"] == 1


def test_a_quilt_nothing_serves_says_so_and_a_server_that_stopped_has_withdrawn(out: Path) -> None:
    quilt = out.parent / "quilt"
    code, _, err = said(quilt)
    assert code == 1 and err.startswith("Nothing serves this quilt")
    announced = here.announce(quilt, 1)  # a port nothing listens on, as one a server that died held
    assert here.ask(quilt) is None and said(quilt)[0] == 1
    here.withdraw(announced)
    assert not announced.exists()
