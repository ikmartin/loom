"""Linux desktop update supervisor. Installed separately, outside the releases it replaces."""

from __future__ import annotations

import contextlib
import fcntl
import http.client
import json
import logging
import os
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "ikmartin/loom"
WORKFLOW = 455807181
INTERVAL = 900
SHA = re.compile("[0-9a-f]{40}")
SERVICES = ("vdesk-loom.service", "loom-quant-history.service")


def latest() -> str:
    """Only successful push runs of this repository's CI on main. Never pull requests or fork artifacts."""
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{WORKFLOW}/runs"
    with urllib.request.urlopen(url + "?branch=main&event=push&status=success&per_page=1", timeout=20) as r:
        data = json.loads(r.read(1 << 20))
    return verified(data["workflow_runs"][0])


def verified(run: dict[str, Any]) -> str:
    sha = str(run["head_sha"])
    expected = {
        "workflow_id": WORKFLOW,
        "path": ".github/workflows/ci.yml",
        "head_branch": "main",
        "event": "push",
        "status": "completed",
        "conclusion": "success",
    }
    if (
        not SHA.fullmatch(sha)
        or run["head_repository"]["full_name"] != REPO
        or any(run.get(k) != v for k, v in expected.items())
    ):
        raise ValueError("Unexpected CI run")
    return sha


def command(*argv: str | Path, timeout: int = 180) -> str:
    return subprocess.run(
        argv,
        check=True,
        timeout=timeout,
        stdout=subprocess.PIPE,
        text=True,
        env={
            "HOME": str(Path.home()),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
        },
    ).stdout.strip()


def checkout(root: Path, base: str, sha: str, stage: Path) -> None:
    """Fetch via public HTTPS. Check ancestry in Git before materializing either half of the application."""
    if not SHA.fullmatch(sha) or not SHA.fullmatch(base):
        raise ValueError("Invalid revision")
    repo = root / "source.git"
    if not repo.exists():
        command("git", "init", "--bare", repo)
    git = ("git", "--git-dir", str(repo))
    command(*git, "config", "remote.origin.url", f"https://github.com/{REPO}.git")
    command(*git, "config", "remote.origin.promisor", "true")
    command(*git, "config", "remote.origin.partialclonefilter", "blob:none")
    command(*git, "fetch", "--no-tags", "--filter=blob:none", "origin", "refs/heads/main:refs/heads/main")
    command(*git, "merge-base", "--is-ancestor", base, sha)
    command(*git, "merge-base", "--is-ancestor", sha, "refs/heads/main")
    command(
        *git,
        "--work-tree",
        stage,
        "restore",
        "--source",
        sha,
        "--worktree",
        "--",
        "loom/src",
        "loom/pyproject.toml",
        "loom/uv.lock",
        "viewer",
        timeout=600,
    )


def build(root: Path, tools: Path, base: str, sha: str) -> None:
    dest = root / "releases" / sha
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)
        checkout(root, base, sha, stage)
        if dest.is_dir():
            if (dest / "revision").read_text().strip() != sha:
                raise ValueError("Unexpected release directory")
            return
        # Only the staging tree is writable. No desktop home, quilt, credentials or systemd bus.
        command(
            "bwrap",
            "--die-with-parent",
            "--new-session",
            "--unshare-pid",
            "--clearenv",
            "--ro-bind",
            "/usr",
            "/usr",
            "--ro-bind",
            "/etc",
            "/etc",
            "--ro-bind",
            "/run/systemd/resolve",
            "/run/systemd/resolve",
            "--symlink",
            "usr/bin",
            "/bin",
            "--symlink",
            "usr/lib",
            "/lib",
            "--symlink",
            "usr/lib64",
            "/lib64",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
            "--ro-bind",
            tools,
            "/tools",
            "--bind",
            stage,
            "/opt/loom",
            "--setenv",
            "PATH",
            "/tools/bin:/tools/py/bin:/usr/bin:/bin",
            "--setenv",
            "HOME",
            "/tmp",
            "--chdir",
            "/opt/loom",
            "/bin/sh",
            "-ec",
            BUILD,
            timeout=600,
        )
        if not (stage / "viewer/build/index.html").is_file():
            raise ValueError("Missing viewer")
        (stage / "revision").write_text(sha + "\n")
        stage.rename(dest)


BUILD = """
cd viewer
npm ci --no-audit --no-fund
npm run build
cd ../loom
UV_PROJECT_ENVIRONMENT=/opt/loom/venv uv sync --locked --no-dev --no-install-project --python /usr/bin/python3.11
echo /opt/loom/loom/src > ../venv/lib/python3.11/site-packages/loom-desktop.pth
../venv/bin/python -IB -c 'from loom import __version__,serve,checkpoints; assert not serve.unbuilt(serve.VIEWER); print(__version__)' > ../version
cd ..
mv viewer/build compiled
rm -rf viewer
mkdir viewer
mv compiled viewer/build
"""


def probe(config: dict[str, Any], sha: str) -> bool:
    """Verify that a new process is serving the intended quilt on both listeners, including its frame policy."""

    def get(path: str, remote: bool = False, **headers: str) -> tuple[int, bytes, str]:
        c = http.client.HTTPConnection("127.0.0.1", config["port"], timeout=3)
        try:
            if remote:
                c.sock = socket.socket(socket.AF_UNIX)
                c.sock.settimeout(3)
                c.sock.connect(config["socket"])
            c.request("GET", path, headers=headers)
            response = c.getresponse()
            return response.status, response.read(8 << 20), response.getheader("Content-Security-Policy") or ""
        finally:
            c.close()

    with open(config["authors"], "rb") as stream:
        team = tomllib.load(stream)
    login = team["owner"]
    auth = {"Tailscale-User-Login": login}
    if get("/api/state", True)[0] != 403:
        return False
    local = json.loads(get("/api/state")[1])
    state = json.loads(get("/api/state", True, **auth)[1])
    if (
        state.get("account") != {"name": team["authors"][login], "owner": True}
        or state.get("run") != local.get("run")
        or state.get("quilt") != config["quilt"]
        or not state.get("history")
        or not state.get("restartable")
    ):
        return False
    if sha != config["bootstrap"] and state.get("release") != sha:
        return False
    if not json.loads(get("/api/files", True, **auth)[1]).get("files"):
        return False
    for remote, parent in [(False, config["local_parent"]), (True, team["parent"])]:
        status, html, policy = get(
            "/?research=1",
            remote,
            **{"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-site", **(auth if remote else {})},
        )
        if (
            status != 200
            or f"frame-ancestors {parent};" not in policy
            or f'data-loom-parent="{parent}"'.encode() not in html
        ):
            return False
    entries = re.findall(rb'import\("(/_app/immutable/entry/[a-zA-Z0-9._-]+\.js)"\)', html)
    if not entries:
        return False
    for entry in entries:
        status, script, _ = get(entry.decode(), True, **auth)
        if status != 200 or not script or script.startswith(b"<!"):
            return False
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(3)
        sock.connect(config["history"])
        sock.sendall(json.dumps({"root": config["root"], "action": "status"}).encode() + b"\n")
        with sock.makefile("rb") as reader:
            history = json.loads(reader.readline(4096))
        return bool(history.get("project")) and not history.get("error")


def healthy(config: dict[str, Any], sha: str) -> bool:
    for _ in range(15):
        time.sleep(1)
        try:
            if probe(config, sha):
                return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
            pass
    return False


def save(path: Path, state: dict[str, Any]) -> None:
    part = path.with_suffix(".tmp")
    with part.open("w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    part.replace(path)


class Supervisor:
    def __init__(self, root: Path):
        self.root = root
        self.config = json.loads((root / "config.json").read_text())
        self.state = root / "state.json"
        self.lock = threading.RLock()
        self.busy = ""
        self.info: dict[str, Any] = json.loads(self.state.read_text())
        self.next = time.monotonic() + INTERVAL

    def record(self, **values: Any) -> None:
        with self.lock:
            updated = {**self.info, **values}
            save(self.state, updated)
            self.info = updated

    def restart(self, sha: str) -> None:
        # A shared lock covers writes in the viewer and the history worker, including any push in flight.
        release = self.root / "releases" / sha
        if not SHA.fullmatch(sha) or not (release / "version").is_file():
            raise ValueError("Unknown release")
        link = self.root / "next"
        link.unlink(missing_ok=True)
        link.symlink_to(release)
        link.replace(self.root / "current")
        command("systemctl", "--user", "restart", *SERVICES, timeout=70)

    @contextlib.contextmanager
    def quiet(self) -> Iterator[None]:
        with (self.root / "control" / "busy").open("rb") as f:
            for attempt in range(25):
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if attempt == 24:
                        raise
                    time.sleep(0.1)
            yield

    def recover(self) -> None:
        """An interrupted switch always starts by recovering the last verified release."""
        old = self.info["installed"]
        with self.quiet():
            self.restart(old)
        if not healthy(self.config, old):
            raise RuntimeError("Previous release failed its health check")
        self.record(pending="", failed=self.info["pending"], error="reverted")

    def switch(self, sha: str, rollback: bool) -> None:
        old = self.info["installed"]
        try:
            with self.quiet():
                self.record(pending=sha)
                self.restart(sha)
        except BlockingIOError:
            self.record(error="writing")
            return
        except Exception:
            if not self.info.get("pending"):
                raise
            logging.exception("Could not start the candidate")
        else:
            try:
                passed = healthy(self.config, sha)
            except Exception:
                logging.exception("Health probe failed")
                passed = False
            if passed:
                self.record(
                    installed=sha,
                    previous=old,
                    updated=int(time.time()),
                    pending="",
                    failed="",
                    automatic=False if rollback else self.info["automatic"],
                    error="",
                )
                return
        self.recover()

    def work(self, action: str) -> None:
        try:
            old = self.info["installed"]
            if action == "rollback":
                self.switch(self.info["previous"], True)
                return
            sha = latest()
            offered = self.info.get("latest")
            self.record(latest=sha, checked=int(time.time()))
            if action == "update" and offered != sha:
                self.record(error="changed")
                return
            if action == "check" or sha == old or (action == "auto" and sha == self.info.get("failed")):
                if sha != self.info.get("failed"):
                    self.record(error="")
                return
            self.busy = "building"
            build(self.root, Path(self.config["tools"]), old, sha)
            if latest() != sha:
                self.record(error="changed")
                return
            self.busy = "switching"
            self.switch(sha, False)
            if self.info["installed"] == sha and not self.info.get("pending"):
                self.prune()
        except Exception:
            logging.exception("Desktop update failed")
            self.record(error="recovery" if self.info.get("pending") else "failed")
        finally:
            with self.lock:
                self.busy = ""

    def prune(self) -> None:
        keep = {self.info["installed"], self.info.get("previous"), self.config["bootstrap"]}
        for path in (self.root / "releases").iterdir():
            if SHA.fullmatch(path.name) and path.name not in keep and not path.is_symlink():
                try:
                    if (path / "revision").read_text().strip() == path.name:
                        shutil.rmtree(path)
                except OSError:
                    logging.exception("Could not remove old release")

    def request(self, data: dict[str, Any], *, timer: bool = False) -> dict[str, Any]:
        with self.lock:
            act = data.get("action")
            if data.get("root") != self.config["root"]:
                raise ValueError
            fields = {"root", "action"}
            if act == "automatic":
                fields.add("enabled")
            if act in ("update", "rollback"):
                fields.add("installed")
            if set(data) != fields:
                raise ValueError
            if act == "status":
                pass
            elif self.busy or self.info.get("pending"):
                return {"error": "busy"}
            elif act == "automatic" and isinstance(data.get("enabled"), bool):
                self.record(automatic=data["enabled"])
            elif (act in ("check", "update", "rollback") or (timer and act == "auto")) and (
                act != "rollback" or self.info.get("previous")
            ):
                if act in ("update", "rollback") and data.get("installed") != self.info["installed"]:
                    return {"error": "changed"}
                self.busy = "switching" if act == "rollback" else "checking"
                threading.Thread(target=self.work, args=(act,), daemon=True).start()
            else:
                raise ValueError
            version = (self.root / "releases" / self.info["installed"] / "version").read_text().strip()
            return {**self.info, "busy": self.busy, "version": version}

    def tick(self) -> None:
        with self.lock:
            if self.info.get("pending") and not self.busy:
                # Retry an interrupted recovery even when the operator has paused updates.
                self.recover()
                return
            if time.monotonic() >= self.next and not self.busy:
                self.next = time.monotonic() + INTERVAL
                if self.info["automatic"]:
                    self.request({"root": self.config["root"], "action": "auto"}, timer=True)


def serve(root: Path) -> None:
    supervisor = Supervisor(root)
    if supervisor.info.get("pending"):
        supervisor.recover()
    path = root / "control" / "updates.sock"

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(3)
            try:
                data = json.loads(self.rfile.readline(4096))
                if not isinstance(data, dict):
                    raise ValueError
                result = supervisor.request(data)
            except (ValueError, OSError):
                result = {"error": "invalid"}
            self.wfile.write(json.dumps(result).encode() + b"\n")

    path.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        path.chmod(0o600)
        server.timeout = 2
        while True:
            server.handle_request()
            supervisor.tick()


if __name__ == "__main__":
    os.umask(0o077)
    serve(Path(sys.argv[1]).resolve())
