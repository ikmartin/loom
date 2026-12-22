"""Exercise the desktop supervisor with disposable release directories and synthetic CI responses."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from loom import checkpoints, updater

OLD, NEW, OTHER = ("a" * 40, "b" * 40, "c" * 40)


def test_only_the_loom_main_push_workflow_can_select_a_release() -> None:
    run = {
        "head_sha": NEW,
        "workflow_id": updater.WORKFLOW,
        "path": ".github/workflows/ci.yml",
        "head_branch": "main",
        "head_repository": {"full_name": updater.REPO},
        "event": "push",
        "status": "completed",
        "conclusion": "success",
    }
    assert updater.verified(run) == NEW
    for key, bad in {
        "head_sha": "main",
        "event": "pull_request",
        "workflow_id": 1,
        "head_repository": {"full_name": "fork/loom"},
        "status": "in_progress",
        "conclusion": "failure",
        "head_branch": "topic",
        "path": "another",
    }.items():
        with pytest.raises(ValueError):
            updater.verified({**run, key: bad})


@pytest.fixture
def desktop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> updater.Supervisor:
    updater.save(tmp_path / "config.json", {"root": "quilt", "tools": "tools", "bootstrap": OLD})
    updater.save(tmp_path / "state.json", {"installed": OLD, "automatic": True})
    for sha in [OLD, NEW]:
        d = tmp_path / "releases" / sha
        d.mkdir(parents=True)
        (d / "version").write_text("1.0")
        (d / "revision").write_text(sha)
    (tmp_path / "current").symlink_to(tmp_path / "releases" / OLD)
    (tmp_path / "control").mkdir()
    (tmp_path / "control" / "busy").touch()
    monkeypatch.setenv("LOOM_UPDATE_SOCKET", str(tmp_path / "control" / "updates.sock"))
    monkeypatch.setattr(updater, "checkout", lambda *args: None)
    monkeypatch.setattr(updater, "latest", lambda: NEW)
    monkeypatch.setattr(updater, "command", lambda *args, **kwargs: "")
    monkeypatch.setattr(updater, "healthy", lambda cfg, sha: True)
    return updater.Supervisor(tmp_path)


def test_manual_check_and_rollback(desktop: updater.Supervisor) -> None:
    d = desktop
    d.work("check")
    assert d.info["latest"] == NEW and d.info["installed"] == OLD
    d.work("auto")
    assert d.info["previous"] == OLD and d.info["updated"]
    assert (d.root / "current").resolve().name == NEW
    d.work("rollback")
    assert (d.root / "current").resolve().name == OLD
    assert not updater.Supervisor(d.root).info["automatic"]
    d.next = 0
    d.tick()
    assert not d.busy
    d.request({"root": "quilt", "action": "automatic", "enabled": True})
    assert updater.Supervisor(d.root).info["automatic"]


def test_failed_candidate_recovers_and_is_not_retried(
    desktop: updater.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    probes = []

    def ok(config, sha):
        probes.append(sha)
        return sha == OLD

    monkeypatch.setattr(updater, "healthy", ok)
    desktop.work("auto")
    desktop.work("auto")
    assert probes == [NEW, OLD]
    assert desktop.info["error"] == "reverted"
    assert (desktop.root / "current").resolve().name == OLD
    assert desktop.info["failed"] == NEW and not desktop.info["pending"]


def test_recover_interruption(desktop: updater.Supervisor) -> None:
    desktop.record(pending=NEW)
    desktop.restart(NEW)
    resumed = updater.Supervisor(desktop.root)
    resumed.recover()
    assert (desktop.root / "current").resolve().name == OLD
    assert json.loads(desktop.state.read_text())["failed"] == NEW


def test_never_interrupt_a_push(desktop: updater.Supervisor, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(updater.time, "sleep", lambda _: None)
    with checkpoints.writing():
        desktop.work("auto")
    assert desktop.info["error"] == "writing" and desktop.info["installed"] == OLD
    assert (desktop.root / "current").resolve().name == OLD


def test_changed_or_failed_build_leaves_current_intact(
    desktop: updater.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    heads = iter([NEW, OTHER])
    monkeypatch.setattr(updater, "latest", lambda: next(heads))
    desktop.work("auto")
    assert desktop.info["error"] == "changed"
    monkeypatch.setattr(updater, "latest", lambda: NEW)

    def broken(*args):
        raise OSError

    monkeypatch.setattr(updater, "build", broken)
    desktop.work("auto")
    assert desktop.info["error"] == "failed"
    assert (desktop.root / "current").resolve().name == OLD


def test_requests_are_pinned_and_cannot_choose_code(desktop: updater.Supervisor) -> None:
    for invalid in [
        {"action": "auto"},
        {"action": "update", "installed": OLD, "sha": NEW},
        {"action": "status", "root": "other"},
        {"action": "automatic", "enabled": "no"},
        {"action": "rollback", "installed": OLD},
    ]:
        with pytest.raises(ValueError):
            desktop.request({"root": "quilt", **invalid})
    assert desktop.request({"action": "update", "installed": OTHER, "root": "quilt"}) == {"error": "changed"}
    desktop.busy = "checking"
    assert desktop.request({"action": "update", "installed": OLD, "root": "quilt"}) == {"error": "busy"}
    assert desktop.request({"action": "status", "root": "quilt"})["version"] == "1.0"
