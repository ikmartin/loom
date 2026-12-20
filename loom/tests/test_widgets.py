"""The second listener, which serves a quilt's HTML files to run in the viewer's tabs (`loom.widgets`): what it serves and refuses, its policy with the internet off and on, what it knows of each page it served; and that the viewer's server answers nothing a widget asks of it."""

from __future__ import annotations

import contextlib
import email.utils
import http.client
import itertools
import json
import re
import socket
import subprocess
import threading
import time
import tracemalloc
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from loom import person, quiltfile, widgets
from loom.cli import main
from loom.serve import Session, listen

FRAME = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "iframe"}
BESIDE = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "script"}


class Served:
    """A served quilt: the viewer's server at `port`, and the widgets' own at `beside`, under `secret`."""

    def __init__(self, quilt: Path, port: int, at: str) -> None:
        self.quilt, self.port = quilt, port
        found = re.fullmatch(r"http://localhost:(\d+)/([\w-]{32})", at)
        assert found is not None, at
        self.beside, self.secret = int(found[1]), found[2]

    def ask(self, port: int, path: str, headers: dict[str, str] | None = None, method: str = "GET", body: bytes = b"") -> tuple[int, dict[str, str], bytes]:  # fmt: skip
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request(method, path, body or None, {"Host": f"127.0.0.1:{port}", **(headers or {})})
        res = conn.getresponse()
        out = res.status, dict(res.getheaders()), res.read()
        conn.close()
        return out

    def get(self, rel: str, headers: dict[str, str] | None = None, load: str = "a", **how: Any) -> tuple[int, dict[str, str], bytes]:  # fmt: skip
        return self.ask(self.beside, f"/{self.secret}/{load}/{rel}", {**BESIDE, **(headers or {})}, **how)

    def state(self) -> dict[str, Any]:
        got: dict[str, Any] = json.loads(self.ask(self.port, "/api/state")[2])["widgets"]
        return got

    def until(self, load: str, saved: int) -> None:
        for _ in range(100):
            if self.state()["loads"].get(load, {}).get("saved", 0) >= saved:
                return
            time.sleep(0.05)
        raise AssertionError(self.state())


@pytest.fixture
def served(tmp_path: Path) -> Iterator[Served]:
    quilt = tmp_path / "q"
    (quilt / "charts/lib").mkdir(parents=True)
    (quilt / "data").mkdir()
    (quilt / "charts/a.html").write_text("<!doctype html><p>a chart</p>", encoding="utf-8")
    (quilt / "charts/index.html").write_text("<p>index</p>", encoding="utf-8")
    (quilt / "charts/lib/m.mjs").write_text("export const n = 1;", encoding="utf-8")
    (quilt / "charts/w.wasm").write_bytes(b"\0asm")
    (quilt / "data/ü 1.json").write_text("[1]", encoding="utf-8")
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    page = "<meta http-equiv=\"content-security-policy\" content=\"default-src 'none'; script-src 'self'\">"
    (viewer / "index.html").write_text(page, encoding="utf-8")
    (viewer / "app.js").write_text("app", encoding="utf-8")
    session = Session(quilt, poll=0.05, look=0.1)
    server = listen(session, viewer, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session.start()
    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", "/api/state")
    at = json.loads(conn.getresponse().read())["widgets"]["at"]
    conn.close()
    yield Served(quilt, port, at)
    session.stop()
    server.shutdown()
    server.server_close()
    with pytest.raises(OSError):  # the second listener goes with the first
        http.client.HTTPConnection("127.0.0.1", Served(quilt, port, at).beside, timeout=2).request("GET", "/")


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)


def test_a_widget_and_what_lies_beside_it_are_served_each_as_its_kind(served: Served) -> None:
    """A page in a frame carries `window.loom` at its head and the line that loads it again at its end, and nothing else does; a folder's path is its `index.html`; HEAD answers as GET without the body."""
    status, headers, body = served.get("charts/a.html", FRAME)
    assert status == 200 and headers["Content-Type"] == "text/html; charset=utf-8"
    assert body.startswith(b"<!doctype html>" + widgets._LOOM + b"<p>a chart</p>" + widgets._BRIDGE) and body.isascii()
    assert served.get("charts/a.html")[2] == b"<!doctype html><p>a chart</p>"
    assert served.get("charts/", FRAME)[2] == widgets.bridged(b"<p>index</p>")
    assert served.get("charts/lib/m.mjs")[1]["Content-Type"].startswith("text/javascript")
    assert served.get("charts/w.wasm")[1]["Content-Type"] == "application/wasm"
    assert served.get("data/%C3%BC%201.json")[2] == b"[1]"
    status, headers, body = served.get("data/%C3%BC%201.json", method="HEAD")
    assert (status, headers["Content-Length"], body) == (200, "3", b"")
    for name in ("Access-Control-Allow-Origin", "Service-Worker-Allowed", "Location"):
        assert name not in headers
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin" and headers["X-DNS-Prefetch-Control"] == "off"


def test_only_a_file_the_tree_lists_is_served_wherever_the_path_or_a_link_leads(served: Served, tmp_path: Path) -> None:
    """Refused: every way up and out, a dotfile, `.loom/`, what git ignores, what the settings hide, a folder, and a link to any of them or out of the quilt; a nested repository's file is served, as the tree lists it."""
    quilt = served.quilt
    git(quilt, "init")
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")
    for rel in (".env", ".loom/records.jsonl", "ignored.csv", "data/ignored/x.csv", "charts/paper.aux", "node_modules/m.js"):  # fmt: skip
        (quilt / rel).parent.mkdir(parents=True, exist_ok=True)
        (quilt / rel).write_text("secret", encoding="utf-8")
    (quilt / ".gitignore").write_text("ignored.csv\ndata/ignored/\nrepo/\n", encoding="utf-8")
    for name, to in {
        "out.txt": tmp_path / "outside.txt",
        "env.txt": quilt / ".env",
        "log.txt": quilt / ".loom/records.jsonl",
        "csv.txt": quilt / "ignored.csv",
        "gone.txt": quilt / "nothing",
        "up": tmp_path,
        "fine.mjs": quilt / "charts/lib/m.mjs",
    }.items():
        (quilt / "charts" / name).symlink_to(to)
    (quilt / "repo").mkdir()
    git(quilt / "repo", "init")
    (quilt / "repo/.gitignore").write_text("own.csv\n", encoding="utf-8")
    (quilt / "repo/w.html").write_text("nested", encoding="utf-8")
    (quilt / "repo/own.csv").write_text("secret", encoding="utf-8")
    assert served.get("repo/w.html")[2] == b"nested"
    assert served.get("charts/fine.mjs")[0] == 200
    refused = [
        "../outside.txt", "..%2foutside.txt", "%2e%2e/outside.txt", "charts/../../outside.txt", "charts/%2e%2e/%2e%2e/outside.txt", "charts/../charts/a.html", "charts%2f..%2f..%2foutside.txt", "..%5coutside.txt", "%252e%252e/outside.txt", "/etc/hosts", "%2fetc%2fhosts", "charts/a.html%00.txt",
        ".env", ".loom/records.jsonl", ".LOOM/records.jsonl", ".git/config", "repo/.git/config", "ignored.csv", "data/ignored/x.csv", "repo/own.csv", "charts/paper.aux", "node_modules/m.js",
        "charts", "data/", "", "nothing.html",
        "charts/out.txt", "charts/env.txt", "charts/log.txt", "charts/csv.txt", "charts/gone.txt", "charts/up/outside.txt",
    ]  # fmt: skip
    for rel in refused:
        status, _, body = served.get(rel)
        assert status in (403, 404) and b"secret" not in body and b"outside" not in body, rel


def test_a_widget_reads_what_the_quilt_s_read_names_though_git_ignores_it_and_nothing_beside(
    served: Served, tmp_path: Path
) -> None:
    """Under `[widgets] read` a file git or `[files] ignore` leaves out is served and a folder answers its listing, without a name under a dot or a link out of what may be read; outside it, and before it is set, the same files are refused as ever."""
    quilt = served.quilt
    git(quilt, "init")
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")
    (quilt / ".gitignore").write_text("/feeds/\n/other/\n", encoding="utf-8")
    for rel, text in {"feeds/state.json": '{"ok": 1}', "feeds/rec/2026-12-19.jsonl": "{}\n", "feeds/rec/2026-12-20.jsonl": "{}\n{}\n", "feeds/rec/.part": "secret", "feeds/.keys/k": "secret", "other/x.csv": "secret", ".env": "secret"}.items():  # fmt: skip
        (quilt / rel).parent.mkdir(parents=True, exist_ok=True)
        (quilt / rel).write_text(text, encoding="utf-8")
    links = {"out.txt": tmp_path / "outside.txt", "env": quilt / ".env", "csv": quilt / "other/x.csv", "up": tmp_path, "same.json": quilt / "feeds/state.json"}  # fmt: skip
    for name, to in links.items():
        (quilt / "feeds" / name).symlink_to(to)
    assert served.get("feeds/state.json")[0] == 404 and served.get("feeds/rec/")[0] == 404
    quiltfile.save(quilt, {"widgets": {"read": ["/feeds/"]}, "files": {"ignore": ["/feeds/"]}})  # read wins over ignore
    status, headers, body = served.get("feeds/state.json")
    assert (status, headers["Content-Type"], body) == (200, "application/json", b'{"ok": 1}')
    assert headers["Last-Modified"] == email.utils.formatdate((quilt / "feeds/state.json").stat().st_mtime, usegmt=True)
    assert (
        served.get("feeds/same.json")[2] == b'{"ok": 1}' and served.get("feeds/rec/2026-12-20.jsonl")[2] == b"{}\n{}\n"
    )
    status, headers, body = served.get("feeds/rec/")
    assert (status, headers["Content-Type"]) == (200, "application/json") and "Content-Security-Policy" in headers
    listing = json.loads(body)
    assert [(e["name"], e["folder"], e["size"]) for e in listing] == [
        ("2026-12-19.jsonl", False, 3),
        ("2026-12-20.jsonl", False, 6),
    ]
    assert listing[1]["modified"] == (quilt / "feeds/rec/2026-12-20.jsonl").stat().st_mtime_ns // 1_000_000
    assert [(e["name"], e["size"]) for e in json.loads(served.get("feeds/")[2])] == [
        ("rec", None),
        ("same.json", 9),
        ("state.json", 9),
    ]
    refused = ["feeds/rec/.part", "feeds/.keys/k", "feeds/.keys/", "feeds/out.txt", "feeds/env", "feeds/csv", "feeds/up/outside.txt", "feeds/up/", "feeds/../.env", "feeds/%2e%2e/.env", "feeds//state.json", "other/x.csv", "other/", ".env", ".git/config", "feeds", "feeds/rec"]  # fmt: skip
    for rel in refused:
        status, _, body = served.get(rel)
        assert status in (403, 404) and b"secret" not in body and b"outside" not in body, rel
    quiltfile.save(quilt, {"widgets": {"read": ["/other/*.csv"]}})
    assert served.get("other/x.csv")[2] == b"secret" and served.get("other/")[0] == 404
    assert served.get("feeds/state.json")[0] == 404


def test_a_large_file_under_read_is_sent_in_pieces_never_held_whole(served: Served) -> None:
    """A file of 300 MB, as a market recording may be, reaches the widget whole while the server holds a few pieces of it at a time."""
    big = served.quilt / "feeds/day.bin"
    big.parent.mkdir()
    with big.open("wb") as f:
        f.truncate(300 << 20)
    quiltfile.save(served.quilt, {"widgets": {"read": ["feeds/"]}})
    tracemalloc.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", served.beside, timeout=30)
        conn.request(
            "GET", f"/{served.secret}/a/feeds/day.bin", headers={"Host": f"127.0.0.1:{served.beside}", **BESIDE}
        )
        res, got = conn.getresponse(), 0
        assert res.status == 200 and res.getheader("Content-Length") == str(300 << 20)
        while chunk := res.read(1 << 20):
            got += len(chunk)
        conn.close()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert got == 300 << 20 and peak < 32 << 20, peak


def test_window_loom_is_set_before_a_page_s_own_script_and_after_its_doctype() -> None:
    """A page keeps its mode, whatever stands before its doctype; one with none takes it first."""
    loom, end = widgets._LOOM, widgets._BRIDGE
    assert (
        widgets.bridged(b"<!DOCTYPE html>\n<script>x</script>")
        == b"<!DOCTYPE html>" + loom + b"\n<script>x</script>" + end
    )
    assert (
        widgets.bridged(b"\xef\xbb\xbf <!-- a -->\n<!doctype html><p>")
        == b"\xef\xbb\xbf <!-- a -->\n<!doctype html>" + loom + b"<p>" + end
    )
    assert widgets.bridged(b"<p>no doctype</p>") == loom + b"<p>no doctype</p>" + end
    assert (
        b'location.pathname.split("/")[2]!=="tab"' in loom
    )  # in a browser tab of its own, outside the viewer, there is no window.loom


def test_the_documents_that_hold_a_label_are_said_for_a_widget_s_link_to_it(served: Served) -> None:
    (served.quilt / "paper.tex").write_text("\\documentclass{article}\\begin{document}\\section{A}\\label{sec:a}\\end{document}\n", encoding="utf-8")  # fmt: skip
    for _ in range(100):
        if json.loads(served.ask(served.port, "/api/holders?label=sec:a")[2]) == [["paper.tex", ""]]:
            break
        time.sleep(0.05)
    assert json.loads(served.ask(served.port, "/api/holders?label=sec:a")[2]) == [["paper.tex", ""]]
    assert json.loads(served.ask(served.port, "/api/holders?label=sec:b")[2]) == []


def test_the_listener_refuses_a_wrong_name_secret_method_or_asker(served: Served) -> None:
    """No host but its own two names; no path without the secret; no method but GET and HEAD; no tab's own page, no service worker, nothing another site loads, though it knew the secret."""
    own = f"/{served.secret}/a/charts/a.html"
    for host in (f"localhost:{served.beside}", f"127.0.0.1:{served.beside}"):
        assert served.get("charts/a.html", {"Host": host})[0] == 200
    for host in ("attacker.example", f"attacker.example:{served.beside}", f"127.0.0.1:{served.port}", "localhost"):
        assert served.get("charts/a.html", {"Host": host})[0] == 403, host
    wrong = ["/", "/charts/a.html", "/a/charts/a.html", f"/{served.secret}", f"/{served.secret}/", f"/{served.secret[:-1]}/a/charts/a.html", f"/{served.secret}x/a/charts/a.html", own.replace("/a/", "/A!/", 1)]  # fmt: skip
    for path in wrong:
        assert served.ask(served.beside, path, BESIDE)[0] in (403, 404), path
    for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "PROPFIND"):
        assert served.ask(served.beside, own, BESIDE, method)[0] in (403, 501), method
    for asker in (
        {"Sec-Fetch-Dest": "document"},
        {"Sec-Fetch-Dest": "serviceworker"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "image"},
    ):
        assert served.get("charts/a.html", asker)[0] == 403, asker
    assert (served.quilt / "charts/a.html").read_text(encoding="utf-8") == "<!doctype html><p>a chart</p>"


def test_every_answer_carries_the_policy_which_follows_the_person_s_setting(served: Served) -> None:
    """Its own path alone while the setting is off, as it starts, and `https:` besides while it is on; a missing file and a refusal carry it too. The viewer may frame what stands under the widgets' one path and nothing else."""

    def policy(rel: str = "charts/a.html", **how: Any) -> dict[str, str]:
        said = served.get(rel, FRAME, **how)[1]["Content-Security-Policy"]
        return dict(d.strip().partition(" ")[::2] for d in said.split(";"))

    off = policy()
    own = f"http://127.0.0.1:{served.beside}/{served.secret}/"  # a path, as the next loom at this address may hold its viewer
    assert off["default-src"] == f"{own} 'unsafe-inline' 'unsafe-eval' data: blob:"
    assert off["form-action"] == off["base-uri"] == own
    assert "'self'" not in json.dumps({**off, "frame-ancestors": ""})
    assert off["frame-ancestors"] == f"'self' http://127.0.0.1:{served.port} http://localhost:{served.port}"
    assert off["sandbox"] == "allow-scripts allow-same-origin allow-forms"
    assert off["report-uri"] == f"/{served.secret}/a"
    assert policy("nothing.js")["default-src"] == policy("data/%C3%BC%201.json")["default-src"] == off["default-src"]
    assert served.state()["internet"] is False
    person.save({"library": {"widget_internet": True}})
    assert policy() == {**off, "default-src": off["default-src"] + " https:"} and served.state()["internet"] is True
    person.save({"library": {"widget_internet": False}})
    assert policy() == off

    for host, other in (("127.0.0.1", "localhost"), ("localhost", "127.0.0.1")):
        for path in ("/", "/app.js"):
            said = served.ask(served.port, path, {"Host": f"{host}:{served.port}"})[1]["Content-Security-Policy"]
            assert said == f"default-src 'none'; script-src 'self'; frame-ancestors 'none'; frame-src http://{other}:{served.beside}/{served.secret}/"  # fmt: skip


def test_the_sites_a_quilt_lists_may_be_fetched_from_and_nothing_more(served: Served) -> None:
    """With no list the policy is what it was; with one, `connect-src` names its sites beside the widget's own path and nothing else of the policy changes; the person's switch for every https site makes the list moot, as it was."""

    def policy() -> dict[str, str]:
        said = served.get("charts/a.html", FRAME)[1]["Content-Security-Policy"]
        return dict(d.strip().partition(" ")[::2] for d in said.split(";"))

    off = policy()
    own = f"http://127.0.0.1:{served.beside}/{served.secret}/"
    assert "connect-src" not in off
    site, other = "https://status.example.ts.net", "https://api.example.org:8443"
    quiltfile.save(served.quilt, {"widgets": {"sites": [site]}})
    one = policy()
    assert one.pop("connect-src") == f"{own} data: blob: {site}" and one == off
    quiltfile.save(served.quilt, {"widgets": {"sites": [site, other, site]}})
    assert policy()["connect-src"] == f"{own} data: blob: {site} {other}"
    person.save({"library": {"widget_internet": True}})
    assert policy() == {**off, "default-src": off["default-src"] + " https:"}
    person.save({"library": {"widget_internet": False}})
    quiltfile.save(served.quilt, {"widgets": {"sites": []}})
    assert policy() == off


def test_what_the_base_class_refuses_by_itself_carries_the_policy_too(served: Served) -> None:
    """An address too long, a header too long or too many, a method or a version it does not know, and a line that is no request: no answer of either server is a bare page a widget could frame and write into."""
    own = f"/{served.secret}/a/charts/a.html"
    get = f"GET {own} HTTP/1.1\r\nHost: 127.0.0.1:{served.beside}\r\n"
    line = 1 + (1 << 16)  # the longest it reads, and one more; nothing is left unread, which would lose the answer
    asks = [
        (414, f"GET {own}?".ljust(line, "x")),
        (431, get + "X: ".ljust(line, "x")),
        (431, get + "X: x\r\n" * 100),
        (501, f"PROPFIND{get[3:]}\r\n"),
        (505, f"GET {own} HTTP/2.0\r\n"),
        (400, f"GET {own} and more HTTP/1.1\r\n"),
    ]
    for port, (code, ask) in itertools.product((served.beside, served.port), asks):
        with socket.create_connection(("127.0.0.1", port), timeout=10) as conn:
            conn.sendall(ask.encode())
            got = b""
            while part := conn.recv(65536):
                got += part
        if (
            code == 505 and not got
        ):  # its version unknown, it is answered as HTTP/0.9, which has no head, so nothing is said
            continue
        head, _, body = got.partition(b"\r\n\r\n")
        assert head.startswith(f"HTTP/1.0 {code} ".encode()) and body == b"", (port, code, got[:300])
        policy = re.search(rb"Content-Security-Policy: (.*)", head)
        assert policy is not None and policy[1].startswith(b"default-src ") and b"frame-ancestors " in policy[1]


def test_a_folder_the_quilt_leaves_out_is_neither_served_listed_nor_watched(served: Served) -> None:
    """`[files] ignore` keeps the listener from what it names, and a change there wakes no watcher, as one beside it does."""
    quilt = served.quilt
    (quilt / "data/run.md").write_text("# Run", encoding="utf-8")
    assert served.get("data/%C3%BC%201.json")[0] == 200
    (quilt / "quilt.toml").write_text('[files]\nignore = ["data/"]\n', encoding="utf-8")

    def state() -> dict[str, Any]:
        got: dict[str, Any] = json.loads(served.ask(served.port, "/api/state")[2])
        return got

    def listed() -> set[str]:
        return {f["path"] for f in json.loads(served.ask(served.port, "/api/files")[2])["files"]}

    for _ in range(100):
        if "data/run.md" not in listed():
            break
        time.sleep(0.05)
    time.sleep(widgets.HELD)  # past the look that saw the list change, and the listener's hold on the last
    before = state()
    assert not [f for f in listed() if f.startswith("data/")] and "charts/a.html" in listed()
    assert served.get("data/%C3%BC%201.json")[0] in (403, 404) and served.get("data/run.md")[0] in (403, 404)
    (quilt / "data/run.md").write_text("# Run, again", encoding="utf-8")
    (quilt / "data/new.md").write_text("# New", encoding="utf-8")
    time.sleep(0.5)
    after = state()
    assert (after["files"], after["pages"]) == (before["files"], before["pages"])
    (quilt / "charts/new.md").write_text("# New", encoding="utf-8")
    for _ in range(100):
        if state()["files"] > before["files"]:
            break
        time.sleep(0.05)
    assert state()["files"] > before["files"]


def test_a_save_of_any_file_a_widget_asked_for_is_told_once_and_of_no_other(served: Served) -> None:
    """Each page by its own load; a file asked for before it was there counts once it is made; the page asked for again starts its record anew."""
    served.get("charts/a.html", FRAME, "one")
    served.get("data/%C3%BC%201.json", load="one")
    served.get("data/later.json", load="one")
    served.get("charts/a.html", FRAME, "two")
    (served.quilt / "charts/index.html").write_text("other", encoding="utf-8")
    time.sleep(0.3)
    assert served.state()["loads"] == {}
    (served.quilt / "data/ü 1.json").write_text("[1, 2]", encoding="utf-8")
    served.until("one", 1)
    (served.quilt / "data/later.json").write_text("[]", encoding="utf-8")
    served.until("one", 2)
    time.sleep(0.3)
    assert served.state()["loads"] == {"one": {"saved": 2, "blocked": []}}
    (served.quilt / "charts/a.html").write_text("new", encoding="utf-8")
    served.until("one", 3)
    served.until("two", 1)
    served.get("charts/a.html", FRAME, "one")
    (served.quilt / "data/later.json").write_text("[1]", encoding="utf-8")
    time.sleep(0.3)
    assert served.state()["loads"]["one"]["saved"] == 3


def test_a_browser_s_report_names_the_sites_a_widget_was_kept_from(served: Served) -> None:
    """The sites alone, each once and a few at most, whatever the report says, as Chrome and as Safari send it; nothing of another kind, of no length or too long, or for a load not open."""
    chrome = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "report", "Content-Type": "application/csp-report"}
    safari = {**chrome, "Sec-Fetch-Dest": "empty", "Origin": "null"}

    def report(uri: Any, headers: dict[str, str] = chrome, pad: int = 0) -> int:
        body = json.dumps({"csp-report": {"blocked-uri": uri, "pad": "x" * pad}}).encode()
        try:
            return served.ask(served.beside, f"/{served.secret}/a", headers, "POST", body)[0]
        except ConnectionError:  # refused with the body unread, the answer may be lost
            return 403

    assert report("https://early.example") == 204 and served.state()["loads"] == {}
    served.get("charts/a.html", FRAME)
    assert report("https://other.example", {**chrome, "Content-Type": "application/json"}) == 403
    assert report("https://long.example", pad=1 << 17) == report("https://x.example", {**chrome, "Content-Length": "-1"}) == 403  # fmt: skip
    for uri in ("https://cdn.example/d3.js?q=1", "https://cdn.example", "inline", "eval", "data", 7, None, "javascript:x", "https://<b>"):  # fmt: skip
        assert report(uri) == 204
    for body in (b"not json", b"[" * 60_000):
        assert served.ask(served.beside, f"/{served.secret}/a", chrome, "POST", body)[0] == 204
    assert served.state()["loads"]["a"]["blocked"] == ["https://cdn.example"]
    assert report("https://safari.example/x", safari) == 204
    assert served.state()["loads"]["a"]["blocked"] == ["https://cdn.example", "https://safari.example"]
    for i in range(50):
        report(f"https://{i}.example")
    assert len(served.state()["loads"]["a"]["blocked"]) == widgets.SITES
    served.get("charts/a.html", FRAME)  # loaded again
    assert "a" not in served.state()["loads"]


def test_what_is_held_of_the_widgets_opened_is_bounded(tmp_path: Path) -> None:
    """The last of them, so many files of each, and no name longer than a file's."""
    loads = widgets.Loads(tmp_path, lambda: None)
    loads.asked("long", "x" * (widgets.NAME + 1))
    assert not loads._held
    for i in range(widgets.LOADS + 10):
        loads.asked(f"l{i}", "a.html")
    for i in range(widgets.FILES + 10):
        loads.asked("l70", f"{i}.json")
    assert len(loads._held) == widgets.LOADS and "l9" not in loads._held
    assert len(loads._held["l70"].files) == widgets.FILES


#: Every GET of the viewer's server, and its pages and files.
ROUTES = ("state", "pdf?document=main.tex", "report?document=main.tex", "records?document=main.tex", "tabs", "settings", "quilt", "notes", "waiting", "label", "files", "file?path=charts/a.html", "page?path=a.md", "source?path=main.tex", "macros", "place", "here", "library", "library/works", "widget?path=charts/a.html", "nothing")  # fmt: skip


def test_the_viewer_s_server_answers_nothing_a_widget_asks(served: Served) -> None:
    """Every route, its page and its files, as a script, an image, a frame or a fetch, by what the browser says of each and no script can change; a POST too. A person's link to the viewer itself opens it, and one to a route does not."""
    asks = [
        {"Sec-Fetch-Site": site, "Sec-Fetch-Dest": dest}
        for site in ("cross-site", "same-site")
        for dest in ("empty", "script", "image", "iframe", "style", "worker")
    ]
    asks.append({"Origin": f"http://localhost:{served.beside}"})  # an old browser, whose fetch says only this
    for path in (*(f"/api/{r}" for r in ROUTES), "/", "/index.html", "/app.js"):
        for headers in asks:
            status, said, body = served.ask(served.port, path, headers)
            assert (status, body) == (403, b""), (path, headers)
            assert "frame-ancestors 'none'" in said["Content-Security-Policy"]
    link = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "document"}
    assert served.ask(served.port, "/", link)[0] == 200
    assert served.ask(served.port, "/api/widget?path=charts/a.html", link)[0] == 403
    for path in ("keep", "undo", "comments", "settings", "open", "box", "tabs", "here", "library/drop"):
        headers = {"Origin": f"http://localhost:{served.beside}", "Sec-Fetch-Site": "cross-site"}
        assert served.ask(served.port, f"/api/{path}", headers, "POST", b"{}")[0] == 403, path


def test_a_busy_port_is_said_in_a_line_and_a_busy_next_one_is_stepped_over(served: Served, tmp_path: Path) -> None:
    """`loom serve` at another's port, or at the one that serves its widgets, says so and stops; where the next port up alone is taken, the widgets have any free one."""
    for port in (served.port, served.beside):
        done = CliRunner().invoke(main, ["serve", str(served.quilt), "--port", str(port)])
        assert done.exit_code == 1 and done.output.splitlines()[-1] == (
            f"Error: cannot listen on port {port}: Address already in use; pass --port N for another"
        ), done.output
    while True:  # a free port whose next one is free to be taken
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        with contextlib.suppress(OSError):
            taken = socket.create_server(("127.0.0.1", port + 1))
            break
    with taken:
        server = listen(Session(served.quilt), tmp_path / "viewer", port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        at = json.loads(served.ask(port, "/api/state")[2])["widgets"]["at"]
        other = Served(served.quilt, port, at)
        assert other.beside != port + 1 and other.get("charts/a.html")[0] == 200
        server.shutdown()
        server.server_close()


def test_a_widget_alone_in_a_browser_tab_is_still_framed(served: Served) -> None:
    """Its page runs no script, frames the widgets' path alone, and hands the widget the state a link gave it, which can name no other address; only a listed HTML file has one."""
    own = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "document"}
    status, headers, body = served.ask(served.port, "/api/widget?path=charts/a.html&state=%3Fk=%22%3E%3Cb%3E%23x", own)
    at = f"http://localhost:{served.beside}"
    assert status == 200 and f'src="{at}/{served.secret}/tab/charts/a.html?k=&quot;&gt;&lt;b&gt;#x"' in body.decode()
    assert 'sandbox="allow-scripts allow-same-origin allow-forms"' in body.decode()
    assert headers["Content-Security-Policy"] == f"default-src 'none'; style-src 'unsafe-inline'; frame-src {at}/{served.secret}/; frame-ancestors 'none'"  # fmt: skip
    assert b'/charts/a.html"' in served.ask(served.port, "/api/widget?path=charts/a.html&state=.evil", own)[2]
    for rel in ("data/%C3%BC%201.json", "nothing.html", "../x.html", ""):
        assert served.ask(served.port, f"/api/widget?path={rel}", own)[0] == 404
