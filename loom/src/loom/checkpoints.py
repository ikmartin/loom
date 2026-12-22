"""A dedicated desktop checkout. Its local branch holds every checkpoint, main only the snapshots the owner publishes.

The worker owns the Git key. The viewer speaks to its private local socket, never takes a repository, shell command or revision from a browser, and cannot choose a different destination. Normal use of loom serve starts no worker.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import secrets
import socket
import socketserver
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from loom import door

BRANCH = "isaac-gpt/quant-checkpoints"
CURRENT = "refs/heads/" + BRANCH
MAIN = "refs/heads/main"
RECEIPT = "refs/loom/last-published"
MAX_DIFF = 256_000
PRIVATE = re.compile(
    r"(^|/)(\.env(\..*)?|\.ssh|\.keys|\.secrets|secrets|keys|\.aws|\.netrc|\.npmrc|id_rsa|id_ed25519|credentials[^/]*\.json|[^/]+\.(?:pem|p12|key|pfx|p8|loom-tmp))(/|$)|^\.loom/(local|agents|cache)/",
    re.I,
)


class Problem(Exception):
    """An explanation safe for the viewer, without Git's output or credentials."""


def destination(project: str) -> str:
    if not re.fullmatch(r"[\w-]+/[\w.-]+", project, re.ASCII):
        raise Problem("Configure a GitHub owner and repository on the desktop.")
    return f"git@github.com:{project}.git"


class History:
    def __init__(self, quilt: Path, project: str):
        self.root = quilt.resolve()
        self.project = project
        self.remote = destination(project)
        self.git = self.root / ".git"
        self.pending = self.git / "loom-pending.json"
        self.tokens: dict[str, tuple[float, str, str]] = {}
        self.first: float | None = None
        self.changed = 0.0
        self.previous: list[tuple[str, int, int]] = []
        self.fault = ""

    def run(self, *args: str, index: Path | None = None, data: str = "") -> str:
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
        if index:
            env["GIT_INDEX_FILE"] = str(index)
        try:
            done = subprocess.run(
                ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "gc.auto=0", *args],
                cwd=self.root,
                env=env,
                capture_output=True,
                input=data.encode(),
                check=True,
                timeout=35,
            )
            return done.stdout.decode("utf-8", "replace").removesuffix("\n")
        except (OSError, subprocess.SubprocessError) as exc:
            if args[0] in ("ls-remote", "push"):
                raise Problem(
                    "GitHub did not confirm the update. Check access and review again. Local history is safe."
                ) from exc
            raise Problem(
                "Git could not complete the operation. Check the desktop checkout, permissions and available space."
            ) from exc

    def check(self) -> None:
        if not self.git.is_dir() or self.git.is_symlink() or not (self.root / "quilt.toml").is_file():
            raise Problem("Use a dedicated Git checkout rooted at this quilt.")
        if self.run("symbolic-ref", "HEAD") != CURRENT:
            raise Problem(f"Local history requires the {BRANCH} branch.")
        for option in ([], ["--push"]):
            if self.run("remote", "get-url", *option, "--all", "origin") != self.remote:
                raise Problem("Origin changed. Check the GitHub repository configured for this quilt.")
        if any(
            (self.git / p).exists()
            for p in (
                "index.lock",
                "MERGE_HEAD",
                "CHERRY_PICK_HEAD",
                "REVERT_HEAD",
                "rebase-merge",
                "rebase-apply",
                "BISECT_START",
            )
        ) or self.run("diff-index", "--cached", "--name-only", "HEAD", "--"):
            raise Problem("Local history paused. Finish the Git operation or commit staged changes on the desktop.")

    def tick(self, now: float) -> None:
        self.check()
        changes = []
        paths = self.run("ls-files", "-z", "--modified", "--others", "--exclude-standard")
        for name in paths.split("\0"):
            if not name or PRIVATE.search(name):
                continue
            try:
                st = (self.root / name).lstat()
                changes.append((name, st.st_mtime_ns, st.st_size))
            except FileNotFoundError:
                changes.append((name, 0, 0))
        if changes != self.previous:
            self.changed, self.previous = now, changes
        if not changes:
            self.first = None
        elif self.first is None:
            self.first = now
        elif now - self.changed >= 60 or now - self.first >= 300:
            self.checkpoint()

    def checkpoint(self) -> str:
        """Stage only in a temporary index. Refuse a staged change and lock out competing Git writers until the branch moves."""
        with door.lock(self.root):
            self.check()
            head = self.run("rev-parse", "HEAD")
            lock = self.git / "index.lock"
            lock.touch(exist_ok=False)
            try:
                if self.run("diff-index", "--cached", "--name-only", head, "--"):
                    raise Problem("Finish your staged changes first.")
                self.run("read-tree", head, index=lock)
                changed = self.run("ls-files", "-z", "--modified", "--others", "--exclude-standard", index=lock)
                paths = [p for p in changed.split("\0") if p and not PRIVATE.search(p)]
                if paths:
                    self.run(
                        "--literal-pathspecs",
                        "add",
                        "-A",
                        "--pathspec-from-file=-",
                        "--pathspec-file-nul",
                        data="\0".join(paths) + "\0",
                        index=lock,
                    )
                tree = self.run("write-tree", index=lock)
                if tree != self.run("rev-parse", head + "^{tree}"):
                    new = self.run("commit-tree", tree, "-p", head, "-m", "Save quilt changes on the desktop")
                    self.run("update-ref", CURRENT, new, head)
                    head = new
                lock.replace(self.git / "index")
            finally:
                lock.unlink(missing_ok=True)
            self.first, self.previous = None, []
            return head

    def status(self) -> dict[str, Any]:
        self.check()
        return {
            "project": self.project,
            "checkpoint": self.run("log", "-1", "--format=%ct", CURRENT),
            "published": self.run("log", "-1", "--format=%ct", MAIN),
            "dirty": self.first is not None,
            "ahead": self.run("rev-parse", CURRENT + "^{tree}") != self.run("rev-parse", MAIN + "^{tree}"),
            "error": self.fault,
            "uncertain": self.pending.exists(),
        }

    def upstream(self) -> str:
        value = self.run("ls-remote", "--exit-code", self.remote, MAIN)
        return value.split()[0]

    def reconcile(self) -> str:
        base = self.run("rev-parse", MAIN)
        if not self.pending.exists():
            return base
        data = json.loads(self.pending.read_text())
        published, source, old = data["commit"], data["source"], data["base"]
        remote = self.upstream()
        if remote == published and base == old:
            if self.run("rev-parse", "refs/remotes/origin/main") not in (old, published):
                raise Problem("The local tracking branch changed. Check both histories before continuing.")
            self.run(
                "update-ref",
                "--stdin",
                data=f"update {MAIN} {published} {old}\nupdate refs/remotes/origin/main {published}\nupdate {RECEIPT} {source}\n",
            )
            base = published
        if remote != base:
            raise Problem("GitHub changed independently. Resolve the two histories on the desktop before pushing.")
        self.pending.unlink()
        return base

    def review(self) -> dict[str, Any]:
        snap = self.checkpoint()
        base = self.reconcile()
        stats = self.run("diff", "--no-renames", "--numstat", "-z", base, snap, "--")
        files = []
        for entry in stats.split("\0"):
            if not entry:
                continue
            added, removed, path = entry.split(chr(9), 2)  # Git numstat uses two tabs before the unescaped path.
            if PRIVATE.search(path):
                raise Problem("Private files in this snapshot require manual review on the desktop.")
            if path.startswith(".loom/") and path.endswith(".jsonl") and removed != "0":
                raise Problem("A Loom log lost entries. Check it on the desktop before publishing.")
            files.append({"path": path, "added": added, "removed": removed})
        then = RECEIPT if self.run("for-each-ref", "--format=%(refname)", RECEIPT) else MAIN
        ahead = int(self.run("rev-list", "--count", snap, "^" + then))
        patch = self.run("diff", "--no-ext-diff", "--no-textconv", "--no-renames", base, snap, "--")
        now = time.monotonic()
        self.tokens = {k: v for k, v in list(self.tokens.items())[-15:] if v[0] > now}
        token = secrets.token_urlsafe(24)
        if files:
            self.tokens[token] = (now + 900, base, snap)
        return {
            "token": token,
            "files": files,
            "ahead": ahead,
            "diff": patch[:MAX_DIFF],
            "truncated": len(patch) > MAX_DIFF,
            "source": snap[:9],
        }

    def push(self, token: str, message: str) -> dict[str, Any]:
        self.check()
        review = self.tokens.get(token)
        if not review or review[0] < time.monotonic():
            raise Problem("This review expired. Review changes again before pushing.")
        if not message.strip() or len(message) > 200 or any(ord(c) < 32 for c in message):
            raise Problem("Enter a one-line commit message of at most 200 characters.")
        _, base, snap = review
        if self.reconcile() != base or self.upstream() != base:
            raise Problem("GitHub or the published snapshot changed. Review both histories before pushing.")
        published = self.run("commit-tree", snap + "^{tree}", "-p", base, "-m", message.strip())
        tmp = self.pending.with_suffix(".tmp")
        tmp.write_text(json.dumps({"base": base, "source": snap, "commit": published}))
        tmp.replace(self.pending)
        self.run("push", "--no-follow-tags", "--recurse-submodules=no", self.remote, published + ":" + MAIN)
        if self.reconcile() != published:
            raise Problem("GitHub did not confirm the new commit. Review again.")
        self.tokens.clear()
        return {"commit": published}


def dispatch(history: History, request: dict[str, Any]) -> dict[str, Any]:
    if request.pop("root", None) != str(history.root):
        raise Problem("This viewer and the history service are serving different quilts.")
    if request == {"action": "status"}:
        return history.status()
    if request == {"action": "review"}:
        return history.review()
    if (
        set(request) == {"action", "token", "message"}
        and request["action"] == "push"
        and all(isinstance(v, str) for v in request.values())
    ):
        return history.push(request["token"], request["message"])
    raise Problem("Invalid history request.")


@contextlib.contextmanager
def writing() -> Iterator[None]:
    """Keep an update from interrupting a viewer write, a checkpoint or a publication."""
    path = os.environ.get("LOOM_UPDATE_SOCKET")
    if path:
        with Path(path).with_name("busy").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            yield
    else:
        yield


def ask(path: str, quilt: Path, request: dict[str, Any], *, updates: bool = False) -> dict[str, Any]:
    """The viewer passes only the action and review data, pinning the root from its own session."""
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(5 if updates else 130)
            sock.connect(path)
            sock.sendall(json.dumps({**request, "root": str(quilt.resolve())}).encode() + b"\n")
            with sock.makefile("rb") as reply:
                result: dict[str, Any] = json.loads(reply.readline(8 << 20))
                return result
    except (OSError, ValueError):
        if updates:
            return {"error": "offline"}
        return {"error": "Could not reach the desktop history service. Check its status before retrying."}


def worker(history: History, path: Path) -> None:
    """One queue for saves, reviews and pushes. A failed network operation never stops local saves."""

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(4)
            try:
                request = json.loads(self.rfile.readline(4096))
                if not isinstance(request, dict):
                    raise ValueError
                with writing():
                    answer = dispatch(history, request)
            except Problem as exc:
                answer = {"error": str(exc)}
            except (OSError, ValueError, KeyError):
                answer = {"error": "Check the desktop history service and its files."}
            with contextlib.suppress(OSError):
                self.wfile.write(json.dumps(answer).encode() + b"\n")

    path.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        path.chmod(0o600)
        next_check = 0.0
        while True:
            now = time.monotonic()
            if now >= next_check:
                try:
                    with writing():
                        history.tick(now)
                    history.fault = ""
                except (Problem, OSError) as exc:
                    history.fault = (
                        str(exc) if isinstance(exc, Problem) else "Check permissions on the quilt and its Git folder."
                    )
                next_check = now + 10
            server.timeout = max(0, next_check - time.monotonic())
            server.handle_request()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local history for a dedicated desktop quilt")
    parser.add_argument("root", type=Path)
    parser.add_argument("project")
    parser.add_argument("socket", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    worker(History(args.root, args.project), args.socket)
