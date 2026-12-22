"""The server's compile cycle: a save compiles the document, a save during a compile compiles once more after it, a failed compile keeps the last good PDF, and the viewer hears of each change through `/api/state` and fetches the PDF from `/api/pdf` and its results from `/api/report`."""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from conftest import needs_tex, serving, unplaced
from loom import editor, person, texreport
from loom.cli import main
from loom.serve import Session, listen, outlines, placed, printed, unbuilt
from loom.tex import Build, Outcome

#: One PDF point in TeX's scaled points, as the hooks write positions.
PT = 65536 * 72.27 / 72


def loom_file(number: int, page: int = 1, y: float = 600) -> str:
    """A report as the hooks write it: a letter page whose text block starts an inch in, and one lemma numbered `number` whose head sits on `page` at `y` points."""

    def sp(pt: float) -> str:
        return str(round(pt * PT))

    return "\n".join(
        [
            "loom|1",
            "env|lemma",
            "|".join(["page", sp(792), sp(72), sp(468), sp(72), sp(648)]),
            "begin|1|0|./main.tex|4|lemma",
            f"head|1|1|{number}",
            f"number|1|{number}",
            "name|1|Lemma",
            "note|1|",
            f"label|1|./main.tex|4|one|{number}",
            f"pos|b|1|{page}|{sp(72)}|{sp(y)}",
            "end|1|6",
            f"pos|e|1|{page}|{sp(300)}|{sp(y - 30)}",
        ]
    )


class FakeBuild:
    """A build whose folder and compiles the test sets: `saved` changes what `files` lists, and each compile takes the next outcome, writing a PDF and its report for a good one, and waits on `gate` while it is cleared; `noticed` waits until the session has taken every save."""

    def __init__(self, tmp: Path, outcomes: list[Outcome]) -> None:
        self.quilt = tmp / "quilt"
        self.quilt.mkdir()
        (self.quilt / "main.tex").write_text("\\documentclass{article}\\begin{document}", encoding="utf-8")
        self.document = "main.tex"
        self.out = tmp
        self.pdf = tmp / "main.pdf"
        self.report = tmp / "main.loom"
        self.outcomes = outcomes
        self.gate = threading.Event()
        self.gate.set()
        self.running = threading.Event()
        self.compiles = 0
        self._files = {"main.tex": (0, 0)}
        self._look = threading.Condition()
        self._looks = 0

    def files(self) -> dict[str, tuple[int, int]]:
        with self._look:
            self._looks += 1
            self._look.notify_all()
            return dict(self._files)

    def noticed(self) -> None:
        """Wait until the session has acted on every save so far: the next look sees them, and the one after it starts once that is done."""
        with self._look:
            past = self._looks + 2
            assert self._look.wait_for(lambda: self._looks >= past, 10)

    def numbers(self) -> dict[str, str]:
        return {}

    def inputs(self) -> set[str]:
        return {"main.tex"}

    def saved(self) -> None:
        self._files["main.tex"] = (time.monotonic_ns(), 1)

    def compile(self, **how: object) -> Outcome:
        self.running.set()
        self.gate.wait(10)
        self.running.clear()
        self.compiles += 1
        outcome = self.outcomes.pop(0)
        if outcome.ok and outcome.new_pdf:
            self.report.write_text(loom_file(self.compiles), encoding="utf-8")
            made = self.pdf.with_suffix(".made")
            made.write_bytes(f"%PDF {self.compiles}".encode())
            made.replace(self.pdf)  # whole at once, as a compile's folder replaces the last
        return outcome

    def stop(self) -> None:
        self.gate.set()


GOOD = Outcome(True, 0.1, new_pdf=True)
BROKEN = Outcome(False, 0.1, "Undefined control sequence.\nl.3 \\foo", "main.tex", 3)


def _until(session: Session, test: Callable[[dict[str, Any]], bool], timeout: float = 10.0) -> dict[str, Any]:
    """The first state of `session` that passes `test`, following it as the viewer does, with how its one open document stands beside it."""
    end = time.monotonic() + timeout

    def now(since: int | None = None, wait: float = 0) -> dict[str, Any]:
        state = session.state(since, wait)
        return {**state, **(next(iter(state["docs"].values())) if len(state["docs"]) == 1 else {})}

    state = now()
    while not test(state):
        left = end - time.monotonic()
        assert left > 0, state
        state = now(state["version"], left)
    return state


@pytest.fixture
def started(tmp_path: Path) -> Iterator[Callable[[list[Outcome]], tuple[Session, FakeBuild]]]:
    sessions: list[Session] = []

    def start(outcomes: list[Outcome]) -> tuple[Session, FakeBuild]:
        build = FakeBuild(tmp_path, outcomes)
        session = serving(build, poll=0.02, look=0.05)
        session.start()
        sessions.append(session)
        return session, build

    yield start
    for s in sessions:
        s.stop()


def test_a_save_compiles_and_a_failed_save_keeps_the_last_good_pdf(started: Any) -> None:
    session, build = started([GOOD, BROKEN, GOOD])
    first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    assert (
        first["last"]["ok"]
        and list(first["docs"]) == ["main.tex"]
        and session.named("main.tex").pdf() == (b"%PDF 1", 1)
    )
    build.saved()
    failed = _until(session, lambda s: s["last"] is not None and not s["last"]["ok"])
    assert failed["pdf"] == 1 and session.named("main.tex").pdf() == (b"%PDF 1", 1)
    assert failed["last"] == {"ok": False, "seconds": 0.1, "message": BROKEN.message, "file": "main.tex", "line": 3}
    build.saved()
    mended = _until(session, lambda s: s["pdf"] == 2 and not s["compiling"])
    assert mended["last"]["ok"] and session.named("main.tex").pdf() == (b"%PDF 3", 2)


def test_saves_during_a_compile_compile_once_more_after_it(started: Any) -> None:
    session, build = started([GOOD, GOOD, GOOD])
    _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    build.gate.clear()
    build.saved()
    assert build.running.wait(5)
    assert _until(session, lambda s: s["compiling"])["compiling"]
    for _ in range(3):
        build.saved()
        build.noticed()
    build.gate.set()
    _until(session, lambda s: not s["compiling"])
    got = session.named("main.tex").pdf()  # its version counts the PDFs asked for, so the second may have had none
    assert build.compiles == 3 and got is not None and got[0] == b"%PDF 3"


def test_a_compile_that_changes_nothing_keeps_the_pdf_s_version(started: Any) -> None:
    session, build = started([GOOD, Outcome(True, 0.1)])
    v = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])["version"]
    build.saved()
    again = _until(session, lambda s: s["version"] >= v + 2 and not s["compiling"])
    assert again["pdf"] == 1 and again["last"]["ok"]


def test_the_last_good_pdf_of_an_earlier_session_shows_at_once(tmp_path: Path, started: Any) -> None:
    (tmp_path / "main.pdf").write_bytes(b"%PDF earlier")
    session, build = started([BROKEN])
    assert session.named("main.tex").pdf() == (b"%PDF earlier", 1)
    assert not _until(session, lambda s: s["last"] is not None)["last"]["ok"]


def test_a_request_for_a_newer_state_waits_for_one(started: Any) -> None:
    session, build = started([GOOD, GOOD])
    v = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])["version"]
    began = time.monotonic()
    assert session.state(v, wait=0.3)["version"] == v and time.monotonic() - began >= 0.3
    threading.Timer(0.2, build.saved).start()
    assert session.state(v, wait=5)["version"] > v
    assert session.state(v - 1, wait=5)["version"] > v - 1


def _get(port: int, path: str, host: str | None = None) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"})
    res = conn.getresponse()
    out = res.status, dict(res.getheaders()), res.read()
    conn.close()
    return out


def test_the_http_api_serves_the_state_the_pdf_and_the_viewer(tmp_path: Path, started: Any) -> None:
    """`/api/state` and `/api/pdf` for the viewer; the built viewer's files, with its index.html for a path it does not hold or one that leaves it; and nothing to a request addressed to another name, as a rebound one is."""
    viewer = tmp_path / "viewer"
    (viewer / "assets").mkdir(parents=True)
    (viewer / "index.html").write_text(
        '<meta http-equiv="content-security-policy" content="default-src \'none\'"><main></main>', encoding="utf-8"
    )
    (viewer / "assets/app.js").write_text("ok", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    session, build = started([GOOD])
    server = listen(session, viewer, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
        status, _, body = _get(port, "/api/state")
        assert status == 200 and json.loads(body)["docs"]["main.tex"]["pdf"] == 1
        status, headers, body = _get(port, "/api/pdf?document=main.tex&v=1")
        assert (status, headers["Content-Type"], headers["X-Loom-Pdf"], body) == (
            200,
            "application/pdf",
            "1",
            b"%PDF 1",
        )
        assert _get(port, "/assets/app.js")[2] == b"ok"
        assert _get(port, "/somewhere/else")[2].endswith(b"<main></main>")
        assert _get(port, "/../secret.txt")[2].endswith(b"<main></main>")
        assert _get(port, "/%2e%2e/secret.txt")[2].endswith(b"<main></main>")
        assert _get(port, "/api/nothing")[0] == 404
        assert _get(port, "/api/pdf?document=main.tex", host="attacker.example:80")[0] == 403
        assert _get(port, "/api/state", host=f"localhost:{port}")[0] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_every_file_of_the_viewer_is_served_with_the_content_policy_its_build_wrote(tmp_path: Path) -> None:
    """Each file of the built viewer, and its index.html for a path it does not hold, is headed with the policy SvelteKit wrote into index.html, `frame-ancestors 'none'` and the widgets' origin alone to frame; a rebuild's policy is served at once, and a build without one gets `default-src 'none'`. The policy runs no script in a browser: `served.e2e.ts` shows that."""
    viewer = tmp_path / "viewer"
    (viewer / "_app").mkdir(parents=True)
    (viewer / "_app/start.js").write_text("ok", encoding="utf-8")
    policy = "default-src 'none'; script-src 'self' 'sha256-abc='"
    (viewer / "index.html").write_text(
        f'<head><meta http-equiv="content-security-policy" content="{policy}"></head>', encoding="utf-8"
    )
    server = listen(Session(tmp_path), viewer, 0)
    port = server.server_address[1]
    held = "; frame-ancestors 'none'; frame-src http://localhost:"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for path in ("/", "/_app/start.js", "/somewhere/else"):
            assert _get(port, path)[1]["Content-Security-Policy"].startswith(policy + held), path
        (viewer / "index.html").write_text("<head></head>", encoding="utf-8")
        status, headers, body = _get(port, "/_app/start.js")
        assert status == 200 and headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert b"npm ci && npm run build" in body and b"<script" not in body
        (viewer / "index.html").unlink()
        assert b"npm ci && npm run build" in _get(port, "/anything")[2]
        assert "Content-Security-Policy" not in _get(port, "/api/state")[1]
    finally:
        server.shutdown()
        server.server_close()


def test_the_viewer_s_page_is_served_in_the_person_s_theme_so_its_first_paint_is_theirs(tmp_path: Path) -> None:
    """`<html>` carries the theme the person chose, and dark pages under Dark alone, and the head the colour scheme the browser paints before any stylesheet; Auto leaves the theme to the computer. Under the same content policy, since the page's script is untouched."""
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    policy = "default-src 'none'; script-src 'self' 'sha256-abc='"
    (viewer / "index.html").write_text(
        f'<!doctype html>\n<html lang="en">\n\t<head>\n<meta http-equiv="content-security-policy" content="{policy}"></head><body></body></html>',
        encoding="utf-8",
    )
    server = listen(Session(tmp_path), viewer, 0)
    port = server.server_address[1]
    held = "; frame-ancestors 'none'; frame-src http://localhost:"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def head() -> str:
        return _get(port, "/")[2].decode().split("<meta http-equiv")[0]

    try:
        assert head() == '<!doctype html>\n<html lang="en">\n\t<head><meta name="color-scheme" content="light dark">\n'
        person.save({"appearance": {"theme": "dark", "dark_pages": True}})
        assert head().startswith('<!doctype html>\n<html data-theme="dark" data-pages="dark" lang="en">')
        assert '<meta name="color-scheme" content="dark">' in head()
        person.save({"appearance": {"theme": "light"}})
        assert head().startswith('<!doctype html>\n<html data-theme="light" lang="en">')
        assert _get(port, "/somewhere")[2].decode().startswith('<!doctype html>\n<html data-theme="light"')
        assert _get(port, "/")[1]["Content-Security-Policy"].startswith(policy + held)
    finally:
        server.shutdown()
        server.server_close()


def test_the_report_is_served_with_its_pdf_and_a_superseded_version_is_refused(tmp_path: Path, started: Any) -> None:
    """`/api/report` gives the results of the PDF `/api/pdf` serves; asked with `?v=` of a version a newer compile replaced, both answer 409, so a PDF and a report fetched apart are of one compile."""
    session, build = started([GOOD, GOOD])
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
        status, headers, body = _get(port, "/api/report?document=main.tex&v=1")
        assert (status, headers["Content-Type"]) == (200, "application/json")
        [lemma] = json.loads(body)["results"]
        assert (lemma["printed"], lemma["labels"], lemma["lines"]) == ("Lemma 1", ["one"], [4, 6])
        build.saved()
        _until(session, lambda s: s["pdf"] == 2 and not s["compiling"])
        assert (
            _get(port, "/api/report?document=main.tex&v=1")[0] == 409
            and _get(port, "/api/pdf?document=main.tex&v=1")[0] == 409
        )
        assert json.loads(_get(port, "/api/report?document=main.tex&v=2")[2])["results"][0]["printed"] == "Lemma 2"
        assert _get(port, "/api/pdf?document=main.tex&v=2")[2] == b"%PDF 2"
    finally:
        server.shutdown()
        server.server_close()


def _post(
    port: int, path: str, body: bytes, origin: str | None, host: str | None = None, site: str | None = "same-origin"
) -> tuple[int, bytes]:
    """A POST as a browser sends it, `site` its `Sec-Fetch-Site`; None for none, as a command sends it."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": host or f"127.0.0.1:{port}", "Content-Type": "application/json"}
    headers |= ({"Origin": origin} if origin else {}) | ({"Sec-Fetch-Site": site} if site else {})
    conn.request("POST", path, body=body, headers=headers)
    res = conn.getresponse()
    out = res.status, res.read()
    conn.close()
    return out


def test_the_quilt_s_files_are_listed_a_pdf_served_and_another_file_opened_outside_loom(
    tmp_path: Path, started: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`/api/files` lists the quilt's files and how each opens; `/api/file` serves a PDF it lists and nothing else; a POST to `/api/open` from the viewer's own page opens a listed file, a text one in the person's editor and any other in its application, and one from anywhere else opens nothing."""
    monkeypatch.setattr(editor, "confirm", lambda command: True)
    editor.set_command("emacsclient -n {path}")
    launched: list[list[str]] = []
    session, build = started([GOOD])
    q = build.quilt
    (q / "figures").mkdir()
    (q / "figures/plot.pdf").write_bytes(b"%PDF plot")
    (q / "table.xlsx").write_bytes(b"cells")
    (q / ".secret.pdf").write_bytes(b"%PDF secret")
    server = listen(session, tmp_path, 0, launch=launched.append)
    port = server.server_address[1]
    own = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, _, body = _get(port, "/api/files")
        listed = json.loads(body)
        assert (status, listed["quilt"]) == (200, "quilt")
        opens = {f["path"]: f["opens"] for f in listed["files"]}
        assert opens["main.tex"] == "document" and opens["figures/plot.pdf"] == "pdf"
        assert opens["table.xlsx"] == "app" and ".secret.pdf" not in opens
        assert _get(port, "/api/file?path=figures/plot.pdf")[2] == b"%PDF plot"
        assert _get(port, "/api/file?path=.secret.pdf")[0] == 404
        assert _get(port, "/api/file?path=table.xlsx")[0] == 404
        assert _get(port, "/api/file?path=../quilt/figures/plot.pdf")[0] == 404

        assert _post(port, "/api/open", b'{"path": "table.xlsx"}', own) == (204, b"")
        assert launched and launched[-1][-1] == str((q / "table.xlsx").resolve())
        launched.clear()
        assert _post(port, "/api/open", b'{"path": "table.xlsx"}', "http://attacker.example")[0] == 403
        assert _post(port, "/api/open", b'{"path": "table.xlsx"}', None)[0] == 403
        assert _post(port, "/api/open", b'{"path": "table.xlsx"}', own, host="attacker.example:80")[0] == 403
        assert _post(port, "/api/open", b'{"path": "main.tex"}', own) == (204, b"")
        assert launched.pop() == ["emacsclient", "-n", str((q / "main.tex").resolve())]
        assert _post(port, "/api/open", b'{"path": "figures/plot.pdf"}', own) == (204, b"")
        assert launched.pop()[-1] == str((q / "figures/plot.pdf").resolve())
        assert _post(port, "/api/open", b'{"path": ".secret.pdf"}', own) == (404, b'{"error": "no-such-file"}')
        assert _post(port, "/api/open", b'{"path": "gone.xlsx"}', own) == (404, b'{"error": "no-such-file"}')
        assert _post(port, "/api/open", b"not json", own) == (400, b'{"error": "bad-request"}')
        assert launched == []
    finally:
        server.shutdown()
        server.server_close()


def test_a_file_added_to_the_quilt_raises_the_files_version(tmp_path: Path, started: Any) -> None:
    session, build = started([GOOD])
    first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    (build.quilt / "notes.md").write_text("new", encoding="utf-8")
    later = _until(session, lambda s: s["files"] > first["files"])
    (build.quilt / "plans").mkdir()
    added = _until(session, lambda s: s["files"] > later["files"])
    (build.quilt / "plans").rmdir()
    gone = _until(session, lambda s: s["files"] > added["files"])
    assert gone["pdf"] == 1 and build.compiles == 1


def test_the_person_s_settings_are_read_and_written_from_their_own_page_and_the_file_list_follows_them(
    tmp_path: Path, started: Any
) -> None:
    """`/api/settings` gives the person's settings and where they are kept; a POST from the viewer's own page writes them into their file, raising `settings` in the state, and one loom cannot write is refused with why; the files listed follow what they hide."""
    session, build = started([GOOD])
    (build.quilt / "CLAUDE.md").write_text("instructions", encoding="utf-8")
    (build.quilt / "main.aux").write_text("aux", encoding="utf-8")
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    own = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def listed() -> set[str]:
        return {f["path"] for f in json.loads(_get(port, "/api/files")[2])["files"]}

    try:
        first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
        said = json.loads(_get(port, "/api/settings")[2])
        assert said == {"where": "~/.config/loom/config.toml", "settings": person.DEFAULTS, "problems": []}
        assert "CLAUDE.md" in listed() and "main.aux" not in listed()

        change = json.dumps({"files": {"hide_aux": False, "hide_agent_config": True}}).encode()
        assert _post(port, "/api/settings", change, "http://attacker.example")[0] == 403
        status, body = _post(port, "/api/settings", change, own)
        assert status == 200 and json.loads(body)["settings"]["files"] == {
            "hide_aux": False,
            "hide_agent_config": True,
            "editor": "",
        }
        assert person.path().read_text(encoding="utf-8") == "[files]\nhide_aux = false\nhide_agent_config = true\n"
        assert "CLAUDE.md" not in listed() and "main.aux" in listed()
        _until(session, lambda s: s["settings"] > first["settings"])

        status, body = _post(port, "/api/settings", b'{"appearance": {"theme": "sepia"}}', own)
        assert status == 409 and "appearance.theme is one of" in json.loads(body)["message"]
        assert json.loads(_get(port, "/api/settings")[2])["settings"]["appearance"]["theme"] == "auto"
    finally:
        server.shutdown()
        server.server_close()


def test_the_outlines_place_each_result_in_pdf_points(tmp_path: Path) -> None:
    """The text block and each result's head and end, in points from the page's lower left; no report, or one cut short, gives none."""
    (tmp_path / "main.loom").write_text(loom_file(3, page=2, y=500), encoding="utf-8")
    drawn = outlines(tmp_path / "main.loom")
    assert drawn["block"] == pytest.approx({"paper": 792, "left": 72, "width": 468, "top": 72, "height": 648})
    [lemma] = drawn["results"]
    assert (lemma["id"], lemma["env"], lemma["number"], lemma["file"]) == (1, "lemma", "3", "./main.tex")
    assert lemma["start"] == pytest.approx({"page": 2, "x": 72, "y": 500})
    assert lemma["stop"] == pytest.approx({"page": 2, "x": 300, "y": 470})
    assert outlines(tmp_path / "none.loom") == {"block": None, "results": []}
    (tmp_path / "cut.loom").write_text("loom|1\nbegin|1|0", encoding="utf-8")
    assert outlines(tmp_path / "cut.loom") == {"block": None, "results": []}


def test_the_pdf_is_not_found_before_one_is_made(tmp_path: Path, started: Any) -> None:
    session, build = started([BROKEN])
    server = listen(session, tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert _get(server.server_address[1], "/api/pdf?document=main.tex")[0] == 404
        assert _get(server.server_address[1], "/api/report?document=main.tex")[0] == 404
    finally:
        server.shutdown()
        server.server_close()


@needs_tex
def test_a_quilt_s_saves_reach_the_served_pdf(tmp_path: Path) -> None:
    """With TeX: the first compile serves a PDF, a broken save keeps it and says TeX's error, and a mended save serves a new one."""
    q = tmp_path / "q"
    q.mkdir()
    doc = q / "main.tex"
    doc.write_text("\\documentclass{article}\n\\begin{document}\nOne.\n\\end{document}\n", encoding="utf-8")
    session = serving(Build(q, "main.tex"), poll=0.05)
    session.start()
    try:
        first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"], 120)
        assert first["last"]["ok"]
        at = placed(session.named("main.tex"), {"file": "main.tex", "line": "3"})
        assert at is not None and at["page"] == 1
        assert placed(session.named("main.tex"), {"page": "1", "y": str(at["y"] + 2)}) == {
            "file": "main.tex",
            "line": 3,
        }
        good = session.named("main.tex").pdf()
        assert good is not None and good[0].startswith(b"%PDF")
        doc.write_text(
            "\\documentclass{article}\n\\begin{document}\n\\nosuchmacro\n\\end{document}\n", encoding="utf-8"
        )
        failed = _until(session, lambda s: s["last"] is not None and not s["last"]["ok"], 60)
        assert failed["last"]["message"].startswith("Undefined control sequence.") and failed["last"]["line"] == 3
        assert session.named("main.tex").pdf() == good
        doc.write_text("\\documentclass{article}\n\\begin{document}\nTwo.\n\\end{document}\n", encoding="utf-8")
        mended = _until(session, lambda s: s["pdf"] == 2 and not s["compiling"], 60)
        assert mended["last"]["ok"] and session.named("main.tex").pdf() != good
    finally:
        session.stop()


def test_serve_says_at_start_that_the_viewer_is_not_built_and_still_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}\\end{document}", encoding="utf-8")
    monkeypatch.setattr("loom.cli.shutil.which", lambda name: "/bin/latexmk")

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise OSError("stop")

    monkeypatch.setattr("loom.serve.listen", refuse)
    result = CliRunner().invoke(main, ["serve", str(tmp_path), "--viewer", str(tmp_path / "none")])
    assert "is not built" in result.output and "npm ci && npm run build" in result.output
    assert "cannot listen" in result.output


def test_a_build_older_than_its_source_is_named_and_a_fresh_one_is_not(tmp_path: Path) -> None:
    """`unbuilt` names a checkout's build older than `src/` or the package files; a folder that is no checkout's, or a fresh build, gets no line."""
    viewer = tmp_path / "viewer" / "build"
    viewer.mkdir(parents=True)
    index = viewer / "index.html"
    index.write_text('<meta http-equiv="content-security-policy" content="default-src \'none\'">', encoding="utf-8")
    assert unbuilt(viewer) is None
    (tmp_path / "viewer/src").mkdir()
    (tmp_path / "viewer/package.json").write_text("{}", encoding="utf-8")
    old = index.stat().st_mtime - 100
    os.utime(index, (old, old))
    os.utime(tmp_path / "viewer/package.json", (old - 5, old - 5))
    (tmp_path / "viewer/src/a.svelte").write_text("", encoding="utf-8")
    line = unbuilt(viewer)
    assert line and "built before its source last changed" in line and "npm ci && npm run build" in line
    os.utime(tmp_path / "viewer/src/a.svelte", (old - 5, old - 5))
    assert unbuilt(viewer) is None


def test_a_quilt_without_a_document_serves_its_notes_their_sources_and_images(tmp_path: Path) -> None:
    """A quilt of notes compiles nothing; `/api/page` renders a Markdown file it lists, `/api/source` gives a markup or `.tex` file as it stands, `/api/file` serves an image sandboxed, and a saved note raises the pages' version."""
    q = tmp_path / "notes"
    (q / "lessons").mkdir(parents=True)
    (q / "ideas").mkdir()
    (q / "lessons/one.md").write_text("# One\n\n![a plot](plot.png) and $x^2$\n", encoding="utf-8")
    (q / "lessons/plot.png").write_bytes(b"\x89PNG plot")
    (q / "solution.tex").write_text("\\section{Not a document}\n", encoding="utf-8")
    (q / "run.py").write_text("print(1)\n", encoding="utf-8")
    (q / "macros.sty").write_text("\\newcommand{\\RR}{\\mathbb{R}}\n", encoding="utf-8")
    session = Session(q, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        state = json.loads(_get(port, "/api/state")[2])
        assert state["docs"] == {}
        listed = json.loads(_get(port, "/api/files")[2])
        opens = {f["path"]: f["opens"] for f in listed["files"]}
        assert listed["folders"] == [{"path": "ideas", "empty": True}]
        assert (opens["lessons/one.md"], opens["solution.tex"], opens["lessons/plot.png"]) == (
            "markup",
            "source",
            "image",
        )
        status, _, body = _get(port, "/api/page?path=lessons/one.md")
        page = json.loads(body)
        assert status == 200 and page["why"] is None and page["refused"] == []
        assert '<img src="/api/file?path=lessons%2Fplot.png" alt="a plot">' in unplaced(page["html"])
        assert '<span class="m-math">\\(x^2\\)</span>' in unplaced(page["html"])
        status, headers, body = _get(port, "/api/source?path=lessons/one.md")
        assert (status, headers["Content-Type"]) == (200, "text/plain; charset=utf-8")
        assert body == b"# One\n\n![a plot](plot.png) and $x^2$\n"
        assert _get(port, "/api/source?path=solution.tex")[2] == b"\\section{Not a document}\n"
        status, headers, body = _get(port, "/api/file?path=lessons/plot.png")
        assert (status, headers["Content-Type"], headers["Content-Security-Policy"]) == (200, "image/png", "sandbox")
        assert body == b"\x89PNG plot"
        assert json.loads(_get(port, "/api/macros")[2]) == {"RR": "\\mathbb{R}"}
        for refused in (
            "/api/page?path=solution.tex",
            "/api/source?path=.hidden.py",
            "/api/page?path=../notes/lessons/one.md",
            "/api/file?path=run.py",
            "/api/pdf?document=solution.tex",
            "/api/place?document=lessons/one.md&page=1&y=10",
        ):
            assert _get(port, refused)[0] == 404, refused
        (q / "lessons/one.md").write_text("# One, edited\n", encoding="utf-8")
        later = _until(session, lambda s: s["pages"] > state["pages"])
        assert later["files"] == state["files"]
        status, body = _post(port, "/api/deny", b'{"path": "ideas", "folder": true}', f"http://127.0.0.1:{port}")
        assert status == 200 and json.loads(body)["denied"]["ideas"]["own"]
        assert json.loads(_get(port, "/api/files")[2])["denied"]["ideas"]["by"] == "/ideas/"
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_a_text_file_is_served_followed_and_never_for_one_the_tree_leaves_out(tmp_path: Path) -> None:
    """`/api/source` gives any text file the tree lists, the beginning alone of a long one with its whole size, and 415 for one that is not text; a save of one it served, or of an image, its going and its coming back raise the texts' version; one git ignores is served under no name, its own or a link's."""
    q = tmp_path / "q"
    (q / "tools").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(q)], check=True)
    put = {".gitignore": "secret.txt\n", "secret.txt": "key\n", "Makefile": "all:\n\ttrue\n", "other.py": "1\n"}
    for rel, text in put.items():
        (q / rel).write_text(text, encoding="utf-8")
    (q / "run.txt").write_bytes(b"line\n" * 20_000)
    (q / "tools/a.bin").write_bytes(b"\0")
    (q / "plot.svg").write_text("<svg/>", encoding="utf-8")
    (q / "link.txt").symlink_to("secret.txt")
    (q / "link.png").symlink_to("secret.txt")
    os.mkfifo(q / "pipe.png")
    session = Session(q, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def raised(act: Callable[[], object], rel: str = "Makefile") -> None:
        was = session.state()
        act()
        later = _until(session, lambda s: s["texts"].get(rel, 0) > was["texts"].get(rel, 0))
        assert later["pages"] == was["pages"] and later["texts"].keys() - was["texts"].keys() <= {rel}

    try:
        status, headers, body = _get(port, "/api/source?path=Makefile")
        assert (status, body, "X-Loom-Whole" in headers) == (200, b"all:\n\ttrue\n", False)
        status, headers, body = _get(port, "/api/source?path=run.txt")
        assert (status, headers["X-Loom-Whole"], body.count(b"line")) == (200, "100000", 10_000)
        assert [_get(port, f"/api/source?path={p}")[0] for p in ("tools/a.bin", "secret.txt", "link.txt")] == [415, 404, 404]  # fmt: skip
        assert json.loads(_get(port, "/api/unshown?in=.&in=tools")[2]) == ["tools/a.bin"]
        assert [_get(port, f"/api/file?path={p}")[0] for p in ("link.png", "pipe.png")] == [404, 404]
        assert _get(port, "/api/file?path=plot.svg")[1]["Content-Security-Policy"] == "sandbox"
        was = session.state()
        (q / "other.py").write_text("22\n", encoding="utf-8")  # nobody has asked for it
        time.sleep(0.3)
        assert session.state()["texts"] == was["texts"]
        raised(lambda: (q / "Makefile").write_text("all:\n", encoding="utf-8"))
        raised(lambda: (q / "Makefile").write_bytes(b"\0\0"))
        assert _get(port, "/api/source?path=Makefile")[0] == 415
        raised((q / "Makefile").unlink)
        assert _get(port, "/api/source?path=Makefile")[0] == 404
        raised(lambda: (q / "Makefile").write_text("back:\n", encoding="utf-8"))
        raised(lambda: (q / "plot.svg").write_text("<svg />", encoding="utf-8"), "plot.svg")
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_serve_serves_a_quilt_without_a_document_and_resolve_refuses_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "note.md").write_text("# A note\n", encoding="utf-8")
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text("<main></main>", encoding="utf-8")
    monkeypatch.setattr("loom.cli.shutil.which", lambda name: None)  # no TeX is needed without a document

    class Stopped:
        server_address = ("127.0.0.1", 1)

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            pass

    monkeypatch.setattr("loom.serve.listen", lambda *a, **k: Stopped())
    result = CliRunner().invoke(main, ["serve", str(tmp_path), "--viewer", str(viewer)])
    assert result.exit_code == 0 and "(no documents; Ctrl-C to stop)" in result.output, result.output
    result = CliRunner().invoke(main, ["resolve", "--quilt", str(tmp_path), "Lemma 1"])
    assert result.exit_code == 2 and "no .tex file in" in result.output


def test_the_list_of_files_says_what_the_quilt_opens_on_and_each_run_of_the_server_is_told_from_another(
    tmp_path: Path, started: Any
) -> None:
    """A file set through `/api/quilt` is in `/api/files`' `open_on`, with why no tab shows it once it is gone, and raises the settings' version; `/api/state`'s `run` is one session's own."""
    session, build = started([GOOD])
    (build.quilt / "home.html").write_text("<h1>Home</h1>", encoding="utf-8")
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert json.loads(_get(port, "/api/files")[2])["open_on"] is None
        before = json.loads(_get(port, "/api/state")[2])
        asked = b'{"viewer": {"open_on": "home.html"}}'
        status, body = _post(port, "/api/quilt", asked, f"http://127.0.0.1:{port}")
        assert status == 200 and json.loads(body)["settings"]["viewer"] == {"open_on": "home.html"}
        assert json.loads(_get(port, "/api/files")[2])["open_on"] == {"path": "home.html", "why": None}
        deadline = time.monotonic() + 5
        while session.state()["settings"] == before["settings"] and time.monotonic() < deadline:
            time.sleep(0.02)
        assert session.state()["settings"] > before["settings"]
        (build.quilt / "home.html").unlink()
        assert json.loads(_get(port, "/api/files")[2])["open_on"] == {"path": "home.html", "why": "missing"}
        assert session.state()["run"] == before["run"] != serving(build).run
    finally:
        server.shutdown()
        server.server_close()


def test_run_in_a_folder_of_the_quilt_serve_reads_the_file_it_opens_on_from_the_quilt_s_top(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "quilt.toml").write_text('[viewer]\nopen_on = "pages/home.html"\n', encoding="utf-8")
    for rel in ("pages/home.html", "pages/pages/home.html"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("<h1>Home</h1>", encoding="utf-8")
    said: list[Any] = []

    def asked(session: Session, *rest: Any, **kwargs: Any) -> Any:
        server = listen(session, tmp_path, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        said.append(json.loads(_get(server.server_address[1], "/api/files")[2]))
        server.shutdown()
        server.server_close()
        raise OSError("asked")

    monkeypatch.setattr("loom.serve.listen", asked)
    monkeypatch.chdir(tmp_path / "pages")
    CliRunner().invoke(main, ["serve", "--viewer", str(tmp_path)])
    assert said[0]["open_on"] == {"path": "pages/home.html", "why": None}
    assert said[0]["open_on"]["path"] in [f["path"] for f in said[0]["files"]]


def test_a_mark_in_the_tree_denies_a_folder_in_claude_code_s_file_and_compiles_nothing(
    tmp_path: Path, started: Any
) -> None:
    """A POST to `/api/deny` keeps agents out of a folder, in `/api/files`' marks and in Claude Code's permission file, and a second lets them back, a hand-written comment in `quilt.toml` kept and no document compiled again."""
    session, build = started([GOOD])
    q = build.quilt
    (q / "notes").mkdir()
    (q / "notes/x.md").write_text("x\n", encoding="utf-8")
    (q / "quilt.toml").write_text("# shared with my coauthors\n", encoding="utf-8")
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{port}"
    _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    try:
        status, body = _post(port, "/api/deny", b'{"path": "notes", "folder": true}', origin)
        assert status == 200 and json.loads(body)["denied"]["notes"] == {"by": "/notes/", "always": False, "own": True}
        rules = json.loads((q / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
        assert "Edit(/notes/**)" in rules and "Edit(/quilt.toml)" in rules
        assert json.loads(_get(port, "/api/files")[2])["denied"]["notes/x.md"]["by"] == "/notes/"
        assert _post(port, "/api/deny", b'{"path": "notes", "folder": true}', origin)[0] == 200
        assert "Edit(/notes/**)" not in (q / ".claude/settings.json").read_text(encoding="utf-8")
        assert _post(port, "/api/deny", b'{"path": "elsewhere", "folder": true}', origin)[0] == 404
        assert _post(port, "/api/deny", b'{"path": "quilt.toml"}', origin)[0] == 409
        time.sleep(0.5)
        assert build.compiles == 1  # where agents may write is no source of the paper's
        assert (q / "quilt.toml").read_text(encoding="utf-8").startswith("# shared with my coauthors\n")
    finally:
        server.shutdown()
        server.server_close()


def test_what_a_reference_prints_and_where_each_label_stands(tmp_path: Path) -> None:
    """A record's words read a label as a reference to it prints: a result's by its head, a section's or an equation's as its spot says; each label with its place, which Review shows over itself."""
    lemma = texreport.Result(1, 0, "lemma", "main.tex", 4, 6, "Lemma", "2", labels=["one"], start=texreport.Place(3, 72.0, 600.456))  # fmt: skip
    section = texreport.Spot("Section 1", "1", "", False, texreport.Place(1, 72.0, 700.0))
    report = texreport.Report([], [lemma], [], {}, spots={"intro": section, "loose": texreport.Spot("", "", "", False, None)})  # fmt: skip
    (tmp_path / "main.aux").write_text("\\newlabel{one}{{2}{3}}\n\\newlabel{intro}{{1}{1}}\n")
    got = printed(tmp_path / "main.loom", report)
    assert got["refs"] == {"one": "2", "intro": "1"} and got["heads"] == {"intro": "Section 1", "one": "Lemma 2"}
    assert got["at"] == {"intro": {"page": 1, "y": 700.0}, "one": {"page": 3, "y": 600.46}}


def test_the_macros_of_a_document_are_its_own_with_the_quilt_s(tmp_path: Path, started: Any) -> None:
    """`/api/macros?document=D` adds D's preamble and the files its compile read to the quilt's `.sty` macros, `/api/macros` alone gives those, and a document the quilt does not hold is refused."""
    session, build = started([GOOD])
    q = build.quilt
    (q / "macros.sty").write_text("\\newcommand{\\RR}{\\mathbb{R}}\n", encoding="utf-8")
    (q / "defs.tex").write_text("\\newcommand{\\Ext}[1][1]{\\mathrm{Ext}^{#1}}\n", encoding="utf-8")
    (q / "main.tex").write_text(
        "\\documentclass{article}\n\\input{defs}\n\\newcommand{\\potE}{\\check{E}}\n\\begin{document}\n",
        encoding="utf-8",
    )
    build.inputs = lambda: {"main.tex", "defs.tex"}  # type: ignore[method-assign]
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        own = {"RR": "\\mathbb{R}", "Ext": ["\\mathrm{Ext}^{#1}", 1, "1"], "potE": "\\check{E}"}
        assert json.loads(_get(port, "/api/macros?document=main.tex")[2]) == own
        assert json.loads(_get(port, "/api/macros")[2]) == {"RR": "\\mathbb{R}"}
        status, _, body = _get(port, "/api/macros?document=elsewhere.tex")
        assert status == 404 and json.loads(body)["error"] == "not-a-document"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "null",
        "http://desk.example",
        "https://*.example",
        "https://desk.example/path",
        "https://desk.example; script-src *",
        "https://user@desk.example",
        "http://localhost:70000",
        "https://desk.example\r\nBad: header",
    ],
)
def test_research_requires_one_exact_origin(tmp_path: Path, origin: str) -> None:
    result = CliRunner().invoke(main, ["serve", str(tmp_path), "--research-parent", origin])
    assert result.exit_code == 2 and "Invalid value" in result.output


def test_only_research_can_be_framed_and_only_the_viewer_posts(tmp_path: Path) -> None:
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text(
        """<html><head><meta http-equiv="content-security-policy" content="default-src 'none'"></head></html>"""
    )
    (tmp_path / "home.html").write_text("<h1>Home</h1>")
    parent, public = "https://desk.example", "https://loom.example:8443"
    host = "loom.example:8443"
    server = listen(Session(tmp_path), viewer, 0, research_parent=parent, public_origin=public)
    port = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def frame(path: str, name: str = host) -> tuple[int, str, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", path, headers={"Host": name, "Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-site"})
        res = conn.getresponse()
        out = res.status, res.getheader("Content-Security-Policy") or "", res.read()
        conn.close()
        return out

    try:
        status, policy, html = frame("/?research=1&document=main.tex")
        assert status == 200 and policy.endswith(f"frame-ancestors {parent}; frame-src 'none'")
        assert b'data-loom-parent="https://desk.example"' in html
        for path in (
            "/",
            "/?document=main.tex",
            "/index.html?research=1",
            "/api/state?research=1",
            "/?research=1&research=0",
        ):
            assert frame(path)[0] == 403
        assert frame("/?research=1", "other.example")[0] == 403
        assert "frame-ancestors 'none'" in _get(port, "/", host)[1]["Content-Security-Policy"]
        assert "widgets" not in json.loads(_get(port, "/api/state", host)[2])
        assert "widgets" in json.loads(_get(port, "/api/state")[2])
        assert b"home.html" not in _get(port, "/api/files", host)[2]
        assert b"home.html" in _get(port, "/api/files")[2]
        assert _get(port, "/api/widget?path=home.html")[0] == 200
        assert _get(port, "/api/widget?path=home.html", host)[0] == 404
        assert _post(port, "/api/tabs", b"{}", parent, host)[0] == 403
        assert _post(port, "/api/tabs", b"{}", public, host, "same-site")[0] == 403
        key = json.loads(_get(port, "/api/state", host)[2])["quilt"]
        saved = json.dumps({"quilt": key, "tabs": {"panes": []}}).encode()
        assert _post(port, "/api/tabs", saved, public, host)[0] == 204
        assert _post(port, "/api/tabs", b"{}", public)[0] == 403
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    ("public", "parent"),
    [("http://loom.example", None), ("https://desk.example:443", "https://desk.example")],
)
def test_a_proxy_requires_https_and_an_origin_of_its_own(tmp_path: Path, public: str, parent: str | None) -> None:
    with pytest.raises(ValueError):
        listen(Session(tmp_path), tmp_path, 0, public_origin=public, research_parent=parent)


def test_restart_runs_the_same_viewer_on_the_bound_port_with_the_same_quilt_and_origins(tmp_path: Path) -> None:
    import sys

    quilt = tmp_path / "my quilt"
    quilt.mkdir()
    (quilt / "quilt.toml").touch()
    (quilt / "loom.py").write_text("raise SystemExit('Do not run a file from the quilt')")
    viewer = tmp_path / "my viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text(
        """<html><head><meta http-equiv="content-security-policy" content="default-src 'none'"></head></html>"""
    )
    parent, public = "https://desk.example", "https://loom.example"
    args = [
        sys.executable,
        "-I",
        "-m",
        "loom",
        "serve",
        "--port",
        "0",
        "--viewer",
        str(viewer),
        "--research-parent",
        parent,
        "--public-origin",
        public,
    ]
    with subprocess.Popen(args, cwd=quilt, stderr=subprocess.PIPE, text=True) as child:
        try:
            assert child.stderr
            line = child.stderr.readline()
            assert "http://127.0.0.1:" in line, line
            origin = line.split()[2].rstrip("/")
            port = int(origin.rsplit(":", 1)[1])
            state = json.loads(_get(port, "/api/state")[2])
            assert state["restartable"]
            body = json.dumps({"run": state["run"]}).encode()
            assert _post(port, "/api/restart", body, parent)[0] == 403
            assert _post(port, "/api/restart", body, origin, site="cross-site")[0] == 403
            assert _post(port, "/api/restart", b'{"run":"old"}', origin)[0] == 409
            assert _post(port, "/api/restart", body[:-1] + b',"port":9999}', origin)[0] == 409
            assert _post(port, "/api/restart", body, origin)[0] == 202
            end = time.monotonic() + 12
            while time.monotonic() < end:
                assert child.poll() is None, child.stderr.read()
                time.sleep(0.1)
                try:
                    new = json.loads(_get(port, "/api/state", "loom.example")[2])
                except (OSError, http.client.HTTPException):
                    continue
                if new["run"] != state["run"]:
                    break
            else:
                pytest.fail("the new server did not answer")
            assert new["quilt"] == state["quilt"]
            assert b"data-loom-parent" not in _get(port, "/")[2]
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {"Host": "loom.example", "Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-site"}
            conn.request("GET", "/?research=1", headers=headers)
            assert b'data-loom-parent="https://desk.example"' in conn.getresponse().read()
            conn.close()
            assert _post(port, "/api/restart", body, origin)[0] == 409
            assert _post(port, "/api/tabs", b"{}", public, "loom.example")[0] == 409
        finally:
            child.terminate()
            child.wait(timeout=8)


def test_restart_waits_for_the_person_to_finish_saving(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saving, finish, restart = threading.Event(), threading.Event(), threading.Event()

    def hold(quilt: Path, tabs: Any) -> bool:
        saving.set()
        return finish.wait(10)

    monkeypatch.setattr("loom.serve.keep", hold)
    server = listen(Session(tmp_path), tmp_path, 0, restart=restart)
    port = server.server_port
    origin = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        state = json.loads(_get(port, "/api/state")[2])
        body = json.dumps({"quilt": state["quilt"], "tabs": {"panes": []}}).encode()
        writer = threading.Thread(target=_post, args=(port, "/api/tabs", body, origin))
        writer.start()
        assert saving.wait(5)
        assert _post(port, "/api/restart", json.dumps({"run": state["run"]}).encode(), origin)[0] == 409
        assert not restart.is_set()
    finally:
        finish.set()
        server.shutdown()
        server.server_close()
