"""Moved files found again (`loom.moves`): a folder renamed, a file moved, a name found in several places left to the person, a placed file giving its siblings the move, and the move followed and undone through the door."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from loom import moves
from loom.cli._quilt import open_scan
from loom.records.annotations import load_records
from loom.records.log import append
from loom.scan.quilt import load_quilt
from tests.unit._quilts import demo

PDF = b"%PDF-1.4 a companion\n"
WRITER = ("human", "A. Author")


def _quilt(tmp_path: Path) -> Path:
    """The demo with a notes folder: links into it by `quilt:` and by relative address, one written with CRLF endings, a mention in words, and an annotation on its PDF with the PDF's hash."""
    q = demo(tmp_path)
    (q / "notes" / "companions").mkdir(parents=True)
    (q / "notes" / "a.md").write_text(
        "# A\n\nSee [b](quilt:notes/companions/b.md#b) and [the PDF](quilt:notes/companions/p.pdf).\n\nKept in `notes/` for now.\n",
        encoding="utf-8",
    )
    (q / "notes" / "companions" / "b.md").write_text("# B\n\nBack to [a](../a.md).\n", encoding="utf-8")
    (q / "notes" / "companions" / "p.pdf").write_bytes(PDF)
    (q / "index.md").write_bytes(b"# Index\r\n\r\n[a](quilt:notes/a.md) and [b](notes/companions/b.md#b).\r\n")
    append(
        q,
        {
            "event": "created",
            "id": "a-2026-11-30-pdf001",
            "author": "A. Author",
            "kind": "human",
            "when": "2026-11-30T00:00:00Z",
            "target": "notes/companions/p.pdf",
            "artifact": hashlib.sha256(PDF).hexdigest(),
            "page": 1,
            "rects": [[1.0, 1.0, 2.0, 2.0]],
            "body": "a comment on the PDF",
        },
    )
    return q


def _files(q: Path) -> dict[str, bytes]:
    """Every file of the person's, by path, with its bytes: all but `.loom/`."""
    return {
        p.relative_to(q).as_posix(): p.read_bytes()
        for p in sorted(q.rglob("*"))
        if p.is_file() and p.relative_to(q).parts[0] != ".loom"
    }


def _target(q: Path) -> str:
    return next(a.target_key for r in load_records(q)[0] for a in r.annotations if a.id == "a-2026-11-30-pdf001")


def test_a_folder_renamed_is_one_move_found_by_content_with_every_link_and_record(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    found, lost = moves.find(open_scan(str(q)))
    assert lost == []
    [m] = found
    assert (m.old, m.new, m.folder, m.how, m.notes) == ("notes", "scratch", True, "content", True)
    # the relative link inside the moved folder still reaches its file, so it is not counted
    assert sorted((f, before, after) for f, _line, before, after in m.links) == [
        ("index.md", "notes/a.md", "scratch/a.md"),
        ("index.md", "notes/companions/b.md", "scratch/companions/b.md"),
        ("scratch/a.md", "notes/companions/b.md", "scratch/companions/b.md"),
        ("scratch/a.md", "notes/companions/p.pdf", "scratch/companions/p.pdf"),
    ]
    assert m.records == [("a-2026-11-30-pdf001", "notes/companions/p.pdf", "scratch/companions/p.pdf")]
    assert [(f, n) for f, n, _ in m.mentions] == [("scratch/a.md", 5)]
    assert m.fields()["files"] == 2 and m.body()["records"] == [{"path": "scratch/companions/p.pdf", "count": 1}]


def test_a_file_moved_out_of_a_folder_that_stays_is_a_move_of_the_file(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    (q / "archive").mkdir()
    os.rename(q / "notes" / "a.md", q / "archive" / "a.md")
    [m], lost = moves.find(open_scan(str(q)))
    assert lost == []
    assert (m.old, m.new, m.folder, m.how, m.notes) == ("notes/a.md", "archive/a.md", False, "name", False)
    # a relative link is followed from its own file
    assert [(f, before, after) for f, _line, before, after in m.links] == [
        ("index.md", "notes/a.md", "archive/a.md"),
        ("notes/companions/b.md", "notes/a.md", "archive/a.md"),
    ]
    assert m.records == []
    moves.apply(open_scan(str(q)), m.old, m.new, notes=False, writer=WRITER)
    assert (q / "notes" / "companions" / "b.md").read_text(
        encoding="utf-8"
    ) == "# B\n\nBack to [a](../../archive/a.md).\n"


def test_a_name_found_in_two_places_falls_to_the_person_and_a_choice_gives_its_move(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    for folder in ("x", "y"):
        (q / folder).mkdir()
        (q / folder / "b.md").write_text("# B\n", encoding="utf-8")
    (q / "notes" / "companions" / "b.md").unlink()
    found, [lost] = moves.find(open_scan(str(q)))
    assert found == []
    assert (lost.old, lost.candidates, lost.links) == ("notes/companions/b.md", ["x/b.md", "y/b.md"], 2)
    assert lost.fields()["new"] is None
    # the folder it was in is still there, so the place chosen moves the file alone
    m = moves.plan(open_scan(str(q)), "notes/companions/b.md", "y/b.md")
    assert (m.old, m.new, m.how) == ("notes/companions/b.md", "y/b.md", "placed")
    assert sorted(f for f, *_ in m.links) == ["index.md", "notes/a.md"]


def test_one_file_placed_by_hand_gives_its_siblings_the_move(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    # a file of each name elsewhere, and the PDF's hash no longer its own: loom cannot tell by itself
    (q / "decoy" / "companions").mkdir(parents=True)
    for name in ("a.md", "companions/b.md", "companions/p.pdf"):
        (q / "decoy" / name).write_bytes(b"decoy\n")
    (q / "scratch" / "companions" / "p.pdf").write_bytes(PDF + b"recompiled\n")
    found, lost = moves.find(open_scan(str(q)))
    assert found == [] and sorted(x.old for x in lost) == [
        "notes/a.md",
        "notes/companions/b.md",
        "notes/companions/p.pdf",
    ]
    m = moves.plan(open_scan(str(q)), "notes/companions/b.md", "scratch/companions/b.md")
    assert (m.old, m.new, m.folder) == ("notes", "scratch", True)
    assert len(m.links) == 4 and len(m.records) == 1


def test_a_plan_refuses_an_old_place_still_there_or_a_new_one_not_there(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    with pytest.raises(moves.MoveRefused) as there:
        moves.plan(open_scan(str(q)), "notes/a.md", "index.md")
    assert there.value.code == "not-gone"
    with pytest.raises(moves.MoveRefused) as gone:
        moves.plan(open_scan(str(q)), "notes/z.md", "nowhere/z.md")
    assert gone.value.code == "not-there"
    with pytest.raises(moves.MoveRefused) as outside:
        moves.plan(open_scan(str(q)), "../z.md", "index.md")
    assert outside.value.code == "bad-field"


def test_a_move_is_followed_in_one_act_and_one_undo_puts_back_every_byte(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    before = _files(q)
    done = moves.apply(open_scan(str(q)), "notes", "scratch", notes=True, writer=WRITER)
    assert (done.files, done.links, done.records, done.notes) == (2, 4, 1, True)
    assert done.act.startswith("moved:")
    # every byte but the links' paths kept: CRLF endings, the anchor, the mention in words
    assert (
        q / "index.md"
    ).read_bytes() == b"# Index\r\n\r\n[a](quilt:scratch/a.md) and [b](scratch/companions/b.md#b).\r\n"
    assert "quilt:scratch/companions/b.md#b" in (q / "scratch" / "a.md").read_text(encoding="utf-8")
    assert "Kept in `notes/` for now." in (q / "scratch" / "a.md").read_text(encoding="utf-8")
    assert _target(q) == "scratch/companions/p.pdf"
    assert load_quilt(q).config.notes_dir == "scratch"
    assert moves.find(open_scan(str(q))) == ([], [])

    undone = moves.undo(q, load_quilt(q).history_dir, done.act, writer=WRITER)
    assert (undone.files, undone.records) == (3, 1)
    assert _files(q) == before
    assert _target(q) == "notes/companions/p.pdf"
    with pytest.raises(moves.MoveRefused) as again:
        moves.undo(q, load_quilt(q).history_dir, done.act, writer=WRITER)
    assert again.value.code == "undone"


def test_an_undo_after_the_file_changed_puts_back_nothing(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    done = moves.apply(open_scan(str(q)), "notes", "scratch", notes=False, writer=WRITER)
    assert not done.notes and load_quilt(q).config.notes_dir == "notes"
    (q / "index.md").write_bytes((q / "index.md").read_bytes() + b"more\r\n")
    edited = _files(q)
    with pytest.raises(moves.MoveRefused) as refused:
        moves.undo(q, load_quilt(q).history_dir, done.act, writer=WRITER)
    assert refused.value.code == "changed-since"
    assert _files(q) == edited and _target(q) == "scratch/companions/p.pdf"
    with pytest.raises(moves.MoveRefused) as unknown:
        moves.undo(q, load_quilt(q).history_dir, "moved:0123456789abcdef", writer=WRITER)
    assert unknown.value.code == "no-such-act"


def test_nothing_named_is_nothing_to_follow(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    moves.apply(open_scan(str(q)), "notes", "scratch", notes=False, writer=WRITER)
    with pytest.raises(moves.MoveRefused) as nothing:
        moves.apply(open_scan(str(q)), "notes", "scratch", notes=False, writer=WRITER)
    assert nothing.value.code == "nothing-moved"


def test_a_longer_path_that_starts_with_the_moved_one_is_left_as_it_is(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    (q / "notes" / "a.md.txt").write_text("kept\n", encoding="utf-8")
    (q / "longer.md").write_text(
        "[a](quilt:notes/a.md) and [t](quilt:notes/a.md.txt), quilt:notes/a.md.\n", encoding="utf-8"
    )
    (q / "archive").mkdir()
    os.rename(q / "notes" / "a.md", q / "archive" / "a.md")
    done = moves.apply(open_scan(str(q)), "notes/a.md", "archive/a.md", notes=False, writer=WRITER)
    assert (q / "longer.md").read_text(encoding="utf-8") == (
        "[a](quilt:archive/a.md) and [t](quilt:notes/a.md.txt), quilt:archive/a.md.\n"
    )
    assert done.links == 4  # two in longer.md, one in index.md, one relative in b.md


def test_a_renamed_file_placed_by_hand_is_taken_as_placed(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    os.rename(q / "scratch" / "a.md", q / "scratch" / "a-renamed.md")
    m = moves.plan(open_scan(str(q)), "notes/a.md", "scratch/a-renamed.md")
    assert (m.old, m.new, m.folder) == ("notes/a.md", "scratch/a-renamed.md", False)
    assert [(f, after) for f, _line, _before, after in m.links] == [("index.md", "scratch/a-renamed.md")]


def test_a_file_whose_content_loom_knows_is_never_taken_by_itself_for_another_of_its_name(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    (q / "notes" / "companions" / "p.pdf").unlink()
    (q / "refs").mkdir()
    (q / "refs" / "p.pdf").write_bytes(b"%PDF-1.4 another paper\n")
    found, [lost] = moves.find(open_scan(str(q)))
    assert found == [] and (lost.old, lost.candidates, lost.records) == ("notes/companions/p.pdf", ["refs/p.pdf"], 1)


def test_a_path_is_read_as_its_normal_form_and_never_as_the_quilt_itself(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    os.rename(q / "notes", q / "scratch")
    assert moves.plan(open_scan(str(q)), "notes/", "scratch/").new == "scratch"
    with pytest.raises(moves.MoveRefused) as dot:
        moves.plan(open_scan(str(q)), "notes", ".")
    assert dot.value.code == "bad-field"


def test_undo_takes_only_a_move(tmp_path: Path) -> None:
    from loom import writes

    q = _quilt(tmp_path)
    with writes.act(q, load_quilt(q).history_dir, "tick", "A. Author") as w:
        w.replace("index.md", b"ticked\n")
        other = w.id
    append(q, {"event": "edited", "id": "a-2026-11-30-pdf001", "when": "2026-11-30T00:00:00Z", "author": "x", "kind": "human", "target": "notes/companions/p.pdf", "moved": {"act": other, "from": "elsewhere.pdf"}})  # fmt: skip
    moves.undo(q, load_quilt(q).history_dir, other, writer=WRITER)
    assert (q / "index.md").read_bytes() == b"ticked\n"


def test_problems_leave_out_what_a_pending_move_explains_and_lint_still_reports_it(tmp_path: Path) -> None:
    from loom.scan.lint import markdown_links

    q = _quilt(tmp_path)
    with (q / "index.md").open("ab") as f:
        f.write(b"\r\nAnd [nowhere](quilt:gone/x.md).\r\n")
    os.rename(q / "notes", q / "scratch")
    result = open_scan(str(q))
    missing = [d for d in markdown_links(result, moved=True) if d.code == "loom:link-target-missing"]
    assert sorted((d.locations[0].file, d.locations[0].line, d.moved) for d in missing) == [
        ("index.md", 3, "notes"),
        ("index.md", 3, "notes"),
        ("index.md", 5, None),
        ("scratch/a.md", 3, "notes"),
        ("scratch/a.md", 3, "notes"),
    ]
    assert missing[0].to_dict()["moved"] == "notes"
    # as `loom lint` reads them: every one reported, none marked
    plain = [d for d in markdown_links(result) if d.code == "loom:link-target-missing"]
    assert len(plain) == len(missing) and not any(d.moved for d in plain)
    # moved back by hand, the move is gone, and so are its links' problems
    os.rename(q / "scratch", q / "notes")
    again = [d for d in markdown_links(open_scan(str(q)), moved=True) if d.code == "loom:link-target-missing"]
    assert [(d.locations[0].file, d.moved) for d in again] == [("index.md", None)]
