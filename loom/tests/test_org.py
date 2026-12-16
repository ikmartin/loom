"""Org notes rendered through Emacs's own exporter: theorem blocks, ids, citations and transclusions resolved from the quilt, no code block or macro run, nothing outside the quilt read, every page cached by what it is made from, and Verbatim where there is no Emacs."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import unplaced
from loom import fence, files, markup, org

needs_emacs = pytest.mark.skipif(org.emacs() is None, reason="no Emacs on this machine")
on_macos = pytest.mark.skipif(
    sys.platform != "darwin", reason="the fence is Apple's sandbox-exec, which only macOS has"
)
fence_up = pytest.mark.skipif(fence.state() is not None, reason="the fence is not up here")

NOTE = """\
:PROPERTIES:
:ID: AAAA-0001
:END:
#+title: Note A
#+SETUPFILE: ../../outside/setup.org
#+SETUPFILE: https://example.org/setup.org
#+OPTIONS: tex:dvipng toc:t
#+cite_export: csl
#+MACRO: run (eval (progn (with-temp-file "{ran}/macro" (insert "x")) "ran"))

A link to [[id:bbbb-0002][the other note]], a bare one to [[id:bbbb-0003]], an unknown [[id:dead-beef][ghost]], and [cite:@lab, p. 3] with {{{run}}} and \\(x^2\\).

* Results
\\begin{theorem}
Every $a_{i}$ is fine.
\\end{theorem}

#+transclude: [[id:cccc-0004][the lemma]]

#+begin_src emacs-lisp :exports results :results silent
(with-temp-file "{ran}/babel" (insert "x"))
#+end_src

#+INCLUDE: "part.org"
#+INCLUDE: "../../outside/secret.org"

#+begin_export html
<script>alert(1)</script><p onclick="go()">raw</p>
#+end_export

[[file:../../outside/secret.org][outside]] and [[file:b.org][inside]].
"""


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    q = tmp_path / "quilt"
    (q / "notes").mkdir(parents=True)
    (q / "refs").mkdir()
    (tmp_path / "outside").mkdir()
    (tmp_path / "ran").mkdir()
    (tmp_path / "outside/secret.org").write_text("SECRET words\n", encoding="utf-8")
    (tmp_path / "outside/setup.org").write_text("#+MACRO: leak SECRET macro\n", encoding="utf-8")
    (q / "notes/a.org").write_text(NOTE.replace("{ran}", str(tmp_path / "ran")), encoding="utf-8")
    (q / "notes/b.org").write_text(
        ":PROPERTIES:\n:ID: BBBB-0002\n:END:\n#+title: Note B\n\n* A heading\n:PROPERTIES:\n:ID: bbbb-0003\n:END:\nB's words.\n",
        encoding="utf-8",
    )
    (q / "notes/c.org").write_text(
        ":PROPERTIES:\n:ID: cccc-0004\n:END:\n#+title: Lemma C\n\nTranscluded words.\n", encoding="utf-8"
    )
    (q / "notes/part.org").write_text("Included words.\n", encoding="utf-8")
    (q / "refs/lab.org").write_text(
        "#+title: A reference\n#+citekey: lab\n#+citelabel: Lab20\n\nThe work.\n", encoding="utf-8"
    )
    return q


def render(q: Path, rel: str = "notes/a.org") -> markup.Page:
    return markup.render(q, rel, files.walk(q, set()).files)


@needs_emacs
def test_a_link_to_a_pdf_keeps_its_page(quilt: Path) -> None:
    (quilt / "refs/b.pdf").write_bytes(b"%PDF")
    (quilt / "notes/d.org").write_text(
        "[[file:../refs/b.pdf#page=13][one]] [[../refs/b.pdf#page=13]]\n", encoding="utf-8"
    )
    html = render(quilt, "notes/d.org").html or ""
    assert html.count('data-path="refs/b.pdf" data-fragment="page=13"') == 2


@needs_emacs
def test_a_link_to_an_html_file_keeps_its_query_and_fragment(quilt: Path) -> None:
    (quilt / "notes/w.html").write_text("<p>", encoding="utf-8")
    (quilt / "notes/d.org").write_text("[[file:w.html?k=1&m=2#top][one]] [[./w.html::#two][two]]\n", encoding="utf-8")
    html = render(quilt, "notes/d.org").html or ""
    assert 'data-path="notes/w.html" data-state="?k=1&amp;m=2#top"' in html
    assert 'data-path="notes/w.html" data-state="#two"' in html


@needs_emacs
def test_a_link_to_a_line_of_a_file_names_the_line(quilt: Path) -> None:
    (quilt / "notes/run.py").write_text("a\nb\n", encoding="utf-8")
    (quilt / "notes/d.org").write_text("[[file:run.py::2][two]]\n", encoding="utf-8")
    assert 'data-path="notes/run.py" data-fragment="L2"' in (render(quilt, "notes/d.org").html or "")


@needs_emacs
def test_a_note_renders_with_its_blocks_links_citations_and_transclusions_resolved_from_the_quilt(quilt: Path) -> None:
    page = render(quilt)
    assert page.why is None and page.html is not None, page.message
    html = unplaced(page.html)
    assert '<div class="m-env m-env-theorem">\n<p class="m-env-label">Theorem</p>' in html
    assert "Every \\(a_{i}\\) is fine." in html and "\\(x^2\\)" in html
    assert '<a class="m-idlink" href="notes/b.org" data-path="notes/b.org">the other note</a>' in html
    assert (
        '<a class="m-idlink" href="notes/b.org#a-heading" data-path="notes/b.org" data-fragment="a-heading">A heading</a>'
        in html
    )
    assert '<span class="m-idlink" data-why="no-id">ghost</span>' in html
    assert '<a class="m-citeref" href="refs/lab.org" data-path="refs/lab.org">[Lab20, p. 3]</a>' in html
    assert "Transcluded words." in html and 'data-path="notes/c.org">Lemma C</a>' in html
    assert "Included words." in html
    assert '<a href="notes/b.org" data-path="notes/b.org">inside</a>' in html
    assert 'data-anchor="results"' in html
    assert html.startswith('<h1 class="m-title" data-line="4">Note A</h1>')


@needs_emacs
def test_a_note_with_a_title_alone_shows_its_title(quilt: Path) -> None:
    (quilt / "notes/t.org").write_text(":PROPERTIES:\n:ID: T-1\n:END:\n#+title: Only a title\n", encoding="utf-8")
    page = render(quilt, "notes/t.org")
    assert (
        page.html is not None and unplaced(page.html).strip() == '<h1 class="m-title" data-line="4">Only a title</h1>'
    )
    (quilt / "notes/u.org").write_text("#+title: Hidden\n#+OPTIONS: title:nil\n\nBody.\n", encoding="utf-8")
    page = render(quilt, "notes/u.org")
    assert page.html is not None and "Hidden" not in page.html and "Body." in page.html


@needs_emacs
def test_a_note_runs_no_code_and_reads_nothing_outside_the_quilt(quilt: Path) -> None:
    """Babel is off, an eval macro is a marker, `tex:dvipng` and `#+cite_export:` are overruled, raw HTML is rebuilt, and an #+INCLUDE, a #+SETUPFILE or a file link outside the quilt, or a URL, is refused."""
    page = render(quilt)
    assert page.html is not None, page.message
    assert list((quilt.parent / "ran").iterdir()) == []
    assert '<span class="m-loom-macro" data-why="macro">…</span>' in page.html
    assert "SECRET" not in page.html
    assert set(page.refused) >= {
        str((quilt.parent / "outside/secret.org").resolve()),
        str((quilt.parent / "outside/setup.org").resolve()),
    }
    assert "&lt;script&gt;alert(1)&lt;/script&gt;<p>raw</p>" in page.html
    assert '<span class="m-refused" data-why="outside">outside</span>' in unplaced(page.html)
    assert "table-of-contents" not in page.html and "<img" not in page.html


@needs_emacs
def test_an_include_inside_an_included_note_is_held_to_the_quilt_too(quilt: Path) -> None:
    (quilt / "notes/part.org").write_text('Included words.\n#+INCLUDE: "../../outside/secret.org"\n', encoding="utf-8")
    page = render(quilt)
    assert page.html is not None and "Included words." in page.html and "SECRET" not in page.html
    assert str((quilt.parent / "outside/secret.org").resolve()) in page.refused


@needs_emacs
def test_a_macro_from_a_refused_setup_file_fails_the_page_which_says_why(quilt: Path) -> None:
    note = quilt / "notes/a.org"
    note.write_text(note.read_text(encoding="utf-8") + "\nAnd {{{leak}}}.\n", encoding="utf-8")
    page = render(quilt)
    assert (page.html, page.why) == (None, "failed")
    assert "leak" in page.message and str((quilt.parent / "outside/setup.org").resolve()) in page.refused


@needs_emacs
def test_each_block_carries_its_line_in_the_note_itself_whatever_was_transcluded_above_it(quilt: Path) -> None:
    page = render(quilt)
    assert page.html is not None
    lines = NOTE.splitlines()
    raw = page.html.split('data-line="')
    at = {int(part.split('"')[0]) for part in raw[1:]}
    assert lines.index("#+begin_src emacs-lisp :exports results :results silent") + 1 in at
    assert lines.index("* Results") + 1 in at
    assert max(at) <= len(lines)


@needs_emacs
def test_an_export_is_kept_until_anything_it_was_made_from_changes(quilt: Path) -> None:
    known = org.notes(quilt, files.walk(quilt, set()).files)
    program = org.emacs()
    assert program is not None

    def exported() -> org.Exported:
        text, _ = org.splice(quilt, "notes/a.org", (quilt / "notes/a.org").read_text(encoding="utf-8"), known)
        return org.export(quilt.resolve(), "notes/a.org", text, program)

    first = exported()
    assert first.html is not None and not first.cached
    again = exported()
    assert again.cached and again.html == first.html and again.refused == first.refused
    (quilt / "notes/part.org").write_text("Included words, edited.\n", encoding="utf-8")
    edited = exported()
    assert not edited.cached and edited.html is not None and "edited" in edited.html
    (quilt / "notes/c.org").write_text(":PROPERTIES:\n:ID: cccc-0004\n:END:\nRewritten lemma.\n", encoding="utf-8")
    page = render(quilt)
    assert page.html is not None and "Rewritten lemma." in page.html


def _ran(monkeypatch: pytest.MonkeyPatch, lisp: str = "") -> list[str]:
    """Each program `subprocess.run` starts from here on, every Emacs evaluating `lisp` before `export.el` loads, and so before its guard."""
    run, started = subprocess.run, []

    def spy(argv: list[str], **kw: object) -> object:
        started.append(argv[0])
        at = argv.index("--batch") + 1
        return run([*argv[:at], *(["--eval", lisp] if lisp else []), *argv[at:]], **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", spy)
    return started


#: Lisp that takes the Unicode case tables out of Emacs's dump, as Debian's emacs-nox ships them, so `capitalize` loads one from Emacs's own lisp, through `insert-file-contents`, while the note is exported.
UNDUMPED_CASE = (
    '(dolist (p \'(titlecase special-titlecase)) (setcdr (assq p char-code-property-alist) (format "uni-%s.el" p)))'
)


@needs_emacs
@pytest.mark.parametrize("keyword", ['#+INCLUDE: "{}"', "#+SETUPFILE: {}"])
def test_emacs_loads_its_own_lisp_during_an_export_but_a_note_never_reads_it(
    quilt: Path, monkeypatch: pytest.MonkeyPatch, keyword: str
) -> None:
    """An Emacs that loads a case table on first use exports the note, and no file of Emacs's is among those read, which key the cache; the note's own #+INCLUDE or #+SETUPFILE of that same file is refused."""
    program = org.emacs()
    assert program is not None
    found = '(princ (file-truename (locate-library "international/uni-titlecase.el" t)))'
    table = subprocess.run(
        [program, "-Q", "--batch", "--eval", found], capture_output=True, text=True, check=True
    ).stdout
    _ran(monkeypatch, UNDUMPED_CASE)
    note = quilt / "notes/a.org"
    note.write_text(note.read_text(encoding="utf-8") + keyword.format(table) + "\n", encoding="utf-8")
    text, _ = org.splice(
        quilt, "notes/a.org", note.read_text(encoding="utf-8"), org.notes(quilt, files.walk(quilt, set()).files)
    )
    done = org.export(quilt.resolve(), "notes/a.org", text, program)
    assert done.html is not None, done.message
    assert done.read and all(Path(p).is_relative_to(quilt.resolve()) for p in done.read)
    assert table in (done.refused or []) and "define-char-code-property" not in done.html


@needs_emacs
@on_macos
@fence_up
def test_with_its_guard_switched_off_emacs_still_reads_nothing_outside_the_quilt_fenced(
    quilt: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With `export.el`'s guard switched off, a note's #+INCLUDE of a file outside the quilt gets nothing of it fenced; unfenced the same note prints it, so the fence is what held."""
    script = tmp_path / "export.el"
    script.write_text(
        org.SCRIPT.read_text(encoding="utf-8").replace("loom-guard t", "loom-guard nil"), encoding="utf-8"
    )
    monkeypatch.setattr(org, "SCRIPT", script)
    (quilt / "notes/x.org").write_text('Before.\n#+INCLUDE: "../../outside/secret.org"\n', encoding="utf-8")
    started = _ran(monkeypatch)
    fenced = render(quilt, "notes/x.org")
    assert started == [fence.SANDBOX] and "SECRET" not in (fenced.html or "") + fenced.message
    shutil.rmtree(fence.cache_dir() / "org", ignore_errors=True)
    monkeypatch.setenv(fence.OFF, "off")
    unfenced = render(quilt, "notes/x.org")
    assert "SECRET" in (unfenced.html or ""), "unfenced and unguarded, Emacs reads it, or the test proves nothing"


@needs_emacs
@on_macos
@fence_up
def test_emacs_writes_nothing_outside_its_run_and_reaches_no_network_fenced(
    quilt: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lisp run before the guard loads, writing a file outside the run and opening a connection to this machine, does neither fenced and both unfenced."""
    listening = socket.create_server(("127.0.0.1", 0))
    listening.setblocking(False)
    written = tmp_path / "outside/written"
    lisp = (
        f'(progn (ignore-errors (with-temp-file "{written}" (insert "x")))'
        f' (ignore-errors (make-network-process :name "x" :host "127.0.0.1" :service {listening.getsockname()[1]})))'
    )

    def reached() -> bool:
        try:
            listening.accept()[0].close()
        except BlockingIOError:
            return False
        return True

    with listening:
        _ran(monkeypatch, lisp)
        assert render(quilt).html is not None
        assert not written.exists() and not reached()
        shutil.rmtree(fence.cache_dir() / "org", ignore_errors=True)
        monkeypatch.setenv(fence.OFF, "off")
        assert render(quilt).html is not None
        assert written.exists() and reached(), "unfenced, the lisp writes and connects, or the test proves nothing"


@needs_emacs
@on_macos
@fence_up
def test_an_ordinary_export_succeeds_fenced_and_is_kept_under_the_key_an_unfenced_one_has(
    quilt: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A note exports fenced; unfenced the same export is found in the cache, since the fence is not among what keys it, and made afresh it is the same HTML."""
    started = _ran(monkeypatch)
    fenced = render(quilt)
    assert (
        started == [fence.SANDBOX] and fenced.html is not None and "Every \\(a_{i}\\) is fine." in unplaced(fenced.html)
    )
    monkeypatch.setenv(fence.OFF, "off")
    known = org.notes(quilt, files.walk(quilt, set()).files)
    text, _ = org.splice(quilt, "notes/a.org", (quilt / "notes/a.org").read_text(encoding="utf-8"), known)
    program = org.emacs()
    assert program is not None
    assert org.export(quilt.resolve(), "notes/a.org", text, program).cached and started == [fence.SANDBOX]
    shutil.rmtree(fence.cache_dir() / "org")
    assert render(quilt) == fenced and started[1:] == [program]


def test_a_note_shows_verbatim_where_there_is_no_emacs(quilt: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(org, "emacs", lambda: None)
    assert render(quilt) == markup.Page(None, "no-emacs")


def test_transclusion_splices_the_note_and_links_back_to_it_and_never_loops(quilt: Path) -> None:
    (quilt / "notes/c.org").write_text(
        ":PROPERTIES:\n:ID: cccc-0004\n:END:\n#+title: C\n#+filetags: :x:\n\nC words.\n#+transclude: [[id:AAAA-0001]]\n"
        "[[file:part.org][part]]\n",
        encoding="utf-8",
    )
    (quilt / "sub").mkdir()
    (quilt / "sub/host.org").write_text("Host.\n#+transclude: [[id:cccc-0004]]\nAfter.\n", encoding="utf-8")
    known = org.notes(quilt, files.walk(quilt, set()).files)
    text, lines = org.splice(quilt, "sub/host.org", (quilt / "sub/host.org").read_text(encoding="utf-8"), known)
    assert "C words." in text and "#+filetags" not in text and ":ID:" not in text
    assert "[[file:../notes/part.org][part]]" in text
    assert text.count("A link to") == 1  # note A spliced once, then its own transclusion of C is a link alone
    assert text.count('href="__IDREF__cccc-0004"') == 2
    assert len(lines) == len(text.splitlines()) and lines[0] == 1 and lines[-1] == 3
    assert set(lines[1:-1]) == {2}


def test_the_quilt_s_notes_are_found_by_id_and_citekey_and_a_heading_by_the_anchor_emacs_gives_it() -> None:
    ids, cites = org._read(
        "n/x.org",
        ":PROPERTIES:\n:ID: Abc\n:END:\n#+title: X\n#+citekey: k1\n* TODO Same :tag:\n:PROPERTIES:\n:ID: h1\n:END:\n* Same\n:PROPERTIES:\n:ID: h2\n:END:\n",
    )
    assert ids == [
        ("abc", org.Note("n/x.org", None, "X")),
        ("h1", org.Note("n/x.org", "same", "TODO Same :tag:")),
        ("h2", org.Note("n/x.org", "same-2", "Same")),
    ]
    assert cites == [("k1", org.Note("n/x.org", None, "k1"))]
    assert org.heading_slug("DONE Résumé, part 2 :a:b:") == "r-sum-part-2"
