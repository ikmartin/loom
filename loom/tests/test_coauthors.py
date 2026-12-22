"""An owner's SSH viewer and Tailscale Serve using a private Unix socket share a quilt."""

from __future__ import annotations

import http.client
import json
import socket
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from course import course
from loom import records
from loom.serve import Session, listen
from test_blocks_served import MD, Page
from test_serve import _get

ORIGIN = "https://machine.example.ts.net:8443"


class Member(Page):
    def __init__(self, quilt: Path, path: Path, login: str):
        super().__init__(quilt, 0)
        self.path, self.login = path, login

    def request(self, path: str, data: object = None, origin: str = ORIGIN) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("localhost", timeout=5)
        conn.sock = socket.socket(socket.AF_UNIX)
        conn.sock.settimeout(5)
        conn.sock.connect(str(self.path))
        headers = {"Sec-Fetch-Site": "same-origin", "Origin": origin}
        if self.login:
            headers["Tailscale-User-Login"] = self.login
        try:
            conn.request(
                "POST" if data is not None else "GET", path, json.dumps(data) if data is not None else None, headers
            )
        except BrokenPipeError:
            pass  # A refusal on the headers can arrive before the client sends the body.
        response = conn.getresponse()
        result = response.status, response.read()
        conn.close()
        return result

    def get(self, path: str) -> Any:
        status, body = self.request(path)
        assert status == 200, body
        return json.loads(body)

    def post(self, path: str, **asked: Any) -> tuple[int, Any]:
        status, body = self.request(path, asked)
        return status, json.loads(body) if body else None


def test_two_people_keep_each_others_work_but_not_each_others_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    q = course(tmp_path / "quilt")
    config = tmp_path / "authors.toml"
    config.write_text(
        f'origin="{ORIGIN}"\nowner="one@github"\nparent="https://desk.example"\n[authors]\n"one@github"="One"\n"two@github"="Two"\n'
    )

    (tmp_path / "index.html").write_text(
        """<html><head><meta http-equiv="content-security-policy" content="default-src 'none'"></head></html>"""
    )
    with tempfile.TemporaryDirectory(dir="/tmp") as short:
        path = Path(short) / "serve.sock"
        monkeypatch.setenv("LOOM_TAILSCALE_AUTHORS", str(config))
        monkeypatch.setenv("LOOM_TAILSCALE_SOCKET", str(path))
        monkeypatch.setenv("LOOM_HISTORY_SOCKET", "/does/not/exist")
        (tmp_path / "busy").touch()
        (tmp_path / "revision").write_text("ab" * 20)
        monkeypatch.setenv("LOOM_UPDATE_SOCKET", str(tmp_path / "absent.sock"))
        monkeypatch.setenv("LOOM_RELEASE_FILE", str(tmp_path / "revision"))
        server = listen(Session(q), tmp_path, 0, research_parent="http://127.0.0.1:8765", restart=threading.Event())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            one, two = (Member(q, path, login + "@github") for login in ("one", "two"))
            for login in ("", "other@github"):
                unknown = Member(q, path, login)
                for resource in ("/", "/api/state", "/api/files", "/api/records"):
                    assert unknown.request(resource)[0] == 403
                assert unknown.request("/api/keep", {})[0] == 403
            assert _get(server.server_port, "/api/state", "machine.example.ts.net:8443")[0] == 403
            assert one.get("/api/state")["history"]
            assert one.get("/api/state")["release"] == "ab" * 20
            assert one.post("/api/updates", action="status")[1] == {"error": "offline"}
            for i in range(2):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                if i:
                    conn.sock = socket.socket(socket.AF_UNIX)
                    conn.sock.connect(str(path))
                headers = {"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-site"}
                if i:
                    headers["Tailscale-User-Login"] = "one@github"
                conn.request("GET", "/?research=1", headers=headers)
                response = conn.getresponse()
                expected = "https://desk.example" if i else "http://127.0.0.1:8765"
                assert response.status == 200 and f"frame-ancestors {expected};" in (
                    response.getheader("Content-Security-Policy") or ""
                )
                assert f'data-loom-parent="{expected}"'.encode() in response.read()
                conn.close()
            for member, opened in [(one, "stopping.org"), (two, MD)]:
                assert member.post("/api/here", viewer="same", view="docs", opened=opened)[0] == 204
            assert one.get("/api/here")["place"]["opened"] == "stopping.org"
            assert two.get("/api/here")["place"]["opened"] == MD
            with ThreadPoolExecutor(max_workers=4) as pool:
                names = list(
                    pool.map(lambda member: member.get("/api/settings")["settings"]["author"]["name"], [one, two] * 6)
                )
            assert names == ["One", "Two"] * 6
            assert one.get("/api/state")["restartable"]
            state = two.get("/api/state")
            assert state["account"] == {"name": "Two", "owner": False}
            assert "release" not in state
            assert not state.get("restartable") and not state.get("history")
            assert two.request("/api/keep", {}, "https://elsewhere.example")[0] == 403
            for admin in ("updates", "history", "restart", "quilt", "deny", "role", "modes", "open"):
                assert two.request("/api/" + admin, {})[0] == 403
            for key in ("author", "notes", "files", "library"):
                assert two.request("/api/settings", {key: {"name": "One"}})[0] == 403
            assert two.post("/api/settings", appearance={"theme": "dark"})[0] == 200
            assert two.get("/api/settings")["settings"]["appearance"]["theme"] == "dark"
            assert one.get("/api/settings")["settings"]["appearance"]["theme"] != "dark"
            assert two.post("/api/tabs", quilt=state["quilt"], tabs={"panes": []})[0] == 204
            assert two.get("/api/tabs") == {"panes": []}
            assert one.get("/api/tabs") is None
            note = two.file("/api/comments", MD, "one step at a time", body="Why?", name="One")
            assert one.post("/api/reply", id=note, body="Here")[0] in (200, 201)
            row = two.records(MD)["comments"][0]
            assert row["name"] == "Two" and row["thread"][0]["name"] == "One"
            assert two.post("/api/unreply", id=note, reply=row["thread"][0]["id"])[0] != 200
            edit = one.file("/api/suggestions", MD, "its first visit", new="the first time", body="")
            assert two.post("/api/keep", document=MD, id=edit)[0] == 200
            review = one.get("/api/waiting")
            assert any(x["id"] == edit and x["author"] == "One" and x["decidedBy"] == "Two" for x in review["decided"])
            assert any(x["id"] == note and x["author"] == "Two" for x in review["items"])
            assert "the first time" in (q / MD).read_text()
            assert [
                (a["event"], a["name"]) for a in map(json.loads, (q / records.SUGGESTIONS).read_text().splitlines())
            ] == [("filed", "One"), ("kept", "Two")]
            assert Page(q, server.server_port).get("/api/state")["account"]["name"] == "One"
        finally:
            server.shutdown()
            server.server_close()
