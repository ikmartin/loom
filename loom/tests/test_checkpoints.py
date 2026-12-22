"""The local history branch and a file-only stand-in for the pinned GitHub repository."""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from loom import checkpoints as cp
from loom.serve import Session, listen
from test_serve import _get, _post


def git(at: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=at, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, cp.History]:
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    q, remote = tmp_path / "my quilt", tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", "-b", "main", str(remote))
    git(tmp_path, "init", "-b", "main", str(q))
    git(q, "config", "user.name", "Test")
    git(q, "config", "user.email", "author@example.org")
    (q / "quilt.toml").touch()
    (q / "paper.md").write_text("First\n")
    (q / ".gitignore").write_text("*.aux\n")
    git(q, "add", ".")
    git(q, "commit", "-m", "First")
    git(q, "remote", "add", "origin", str(remote))
    git(q, "push", "-u", "origin", "main")
    git(q, "switch", "-c", cp.BRANCH)
    monkeypatch.setattr(cp, "destination", lambda project: str(remote))
    return q, remote, cp.History(q, "author/quilt")


def test_automatic_checkpoints_and_only_one_reviewed_commit_goes_to_github(pair: Any) -> None:
    q, remote, h = pair
    old = git(remote, "rev-parse", "main")
    paper = q / "paper.md"
    paper.write_text("A draft\n")
    h.tick(0)
    h.tick(59)
    assert git(q, "rev-parse", "HEAD") == old
    h.tick(60)
    draft = git(q, "rev-parse", "HEAD")
    assert draft != old and not git(q, "status", "--porcelain")
    paper.write_text("Reviewed\n")
    (q / ".loom").mkdir(exist_ok=True)
    (q / ".loom/comments.jsonl").write_text('{"by":"person","name":"Isaac"}\n')
    (q / "new note.md").write_text("New\n")
    (q / "ref").symlink_to("paper.md")
    (q / "paper.aux").touch()
    (q / ".env").write_text("private")
    (q / ".loom/local/temporary").touch()
    review = h.review()
    assert review["ahead"] == 2 and git(remote, "rev-parse", "main") == old
    assert {x["path"] for x in review["files"]} == {"paper.md", "new note.md", "ref", ".loom/comments.jsonl"}
    assert "+Reviewed" in review["diff"]
    paper.write_text("Later\n")
    h.review()
    receipt = h.push(review["token"], "Reviewed paper")
    assert receipt["commit"] == git(remote, "rev-parse", "main")
    assert git(remote, "log", "--format=%s") == "Reviewed paper\nFirst"
    assert git(remote, "show", "main:paper.md") == "Reviewed"
    assert git(remote, "show", "main:.loom/comments.jsonl").endswith('"Isaac"}')
    assert git(remote, "show", "main:ref") == "paper.md"
    assert git(q, "show", draft + ":paper.md") == "A draft"
    assert git(q, "show", "HEAD:paper.md") == "Later"
    assert git(q, "rev-parse", "main") == receipt["commit"]
    assert [f["path"] for f in h.review()["files"]] == ["paper.md"]
    with pytest.raises(cp.Problem):
        h.push(review["token"], "Again")


def test_continuous_writing_and_staged_work(pair: Any) -> None:
    q, remote, h = pair
    for i in range(0, 301, 30):
        (q / "paper.md").write_text(str(i))
        h.tick(i)
    assert git(q, "show", "HEAD:paper.md") == "300"
    assert git(remote, "show", "main:paper.md") == "First"
    (q / "paper.md").write_text("Mine")
    git(q, "add", "paper.md")
    (q / "paper.md").write_text("Also mine")
    with pytest.raises(cp.Problem):
        h.review()
    assert git(q, "show", ":paper.md") == "Mine"
    assert git(q, "show", "HEAD:paper.md") == "300"


def test_divergence_or_changed_destination_never_overwrites_the_remote(pair: Any) -> None:
    q, remote, h = pair
    (q / "paper.md").write_text("Desktop")
    token = h.review()["token"]
    elsewhere = q.parent / "other"
    git(q, "clone", str(remote), str(elsewhere))
    (elsewhere / "paper.md").write_text("Laptop")
    git(elsewhere, "-c", "user.name=Other", "-c", "user.email=other@example.org", "commit", "-am", "Laptop")
    git(elsewhere, "push", "origin", "main")
    with pytest.raises(cp.Problem, match="changed"):
        h.push(token, "Publication")
    assert git(remote, "show", "main:paper.md") == "Laptop"
    assert git(q, "show", "HEAD:paper.md") == "Desktop"
    git(q, "remote", "set-url", "--push", "origin", str(elsewhere))
    with pytest.raises(cp.Problem):
        h.review()


def test_preview_survives_offline_and_failed_push_can_be_retried(pair: Any) -> None:
    q, remote, h = pair
    (q / "paper.md").write_text("Changed")
    moved = remote.rename(remote.with_name("offline"))
    preview = h.review()
    with pytest.raises(cp.Problem):
        h.push(preview["token"], "Publish")
    moved.rename(remote)
    assert h.push(preview["token"], "Publish")["commit"] == git(remote, "rev-parse", "main")
    assert not h.review()["files"]


def test_history_is_opt_in_and_only_the_local_viewer_can_request_it(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    q, remote, h = pair
    session = Session(q)
    public = "https://loom.example"

    def ask(socket: str, root: Path, request: dict[str, Any]) -> dict[str, Any]:
        return cp.dispatch(h, {**request, "root": str(root)})

    monkeypatch.setattr(cp, "ask", ask)
    for enabled in (False, True):
        if enabled:
            monkeypatch.setenv("LOOM_HISTORY_SOCKET", "/private/history")
        server = listen(session, q, 0, public_origin=public)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_port
        origin = f"http://127.0.0.1:{port}"
        data = b'{"action":"status"}'
        try:
            assert bool(json.loads(_get(port, "/api/state")[2]).get("history")) == enabled
            assert not json.loads(_get(port, "/api/state", "loom.example")[2]).get("history")
            assert _post(port, "/api/history", data, public, "loom.example")[0] in (403, 404)
            assert _post(port, "/api/history", data, origin, site="cross-site")[0] == 403
            status, body = _post(port, "/api/history", data, origin)
            assert status == (200 if enabled else 404)
            if enabled:
                assert json.loads(body)["project"] == "author/quilt"
        finally:
            server.shutdown()
            server.server_close()


def test_arbitrary_paths_commands_and_stale_reviews_are_refused(pair: Any) -> None:
    q, remote, h = pair
    for body in (
        {"action": "push", "token": "", "message": "Test", "remote": "other"},
        {"action": "push", "token": "bad", "message": "Test"},
        {"action": "pull"},
    ):
        with pytest.raises(cp.Problem):
            cp.dispatch(h, {"root": str(q), **body})
    assert not h.review()["files"]
    assert git(remote, "rev-parse", "main") == git(q, "rev-parse", "main")


def test_receipt_recovers_after_losing_the_push_reply(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    q, remote, h = pair
    (q / "paper.md").write_text("Accepted by the remote")
    review = h.review()
    original = h.run

    def interrupted(*args: str, **kwargs: Any) -> str:
        value: str = original(*args, **kwargs)
        if args[0] == "push":
            raise cp.Problem("Interrupted")
        return value

    monkeypatch.setattr(h, "run", interrupted)
    with pytest.raises(cp.Problem, match="Interrupted"):
        h.push(review["token"], "One publication")
    assert h.pending.exists()
    again = cp.History(q, "author/quilt")
    assert not again.review()["files"]
    assert not again.pending.exists()
    assert git(q, "rev-parse", "main") == git(remote, "rev-parse", "main")
    assert git(remote, "rev-list", "--count", "main") == "2"


def test_review_refuses_truncated_logs_and_records_deletions(pair: Any) -> None:
    q, remote, h = pair
    (q / ".loom").mkdir(exist_ok=True)
    log = q / ".loom/comments.jsonl"
    log.write_text("one\ntwo\n")
    (q / "paper.md").unlink()
    review = h.review()
    assert any(x["path"] == "paper.md" and x["removed"] == "1" for x in review["files"])
    h.push(review["token"], "Log")
    log.write_text("one\n")
    with pytest.raises(cp.Problem, match="log"):
        h.review()
    assert git(remote, "show", "main:.loom/comments.jsonl") == "one\ntwo"
