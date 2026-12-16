"""Where the words of a rendered Markdown or Org page stand in its file: each character shown stands for the one at its place, what is written otherwise is taken whole, what has no certain place says none, and a page cannot forge one."""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import pytest

from course import course
from loom import markup, org, places
from loom.allow import clean

needs_emacs = pytest.mark.skipif(org.emacs() is None, reason="no Emacs on this machine")

LESSON = r"""---
title: front
---
# The *first* lesson #

Para *em* and **strong `co de`** and ***both***, a_b_c, 2*3
cont &amp; more \* esc\
hard $x^2$ and \(y\) and [a *link*](b.md "t") <https://e.org> <loom:lem:a> <loom:gone>.
- [ ] a task **b**
  lazy on
- c

  > quoted *e*
  > r

  ```py
  code x
    more
  ```

| a | b |
|---|---|
| *c* | d \| e `f \| g` |
| last |

Setext *title*
two
=====

$$
x
$$

- $$z$$ in item

> $$
> y
> $$

\begin{align}
a &= b
\end{align}

<div>
hi raw words
</div>

Some <b>inline</b> tag, [^1] `` a ` b `` and a [ref].

[ref]: b.md

	indented
	tcode
"""

NOTE = r"""#+title: A title with $x^2$ and *bold*
#+MACRO: foo expanded words
:PROPERTIES:
:ID: top
:END:

First words /em and *both*/ =code x= ~v~ "quoted" it's a -- b --- c ... d.
  second line \(a+b\) and \alpha and x^{2} [fn:1] [fn:: inline note *b*].

* TODO A heading /with/ em :tag:
:PROPERTIES:
:ID: h1
:END:
Para [[id:bbbb][the *other* note]] and [[id:bbbb]] and [[https://e.org][web]] {{{foo}}} tail.

- [ ] item *one*
  more on
- bullet :: in a bulleted list
- long item in
  two lines, and
  the *last* one
  ends

Then a list of terms.

- term *t* :: desc
- other :: descr

| a | b *c* |
|---+-------|
| d | $z$   |

#+begin_src python
    x = 1
      y < 2
    ,* star
#+end_src

#+begin_theorem
Every thing [cite:@k].
#+end_theorem

\begin{align}
a &= b
\end{align}

#+transclude: [[id:bbbb]]

#+INCLUDE: "inc.org"

#+begin_verse
one
  two
#+end_verse

: fixed

** \alpha first
After it.

[fn:1] The footnote /words/.
"""


class Leaves(HTMLParser):
    """A page's words, each with the place its nearest element says, None where none does."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.open: list[tuple[str, str | None]] = []
        self.said: list[tuple[str, str | None]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in ("br", "col", "hr", "img", "input"):
            self.open.append((tag, dict(attrs).get("data-at")))

    def handle_endtag(self, tag: str) -> None:
        self.open.pop()

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.said.append((data, next((at for _, at in reversed(self.open) if at), None)))


def leaves(html: str, raw: str) -> dict[str, str | None]:
    """What each run of words of a page is written as in `raw`; a run that says it stands one for one is checked to."""
    out: dict[str, str | None] = {}
    for words, at in Leaves(html).said:
        if at is None or at == "away":
            out.setdefault(words.strip(), at)
            continue
        a, _, b = at.partition("-")
        source = raw[int(a) : int(b) if b else int(a) + len(words)]
        assert b or source == words
        for shown, written in [(words, source)] if b else zip(words.split("\n"), source.split("\n"), strict=True):
            out.setdefault(shown.strip(), written.strip())
    return out


@pytest.mark.parametrize("ends", ["\n", "\r\n"])
def test_each_construct_of_a_markdown_page_stands_where_it_is_written(tmp_path: Path, ends: str) -> None:
    raw = "\ufeff" + LESSON.replace("\n", ends)
    (tmp_path / "a.md").write_bytes(raw.encode())
    page = markup.render(tmp_path, "a.md", {"a.md", "b.md"}, {"lem:a": "Lemma 2"})
    assert page.html is not None
    said = leaves(page.html, raw)
    whole = {
        "&": "&amp;",
        "\\(x^2\\)": "$x^2$",
        "\\(y\\)": "\\(y\\)",
        "Lemma 2": "<loom:lem:a>",
        "gone": "<loom:gone>",
        "|": "\\|",
        "\\[\nx\n\\]": "$$\nx\n$$",
        "\\[z\\]": "$$z$$",
        "\\[\ny\n\\]": "$$\n> y\n> $$",
        "\\begin{align}\na &= b\n\\end{align}": "\\begin{align}\na &= b\n\\end{align}",
    }
    for words, source in whole.items():
        assert said[words] == source.replace("\n", ends), words
    assert said["*"] == "\\*"
    plain = ["first", "lesson", "em", "co de", "both", ", a_b_c, 2*3", "cont", "hard", "link", "https://e.org"]
    plain += ["a task", "b", "lazy on", "quoted", "r", "code x", "more", "c", "d", "last", "title", "two", "inline"]
    plain += ["a ` b", "ref", "indented", "tcode"]
    assert {w: said[w] for w in plain} == {w: w for w in plain}
    assert said["hi raw words"] is None


@needs_emacs
@pytest.mark.parametrize("ends", ["\n", "\r\n"])
def test_each_construct_of_an_org_page_stands_where_it_is_written(tmp_path: Path, ends: str) -> None:
    raw = NOTE.replace("\n", ends)
    (tmp_path / "a.org").write_bytes(raw.encode())
    (tmp_path / "b.org").write_text(
        ":PROPERTIES:\n:ID: bbbb\n:END:\n#+title: B\n\nElse *where* $k$.\n", encoding="utf-8"
    )
    (tmp_path / "inc.org").write_text("Included.\n", encoding="utf-8")
    page = markup.render(tmp_path, "a.org", {"a.org", "b.org", "inc.org"}, {})
    assert page.html is not None, page.message
    said = leaves(page.html, raw)
    whole = {
        "“": '"',
        "’": "'",
        "–": "--",
        "—": "---",
        "…": "...",
        "\\(x^2\\)": "$x^2$",
        "\\(a+b\\)": "\\(a+b\\)",
        "α": "\\alpha",
        "B": "[[id:bbbb]]",
        "[k]": "[cite:@k]",
        "fixed": ": fixed",
        "\\begin{align}\na &= b\n\\end{align}": "\\begin{align}\na &= b\n\\end{align}".replace("\n", ends),
    }
    for words, source in whole.items():
        assert said[words] == source, words
    plain = ["A title with", "bold", "First words", "em and", "both", "code x", "v", "quoted", "second line", "2"]
    plain += [
        "A heading",
        "with",
        "other",
        "web",
        "item",
        "one",
        "more on",
        "in a bulleted list",
        "long item in",
        "two lines, and",
        "the",
        "last",
        "ends",
        "term",
        "t",
        "desc",
    ]
    plain += ["a", "d", "x = 1", "y < 2", "* star", "Every thing", "first", "After it.", "The footnote", "words"]
    plain += ["inline note"]
    assert {w: said[w] for w in plain} == {w: w for w in plain}
    assert said["Else"] == said["where"] == said["Included."] == "away"
    assert said["expanded words tail."] is None and 'data-anchor="bullet"' in page.html


@needs_emacs
def test_the_courses_org_note_says_where_its_words_stand_below_its_drawers(tmp_path: Path) -> None:
    quilt = course(tmp_path / "quilt")
    page = markup.render(quilt, "stopping.org", {"stopping.org", "course/01-walks.md"})
    assert page.html is not None, page.message
    said = leaves(page.html, (quilt / "stopping.org").read_text(encoding="utf-8"))
    assert said["Statement"] == "Statement" and said["the first lesson"] == "the first lesson"
    assert said["finitely many steps to check"] == "finitely many steps to check"


def test_a_page_cannot_say_where_its_words_stand_itself(tmp_path: Path) -> None:
    text = '<span data-at="0">forged</span> <span data-run="0-5">forged too</span> <b data-at="3-9">and</b>\n'
    (tmp_path / "a.md").write_text(text, encoding="utf-8")
    html = markup.render(tmp_path, "a.md", {"a.md"}).html
    assert html is not None and "data-run" not in html
    for words, source in leaves(html, text).items():
        assert source == words
    assert clean('<p data-at="k1-2" data-run="1-2">x</p>', "a.md", set()) == "<p>x</p>"
    assert clean('<p data-at="k1-9">x</p>', "a.md", set(), "k", "four") == "<p>x</p>"


@pytest.mark.parametrize(
    ("shown", "source", "pieces"),
    [
        ("a b", "a b", [("a b", 0, None)]),
        ("a\nb", "a\n  b", [("a", 0, None), ("\n", 1, 4), ("b", 4, None)]),
        ("“a” – b", '"a" -- b', [("“", 0, 1), ("a", 1, None), ("”", 2, 3), (" ", 3, None), ("–", 4, 6), (" b", 6, None)]),
        ("x\n* y", "  x\n  ,* y\n", [("x", 2, None), ("\n", 3, 6), ("* y", 7, None)]),
        ("a b", "ab", None),
        ("a", "a b", None),
        ("expanded", "{{{m}}}", None),
    ],
)  # fmt: skip
def test_words_are_traced_to_their_source_or_not_at_all(
    shown: str, source: str, pieces: list[places.Piece] | None
) -> None:
    assert places.trace(shown, source, 0, len(source)) == pieces
    assert unescape(shown) == shown


TITLED = """#+title: On [cite:@k] walks

** a [cite:@k] b
Under it [cite:@k].

* [cite:@k] first
* C $x$ [[file:b.org][d]] <2026-01-01 Thu> x_1 [fn:1] [1/2] *e* [cite:@k]
- t [cite:@k] u :: d [cite:@k]

[fn:1] A note.
"""


@needs_emacs
def test_a_citation_in_a_title_or_a_heading_costs_the_page_nothing(tmp_path: Path) -> None:
    (tmp_path / "a.org").write_text(TITLED, encoding="utf-8")
    (tmp_path / "b.org").write_text("B\n", encoding="utf-8")
    page = markup.render(tmp_path, "a.org", {"a.org", "b.org"})
    assert page.html is not None, page.message
    said = leaves(page.html, TITLED)
    assert (said["a"], said["Under it"], said["d"]) == ("a", "Under it", "d")


@needs_emacs
@pytest.mark.parametrize("fails", ["loom--bounds", "loom--range"])
def test_an_export_that_cannot_say_where_words_stand_still_makes_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str
) -> None:
    script = tmp_path / "export.el"
    head, _, rest = org.SCRIPT.read_text(encoding="utf-8").partition(f"(defun {fails} ")
    args, _, body = rest.partition("\n")
    script.write_text(f'{head}(defun {fails} {args} (error "Nowhere"))\n(defun unused {args}\n{body}', encoding="utf-8")
    quilt = course(tmp_path / "quilt")
    whole = markup.render(quilt, "stopping.org", {"stopping.org", "course/01-walks.md"})
    monkeypatch.setattr(org, "SCRIPT", script)
    page = markup.render(quilt, "stopping.org", {"stopping.org", "course/01-walks.md"})
    assert page.html is not None and whole.html is not None, page.message
    assert re.sub("<[^>]*>", "", page.html) == re.sub("<[^>]*>", "", whole.html)
    assert page.html.count("data-at") < whole.html.count("data-at")


@pytest.mark.parametrize("rel", ["course/01-walks.md", pytest.param("stopping.org", marks=needs_emacs)])
def test_a_fault_in_placing_the_words_of_a_page_costs_only_their_places(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], rel: str
) -> None:
    quilt = course(tmp_path / "quilt")
    whole = markup.render(quilt, rel, {"stopping.org", "course/01-walks.md"}).html

    def fault(*_: object) -> None:
        raise IndexError("a fault")

    monkeypatch.setattr("loom.allow.trace", fault)
    html = markup.render(quilt, rel, {"stopping.org", "course/01-walks.md"}).html
    assert html is not None and whole is not None and "data-at" in whole and "data-at" not in html
    assert re.sub("<[^>]*>", "", html) == re.sub("<[^>]*>", "", whole)
    assert f"where the words of {rel} stand" in capsys.readouterr().err
