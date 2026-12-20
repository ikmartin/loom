"""The review copy (`loom.review`): each pending suggestion applied to a copy in loom's cache where Keep would write it, its new text in red, the person's files untouched; one Keep refuses, one overlapping another and one that breaks the compile are left out and named.

The documents are compiled with latexmk as `loom serve` compiles them, in an isolated TeX tree; relloc where a copy is at hand (`test_texreport.paper`).
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import shutil
import threading
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw
import pytest

from conftest import needs_tex, serving
from loom import records, review
from loom.review import _markable
from loom.serve import listen
from loom.tex import Build
from test_serve import _get, _post, _until
from test_texreport import paper

#: A request for the review copy, naming its document.
BODY = b'{"document": "main.tex"}'

DOC = r"""\documentclass{amsart}
\newtheorem{lemma}{Lemma}
\begin{document}
\begin{lemma}\label{first}
Let $x$ be a point of the space.
\begin{align}
  f(x) &= x + 1 \\
  g(x) &= x^2
\end{align}
The first paragraph ends here.

A second paragraph starts here and goes on.
\end{lemma}
\begin{lemma}\label{second}
Every $\alpha^2$ is positive, and nothing more.
Another line so that the end stays below.
\end{lemma}
\begin{lemma}\label{third}
Undefined words come here.
\end{lemma}
\end{document}
"""


def red(pdf: bytes) -> str:
    """The characters `pdf` fills in red, in reading order."""
    out = []
    for page in pdfium.PdfDocument(pdf):
        text = page.get_textpage()
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        for i in range(text.count_chars()):
            raw.FPDFText_GetFillColor(text.raw, i, r, g, b, a)
            if r.value > 200 and g.value < 60 and b.value < 60:
                out.append(chr(raw.FPDFText_GetUnicode(text.raw, i)))
    return "".join(out)


def red_between(pdf: bytes, at: tuple[float, ...]) -> str:
    """The characters `pdf` fills in red on page `at[0]` whose middle lies between `at[1]` and `at[2]`, its top and bottom."""
    page = pdfium.PdfDocument(pdf)[int(at[0]) - 1].get_textpage()
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    out = []
    for i in range(page.count_chars()):
        box = page.get_charbox(i, loose=True)
        raw.FPDFText_GetFillColor(page.raw, i, r, g, b, a)
        if r.value > 200 and g.value < 60 and b.value < 60 and at[2] <= (box[1] + box[3]) / 2 <= at[1]:
            out.append(chr(raw.FPDFText_GetUnicode(page.raw, i)))
    return "".join(out)


def text(pdf: bytes) -> str:
    return "".join(page.get_textpage().get_text_range() for page in pdfium.PdfDocument(pdf))


def digest(folder: Path) -> str:
    """Every file under `folder`, its path and bytes, as one digest."""
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


@pytest.mark.parametrize(
    ("before", "new", "after", "ok"),
    [
        ("Let ", "x be", " a point", True),
        ("\\begin{align}\n  f(x) &= ", "x + 2", " \\\\\n", True),
        ("words \\\\\n  ", "g(x) &= x", "\n\\end{align}", True),
        ("% a comment, ", "words", "\n", False),
        ("see \\ref{lem:", "b", "}", False),
        ("\\begin{", "align*", "}", False),
        ("a ", "{b c", " d", False),
        ("$x", "^2", "$", False),
        ("$", "\\alpha", "^2$", False),
        ("\\mathcal", "{X}", " is", False),
        ("$", "\\mathcal", "{X}$", False),
        ("a ", "  ", " b", False),
    ],
    ids=[
        "prose",
        "display",
        "row",
        "comment",
        "label",
        "environment",
        "braces",
        "opens-on-script",
        "closes-before-script",
        "opens-on-argument",
        "closes-before-argument",
        "blank",
    ],
)
def test_a_new_text_is_marked_only_where_the_marks_leave_it_read_as_it_is(
    before: str, new: str, after: str, ok: bool
) -> None:
    assert _markable(before, new, after) is ok


def quilt_with(tmp_path: Path, source: Path | None = None, main: str = "main.tex") -> tuple[Path, Build]:
    """A quilt holding DOC, or a copy of `source`, compiled once with its records carried."""
    q = tmp_path / "quilt"
    if source is not None:
        shutil.copytree(source, q)
    else:
        q.mkdir()
        (q / main).write_text(DOC, encoding="utf-8")
    build = Build(q, main, carry=records.carry(q, main))
    assert build.compile().ok
    return q, build


def suggest(q: Path, build: Build, statement: int, old: str, new: str) -> str:
    now = records.compiled(build.out, build.document)
    assert now is not None
    return records.file_suggestion(q, build.document, now, str(statement), old, new, by="agent").id


@needs_tex
def test_each_pending_suggestion_is_red_on_a_copy_and_what_cannot_be_shown_is_said(tmp_path: Path) -> None:
    """In a display, across a paragraph's end and across an environment's end, the new text is red; one before a script is applied unmarked; a stale one, one overlapping another and one whose new text breaks the compile are left out; the quilt's bytes, its logs among them, do not change."""
    q, build = quilt_with(tmp_path)
    display = suggest(q, build, 0, "x + 1", "x + y_{\\mathrm{new}}")
    overlap = suggest(q, build, 0, "x + 1", "x + 3")
    paragraph = suggest(q, build, 0, "ends here.\n\nA second", "closes here.\n\nThen a second")
    environment = suggest(q, build, 0, "x^2\n\\end{align}\nThe first", "x^3\n\\end{align}\nThe very first")
    unmarked = suggest(q, build, 1, "\\alpha", "\\beta")
    stale = suggest(q, build, 1, "Another line", "A further line")
    breaks = suggest(q, build, 2, "Undefined words", "\\nosuchcommand words")
    main = q / "main.tex"
    main.write_text(main.read_text(encoding="utf-8").replace("Another line", "Some other line"), encoding="utf-8")
    before = digest(q)

    made = review.build(build)

    assert digest(q) == before
    assert made.pdf is not None and made.failed == ""
    assert made.red == [display, environment, paragraph] and made.unmarked == [unmarked]
    assert {k: why for k, (why, _) in made.left.items()} == {overlap: "overlaps", stale: "stale", breaks: "breaks"}
    assert "Undefined control sequence" in made.left[breaks][1]
    shown = red(made.pdf)
    assert all(w in shown for w in ("new", "closes", "Then", "very")) and "β" not in shown
    assert "β" in text(made.pdf) and "Some other line" in text(made.pdf).replace("\r\n", " ")
    assert not review.folder(build).exists() and review.folder(build).parent == build.folder.parent
    # where each applied one prints: its own red words, and an unmarked one's lines
    assert set(made.at) == {display, environment, paragraph, unmarked}
    assert "new" in red_between(made.pdf, made.at[display]) and "closes" not in red_between(made.pdf, made.at[display])
    assert "very" in red_between(made.pdf, made.at[environment])
    assert all(w in red_between(made.pdf, made.at[paragraph]) for w in ("closes", "Then"))
    page, top, bottom = made.at[unmarked]
    assert page == 1 and top - bottom < 40
    assert len(made.at[display]) == 5 and made.at[display][3] < made.at[display][4]
    assert made.spans[display] == [made.at[display][:3]] and made.spans[unmarked] == [made.at[unmarked]]


@needs_tex
def test_a_suggestion_the_person_is_editing_is_red_on_the_copy_as_they_edited_it(tmp_path: Path) -> None:
    q, build = quilt_with(tmp_path)
    edited = suggest(q, build, 0, "ends here.", "ends right here.")
    other = suggest(q, build, 1, "nothing more.", "nothing else.")
    before = digest(q)
    made = review.build(build, edits={edited: "stops abruptly here."})
    assert made.red == [edited, other] and digest(q) == before
    shown = red(made.pdf or b"")
    assert "abruptly" in shown and "right" not in shown and "else" in shown


@needs_tex
def test_a_new_text_running_onto_later_pages_is_found_on_each(tmp_path: Path) -> None:
    """`spans` holds every page a long new text prints on, in order, its red words between each one's top and bottom; `at` its first."""
    q, build = quilt_with(tmp_path)
    long = suggest(
        q, build, 2, "come here.", "come here. " + "Many more words follow in this place. " * 300 + "The last words."
    )
    made = review.build(build)
    assert made.red == [long]
    pages = [int(p) for p, _, _ in made.spans[long]]
    assert len(pages) >= 2 and pages == list(range(pages[0], pages[0] + len(pages))) and pages[0] == made.at[long][0]
    assert "Many" in red_between(made.pdf or b"", made.spans[long][1]) and "last" in red_between(
        made.pdf or b"", made.spans[long][-1]
    )


@needs_tex
def test_a_breakage_tex_places_outside_every_new_text_is_found_by_halving(tmp_path: Path) -> None:
    """An environment a new text opens and never closes stops TeX at its statement's end: halving finds it, and the rest are red."""
    q, build = quilt_with(tmp_path)
    good = suggest(q, build, 0, "ends here.", "ends right here.")
    broken = suggest(q, build, 1, "nothing more.", "nothing \\begin{center} more.")
    other = suggest(q, build, 2, "come here.", "come just here.")
    made = review.build(build)
    assert made.pdf is not None and made.red == [good, other]
    assert list(made.left) == [broken] and "ended by \\end{lemma}" in made.left[broken][1]


@needs_tex
def test_a_paper_that_does_not_compile_as_it_stands_has_no_review_copy(tmp_path: Path) -> None:
    q, build = quilt_with(tmp_path)
    suggest(q, build, 0, "ends here.", "ends right here.")
    main = q / "main.tex"
    main.write_text(main.read_text(encoding="utf-8").replace("Undefined words", "\\nosuchcommand"), encoding="utf-8")
    made = review.build(build)
    assert made.pdf is None and made.failed.startswith("the paper as it stands does not compile")


@needs_tex
def test_the_review_copy_is_asked_for_from_the_viewer_s_page_alone_and_outdated_by_a_suggestion_or_a_save(
    tmp_path: Path,
) -> None:
    q, build = quilt_with(tmp_path)
    session = serving(build, poll=0.05, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        state = _until(session, lambda s: s["pdf"] is not None and not s["compiling"], timeout=60)
        s = suggest(q, build, 0, "ends here.", "ends right here.")
        state = _until(session, lambda x: x["review"] > state["review"])
        own = f"http://127.0.0.1:{port}"
        assert _post(port, "/api/review", BODY, "http://attacker.example")[0] == 403
        assert _post(port, "/api/review", BODY, own, site=None)[0] == 403
        assert _get(port, "/api/review")[0] == 404
        status, headers, body = _post_with_headers(port, own)
        said = json.loads(headers["X-Loom-Review"])
        assert status == 200 and body.startswith(b"%PDF") and "right" in red(body)
        assert {k: v for k, v in said.items() if k not in ("at", "spans")} == {
            "basis": state["review"],
            "red": [s],
            "unmarked": [],
            "left": [],
        }
        assert list(said["at"]) == [s] and "right" in red_between(body, tuple(said["at"][s]))
        assert said["spans"] == {s: [said["at"][s][:3]]}
        assert not review.folder(build).exists()
        assert _post(port, "/api/review", b'{"document": "main.tex", "edits": {"x": 3}}', own)[0] == 400
        edited = json.dumps({"document": "main.tex", "edits": {s: "ends abruptly here."}}).encode()
        assert "abruptly" in red(_post_with_headers(port, own, edited)[2])
        suggest(q, build, 1, "nothing more.", "nothing else.")
        state = _until(session, lambda x: x["review"] > said["basis"])
        (q / "main.tex").write_text(DOC.replace("goes on", "goes further"), encoding="utf-8")
        _until(session, lambda x: x["review"] > state["review"])
    finally:
        server.shutdown()
        session.stop()


def _post_with_headers(port: int, origin: str, body: bytes = BODY) -> tuple[int, dict[str, str], bytes]:
    """A POST to `/api/review` as the viewer's page sends it, with the answer's headers."""
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    headers = {"Host": f"127.0.0.1:{port}", "Origin": origin, "Sec-Fetch-Site": "same-origin"}
    conn.request("POST", "/api/review", body=body, headers={**headers, "Content-Type": "application/json"})
    res = conn.getresponse()
    out = res.status, dict(res.getheaders()), res.read()
    conn.close()
    return out


@needs_tex
def test_on_relloc_three_pending_suggestions_one_in_a_display_are_red(tmp_path: Path) -> None:
    source = paper("relloc")
    if source is None:
        pytest.skip("no copy of relloc")
    q, build = quilt_with(tmp_path, source, "draft3.tex")
    now = records.compiled(build.out, "draft3.tex")
    assert now is not None
    at = {r.label: i for i, r in enumerate(now.results) if r.label}
    shown = [
        suggest(
            q,
            build,
            at["thm:main-localization-formula"],
            "\\quad \\in A^T_*(M^T),",
            "\\qquad \\in A^T_*(M^T_{\\mathrm{fix}}),",
        ),
        suggest(
            q,
            build,
            at["lem:torus-actions-are-nice"],
            "split torus over \\(S\\)",
            "split torus of rank \\(r\\) over \\(S\\)",
        ),
        suggest(q, build, at["prop:condition-for-monomorphism"], "is a monomorphism.", "is a monomorphism of stacks."),
    ]
    stale = suggest(
        q,
        build,
        at["lem:fixed-stack-parameterizes-splittings"],
        "parameterizes sections of",
        "parametrizes sections of",
    )
    main = q / "draft3.tex"
    main.write_text(
        main.read_text(encoding="utf-8").replace("parameterizes sections of", "classifies sections of"),
        encoding="utf-8",
    )
    before = digest(q)
    made = review.build(build)
    assert digest(q) == before
    assert made.pdf is not None and sorted(made.red) == sorted(shown) and list(made.left) == [stale]
    assert all(w in red(made.pdf) for w in ("fix", "rank", "of stacks"))
