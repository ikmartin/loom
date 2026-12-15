"""A checkbox in a Markdown or Org file: drawn where a list item begins with one, and a click writes its mark in the person's file, that one character and no other byte (P7), refused where the file is no longer the one drawn, and taken only from the viewer's own page."""

from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from conftest import unplaced
from loom import door, files, markup, org
from loom.serve import Session, listen
from test_serve import _post

needs_emacs = pytest.mark.skipif(org.emacs() is None, reason="no Emacs on this machine")

MARKDOWN = """\
---
title: a [ ] plan
---
# Plan

- [ ] open, with $x^2$ and é
- [x] done
  - [ ] nested
  - [X] nested, done
- not [ ] first
- [ ]() a link
- [x]closed up

1. [ ] numbered
2. - [x] a list in a list

> - [ ] quoted

* [ ] a loose one

  its second paragraph

- # [ ] a heading
- `[ ]` in code

[ ] a paragraph

```
- [ ] fenced
```

    - [ ] indented

<input type="checkbox" data-box="6">
"""
ORG = """\
:PROPERTIES:
:ID: aaaa-0001
:END:
#+title: Plan

- [-] half
  - [X] done, $x^2$
  - [ ] open
- [ ] a tag :: its words
- not [ ] first
5. [@5] [ ] numbered

#+transclude: [[id:bbbb-0002][the other]]

#+begin_example
- [ ] an example
#+end_example

=- [ ] verbatim=

#+INCLUDE: "part.org"

#+begin_export html
<input type="checkbox" data-box="8">loombox0o8e
#+end_export
"""


def render(q: Path, rel: str) -> markup.Page:
    return markup.render(q, rel, files.walk(q, set()).files)


def drawn(page: markup.Page) -> list[str]:
    """The checkboxes of a page, each by its attributes."""
    return re.findall(r'<input type="checkbox" ([^>]*)>', page.html or "")


def line(text: str, words: str) -> int:
    return next(i for i, at in enumerate(text.splitlines(), 1) if words in at)


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    q = tmp_path / "quilt"
    (q / "notes").mkdir(parents=True)
    (q / "notes/a.md").write_bytes(MARKDOWN.encode())
    (q / "notes/crlf.md").write_bytes(MARKDOWN.replace("\n", "\r\n").encode())
    (q / "notes/a.org").write_bytes(ORG.encode())
    (q / "notes/b.org").write_bytes(b":PROPERTIES:\n:ID: bbbb-0002\n:END:\n\n- [ ] another note's\n")
    (q / "notes/part.org").write_bytes(b"- [X] an included note's\n")
    return q


def ticked(q: Path, rel: str, words: str, checked: bool) -> tuple[bytes, bytes]:
    """The file before and after a click on the box whose line holds `words`."""
    before, page = (q / rel).read_bytes(), render(q, rel)
    n = line(before.decode(), words)
    now = markup.tick(q, rel, files.walk(q, set()).files, page.digest, n, checked)
    after = (q / rel).read_bytes()
    assert now == door.digest(after) == render(q, rel).digest
    return before, after


def differs(before: bytes, after: bytes) -> list[tuple[str, str]]:
    """What each byte that changed was and is, the two files one length."""
    assert len(before) == len(after)
    return [(chr(a), chr(b)) for a, b in zip(before, after, strict=True) if a != b]


def test_a_markdown_item_that_begins_with_a_box_is_drawn_with_one_and_code_headings_and_raw_html_are_not(quilt: Path) -> None:  # fmt: skip
    page = render(quilt, "notes/a.md")
    boxes = {"open": "", "done": " checked", "nested": "", "nested, done": " checked", "numbered": ""}
    boxes |= {"a list in a list": " checked", "quoted": "", "a loose one": ""}
    assert drawn(page) == [f'data-box="{line(MARKDOWN, "] " + w)}"{on}' for w, on in boxes.items()]
    html = unplaced(page.html)
    for words in ("- [ ] fenced", "- [ ] indented", "<code>[ ]</code>", "not [ ] first", "[ ] a heading", "<p data-line=\"26\">[ ] a paragraph"):  # fmt: skip
        assert words in html, words
    assert '&lt;input type="checkbox" data-box="6"&gt;' in html and "loombox" not in html
    assert unplaced(render(quilt, "notes/crlf.md").html) == html


@pytest.mark.parametrize("rel", ["notes/a.md", "notes/crlf.md"])
def test_a_click_changes_the_mark_s_one_character_of_a_markdown_file_and_no_other_byte(quilt: Path, rel: str) -> None:
    for words in ("] open", "] nested", "] numbered", "] quoted", "] a loose one"):
        before, after = ticked(quilt, rel, words, True)
        assert differs(before, after) == [(" ", "x")]
        n = line(before.decode(), words) - 1
        was, now = before.split(b"\n"), after.split(b"\n")
        assert was[:n] + was[n + 1 :] == now[:n] + now[n + 1 :] and now[n] == was[n].replace(b"[ ]", b"[x]")
        assert differs(after, ticked(quilt, rel, words, False)[1]) == [("x", " ")]
    assert differs(*ticked(quilt, rel, "] nested, done", False)) == [("X", " ")]
    acts = [a for a in door.acts(quilt) if a.kind == "mark"]
    assert len(acts) == 11 and {a.state for a in acts} == {"done"} and acts[0].file == rel


@needs_emacs
def test_an_org_item_s_box_is_drawn_and_written_its_half_done_one_drawn_alone_and_another_file_s_left(quilt: Path) -> None:  # fmt: skip
    page = render(quilt, "notes/a.org")
    assert page.refused == [] and drawn(page) == [
        "data-half",
        f'data-box="{line(ORG, "] done")}" checked',
        f'data-box="{line(ORG, "] open")}"',
        f'data-box="{line(ORG, "] a tag")}"',
        f'data-box="{line(ORG, "] numbered")}"',
        "data-away",
        "data-away checked",
    ]
    html = unplaced(page.html)
    assert "- [ ] an example" in html and "<code>- [ ] verbatim</code>" in html and "loombox0o8e" in html
    assert not re.search(r'class="m-(?:on|off|trans)"', html)
    other = (quilt / "notes/b.org").read_bytes()
    for words in ("] open", "] a tag", "] numbered"):
        assert differs(*ticked(quilt, "notes/a.org", words, True)) == [(" ", "X")]
    assert differs(*ticked(quilt, "notes/a.org", "] done", False)) == [("X", " ")]
    for words in ("] half", "#+transclude", "] an example", "data-box"):
        with pytest.raises(door.Changed):
            ticked(quilt, "notes/a.org", words, True)
    assert (quilt / "notes/b.org").read_bytes() == other


@pytest.mark.parametrize("rel", ["notes/bom.md", pytest.param("notes/bom.org", marks=needs_emacs)])
def test_a_box_on_the_first_line_after_a_byte_order_mark_is_drawn_and_written(quilt: Path, rel: str) -> None:
    (quilt / rel).write_bytes(b"\xef\xbb\xbf- [ ] one\n- [ ] two\n")
    assert drawn(render(quilt, rel)) == ['data-box="1"', 'data-box="2"']
    mark = "X" if rel.endswith(".org") else "x"
    for words in ("] one", "] two"):
        assert differs(*ticked(quilt, rel, words, True)) == [(" ", mark)]
    assert (quilt / rel).read_bytes() == f"\ufeff- [{mark}] one\n- [{mark}] two\n".encode()


def test_a_file_changed_since_it_was_drawn_is_refused_whole_and_a_line_with_no_box_or_a_read_only_file_too(quilt: Path) -> None:  # fmt: skip
    path, listed = quilt / "notes/a.md", files.walk(quilt, set()).files
    page = render(quilt, "notes/a.md")
    n = line(MARKDOWN, "] open")
    for wrong in (line(MARKDOWN, "fenced"), line(MARKDOWN, "# Plan"), 0, -1, 999):
        with pytest.raises(door.Changed):
            markup.tick(quilt, "notes/a.md", listed, page.digest, wrong, True)
    edited = MARKDOWN.replace("# Plan", "# The plan").encode()  # the box still stands on its line
    path.write_bytes(edited)
    with pytest.raises(door.Changed, match="changed since this page was drawn"):
        markup.tick(quilt, "notes/a.md", listed, page.digest, n, True)
    assert path.read_bytes() == edited
    path.chmod(0o444)
    with pytest.raises(door.Refused, match="read-only"):
        markup.tick(quilt, "notes/a.md", listed, render(quilt, "notes/a.md").digest, n, True)
    assert path.read_bytes() == edited and not door.acts(quilt)


@pytest.fixture
def port(quilt: Path) -> Iterator[int]:
    server = listen(Session(quilt), quilt, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def test_the_server_takes_a_click_from_its_own_page_alone_on_a_listed_note_alone(
    quilt: Path, port: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own, path = f"http://127.0.0.1:{port}", quilt / "notes/a.md"
    outside = tmp_path / "outside.md"
    for at in (outside, quilt / ".hidden.md", quilt / "plain.txt"):
        at.write_text("- [ ] one\n", encoding="utf-8")
    (quilt / "notes/out.md").symlink_to(outside)
    asked = {"path": "notes/a.md", "digest": render(quilt, "notes/a.md").digest, "line": line(MARKDOWN, "] open"), "checked": True}  # fmt: skip

    def post(origin: str | None = own, site: str | None = "same-origin", **change: object) -> tuple[int, dict[str, str]]:  # fmt: skip
        status, body = _post(port, "/api/box", json.dumps({**asked, **change}).encode(), origin, site=site)
        return status, json.loads(body or b"{}")

    for origin, site in ((None, None), ("http://attacker.example", "cross-site"), (own, None), (own, "cross-site")):
        assert post(origin, site)[0] == 403
    digest = door.digest(b"- [ ] one\n")
    for rel in ("../outside.md", str(outside), "notes/out.md", ".hidden.md", "plain.txt", "notes/none.md"):
        assert post(path=rel, digest=digest, line=1)[0] == 404, rel
    for wrong in ({"line": "6"}, {"line": True}, {"checked": 1}, {"path": 3}, {"digest": None}):
        assert post(**wrong)[0] == 400, wrong
    assert path.read_bytes() == MARKDOWN.encode() and outside.read_text(encoding="utf-8") == "- [ ] one\n"

    status, said = post()
    assert status == 200 and path.read_bytes() == MARKDOWN.replace("- [ ] open", "- [x] open").encode()
    assert post()[1]["error"] == "changed"  # drawn before the click
    assert post(digest=said["digest"], checked=False)[0] == 200 and path.read_bytes() == MARKDOWN.encode()
    real = os.fsync

    def save_meanwhile(fd: int) -> None:
        real(fd)
        path.write_bytes(MARKDOWN.encode() + b"saved\n")

    with monkeypatch.context() as patched:
        patched.setattr(os, "fsync", save_meanwhile)
        assert post()[1]["error"] == "changed"  # while loom wrote it
    assert path.read_bytes() == MARKDOWN.encode() + b"saved\n"
    path.write_bytes(MARKDOWN.encode())
    path.chmod(0o444)
    status, said = post()
    assert (status, said["error"], said["message"]) == (409, "refused", "notes/a.md is read-only")
