"""The review panel's comparison spans (`render/review_compare._changed`): which characters of the accepted and the current text differ, word by word."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from loom.render.review_compare import _changed


@pytest.mark.parametrize(
    ("before", "after", "left", "right"),
    [
        ("a b c", "a x c", [[2, 3]], [[2, 3]]),  # a word replaced
        ("a c", "a b c", [[2, 2]], [[2, 3]]),  # a word inserted: an empty span marks where on the left
        ("a b", "a", [[2, 3]], [[1, 1]]),  # a trailing word removed: the right's point is its end
        ("x", "", [[0, 1]], [[0, 0]]),
        ("same text", "same text", [], []),
        ("one two three", "one 2 three four", [[4, 7], [13, 13]], [[4, 5], [12, 16]]),
        ("a line\nrewrapped  here", "a line rewrapped\nhere", [], []),  # spacing alone is no change
    ],
)
def test_changed_spans_are_character_ranges_of_the_differing_words(
    before: str, after: str, left: list[list[int]], right: list[list[int]]
) -> None:
    assert _changed(before, after) == (left, right)


def test_a_whole_document_is_matched_over_its_words_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """An agent's copy against its document: the matcher is given the words and never the spaces between them, since one indexing each of a document's thousands of single spaces took fourteen seconds on relloc's, on every build."""
    import difflib

    given: list[tuple[int, int]] = []

    class Seen(difflib.SequenceMatcher[str]):
        def __init__(
            self, isjunk: Callable[[str], bool] | None, a: list[str], b: list[str], autojunk: bool = True
        ) -> None:
            given.append((len(a), len(b)))
            assert not any(not w.strip() for w in [*a, *b])
            super().__init__(isjunk, a, b, autojunk)

    monkeypatch.setattr(difflib, "SequenceMatcher", Seen)
    words = ["the" if i % 7 == 0 else f"w{i % 3000}" for i in range(12000)]
    before = " ".join(words)
    after = " ".join(words[:6000] + ["changed"] + words[6000:])
    left, right = _changed(before, after)
    assert given == [(12000, 12001)]
    assert right == [[after.index(" changed ") + 1, after.index(" changed ") + 8]] and left


def test_a_previews_headings_take_the_numbers_their_document_prints() -> None:
    """A snippet's counters start at zero, so TeX numbers its section 1 and amsart's run-in subsubsection 0.0.1.; each numbered head takes the number its label has in the document, and a text whose heads and commands do not pair up is left as TeX drew it."""
    from loom.render.changes import _heads_numbered
    from loom.render.fromhtml import html_of, parse

    clean = (
        "\\section{Second}\\label{a}\nProse.\n\\section*{Unnumbered}\n\\subsubsection{Punctured maps} \\label{b}\nMore."
    )
    drawn = '<h3><span class="number">1 </span> Second</h3><p>Prose.</p><h3>Unnumbered</h3><p><span data-head="subsubsectionHead"><span class="number">0.0.1.</span> Punctured maps</span> More.</p>'
    body = parse(drawn).kids
    _heads_numbered(body, clean, {"a": "2", "b": "2.1.6"})
    out = "".join(html_of(k) for k in body)
    assert '<span class="number">2 </span> Second' in out and '<span class="number">2.1.6.</span> Punctured' in out
    body = parse(drawn).kids
    _heads_numbered(body, clean + "\n\\section{Third}", {"a": "2", "b": "2.1.6"})
    assert "".join(html_of(k) for k in body) == drawn


def test_a_batch_of_previews_draws_its_diagrams_in_one_tex_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every diagram of a batch of previews is drawn in one TeX run, which costs over a second however little it draws, and each preview shows its own."""
    from loom.render.changes import preview_html
    from loom.render.fragments import FragmentRenderer, Later, RenderPlan
    from loom.render.snippets import Snippet, Snippets
    from loom.scan.quilt import load_quilt
    from loom.scan.scan import scan
    from tests.helpers import ok

    ok("init", str(tmp_path / "demo"), "--demo", cwd=tmp_path)
    result = scan(load_quilt(tmp_path / "demo"))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))

    def made(root, base, preamble, texts, cache, **kwargs):  # type: ignore[no-untyped-def]
        # TeX stood in for: each text a diagram, as TeX4ht leaves one for loom to draw
        return Snippets(made=[Snippet(f'<div class="math display" data-at=":1">\\[{t}\\]</div>') for t in texts])

    runs: list[list[str]] = []

    def pictures(self, owner, displays):  # type: ignore[no-untyped-def]
        runs.append(displays)
        return [f"svg/{i}.svg" for i in range(len(displays))]

    monkeypatch.setattr("loom.render.snippets.render_snippets", made)
    monkeypatch.setattr(FragmentRenderer, "pictures", pictures)
    texts = [f"\\begin{{tikzcd}} A{i} \\arrow[r] & B{i} \\end{{tikzcd}}" for i in range(3)]
    out = preview_html(renderer, [Later(result.default_master or "", t, None, []) for t in texts])
    assert len(runs) == 1 and len(runs[0]) == 3
    assert [re.findall(r'<img src="svg/(\d)\.svg"', o) for o in out] == [["0"], ["1"], ["2"]]
