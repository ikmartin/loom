"""loom serve: static routes with the SPA fallback, ETag on the manifest, the fetched-work store, republish on change, no outgoing requests. The write API is test_write_api.py."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import PATIENCE, ok, refused
from tests.unit._quilts import demo
from tests.unit.render._serve import get


def test_serve_static_routes(session) -> None:  # type: ignore[no-untyped-def]
    s, d = session
    status, headers, body = get(s.url)
    assert status == 200 and b"<title>viewer</title>" in body
    status, _, body = get(s.url + "node/dm-0003")
    assert status == 200 and b"<title>viewer</title>" in body  # SPA fallback
    status, _, body = get(s.url + "_app/x.js")
    assert status == 200 and body == b"console.log(1)"
    status, headers, body = get(s.url + "build/manifest.json")
    assert status == 200 and headers["Content-Type"].startswith("application/json")
    manifest = json.loads(body)
    assert manifest["corpus"]["name"] == "The loom demo"  # [quilt] name, not the directory
    etag = headers["ETag"]
    status, _, _ = get(s.url + "build/manifest.json", {"If-None-Match": etag})
    assert status == 304
    status, _, body = get(s.url + "build/fragments/nodes/dm-0003.html")
    assert status == 200 and b'data-id="dm-0003"' in body
    assert get(s.url + "build/../config.toml")[0] == 404
    assert get(s.url + "missing.css")[0] == 404
    assert get(s.url + "_api")[0] == 200  # the write API answers here now; 404 is what a read-only publisher sends


def test_serve_keeps_the_viewer_it_started_with_and_says_when_loom_moves_on(session) -> None:  # type: ignore[no-untyped-def]
    """A viewer vendored while a server runs is not served beside the code it was not built for: the server serves the copy it took at start, and `/_api` says it is stale, so the page can say to restart."""
    s, _ = session
    body = json.loads(get(s.url + "_api")[2])
    assert body["viewer"] == "" and body["stale"] is False
    # vendored again: a new version named, the old script gone
    (s.bundle_dir / "_app" / "version.json").write_text('{"version":"2"}', encoding="utf-8")
    (s.bundle_dir / "_app" / "x.js").unlink()
    assert get(s.url + "_app/x.js")[2] == b"console.log(1)"
    assert json.loads(get(s.url + "_api")[2])["stale"] is True


def test_a_viewer_served_from_where_it_is_built_shows_a_rebuild_with_no_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`loom serve --viewer PATH` is for trying a change to the viewer: the server reads the built viewer on every request, so a rebuild is served at once, and `/_api` names the build there now, which tells an open tab it is behind. It is stale only when loom's own code has moved."""
    from loom.render import serve as serve_mod
    from loom.render.serve import ServeSession
    from loom.scan.quilt import load_quilt
    from tests.unit.render._serve import QuickServer, fake_bundle

    monkeypatch.setattr(serve_mod, "ThreadingHTTPServer", QuickServer)
    d, bundle = demo(tmp_path), fake_bundle(tmp_path)
    s = ServeSession(load_quilt(d), bundle, port=0, compile_masters=False, interval=0.2, live=True)
    s.listen()
    try:
        assert get(s.url + "_app/x.js")[2] == b"console.log(1)"
        assert json.loads(get(s.url + "_api")[2])["viewer"] == ""
        # built again where it lies: a new version named, the script changed
        (bundle / "_app" / "version.json").write_text('{"version":"2"}', encoding="utf-8")
        (bundle / "_app" / "x.js").write_text("console.log(2)", encoding="utf-8")
        assert get(s.url + "_app/x.js")[2] == b"console.log(2)"
        body = json.loads(get(s.url + "_api")[2])
        assert body["viewer"] == "2" and body["stale"] is False
    finally:
        s.stop()


def test_serve_refuses_a_viewer_path_that_holds_no_built_viewer(tmp_path: Path) -> None:
    d = demo(tmp_path)
    (tmp_path / "unbuilt").mkdir()
    refused(
        "serve",
        "--port",
        "0",
        "--viewer",
        str(tmp_path / "unbuilt"),
        cwd=d,
        code=2,
        match="has no index.html; build the viewer there first",
    )


def test_requests_between_a_change_and_its_publication_read_one_scan_of_the_quilt_as_it_stands(tmp_path, serve) -> None:  # type: ignore[no-untyped-def]
    """While a source has changed and no build has published it, as through a long publication, every request reads one scan of the quilt as it now stands, made once, rather than each scanning afresh; another change makes another, and a publication hands back its own."""
    from loom.render.endpoints.base import _current

    d = demo(tmp_path)
    s = serve(d, watch=False)
    published = s.last_report.result
    assert _current(d) is published
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    time.sleep(0.05)
    node.write_text(node.read_text().replace("[Orbits]", "[Orbits, revised]"))
    first = _current(d)
    assert first is not None and first is not published and first.nodes["dm-0002"].title == "Orbits, revised"
    assert _current(d) is first
    time.sleep(0.05)
    node.write_text(node.read_text().replace("[Orbits, revised]", "[Orbits, again]"))
    second = _current(d)
    assert second is not first and second.nodes["dm-0002"].title == "Orbits, again"
    s.rebuild()
    assert _current(d) is s.last_report.result


def test_serve_republishes_on_change(session) -> None:  # type: ignore[no-untyped-def]
    s, d = session
    _, headers, _ = get(s.url + "build/manifest.json")
    before = headers["ETag"]
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    time.sleep(0.3)
    node.write_text(node.read_text().replace("[Orbits]", "[Orbits, revised]"))
    os.utime(node, None)
    deadline = time.time() + PATIENCE
    after = before
    while time.time() < deadline:
        _, headers, body = get(s.url + "build/manifest.json")
        after = headers["ETag"]
        if after != before:
            break
        time.sleep(0.2)
    assert after != before, "manifest did not change within the deadline"
    assert json.loads(body)["nodes"]["dm-0002"]["title"] == "Orbits, revised"
    deadline = time.time() + PATIENCE
    while s.builds < 2 and time.time() < deadline:  # the counter steps after the publish the ETag already shows
        time.sleep(0.1)
    assert s.builds >= 2


def test_a_suggestion_the_person_types_in_is_kept_by_loom_and_drawn_no_more(session) -> None:  # type: ignore[no-untyped-def]
    """The words of an agent's suggested edit typed into the paper by hand: the server records it kept as loom's own act and publishes again, so no row waits on it."""
    from tests.helpers import json_of

    s, d = session
    made = json_of("suggest", "dm-0002", "--quote", "one or two points", "--with", "at most two points", "--as", "Referee Agent", "--json", cwd=d, env={"AI_AGENT": "1"})  # fmt: skip
    edit = made["edit"]
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    time.sleep(0.3)
    node.write_text(node.read_text().replace("one or two points", "at most two points"))
    os.utime(node, None)
    deadline = time.time() + PATIENCE
    ids = [edit]
    while time.time() < deadline:
        _, _, body = get(s.url + "build/manifest.json")
        ids = [c["id"] for c in json.loads(body).get("changes", [])]
        if edit not in ids and "at most two points" in body.decode():
            break
        time.sleep(0.2)
    assert edit not in ids
    log = (d / ".loom/records/edits/log.jsonl").read_text()
    assert [json.loads(line)["author"] for line in log.splitlines() if '"kept"' in line] == ["loom"]


def test_serve_no_notification_sent(session, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    s, d = session
    calls: list[str] = []
    import http.client

    original = http.client.HTTPConnection.request

    def spy(self, method, url, *a, **k):  # type: ignore[no-untyped-def]
        if self.host not in ("127.0.0.1", "localhost"):
            calls.append(f"{method} {self.host}{url}")
        return original(self, method, url, *a, **k)

    monkeypatch.setattr(http.client.HTTPConnection, "request", spy)
    s.rebuild([d / "drafting" / "nodes" / "dm-0001.tex"])
    assert calls == []


def test_serve_refuses_a_loom_viewer_bundle_that_names_no_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The variable is the person's choice of viewer: serving another one instead would hide the mistake, and a suite pointed at a fresh build would pass against the old one."""
    d = tmp_path / "demo"
    ok("init", str(d), "--demo")
    monkeypatch.setenv("LOOM_VIEWER_BUNDLE", str(tmp_path / "nowhere"))
    refused(
        "serve", "--port", "0", cwd=d, code=2, match=f"LOOM_VIEWER_BUNDLE={tmp_path / 'nowhere'} is not a directory"
    )


def test_serve_exit_2_without_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d = demo(tmp_path)
    monkeypatch.delenv("LOOM_VIEWER_BUNDLE", raising=False)
    monkeypatch.setattr("loom.render.serve.find_bundle", lambda: None)
    refused("serve", "--port", "0", cwd=d, code=2, match="bundle")


def test_serve_spa_fallback_for_dotted_routes(session) -> None:  # type: ignore[no-untyped-def]
    s, _d = session
    status, _h, body = get(s.url + "node/Man12-thm-4.1")
    assert status == 200 and b"<!doctype html>" in body[:200].lower()  # a key with dots is a route, not a file
    status, _h, _b = get(s.url + "_app/immutable/missing.js")
    assert status == 404  # a missing asset stays a 404
    status, _h, _b = get(s.url + "favicon.png")
    assert status == 404  # so does a file-typed path the bundle lacks, outside _app/


def test_serve_offers_a_stored_pdf_by_its_hash(session) -> None:  # type: ignore[no-untyped-def]
    """The viewer opens a work at the place a comment points to, so the server offers the PDFs the library stores, by their hash: localhost, read only, and named by 64 hexadecimal digits and nothing else."""
    import hashlib

    from loom.paths import LIBRARY_DOCUMENTS

    s, d = session
    data = b"%PDF-1.4\nstored\n"
    digits = hashlib.sha256(data).hexdigest()
    (d / LIBRARY_DOCUMENTS).mkdir(parents=True, exist_ok=True)
    (d / LIBRARY_DOCUMENTS / f"{digits}.pdf").write_bytes(data)

    status, headers, body = get(s.url + f"_api/library/pdf/{digits}")
    assert status == 200 and body == data and headers["Content-Type"] == "application/pdf"

    status, _, _ = get(s.url + f"_api/library/pdf/{'0' * 64}")
    assert status == 404  # a PDF the store lacks is a 404, never the app shell

    status, _, _ = get(s.url + "_api/library/pdf/../../config.toml")
    assert status == 404  # nothing but a hash names a stored PDF


def test_each_served_folder_answers_its_own_files_and_no_sibling_s(session) -> None:  # type: ignore[no-untyped-def]
    """The site and the compile folders are served from folders side by side, so a sibling whose name begins the same (`tex` and `texx`) is outside, by path and not by spelling."""
    from loom.paths import SITE, TEX, document_build

    s, d = session
    pdf = d / document_build("drafting/main.tex") / "main.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"%PDF-1.4\ncompiled\n")
    status, _, body = get(s.url + f"build/tex/{pdf.parent.name}/main.pdf")
    assert status == 200 and body.startswith(b"%PDF")
    for folder in (SITE, TEX):
        sibling = d / f"{folder}x"
        sibling.mkdir(parents=True, exist_ok=True)
        (sibling / "leak.txt").write_text("not served", encoding="utf-8")
    for address in ("build/../sitex/leak.txt", "build/tex/../texx/leak.txt"):
        assert get(s.url + address)[0] == 404, address


def test_the_watcher_watches_what_the_write_api_writes(tmp_path: Path) -> None:
    """A write through `loom serve`'s own API appended to the log and the page it came from never changed: the watcher's directory list still said `comments/`, the name the log replaced in 0.10, and `.jsonl` was not a watched suffix (DR-174)."""
    from loom.render.watch import snapshot

    q = tmp_path / "q"
    (q / ".loom/records/annotations").mkdir(parents=True)
    (q / "drafting" / "nodes").mkdir(parents=True)
    (q / "config.toml").write_text('[quilt]\nname = "q"\n', encoding="utf-8")
    (q / ".loom/records/annotations" / "log.jsonl").write_text('{"event": "created"}\n', encoding="utf-8")
    (q / "drafting" / "nodes" / "n.tex").write_text("\\begin{lemma}\\end{lemma}\n", encoding="utf-8")

    watched = {p.relative_to(q).as_posix() for p in snapshot(q)}
    assert ".loom/records/annotations/log.jsonl" in watched
    assert {"config.toml", "drafting/nodes/n.tex"} <= watched


def test_a_change_under_a_lake_project_s_build_wakes_no_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Lake project's `.lake` (its build, and every package it depends on: Mathlib's alone is tens of thousands of files) is pruned from the watcher's walk, so the one-second poll never lists it, and a file there that has a watched suffix, a `.tex` or a `.sty` among them, wakes nothing."""
    from loom.files import Shown
    from loom.render import watch
    from loom.render.watch import snapshot

    q = tmp_path / "q"
    lake = q / "lean" / ".lake" / "packages" / "mathlib"
    lake.mkdir(parents=True)
    (q / "config.toml").write_text('[quilt]\nname = "q"\n', encoding="utf-8")
    (q / "main.tex").write_text("x", encoding="utf-8")
    (lake / "notes.tex").write_text("x", encoding="utf-8")
    listed: list[str] = []
    walk = os.walk

    def recorded(top: Path):  # type: ignore[no-untyped-def]
        for here, dirs, files in walk(top):
            listed.append(Path(here).relative_to(q).as_posix())
            yield here, dirs, files

    monkeypatch.setattr(watch.os, "walk", recorded)
    shown = Shown(q)
    before = snapshot(q, shown)
    assert q / "main.tex" in before and "lean" in listed
    assert not [d for d in listed if ".lake" in d.split("/")], listed
    time.sleep(0.05)
    (lake / "notes.tex").write_text("changed", encoding="utf-8")
    (lake / "lean.sty").write_text("new", encoding="utf-8")
    assert snapshot(q, shown) == before


def test_the_watcher_never_walks_a_lake_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A Lake project is the agents' own and the scan reads none of it (`scan.source.lake_root`), so the one-second poll prunes its root: a `.tex` the skills' linters copy there and the project's `.toml` and `.json` wake no build; what of it the viewer shows is watched for the file tree alone."""
    from loom.render import watch
    from loom.render.watch import snapshot

    q = tmp_path / "q"
    (q / "lean" / "source").mkdir(parents=True)
    (q / "config.toml").write_text('[quilt]\nname = "q"\n', encoding="utf-8")
    (q / "main.tex").write_text("x", encoding="utf-8")
    (q / "lean" / "lakefile.toml").write_text('name = "proof"\n', encoding="utf-8")
    (q / "lean" / "lake-manifest.json").write_text("{}", encoding="utf-8")
    (q / "lean" / "source" / "n.tex").write_text("x", encoding="utf-8")
    listed: list[str] = []
    walk = os.walk

    def recorded(top: Path):  # type: ignore[no-untyped-def]
        for here, dirs, files in walk(top):
            listed.append(Path(here).relative_to(q).as_posix())
            yield here, dirs, files

    monkeypatch.setattr(watch.os, "walk", recorded)
    before = snapshot(q)
    assert q / "main.tex" in before
    assert not [p for p in before if p.is_relative_to(q / "lean")], before
    assert not [d for d in listed if d == "lean" or d.startswith("lean/")], listed


def test_a_delete_changes_records_alone_and_a_saved_preview_changes_nothing_the_watcher_sees(tmp_path: Path) -> None:
    """A delete keeps the log as it was in `.loom/local/`, and an adoption or incorporation keeps its preview there until it is applied; no build reads either, so a delete rebuilds from the last scan and a preview rebuilds nothing."""
    from loom.paths import ADOPTION_PREVIEWS, BEFORE_DELETE, INCORPORATION_PREVIEWS
    from loom.render.watch import scan_unread, snapshot

    q = demo(tmp_path)
    made = ok("annotate", "dm-0003", "Which orbit?", "--type", "question", "--as", "A. Author", cwd=q).output.split()[0]
    before = snapshot(q)
    time.sleep(0.05)
    ok("annotate", "--delete", made, "--as", "A. Author", cwd=q)
    assert (q / BEFORE_DELETE).is_file()
    after = snapshot(q)
    changed = [p for p, m in after.items() if before.get(p) != m] + [p for p in before if p not in after]
    assert changed and scan_unread(q, changed), [p.relative_to(q).as_posix() for p in changed]
    for folder in (ADOPTION_PREVIEWS, INCORPORATION_PREVIEWS):
        (q / folder).mkdir(parents=True, exist_ok=True)
        (q / folder / "token.json").write_text("{}", encoding="utf-8")
    assert snapshot(q) == after


def test_the_watcher_does_not_chase_its_own_build(session, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    """Every build rewrites `.loom/local/last-seen.json`, so a watcher that watches it rebuilds once a second for ever after the first change: the manifest gets a new `generated` each time, and the viewer, which re-renders on a new hash, closed every comment box a second after it was opened."""
    from loom.render import watch
    from loom.render.watch import snapshot

    polls = [0]

    def counted(root: Path, shown: Any = None) -> dict[Path, float]:
        polls[0] += 1
        return snapshot(root, shown)

    monkeypatch.setattr(watch, "snapshot", counted)
    s, d = session
    assert not [p for p in snapshot(d) if p.name == "last-seen.json"]

    node = d / "drafting" / "nodes" / "dm-0002.tex"
    time.sleep(0.3)
    node.write_text(node.read_text().replace("[Orbits]", "[Orbits, again]"))
    deadline = time.time() + PATIENCE
    while s.builds < 2 and time.time() < deadline:
        time.sleep(0.1)
    assert s.builds >= 2, "the change was not picked up"
    settled, seen = s.builds, polls[0]
    # a watcher that chased its own build would rebuild on the first poll after it, so three polls settle it
    deadline = time.time() + PATIENCE
    while polls[0] < seen + 3 and time.time() < deadline:
        time.sleep(0.05)
    assert polls[0] >= seen + 3, "the watcher stopped polling"
    assert s.builds == settled


def test_the_file_holding_the_token_is_readable_by_its_owner_alone(tmp_path: Path) -> None:
    """On a machine other people have accounts on, the token would otherwise be anyone's to read: whatever the umask, and over a file an earlier server left open to all."""
    import os
    import stat

    from loom.machine import read_token, token_file
    from loom.render.serve import write_serve_json

    root = tmp_path / "quilt"
    old = os.umask(0)
    try:
        token = write_serve_json(root, 8791)
        assert stat.S_IMODE(token_file(root).stat().st_mode) == 0o600
        assert stat.S_IMODE(token_file(root).parent.stat().st_mode) == 0o700
        token_file(root).chmod(0o644)
        again = write_serve_json(root, 8791)
    finally:
        os.umask(old)
    assert stat.S_IMODE(token_file(root).stat().st_mode) == 0o600
    assert again != token and read_token(root) == again


def test_a_quilt_committed_or_copied_whole_carries_no_token(tmp_path: Path) -> None:
    """The token that authorises writes is kept in the machine's place, keyed by the quilt's path, so nothing under the quilt holds it and a copy of the quilt reads none."""
    import shutil

    from loom.machine import data_dir, forget_token, read_token, token_file
    from loom.render.serve import write_serve_json

    here, copy = tmp_path / "here", tmp_path / "copy"
    here.mkdir()
    token = write_serve_json(here, 8791)
    assert token_file(here).is_relative_to(data_dir()) and not token_file(here).is_relative_to(here)
    assert not any(token.encode() in p.read_bytes() for p in here.rglob("*") if p.is_file())
    shutil.copytree(here, copy)
    assert read_token(here) == token and read_token(copy) == ""
    forget_token(here)
    assert read_token(here) == ""


def test_a_link_into_the_running_viewer_is_offered_only_while_one_is_running(tmp_path: Path, accepting: int) -> None:
    """`serve.json` outlives the process that wrote it, so a command that printed a link from the file alone would send its reader to a tab that never loads (plan 0.13 §9, the `open:` line)."""
    import json as _json
    import socket

    from loom.render.serve import SERVE_JSON, open_url, write_serve_json

    root = tmp_path / "quilt"
    root.mkdir()
    assert open_url(root) == "", "nothing has ever served this quilt"

    write_serve_json(root, accepting)
    # this process wrote it, this process is alive and its port accepts, which is the case the check is meant to pass
    assert open_url(root) == f"http://127.0.0.1:{accepting}/"
    assert open_url(root, "library/Bellamy19?page=2") == f"http://127.0.0.1:{accepting}/library/Bellamy19?page=2"

    # a pid nothing holds: the file is stale and the honest answer is no link at all
    p = root / SERVE_JSON
    data = _json.loads(p.read_text())
    data["pid"] = 2**22  # above every pid_max this runs on
    p.write_text(_json.dumps(data))
    assert open_url(root) == ""

    # a pid that is held, as a dead server's zombie or a program given its pid after a restart holds it, but a port nothing accepts on
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        closed = s.getsockname()[1]
    write_serve_json(root, closed)
    assert open_url(root) == ""


def test_a_link_is_offered_only_into_this_quilts_own_server(tmp_path: Path, accepting: int) -> None:
    """T7: the re-grade's copied quilt carried the other's `serve.json`, and `library locate` printed an `open:` link into that quilt's live viewer."""
    import shutil

    from loom.render.serve import open_url, write_serve_json

    here, copy = tmp_path / "here", tmp_path / "copy"
    here.mkdir()
    write_serve_json(here, accepting)
    shutil.copytree(here, copy)
    assert open_url(here) == f"http://127.0.0.1:{accepting}/" and open_url(copy) == ""


def test_one_server_runs_per_quilt_and_the_watcher_ignores_its_note(tmp_path: Path, accepting: int) -> None:
    """T7: two `serve`s on one quilt retriggered each other, each rebuilding when the other wrote `.loom/local/serve.json`."""
    from loom.render.serve import write_serve_json
    from loom.render.watch import snapshot

    q = demo(tmp_path)
    write_serve_json(q, accepting)  # this process stands in for the server that is running
    assert ".loom/local/serve.json" not in {p.relative_to(q).as_posix() for p in snapshot(q)}
    refused(
        "serve",
        "--port",
        "0",
        cwd=q,
        code=2,
        match=f"loom serve is already running for this quilt at http://127.0.0.1:{accepting}/",
    )


def test_edit_between_initial_publish_and_watcher_start_is_not_lost(tmp_path, serve, monkeypatch):
    from loom.render.serve import ServeSession

    q = demo(tmp_path)
    first_build = ServeSession.first_build

    def publish_then_edit(self):
        first_build(self)
        node = q / "drafting/nodes/dm-0002.tex"
        node.write_text(node.read_text().replace("[Orbits]", "[Edited at startup]"))

    monkeypatch.setattr(ServeSession, "first_build", publish_then_edit)
    session = serve(q)
    deadline = time.monotonic() + PATIENCE
    while time.monotonic() < deadline:
        _, _, body = get(session.url + "build/manifest.json")
        # the manifest is written inside the build and the build is counted after it, so the title and the count are waited for together
        if json.loads(body)["nodes"]["dm-0002"]["title"] == "Edited at startup" and session.builds >= 2:
            break
        time.sleep(0.05)
    else:
        pytest.fail("The edit after initial publication was absorbed into the watcher's baseline")


class _Asked:
    """A compile queue that only records what it is asked for."""

    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def want(self, docs: list[str]) -> None:
        self.asked.append(list(docs))

    def state(self) -> dict[str, Any]:
        return {}

    def stop(self) -> None:
        pass


def test_a_write_through_the_api_asks_for_the_compiles_it_reaches(serve, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """The watcher is set past what a write publishes, so the publication asks: a suggested edit taken in the viewer compiles its document, and a write that changes no source asks for nothing."""
    from tests.unit.render._serve import post

    q = demo(tmp_path)
    s = serve(q, watch=False)
    queue = _Asked()
    s.compiles = queue
    edit_id = json.loads(
        ok(
            "suggest",
            "dm-0002",
            "--quote",
            "one or two points",
            "--with",
            "at most two points",
            "--as",
            "Tom",
            "--json",
            cwd=q,
        ).stdout
    )["edit"]
    s.rebuild(records=True)
    assert queue.asked == []
    status, answer = post(s.url + "_api/change-keep", {"changes": [edit_id], "author": "Tom"})
    assert status == 200, answer
    # asked once the publication is out, as the build's last step
    deadline = time.time() + PATIENCE
    while not queue.asked and time.time() < deadline:
        time.sleep(0.05)
    assert len(queue.asked) == 1 and "drafting/main.tex" in queue.asked[0]


def test_a_write_of_records_publishes_from_the_last_scan_and_once(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A session, an annotation and a message change nothing the scan reads: each is published straight after it answers, from the last scan, and the watcher, which sees the same files afterwards, builds nothing more (plan 0.18.2)."""
    from loom.render import build as build_mod
    from tests.unit.render._serve import post

    s = serve(demo(tmp_path), watch=False)
    scans = [0]
    real = build_mod.scan

    def counted(quilt):  # type: ignore[no-untyped-def]
        scans[0] += 1
        return real(quilt)

    monkeypatch.setattr(build_mod, "scan", counted)
    monkeypatch.setattr("loom.cli._quilt.scan", counted)  # the write API's own reads: the publisher's scan serves them
    before = s.builds
    status, made = post(s.url + "_api/session-new", {"title": "a sitting", "author": "A. Author"})
    assert status == 200
    sid = str(made["result"]).split()[0]
    assert (
        post(
            s.url + "_api/annotate", {"target": "dm-0003", "message": "A note.", "session": sid, "author": "A. Author"}
        )[0]
        == 200
    )
    assert (
        post(s.url + "_api/session-rename", {"session": sid, "title": "a better title", "author": "A. Author"})[0]
        == 200
    )
    assert s.builds == before + 3 and scans[0] == 0
    manifest = json.loads(get(s.url + "build/manifest.json")[2])
    assert any(
        a["target"].get("key") == "dm-0003" and "A note." in json.dumps(a) for a in manifest["annotations"].values()
    )
    assert s.watcher is not None
    s.watcher.start()
    time.sleep(1.0)  # five polls
    assert s.builds == before + 3, "the watcher built again what the API had published"


def test_a_write_the_watcher_sees_first_is_published_and_built_at_most_once_more(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A write that is slow to return is seen by the watcher, which may build it while the request is still at work, since an act holds no lock a build takes for longer than its reading. The request then names a build that begins after it, builds that once, and the watcher finds nothing more to build."""
    from loom.render import api
    from tests.unit.render._serve import post

    s = serve(demo(tmp_path))
    real = api.handle

    def slow(root, endpoint, body):  # type: ignore[no-untyped-def]
        answer = real(root, endpoint, body)
        if endpoint == "annotate":
            time.sleep(0.8)  # four polls: the watcher has seen the log by now
        return answer

    monkeypatch.setattr(api, "handle", slow)
    status, made = post(s.url + "_api/session-new", {"title": "a sitting", "author": "A. Author"})
    assert status == 200
    sid = str(made["result"]).split()[0]
    time.sleep(0.6)  # the watcher has looked at the new session
    before = s.builds
    note = {"target": "dm-0003", "message": "A note.", "session": sid, "author": "A. Author"}
    assert post(s.url + "_api/annotate", note)[0] == 200
    assert before + 1 <= s.builds <= before + 2
    built = s.builds
    time.sleep(0.6)
    assert s.builds == built, "the watcher built again what was published"
    assert "A note." in get(s.url + "build/manifest.json")[2].decode()


def test_a_burst_of_edits_publishes_once(session) -> None:  # type: ignore[no-untyped-def]
    """A poll that sees the first edit of a burst publishes all of it, since a build reads the files as they are when it begins. The publication lock makes it so here: that poll's build waits on it while the rest of the burst is written, where it would otherwise depend on whether the burst fits between two polls."""
    s, d = session
    time.sleep(0.3)
    before = s.builds
    saw_the_first = threading.Event()
    publish = s.watcher.on_change

    def noted(changed: list[Path]) -> None:
        saw_the_first.set()
        publish(changed)

    s.watcher.on_change = noted
    with s.lock:
        for name in ("dm-0001.tex", "dm-0002.tex", "dm-0003.tex"):
            node = d / "drafting" / "nodes" / name
            node.write_text(node.read_text() + "\n% edited\n")
            assert saw_the_first.wait(PATIENCE), "no poll saw the first edit"
            time.sleep(0.2)  # for that poll to reach the lock
    deadline = time.time() + PATIENCE
    while s.builds == before and time.time() < deadline:
        time.sleep(0.05)
    time.sleep(1.0)
    assert s.builds == before + 1


def test_serve_streams_each_publication_and_ends_when_it_stops(session) -> None:  # type: ignore[no-untyped-def]
    """`/_api/stream` says each time a new manifest is published, and nothing about what changed, so a viewer listening fetches it at once instead of on its next poll; it opens with how the compiles stand, who is connected and how the builds ended, says again when the compiles change and when a build ends; the server's stop ends it (plan 0.19.2, 0.29.1)."""
    import urllib.request

    s, d = session
    assert json.loads(get(s.url + "_api")[2])["stream"] is True
    with urllib.request.urlopen(s.url + "_api/stream", timeout=PATIENCE) as resp:
        assert resp.headers["Content-Type"] == "text/event-stream"
        assert resp.readline() == b": open\n" and resp.readline() == b"\n"
        assert [resp.readline(), resp.readline(), resp.readline()] == [b"event: compiles\n", b"data: {}\n", b"\n"]
        assert [resp.readline(), resp.readline(), resp.readline()] == [b"event: connected\n", b"data: []\n", b"\n"]
        assert resp.readline() == b"event: built\n"
        opened = json.loads(resp.readline()[len(b"data: ") :])
        assert opened["server"] == os.getpid() and opened["published"] == s.builds and opened["failed"] == 0
        assert resp.readline() == b"\n"
        s.rebuild()
        assert [resp.readline(), resp.readline(), resp.readline()] == [b"event: manifest\n", b"data:\n", b"\n"]
        assert resp.readline() == b"event: built\n"
        assert json.loads(resp.readline()[len(b"data: ") :])["published"] == opened["published"] + 1
        assert resp.readline() == b"\n"
        s.publications.compiled(b'{"main.tex":{"state":"queued","again":false,"last":null}}')
        assert resp.readline() == b"event: compiles\n"
        assert json.loads(resp.readline()[len(b"data: ") :])["main.tex"]["state"] == "queued"
        s.publications.close()
        assert resp.read() == b"\n"


def _held_build(monkeypatch: pytest.MonkeyPatch, fail: bool = False) -> tuple[threading.Event, threading.Event]:
    """Hold every build from now on until the second event is set, the first saying one began; with `fail`, the held build then raises."""
    from loom.render import serve as serve_mod

    began, go = threading.Event(), threading.Event()
    real = serve_mod.build

    def held(*args, **kwargs):  # type: ignore[no-untyped-def]
        began.set()
        assert go.wait(PATIENCE)
        if fail:
            raise OSError("the disk is full")
        return real(*args, **kwargs)

    monkeypatch.setattr(serve_mod, "build", held)
    return began, go


def test_a_write_answers_once_recorded_and_names_the_build_that_publishes_it(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A write from the viewer answers as soon as the act is recorded, while the build that publishes it has not ended, and names that build; the stream says when it published, and the manifest then holds the write."""
    from tests.unit.render._serve import landed, post

    d = demo(tmp_path)
    s = serve(d, watch=False)
    began, go = _held_build(monkeypatch)
    answers: list[tuple[int, Any]] = []
    note = {"target": "dm-0003", "message": "Answered early.", "author": "A. Author"}
    writer = threading.Thread(target=lambda: answers.append(post(s.url + "_api/annotate", note, settle=False)))
    writer.start()
    assert began.wait(PATIENCE), "no build began after the write"
    writer.join(10.0)
    try:
        assert answers, "the write waited for its publication before it answered"
        status, answer = answers[0]
        assert status == 200 and answer["ok"] is True
        assert "Answered early." in (d / ".loom/records/annotations/log.jsonl").read_text(encoding="utf-8")
        assert answer["publication"] == s._begun, "the answer names another build than the one publishing it"
        assert "Answered early." not in get(s.url + "build/manifest.json")[2].decode()
    finally:
        go.set()
    state = landed(s.url, answer["publication"])
    assert state["published"] == answer["publication"] and state["failed"] == 0
    assert "Answered early." in get(s.url + "build/manifest.json")[2].decode()


def test_writes_sent_during_a_build_answer_at_once_and_one_build_publishes_them(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A write sent while a build renders takes the door's lock alone, so it answers before that build ends; each answer names the next build, and once the build in flight ends one build publishes them all."""
    from tests.unit.render._serve import landed, post

    d = demo(tmp_path)
    s = serve(d, watch=False)
    began, go = _held_build(monkeypatch)
    before = s.builds
    saving = threading.Thread(target=s.rebuild)
    saving.start()
    assert began.wait(PATIENCE)
    try:
        answers = [
            post(s.url + "_api/annotate", {"target": "dm-0003", "message": m, "author": "A. Author"}, settle=False)
            for m in ("One.", "Two.")
        ]
        assert [a[0] for a in answers] == [200, 200]
        assert saving.is_alive(), "the writes waited for the build in flight"
        assert {a[1]["publication"] for a in answers} == {s._begun + 1}
    finally:
        go.set()
    saving.join(PATIENCE)
    state = landed(s.url, answers[0][1]["publication"])
    assert state["published"] == answers[0][1]["publication"] and state["failed"] == 0
    time.sleep(0.3)  # the second request has looked at the builds
    assert s.builds == before + 2
    manifest = get(s.url + "build/manifest.json")[2].decode()
    assert "One." in manifest and "Two." in manifest


def test_a_write_of_records_after_a_save_the_last_scan_missed_scans_again(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A build after a write of records alone reuses the last scan only while no file that scan reads has changed since: a save the watcher has not yet built is read, not marked published unread."""
    from tests.unit.render._serve import post

    d = demo(tmp_path)
    s = serve(d, watch=False)
    node = d / "drafting" / "nodes" / "dm-0003.tex"
    node.write_text(node.read_text().replace("\\end{", "Words saved by hand.\n\\end{", 1))
    assert post(s.url + "_api/annotate", {"target": "dm-0003", "message": "A note.", "author": "A. Author"})[0] == 200
    assert s.last_report is not None
    assert "Words saved by hand." in s.last_report.result.files[node.relative_to(d).as_posix()].text


def test_a_write_counted_while_a_build_from_the_last_scan_decides_is_read_by_the_build_it_names(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A source write answered while a records build decides whether to reuse the last scan names either that build, which then reads it, or a later one: never a build that publishes the last scan under its number."""
    from loom.render import serve as serve_mod

    d = demo(tmp_path)
    s = serve(d, watch=False)
    node = d / "drafting" / "nodes" / "dm-0003.tex"
    real = serve_mod.scan_unread
    named: list[int] = []

    def then_a_write(*args, **kwargs):  # type: ignore[no-untyped-def]
        if not named and sys._getframe(1).f_code.co_name == "rebuild":
            node.write_text(node.read_text().replace("\\end{", "Kept by an act.\n\\end{", 1))
            named.append(s.upcoming(records=False))
        return real(*args, **kwargs)

    monkeypatch.setattr(serve_mod, "scan_unread", then_a_write)
    s.rebuild(records=True)
    assert named, "the build never asked whether it may reuse its scan"
    assert s.last_report is not None
    read = "Kept by an act." in s.last_report.result.files[node.relative_to(d).as_posix()].text
    assert read if named[0] == s._begun else named[0] > s._begun


def test_a_build_that_fails_after_a_write_is_said_and_the_write_stands(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """The write is recorded and answered; the build that was to publish it fails, and the stream says that build failed and why, so a page that waits on it stops waiting and says so."""
    from tests.unit.render._serve import landed, post

    d = demo(tmp_path)
    s = serve(d, watch=False)
    _, go = _held_build(monkeypatch, fail=True)
    go.set()
    status, answer = post(
        s.url + "_api/annotate", {"target": "dm-0003", "message": "Kept anyway.", "author": "A. Author"}, settle=False
    )
    assert status == 200 and answer["ok"] is True
    state = landed(s.url, answer["publication"])
    assert state["failed"] == answer["publication"] and state["published"] < answer["publication"]
    assert "the disk is full" in state["why"]
    assert "Kept anyway." in (d / ".loom/records/annotations/log.jsonl").read_text(encoding="utf-8")


def test_a_build_that_fails_before_it_reads_the_files_still_takes_its_number(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """A build that fails before it is under way (the files unreadable) is numbered and said all the same, so the next write names a later build and is never taken for the failed one's."""
    from loom.render import serve as serve_mod
    from tests.unit.render._serve import landed, post

    s = serve(demo(tmp_path), watch=False)
    real = serve_mod.snapshot
    broken = [True]

    def snap(*args, **kwargs):  # type: ignore[no-untyped-def]
        # the build's own look at the files, not the write's reads
        if broken[0] and sys._getframe(1).f_code.co_name == "rebuild":
            raise OSError("the files cannot be read")
        return real(*args, **kwargs)

    monkeypatch.setattr(serve_mod, "snapshot", snap)
    note = {"target": "dm-0003", "message": "One.", "author": "A. Author"}
    status, first = post(s.url + "_api/annotate", note, settle=False)
    assert status == 200
    assert landed(s.url, first["publication"])["failed"] == first["publication"]
    broken[0] = False
    status, second = post(s.url + "_api/annotate", {**note, "message": "Two."}, settle=False)
    assert status == 200 and second["publication"] > first["publication"]
    assert landed(s.url, second["publication"])["published"] == second["publication"]


def test_a_second_write_names_a_later_build_than_the_first(
    serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """Two writes, the second sent while the first one's build is held: each answers with its own build, the second's later, and once both ended the stream says the later one published, so a page waiting on either stops waiting."""
    from tests.unit.render._serve import landed, post

    s = serve(demo(tmp_path), watch=False)
    began, go = _held_build(monkeypatch)
    answers: list[tuple[int, Any]] = []
    first = threading.Thread(
        target=lambda: answers.append(
            post(s.url + "_api/annotate", {"target": "dm-0003", "message": "One.", "author": "A. Author"}, settle=False)
        )
    )
    first.start()
    assert began.wait(PATIENCE)
    first.join(10.0)
    second = threading.Thread(
        target=lambda: answers.append(
            post(s.url + "_api/annotate", {"target": "dm-0003", "message": "Two.", "author": "A. Author"}, settle=False)
        )
    )
    second.start()
    go.set()
    second.join(PATIENCE)
    assert [a[0] for a in answers] == [200, 200]
    one, two = answers[0][1]["publication"], answers[1][1]["publication"]
    assert two > one
    assert landed(s.url, two)["published"] >= two


def test_the_watcher_sees_loom_s_own_records_between_full_scans(tmp_path: Path) -> None:
    """An append to the annotation log is seen though the next scan of the tree is an hour away, so an agent's finding reaches a served page without waiting out a scan (plan 0.19.2)."""
    from loom.render.watch import Watcher

    (tmp_path / ".loom/records/annotations").mkdir(parents=True)
    entries = tmp_path / ".loom/records/annotations" / "log.jsonl"
    entries.write_text("")
    seen: list[list[Path]] = []
    w = Watcher(tmp_path, seen.append, interval=3600.0)
    w.start()
    try:
        time.sleep(0.3)
        entries.write_text('{"event": "created"}\n')
        deadline = time.time() + PATIENCE
        while not seen and time.time() < deadline:
            time.sleep(0.05)
        assert seen and any(p.name == "log.jsonl" for p in seen[0])
    finally:
        w.stop()


def test_a_record_written_before_the_watcher_starts_is_seen_on_its_first_poll(tmp_path: Path) -> None:
    """An annotation filed while the first build ran, after it read the files and before the watcher began, is seen on the first poll rather than at the first full scan, an hour away."""
    from loom.render.watch import Watcher

    (tmp_path / ".loom/records/annotations").mkdir(parents=True)
    entries = tmp_path / ".loom/records/annotations" / "log.jsonl"
    entries.write_text("")
    seen: list[list[Path]] = []
    w = Watcher(tmp_path, seen.append, interval=3600.0)
    time.sleep(0.05)  # a later mtime than the baseline's on a filesystem with coarse timestamps
    entries.write_text('{"event": "created"}\n')
    w.start()
    try:
        deadline = time.time() + PATIENCE
        while not seen and time.time() < deadline:
            time.sleep(0.05)
        assert seen and any(p.name == "log.jsonl" for p in seen[0])
    finally:
        w.stop()


def test_the_watcher_still_scans_the_tree_on_its_interval(tmp_path: Path) -> None:
    """A source file outside the records is seen by the full scan, at the interval it was given."""
    from loom.render.watch import Watcher

    source = tmp_path / "main.tex"
    source.write_text("a")
    seen: list[list[Path]] = []
    w = Watcher(tmp_path, seen.append, interval=0.5)
    w.start()
    try:
        time.sleep(0.2)
        source.write_text("b")
        deadline = time.time() + PATIENCE
        while not seen and time.time() < deadline:
            time.sleep(0.05)
        assert seen and seen[0] == [source]
    finally:
        w.stop()


def test_a_server_at_rest_gives_back_what_its_builds_left_once_after_a_burst(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each rebuild restarts the wait, so a burst of saves gives back once, after the last; neither a save nor a write waits for it."""
    from loom.render import serve as served
    from loom.scan.quilt import load_quilt
    from tests.unit.render._serve import fake_bundle

    given: list[float] = []
    timers: list[threading.Timer] = []
    # `give_back` is the module's, so a settle timer another test's server left running reaches it too: only a call from one of this server's own timers counts
    monkeypatch.setattr(
        served, "give_back", lambda: given.append(time.monotonic()) if threading.current_thread() in timers else None
    )

    class Counted(threading.Timer):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            timers.append(self)

    monkeypatch.setattr(threading, "Timer", Counted)
    s = served.ServeSession(load_quilt(demo(tmp_path)), fake_bundle(tmp_path), port=0, compile_masters=False)
    try:
        s.SETTLE_AFTER = 3600
        for _ in range(3):
            s.rebuild()
        assert [t.finished.is_set() for t in timers] == [True, True, False] and given == []
        s.SETTLE_AFTER = 0
        s.rebuild()
        deadline = time.monotonic() + PATIENCE
        while not given and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(given) == 1
    finally:
        s.stop()


def test_giving_back_runs_where_there_is_nothing_to_give() -> None:
    from loom.render.serve import give_back

    give_back()
    give_back()
