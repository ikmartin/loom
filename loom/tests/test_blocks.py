"""Comments and suggestions on Markdown and Org files: a file read as headings and blocks, its records filed on them, found again after each kind of edit, and kept and undone through the door."""

from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from course import LESSON, NOTE, course
from loom import blocks, door, fence, records, resolve, waiting

MD, ORG = "course/01-walks.md", "stopping.org"
STEP = "each path can be reflected after its first visit"


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    return course(tmp_path / "quilt")


def save(quilt: Path, rel: str, text: str, *, ago: float = 60) -> None:
    """The file saved `ago` seconds ago; `newline=""` so its own line ends stand."""
    with open(quilt / rel, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.utime(quilt / rel, (time.time() - ago,) * 2)


def at(quilt: Path, rel: str) -> records.Compiled:
    now = records.compiled(records.seen(quilt, rel), rel)
    assert now is not None
    return now


def unit(now: records.Compiled, words: str) -> str:
    [key] = [f"p{j}" for j, g in enumerate(now.prose.paragraphs) if words in g.text]
    return key


def comment(quilt: Path, rel: str, words: str) -> str:
    now = at(quilt, rel)
    return records.file_comment(quilt, rel, now, unit(now, words), "Why?", quote=words, by="person").id


def suggest(quilt: Path, rel: str, old: str, new: str) -> str:
    now = at(quilt, rel)
    return records.file_suggestion(quilt, rel, now, unit(now, old), old, new, by="agent").id


def stands(quilt: Path, rel: str, id: str) -> tuple[str, str, str]:
    """A record's state, what its unit is called and the words it is drawn on."""
    now, spots = records.place(quilt, rel, records.seen(quilt, rel))
    assert now is not None
    u = now.unit(spots[id].statement)
    if u is None:
        return spots[id].state, "", ""
    return spots[id].state, resolve.named(u), u.text[slice(*spots[id].span)] if spots[id].span else ""


def test_a_markdown_file_is_its_headings_and_the_blocks_between_blank_lines() -> None:
    text = "---\na: b\n---\nfirst\nlines\n\n# One *two* #\nunder it\n\n```py\nx\n\ny\n```\n\n$$\na\n\nb\n$$\n\nSub\n---\n- one\n\n  # not a heading\n"
    p = blocks.prose(text, "n.md")
    assert [(h.title, h.line) for h in p.headings] == [("One *two*", 7), ("Sub", 22)]
    assert [(g.text, g.section) for g in p.paragraphs] == [
        ("---\na: b\n---", -1),
        ("first\nlines", -1),
        ("# One *two* #", 0),
        ("under it", 0),
        ("```py\nx\n\ny\n```", 0),
        ("$$\na\n\nb\n$$", 0),
        ("Sub\n---", 1),
        ("- one", 1),
        ("# not a heading", 1),
    ]
    for g in p.paragraphs:
        assert text[slice(*g.span)] == g.text


def test_an_org_files_headings_carry_their_ids_and_its_blocks_and_drawers_stand_whole() -> None:
    text = NOTE + "\n#+begin_src python\nx\n\n,* y\n#+end_src\n"
    p = blocks.prose(text, "stopping.org")
    assert [(h.title, h.label) for h in p.headings] == [("Statement", "0c9f-bb"), ("Failure", "")]
    texts = [g.text for g in p.paragraphs]
    assert ":PROPERTIES:\n:ID: 0c9f-bb\n:END:" in texts and "* Statement" in texts
    assert "#+begin_src python\nx\n\n,* y\n#+end_src" in texts


@pytest.mark.parametrize("ends", ["\n", "\r\n"])
def test_a_blocks_place_counts_the_files_own_line_ends_and_byte_order_mark(ends: str) -> None:
    for text, rel in ((LESSON, "a.md"), (NOTE, "a.org")):
        raw = "﻿" + text.replace("\n", ends)
        for g in blocks.prose(raw, rel).paragraphs:
            assert raw[slice(*g.span)] == g.text and not g.text.startswith("﻿")


EDITS: dict[str, Callable[[str], str]] = {
    "text added above": lambda t: t.replace("# Lesson 1: Random walks\n", "# Lesson 1: Random walks\n\nA new start.\n\nAnd more.\n"),
    "a heading added above": lambda t: t.replace("## The reflection", "## Notation\n\nWe write $S_n$.\n\n## The reflection"),
    "its heading reworded": lambda t: t.replace("## The reflection principle", "## The reflection principle, proved"),
    "its heading renamed": lambda t: t.replace("## The reflection principle", "## Counting by mirrors"),
    "its block moved under another heading": lambda t: _moved(t),
    "its block moved above its neighbour": lambda t: _swapped(t),
    "the words around it edited": lambda t: t.replace("This holds because", "It is true, since").replace("is a bijection of the paths", "pairs the paths off"),
}  # fmt: skip


def _paragraph(text: str) -> str:
    return next(p for p in text.split("\n\n") if STEP in p)


def _moved(text: str) -> str:
    p = _paragraph(text)
    return text.replace(p + "\n\n", "").replace("Exercise.\n", "Exercise.\n\n" + p + "\n")


def _swapped(text: str) -> str:
    p = _paragraph(text)
    return text.replace(p + "\n\n", "").replace("The number of paths", p + "\n\nThe number of paths")


@pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())
def test_a_comment_and_a_suggestion_are_found_again_after(quilt: Path, edit: Callable[[str], str]) -> None:
    save(quilt, MD, LESSON)
    m, s = comment(quilt, MD, STEP), suggest(quilt, MD, "its first visit", "the first time it comes there")
    assert edit(LESSON) != LESSON
    save(quilt, MD, edit(LESSON))
    assert stands(quilt, MD, m)[0::2] == ("placed", STEP)
    assert stands(quilt, MD, s)[0::2] == ("placed", "its first visit")


def test_a_record_whose_block_is_deleted_says_it_lost_its_place_and_a_suggestion_whose_words_changed_is_stale(
    quilt: Path,
) -> None:
    save(quilt, MD, LESSON)
    m, s = comment(quilt, MD, STEP), suggest(quilt, MD, "its first visit", "the first time")
    save(quilt, MD, LESSON.replace("its first visit", "its very first visit"))
    assert stands(quilt, MD, s) == ("stale", 'a paragraph under "The reflection principle"', "")
    save(quilt, MD, LESSON.replace(_paragraph(LESSON) + "\n\n", ""))
    assert stands(quilt, MD, m)[0] == stands(quilt, MD, s)[0] == "removed"
    save(quilt, MD, LESSON)
    assert stands(quilt, MD, m)[0::2] == ("placed", STEP)


def test_short_blocks_that_read_alike_are_not_taken_for_one_another(quilt: Path) -> None:
    save(quilt, MD, LESSON)
    m = comment(quilt, MD, "Exercise.")
    save(quilt, MD, LESSON.replace("Exercise.\n", "").rstrip() + "\n\nExercise.\n")
    assert stands(quilt, MD, m)[0] == "removed"


def test_an_org_heading_is_found_by_its_id_whatever_it_is_called_and_wherever_it_goes(quilt: Path) -> None:
    m = comment(quilt, ORG, "bounded then")
    head, _, rest = NOTE.partition("* Statement")
    statement, _, failure = rest.partition("* Failure")
    save(
        quilt, ORG, f"{head}* New\nWords.\n\n* Failure{failure}\n* Another name{statement.replace('If ', 'Whenever ')}"
    )
    assert stands(quilt, ORG, m) == ("placed", 'a paragraph under "Another name"', "bounded then")


def test_records_are_found_with_no_cache_and_after_many_saves_a_moment_apart(quilt: Path) -> None:
    save(quilt, MD, LESSON)
    m = comment(quilt, MD, STEP)
    text = LESSON
    for n, word in enumerate(["This holds because", "which is", "a bijection", "of the paths"]):
        text = text.replace(word, f"{word} word{n}")
        save(quilt, MD, text, ago=40 - 10 * n)
        assert stands(quilt, MD, m)[0::2] == ("placed", STEP)
    save(quilt, MD, EDITS["its heading renamed"](LESSON))
    cache = records.seen(quilt, MD).parents[2]
    door_cleared = [p for p in cache.rglob("*") if p.is_file()]
    for p in door_cleared:
        p.unlink()
    assert stands(quilt, MD, m)[0::2] == ("placed", STEP)


def test_half_a_file_an_editor_is_writing_loses_no_record(quilt: Path) -> None:
    save(quilt, MD, LESSON)
    m = comment(quilt, MD, STEP)
    save(quilt, MD, edited := LESSON.replace("This holds because", "It holds since"))
    assert stands(quilt, MD, m)[0] == "placed"
    for part in ("", LESSON[:200]):
        save(quilt, MD, part, ago=0)
        assert stands(quilt, MD, m)[0] == "removed"
    save(quilt, MD, edited.replace("which is a", "a"), ago=0)
    assert stands(quilt, MD, m)[0::2] == ("placed", STEP)


@pytest.mark.parametrize("ends", ["\n", "\r\n"])
def test_keep_changes_those_words_alone_and_is_undone(quilt: Path, ends: str) -> None:
    raw = "﻿" + LESSON.replace("\n", ends)
    save(quilt, MD, raw)
    s = suggest(quilt, MD, "its first visit", "the first visit it makes")
    raw = "﻿New above.\n\n".replace("\n", ends) + raw[1:]
    save(quilt, MD, raw)
    records.keep(quilt, MD, records.seen(quilt, MD), s, by="person")
    with open(quilt / MD, encoding="utf-8", newline="") as f:
        assert f.read() == raw.replace("its first visit", "the first visit it makes")
    records.undo(quilt, s, by="person")
    with open(quilt / MD, encoding="utf-8", newline="") as f:
        assert f.read() == raw
    assert stands(quilt, MD, s)[0] == "placed"


def test_keep_takes_the_file_as_it_stands_when_it_is_asked_and_refuses_where_the_words_are_gone(quilt: Path) -> None:
    """The person may save between the page's last reading and their click: Keep writes into that save, or says no, and never over it."""
    save(quilt, MD, LESSON)
    s = suggest(quilt, MD, "its first visit", "the first time")
    out = records.seen(quilt, MD)
    save(quilt, MD, newer := LESSON.replace("This holds because", "Saved since:"), ago=0)
    records.keep(quilt, MD, out, s, by="person")
    assert (quilt / MD).read_text(encoding="utf-8") == newer.replace("its first visit", "the first time")
    save(quilt, MD, after := newer.replace("its first visit", "the first time, as I wrote"), ago=0)
    with pytest.raises(records.Refused):
        records.undo(quilt, s, by="person")
    t = suggest(quilt, MD, "equal chance", "chance one half")
    out = records.seen(quilt, MD)
    save(quilt, MD, gone := after.replace("equal chance", "even odds"), ago=0)
    with pytest.raises(records.Refused) as no:
        records.keep(quilt, MD, out, t, by="person")
    assert no.value.code == "stale" and (quilt / MD).read_text(encoding="utf-8") == gone


def test_the_door_refuses_a_note_that_is_a_link_out_of_the_quilt(quilt: Path, tmp_path: Path) -> None:
    (tmp_path / "away.md").write_text("Words that stand elsewhere, and only there.\n", encoding="utf-8")
    (quilt / "away.md").symlink_to(tmp_path / "away.md")
    s = suggest(quilt, "away.md", "elsewhere", "there")
    with pytest.raises(records.Refused) as no:
        records.keep(quilt, "away.md", records.seen(quilt, "away.md"), s, by="person")
    assert no.value.code == "refused" and "elsewhere" in (tmp_path / "away.md").read_text(encoding="utf-8")
    assert not [a for a in door.acts(quilt) if a.state == "done"]
    assert re.search("away.md", str(no.value))


def test_a_file_gone_as_it_is_read_takes_only_its_own_records_from_the_list(
    quilt: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An editor that replaces a file leaves none for a moment, and Review asks about every file at once."""
    (quilt / "gone.md").write_text("Some words to file on.\n")
    comment(quilt, "gone.md", "words to file")
    comment(quilt, ORG, "finitely many steps")
    seen = records.seen

    def late(quilt: Path, document: str) -> Path:
        (quilt / "gone.md").unlink(missing_ok=True)
        return seen(quilt, document)

    monkeypatch.setattr(records, "seen", late)
    assert list(records.filed_on_notes(quilt)) == [ORG]


def test_a_stale_suggestion_on_a_file_gone_since_it_was_read_is_judged_by_the_text_read(quilt: Path) -> None:
    """Whether its words stand already is read from the file once more, which an editor may be replacing; a Keep still says no."""
    s = suggest(quilt, ORG, "finitely many steps", "only finitely many steps")
    save(quilt, ORG, (quilt / ORG).read_text().replace("finitely many steps", "a bounded number of steps"))
    out = records.seen(quilt, ORG)
    (quilt / ORG).unlink()
    assert [i["id"] for i in waiting.listed(quilt, {ORG: out})[0]] == [s]
    with pytest.raises((records.Refused, door.Refused)):
        records.keep(quilt, ORG, out, s, by="person")
    assert not (quilt / ORG).exists()


TWIN = "Prove the claim by induction on the number of steps taken by the walk."
TWINS = f"# Course\n\n## One\n\nWords of the first.\n\n{TWIN}\n\n## Two\n\nWords of the second.\n\n{TWIN}\n"


@pytest.mark.parametrize("cache", [True, False])
def test_records_on_a_deleted_paragraph_never_go_to_one_that_reads_alike(quilt: Path, cache: bool) -> None:
    """Deleted with its lesson, the paragraph is gone for its comment and its suggestion, though another lesson holds the same words; saves after it change nothing, Keep writes nothing, and both stand again once it is put back."""
    save(quilt, MD, TWINS)
    now = at(quilt, MD)
    key = next(f"p{j}" for j, g in enumerate(now.prose.paragraphs) if g.text == TWIN)
    c = records.file_comment(quilt, MD, now, key, "Why?", quote="induction", by="person").id
    s = records.file_suggestion(quilt, MD, now, key, "steps taken", "steps made", by="agent").id
    cut = TWINS.replace(f"## One\n\nWords of the first.\n\n{TWIN}\n\n", "")
    for text in (cut, cut.replace("the second", "this one")):
        if not cache:
            shutil.rmtree(fence.cache_dir() / "notes")
        save(quilt, MD, text)
        assert {stands(quilt, MD, r)[0] for r in (c, s)} == {"removed"}
        with pytest.raises(records.Refused):
            records.keep(quilt, MD, records.seen(quilt, MD), s, by="person")
    save(quilt, MD, TWINS)
    assert stands(quilt, MD, c) == ("placed", 'a paragraph under "One"', "induction")


def test_a_copy_made_after_filing_is_not_taken_for_the_paragraph_deleted(quilt: Path) -> None:
    save(quilt, MD, TWINS.replace(f"\n{TWIN}\n", "", 2).replace("the first.\n", f"the first.\n\n{TWIN}\n"))
    c = comment(quilt, MD, "induction")
    save(quilt, MD, TWINS)
    assert stands(quilt, MD, c)[0] == "placed"
    cut = TWINS.replace(f"\n{TWIN}\n", "", 1)
    for text in (cut, cut + "\nMore words.\n"):
        save(quilt, MD, text)
        assert stands(quilt, MD, c)[0] == "removed"


def test_a_comment_on_a_headings_own_words_names_the_heading_and_one_below_it_a_paragraph_under_it(quilt: Path) -> None:
    for rel, quote, head in (
        (MD, "reflection principle", 'the heading "The reflection principle"'),
        (MD, "number of paths that", 'a paragraph under "The reflection principle"'),
        (ORG, "Statement", 'the heading "Statement"'),
        (ORG, "bounded then", 'a paragraph under "Statement"'),
    ):
        assert stands(quilt, rel, comment(quilt, rel, quote))[1] == head
