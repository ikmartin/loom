"""The cases of the endpoints for moved files: a move previewed, a file located in the system's dialog, a move followed, and that undone."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from loom.render.serve import ServeSession
from tests.unit.render.write_api._cases import WHO, Serve, case, on_demo, refuses, succeeds

AGENT = "Moves Agent"


def _moved(serve: Serve, tmp_path: Path) -> tuple[ServeSession, Path]:
    """A served demo whose notes folder, which a note links into, was renamed outside loom."""
    s, q, _sid = on_demo(serve, tmp_path)
    (q / "notes").mkdir()
    (q / "notes" / "a.md").write_text("# A\n", encoding="utf-8")
    (q / "index.md").write_text("[a](quilt:notes/a.md)\n", encoding="utf-8")
    os.rename(q / "notes", q / "scratch")
    return s, q


@case("move-plan")
def _move_plan(serve: Serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s, _q = _moved(serve, tmp_path)
    move = succeeds(s, "move-plan", {"old": "notes/a.md", "new": "scratch/a.md"})["move"]
    assert (move["old"], move["new"], move["folder"], move["how"], move["links"]) == (
        "notes",
        "scratch",
        True,
        "placed",
        1,
    )
    assert move["body"]["files"] == [
        {"path": "index.md", "links": [{"line": 1, "from": "notes/a.md", "to": "scratch/a.md"}]}
    ]
    refuses(s, "move-plan", {"old": "index.md", "new": "scratch/a.md"}, 409, "not-gone", "still there")


@case("move-locate")
def _move_locate(serve: Serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loom.render.endpoints import moves

    s, q = _moved(serve, tmp_path)
    chosen: list[Path | None] = [q / "scratch" / "a.md"]
    monkeypatch.setattr(moves, "chosen_file", lambda prompt: chosen[0])
    assert succeeds(s, "move-locate", {"old": "notes/a.md", "author": WHO})["move"]["new"] == "scratch"
    chosen[0] = None
    assert succeeds(s, "move-locate", {"old": "notes/a.md", "author": WHO})["cancelled"] is True
    chosen[0] = tmp_path / "elsewhere.md"
    refuses(s, "move-locate", {"old": "notes/a.md", "author": WHO}, 409, "outside-quilt", "not in this quilt")
    refuses(s, "move-locate", {"old": "notes/a.md", "author": AGENT}, 403, "author-only", "only the author")


@case("move-apply")
def _move_apply(serve: Serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s, q = _moved(serve, tmp_path)
    listed = succeeds(s, "review-list", {"kind": "moved"})["groups"]
    assert [r["row"] for g in listed for r in g["rows"]] == ["moved:notes"]
    refuses(s, "move-apply", {"old": "notes", "new": "scratch", "author": AGENT}, 403, "author-only", "only the author")
    assert (q / "index.md").read_text(encoding="utf-8") == "[a](quilt:notes/a.md)\n"
    done = succeeds(s, "move-apply", {"old": "notes", "new": "scratch", "notes": True, "author": WHO})
    assert (done["links"], done["files"], done["notes"]) == (1, 1, True) and done["act"].startswith("moved:")
    assert (q / "index.md").read_text(encoding="utf-8") == "[a](quilt:scratch/a.md)\n"
    assert 'dir = "scratch"' in (q / "config.toml").read_text(encoding="utf-8")
    refuses(s, "move-apply", {"old": "notes", "new": "scratch", "author": WHO}, 409, "nothing-moved", "nothing names")


@case("move-undo")
def _move_undo(serve: Serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loom.machine import quilt_id

    s, q = _moved(serve, tmp_path)
    config = (q / "config.toml").read_bytes()
    act = succeeds(s, "move-apply", {"old": "notes", "new": "scratch", "notes": True, "author": WHO})["act"]
    refuses(s, "move-undo", {"act": act, "author": WHO}, 409, "other-quilt", "nothing was undone")
    refuses(s, "move-undo", {"act": act, "quilt": quilt_id(q), "author": AGENT}, 403, "author-only", "only the author")
    assert succeeds(s, "move-undo", {"act": act, "quilt": quilt_id(q), "author": WHO})["files"] == 2
    assert (q / "index.md").read_text(encoding="utf-8") == "[a](quilt:notes/a.md)\n"
    assert (q / "config.toml").read_bytes() == config
    refuses(s, "move-undo", {"act": act, "quilt": quilt_id(q), "author": WHO}, 409, "undone", "undone already")
