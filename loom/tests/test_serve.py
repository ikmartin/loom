"""The server's compile cycle: a save compiles the document, a save during a compile compiles once more after it, a failed compile keeps the last good PDF, and the viewer hears of each change through `/api/state` and fetches the PDF from `/api/pdf`."""

from __future__ import annotations

import http.client
import json
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from conftest import needs_tex
from loom.cli import main
from loom.serve import Session, listen
from loom.tex import Build, Outcome


class FakeBuild:
    """A build whose folder and compiles the test sets: `saved` changes what `files` lists, and each compile takes the next outcome, writing a PDF for a good one, and waits on `gate` while it is cleared."""

    def __init__(self, tmp: Path, outcomes: list[Outcome]) -> None:
        self.document = "main.tex"
        self.pdf = tmp / "main.pdf"
        self.outcomes = outcomes
        self.gate = threading.Event()
        self.gate.set()
        self.running = threading.Event()
        self.compiles = 0
        self._files = {"main.tex": (0, 0)}

    def files(self) -> dict[str, tuple[int, int]]:
        return dict(self._files)

    def saved(self) -> None:
        self._files["main.tex"] = (time.monotonic_ns(), 1)

    def compile(self) -> Outcome:
        self.running.set()
        self.gate.wait(10)
        self.running.clear()
        self.compiles += 1
        outcome = self.outcomes.pop(0)
        if outcome.ok and outcome.new_pdf:
            self.pdf.write_bytes(f"%PDF {self.compiles}".encode())
        return outcome

    def stop(self) -> None:
        self.gate.set()


GOOD = Outcome(True, 0.1, new_pdf=True)
BROKEN = Outcome(False, 0.1, "Undefined control sequence.\nl.3 \\foo", "main.tex", 3)


def _until(session: Session, test: Callable[[dict[str, Any]], bool], timeout: float = 10.0) -> dict[str, Any]:
    """The first state of `session` that passes `test`, following it as the viewer does."""
    end = time.monotonic() + timeout
    state = session.state()
    while not test(state):
        left = end - time.monotonic()
        assert left > 0, state
        state = session.state(state["version"], wait=left)
    return state


@pytest.fixture
def started(tmp_path: Path) -> Iterator[Callable[[list[Outcome]], tuple[Session, FakeBuild]]]:
    sessions: list[Session] = []

    def start(outcomes: list[Outcome]) -> tuple[Session, FakeBuild]:
        build = FakeBuild(tmp_path, outcomes)
        session = Session(build, poll=0.02)  # type: ignore[arg-type]
        session.start()
        sessions.append(session)
        return session, build

    yield start
    for s in sessions:
        s.stop()


def test_a_save_compiles_and_a_failed_save_keeps_the_last_good_pdf(started: Any) -> None:
    session, build = started([GOOD, BROKEN, GOOD])
    first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    assert first["last"]["ok"] and first["document"] == "main.tex" and session.pdf() == (b"%PDF 1", 1)
    build.saved()
    failed = _until(session, lambda s: s["last"] is not None and not s["last"]["ok"])
    assert failed["pdf"] == 1 and session.pdf() == (b"%PDF 1", 1)
    assert failed["last"] == {"ok": False, "seconds": 0.1, "message": BROKEN.message, "file": "main.tex", "line": 3}
    build.saved()
    mended = _until(session, lambda s: s["pdf"] == 2 and not s["compiling"])
    assert mended["last"]["ok"] and session.pdf() == (b"%PDF 3", 2)


def test_saves_during_a_compile_compile_once_more_after_it(started: Any) -> None:
    session, build = started([GOOD, GOOD, GOOD])
    _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
    build.gate.clear()
    build.saved()
    assert build.running.wait(5)
    assert _until(session, lambda s: s["compiling"])["compiling"]
    for _ in range(3):
        build.saved()
        time.sleep(0.05)
    build.gate.set()
    _until(session, lambda s: s["pdf"] == 3 and not s["compiling"])
    time.sleep(0.2)
    assert build.compiles == 3


def test_a_compile_that_changes_nothing_keeps_the_pdf_s_version(started: Any) -> None:
    session, build = started([GOOD, Outcome(True, 0.1)])
    v = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])["version"]
    build.saved()
    again = _until(session, lambda s: s["version"] >= v + 2 and not s["compiling"])
    assert again["pdf"] == 1 and again["last"]["ok"]


def test_the_last_good_pdf_of_an_earlier_session_shows_at_once(tmp_path: Path, started: Any) -> None:
    (tmp_path / "main.pdf").write_bytes(b"%PDF earlier")
    session, build = started([BROKEN])
    assert session.pdf() == (b"%PDF earlier", 1)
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
    (viewer / "index.html").write_text("<main></main>", encoding="utf-8")
    (viewer / "assets/app.js").write_text("ok", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    session, build = started([GOOD])
    server = listen(session, viewer, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _until(session, lambda s: s["pdf"] == 1 and not s["compiling"])
        status, _, body = _get(port, "/api/state")
        assert status == 200 and json.loads(body)["pdf"] == 1
        status, headers, body = _get(port, "/api/pdf?v=1")
        assert (status, headers["Content-Type"], headers["X-Loom-Pdf"], body) == (
            200,
            "application/pdf",
            "1",
            b"%PDF 1",
        )
        assert _get(port, "/assets/app.js")[2] == b"ok"
        assert _get(port, "/somewhere/else")[2] == b"<main></main>"
        assert _get(port, "/../secret.txt")[2] == b"<main></main>"
        assert _get(port, "/%2e%2e/secret.txt")[2] == b"<main></main>"
        assert _get(port, "/api/nothing")[0] == 404
        assert _get(port, "/api/pdf", host="attacker.example:80")[0] == 403
        assert _get(port, "/api/state", host=f"localhost:{port}")[0] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_the_pdf_is_not_found_before_one_is_made(tmp_path: Path, started: Any) -> None:
    session, build = started([BROKEN])
    server = listen(session, tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert _get(server.server_address[1], "/api/pdf")[0] == 404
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
    session = Session(Build(q, "main.tex"), poll=0.05)
    session.start()
    try:
        first = _until(session, lambda s: s["pdf"] == 1 and not s["compiling"], 120)
        assert first["last"]["ok"]
        good = session.pdf()
        assert good is not None and good[0].startswith(b"%PDF")
        doc.write_text(
            "\\documentclass{article}\n\\begin{document}\n\\nosuchmacro\n\\end{document}\n", encoding="utf-8"
        )
        failed = _until(session, lambda s: s["last"] is not None and not s["last"]["ok"], 60)
        assert failed["last"]["message"].startswith("Undefined control sequence.") and failed["last"]["line"] == 3
        assert session.pdf() == good
        doc.write_text("\\documentclass{article}\n\\begin{document}\nTwo.\n\\end{document}\n", encoding="utf-8")
        mended = _until(session, lambda s: s["pdf"] == 2 and not s["compiling"], 60)
        assert mended["last"]["ok"] and session.pdf() != good
    finally:
        session.stop()


@pytest.mark.parametrize(
    ("files", "args", "said"),
    [
        ({}, [], "no .tex file in"),
        (
            {
                "a.tex": "\\documentclass{article}\\begin{document}\\end{document}",
                "b.tex": "\\documentclass{article}\\begin{document}\\end{document}",
            },
            [],
            "2 files begin a document: a.tex, b.tex; pass --main FILE",
        ),
        ({}, ["--main", "nothere.tex"], "nothere.tex is not a file in"),
    ],
    ids=["no document", "two documents", "no such file"],
)
def test_serve_refuses_what_names_no_one_document(
    tmp_path: Path, files: dict[str, str], args: list[str], said: str
) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    result = CliRunner().invoke(main, ["serve", str(tmp_path), *args])
    assert result.exit_code == 2 and said in result.output, result.output


def test_serve_refuses_without_a_built_viewer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}\\end{document}", encoding="utf-8")
    monkeypatch.setattr("loom.cli.shutil.which", lambda name: "/bin/latexmk")
    result = CliRunner().invoke(main, ["serve", str(tmp_path), "--viewer", str(tmp_path / "none")])
    assert result.exit_code == 1 and "the viewer is not built" in result.output and "npm run build" in result.output
