"""The one door into a person's file (`loom.door`), held to P7: a Keep changes only the old text it replaces, an undo puts back exactly the bytes that Keep replaced and only where it wrote them, and anything refused changes no byte.

Random sequences of keeps, undos and outside edits run on copies of the real papers (`test_texreport.paper`: under `$LOOM_PAPERS`, else in the main checkout's `tests/fixtures/`), every file's bytes checked against a model after each step.
"""

from __future__ import annotations

import ctypes
import json
import os
import plistlib
import random
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from loom import door
from test_texreport import PAPERS, paper

#: Steps in each random sequence.
STEPS = 400
#: Pieces new text is made of: words, LaTeX, characters of several bytes, line breaks, nothing.
PIECES = ["x", "the map", "\\alpha", "é", "∑_{i=1}^n", "\n", "\n\n", " ", "", "\\begin{proof}\n", "ℓ-adic"]


def made(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randrange(0, 4)))


def stands_once(text: str, ctx: str) -> list[int]:
    """Where `ctx` stands in `text` beginning a line and ending one."""
    out, i = [], text.find(ctx)
    while i >= 0:
        if (i == 0 or text[i - 1] == "\n") and (ctx.endswith("\n") or i + len(ctx) == len(text)):
            out.append(i)
        i = text.find(ctx, i + 1)
    return out


@dataclass
class Kept:
    """A Keep the model tracks: its file, where its context stands now (None once something changed it), the context, its new text's place in it, and what it replaced."""

    act: str
    rel: str
    start: int | None
    ctx: str
    offset: int
    old: str
    new: str
    undone: bool = False


class Model:
    """What every file of the quilt should hold, and each Keep's context, moved by every change."""

    def __init__(self, quilt: Path, rels: list[str]) -> None:
        self.quilt = quilt
        self.text = {rel: (quilt / rel).read_bytes().decode("utf-8") for rel in rels}
        self.kept: list[Kept] = []

    def change(self, rel: str, a: int, b: int, new: str) -> None:
        """Put `new` in place of `a`..`b` of `rel` in the model, moving every context after it and breaking every one it touches."""
        if self.text[rel][a:b] == new:
            return
        self.text[rel] = self.text[rel][:a] + new + self.text[rel][b:]
        for k in self.kept:
            if k.rel != rel or k.start is None:
                continue
            if b <= k.start:
                k.start += len(new) - (b - a)
            elif a < k.start + len(k.ctx):
                k.start = None

    def check(self) -> None:
        for rel, text in self.text.items():
            assert (self.quilt / rel).read_bytes() == text.encode("utf-8"), rel


def play(quilt: Path, rels: list[str], seed: int) -> dict[str, int]:
    """One random sequence of keeps, undos and outside edits; every step checked. Returns how many of each were made or refused."""
    rng = random.Random(seed)
    model = Model(quilt, rels)
    tally: dict[str, int] = {}
    for _ in range(STEPS):
        rel = rng.choice(rels)
        text = model.text[rel]
        roll = rng.random()
        if model.kept and roll < 0.15:
            k = rng.choice(model.kept) if rng.random() < 0.5 else model.kept[-1]
            text = model.text[k.rel]
            found = stands_once(text, k.ctx)
            try:
                door.undo(quilt, k.act)
            except door.Refused:
                assert k.undone or len(found) != 1, f"undo of {k.act} refused where its context stands once"
                tally["undo refused"] = tally.get("undo refused", 0) + 1
                model.check()
                continue
            assert not k.undone and len(found) == 1, f"undo of {k.act} made where its context did not stand once"
            # where nothing touched it, the context is where the Keep left it; where something did, only undoing that brings it back
            assert k.start in (None, found[0]), f"undo of {k.act} made away from where it wrote"
            at = found[0] + k.offset
            assert text[at : at + len(k.new)] == k.new
            model.change(k.rel, at, at + len(k.new), k.old)
            k.undone = True
            tally["undone"] = tally.get("undone", 0) + 1
        elif roll < 0.6:
            a = rng.randrange(len(text))
            b = min(len(text), a + rng.choice([1, 2, 5, 12, 40, 160]))
            old, new = text[a:b], made(rng)
            if new == old or rng.random() < 0.1:
                # one that says nothing, or one naming words the file does not hold there
                wrong = old if new == old else "\u2603" + old
                with pytest.raises(door.Refused):
                    door.keep(quilt, rel, a, wrong, new, "s-x")
                model.check()
                tally["keep refused"] = tally.get("keep refused", 0) + 1
                continue
            act = door.keep(quilt, rel, a, old, new, "s-x")
            model.change(rel, a, b, new)
            start, ctx = door.context(model.text[rel], a, a + len(new))
            model.kept.append(Kept(act, rel, start, ctx, a - start, old, new))
            tally["kept"] = tally.get("kept", 0) + 1
        else:
            near = [k for k in model.kept if k.rel == rel and k.start is not None]
            if near and rng.random() < 0.5:
                k = rng.choice(near)
                assert k.start is not None
                a = max(0, min(len(text) - 1, k.start + rng.randrange(-200, len(k.ctx) + 200)))
            else:
                a = rng.randrange(len(text))
            b = min(len(text), a + rng.choice([0, 0, 1, 3, 30]))
            new = made(rng)
            model.change(rel, a, b, new)
            (quilt / rel).write_bytes(model.text[rel].encode("utf-8"))
            tally["outside"] = tally.get("outside", 0) + 1
        model.check()
    return tally


@pytest.mark.parametrize("seed", [1, 2])
@pytest.mark.parametrize("name", list(PAPERS))
def test_random_keeps_undos_and_outside_edits_change_no_byte_but_what_was_kept(
    name: str, seed: int, tmp_path: Path
) -> None:
    source = paper(name)
    if source is None:
        pytest.skip(f"no copy of {name}")
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    rels = []
    for f in sorted(source.rglob("*.tex")):
        rel = f.relative_to(source).as_posix()
        (quilt / rel).parent.mkdir(parents=True, exist_ok=True)
        (quilt / rel).write_bytes(f.read_bytes())
        rels.append(rel)
    tally = play(quilt, rels, seed)
    assert tally.get("kept", 0) > 40 and tally.get("undone", 0) > 3 and tally.get("outside", 0) > 30, tally
    assert tally.get("undo refused", 0) + tally.get("keep refused", 0) > 3, tally
    assert not list(quilt.rglob("*.loom-tmp"))
    for f in sorted(source.rglob("*.tex")):
        assert f.read_bytes() == (source / f.relative_to(source)).read_bytes()


# ---------------------------------------------------------------- one at a time


TEXT = "\\begin{lemma}\nEvery finite graph has an even cycle.\n\\end{lemma}\n\nSome words of prose.\n" * 2 + "Last é.\n"


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    q = tmp_path / "quilt"
    q.mkdir()
    (q / "main.tex").write_text(TEXT, encoding="utf-8")
    return q


def test_an_undo_right_after_a_keep_puts_back_the_exact_bytes(quilt: Path) -> None:
    at = TEXT.index("an even cycle")
    act = door.keep(quilt, "main.tex", at, "an even cycle", "a cycle of ℓ-adic length", "s-1")
    assert (quilt / "main.tex").read_text(encoding="utf-8") == TEXT.replace(
        "an even cycle", "a cycle of ℓ-adic length", 1
    )
    door.undo(quilt, act)
    assert (quilt / "main.tex").read_bytes() == TEXT.encode()


def test_a_file_of_crlf_lines_keeps_its_endings_and_comes_back_whole(quilt: Path) -> None:
    crlf = TEXT.replace("\n", "\r\n").encode()
    (quilt / "main.tex").write_bytes(crlf)
    at = TEXT.replace("\n", "\r\n").index("Some words")
    act = door.keep(quilt, "main.tex", at, "Some words", "Two lines\nof words", "s-1")
    assert (quilt / "main.tex").read_bytes() == crlf.replace(b"Some words", b"Two lines\r\nof words", 1)
    door.undo(quilt, act)
    assert (quilt / "main.tex").read_bytes() == crlf


def test_an_undo_after_an_edit_elsewhere_takes_out_only_what_the_keep_wrote(quilt: Path) -> None:
    act = door.keep(quilt, "main.tex", TEXT.rindex("Some words"), "Some words", "Other words", "s-1")
    now = (quilt / "main.tex").read_text(encoding="utf-8")
    (quilt / "main.tex").write_text("% a line the person added\n" + now.replace("Every finite", "Each finite", 1))
    door.undo(quilt, act)
    assert (quilt / "main.tex").read_text() == "% a line the person added\n" + TEXT.replace(
        "Every finite", "Each finite", 1
    )


@pytest.mark.parametrize("where", ["the kept line", "two lines above", "the line below"])
def test_an_undo_refuses_where_the_file_changed_at_the_keep_or_beside_it(quilt: Path, where: str) -> None:
    act = door.keep(quilt, "main.tex", TEXT.rindex("Some words"), "Some words", "Other words", "s-1")
    now = (quilt / "main.tex").read_text()
    end = now.rindex("\\end{lemma}\n")
    changed = {
        "the kept line": now.replace("Other words of prose.", "Other words of verse."),
        "two lines above": now[:end] + "\\end{lemma}%\n" + now[end + 12 :],
        "the line below": now.replace("Last é.\n", "Last é, changed.\n"),
    }[where]
    (quilt / "main.tex").write_text(changed)
    with pytest.raises(door.Refused, match="changed"):
        door.undo(quilt, act)
    assert (quilt / "main.tex").read_text() == changed


def test_an_undo_refuses_twice_and_where_the_keep_wrote_text_that_now_stands_twice(quilt: Path) -> None:
    first = door.keep(quilt, "main.tex", TEXT.index("Every finite"), "Every", "Each", "s-1")
    door.undo(quilt, first)
    with pytest.raises(door.Refused, match="already undone"):
        door.undo(quilt, first)
    again = door.keep(quilt, "main.tex", TEXT.rindex("Every finite"), "Every", "Each", "s-2")
    now = (quilt / "main.tex").read_text()
    (quilt / "main.tex").write_text(now + now)
    with pytest.raises(door.Refused, match="twice"):
        door.undo(quilt, again)


@pytest.mark.parametrize(
    "at, old, new, why",
    [
        (TEXT.index("Every"), "Every", "Every", "nothing"),
        (TEXT.index("Every"), "Each", "Every", "no longer holds"),
        (TEXT.index("Every"), "", "Each", "nothing"),
        (len(TEXT) + 3, "Every", "Each", "no longer holds"),
    ],
)
def test_a_keep_refuses_what_says_nothing_or_what_the_file_no_longer_holds(
    quilt: Path, at: int, old: str, new: str, why: str
) -> None:
    with pytest.raises(door.Refused, match=why):
        door.keep(quilt, "main.tex", at, old, new, "s-1")
    assert (quilt / "main.tex").read_text() == TEXT and not door.acts(quilt)


def test_a_keep_refuses_a_file_that_is_not_utf8_or_lies_outside_the_quilt(quilt: Path, tmp_path: Path) -> None:
    (quilt / "latin1.tex").write_bytes("Caf\xe9 au lait.\n".encode("latin-1"))
    with pytest.raises(door.Refused, match="UTF-8"):
        door.keep(quilt, "latin1.tex", 0, "Caf", "Tea", "s-1")
    (tmp_path / "outside.tex").write_text(TEXT)
    (quilt / "link.tex").symlink_to(tmp_path / "outside.tex")
    for rel in ("../outside.tex", "link.tex", str(tmp_path / "outside.tex")):
        with pytest.raises(door.Refused, match="outside the quilt"):
            door.keep(quilt, rel, 0, "\\begin", "\\end", "s-1")
    assert (tmp_path / "outside.tex").read_text() == TEXT and not door.acts(quilt)


def test_the_bytes_a_keep_replaces_are_journalled_before_the_file_is_written(
    quilt: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, object]] = []
    real = os.replace

    def replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        if Path(dst).name == "main.tex":
            seen.extend(json.loads(line) for line in (quilt / door.JOURNAL).read_text().splitlines())
        real(src, dst)

    monkeypatch.setattr(os, "replace", replace)
    door.keep(quilt, "main.tex", TEXT.index("Every"), "Every finite", "Each finite", "s-1")
    assert [(e["step"], e["old"]) for e in seen] == [("begin", "Every finite")]


def test_a_keep_refuses_when_the_person_saves_while_it_writes(quilt: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = os.fsync

    def save_meanwhile(fd: int) -> None:
        real(fd)
        if (quilt / "main.tex").read_text() == TEXT:
            (quilt / "main.tex").write_text(TEXT + "% saved in the editor\n")

    monkeypatch.setattr(os, "fsync", save_meanwhile)
    with pytest.raises(door.Changed, match="changed while"):
        door.keep(quilt, "main.tex", TEXT.index("Every"), "Every", "Each", "s-1")
    monkeypatch.undo()
    assert (quilt / "main.tex").read_text() == TEXT + "% saved in the editor\n"
    assert not list(quilt.rglob("*.loom-tmp")) and [a.state for a in door.acts(quilt)] == ["abandoned"]


@pytest.mark.skipif(sys.platform not in ("darwin", "linux"), reason="no extended attributes loom copies")
def test_a_write_keeps_the_file_s_extended_attributes_and_gives_it_a_new_time(quilt: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    path, name = quilt / "main.tex", "com.apple.metadata:_kMDItemUserTags" if sys.platform == "darwin" else "user.tags"
    tag = plistlib.dumps(["Draft\n6"], fmt=plistlib.FMT_BINARY)

    def tags() -> bytes:
        if sys.platform == "linux":
            return os.getxattr(path, name)
        return bytes.fromhex(subprocess.run(["xattr", "-px", name, path], check=True, capture_output=True, text=True).stdout)  # fmt: skip

    if sys.platform == "linux":
        os.setxattr(path, name, tag)
    else:
        subprocess.run(["xattr", "-wx", name, tag.hex(), path], check=True)
    os.utime(path, (1, 1))
    door.keep(quilt, "main.tex", TEXT.index("Every"), "Every", "Each", "s-1")
    assert tags() == tag and path.stat().st_mtime > 1

    def fails(*_: object) -> None:
        raise OSError("no attributes here")

    where, what = (ctypes, "CDLL") if sys.platform == "darwin" else (os, "listxattr")
    monkeypatch.setattr(where, what, fails)
    door.keep(quilt, "main.tex", TEXT.index("Every"), "Each", "Any", "s-2")
    assert path.read_text() == TEXT.replace("Every", "Any", 1)


def test_a_write_cut_short_is_settled_by_the_next_act_as_done_or_abandoned(
    quilt: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.replace

    def crash_before(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", crash_before)
    with pytest.raises(KeyboardInterrupt):
        door.keep(quilt, "main.tex", TEXT.index("Every"), "Every", "Each", "s-1")
    monkeypatch.setattr(os, "replace", real)
    journal = door.append

    def cut_before_done(path: Path, entry: dict[str, object]) -> None:
        if entry.get("step") == "done":
            raise KeyboardInterrupt
        journal(path, entry)

    monkeypatch.setattr(door, "append", cut_before_done)
    with pytest.raises(KeyboardInterrupt):
        door.keep(quilt, "main.tex", TEXT.rindex("Every"), "Every", "Each", "s-2")
    monkeypatch.undo()
    assert (quilt / "main.tex").read_text() == TEXT[: TEXT.rindex("Every")] + "Each" + TEXT[TEXT.rindex("Every") + 5 :]
    assert [a.state for a in door.acts(quilt)] == ["abandoned", "begun"]
    door.settle(quilt)
    assert [a.state for a in door.acts(quilt)] == ["abandoned", "done"] and not list(quilt.rglob("*.loom-tmp"))
