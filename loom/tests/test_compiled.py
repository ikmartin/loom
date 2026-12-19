"""A command that needs a document's compile makes one, as the server does and never beside it: one compile of a document runs at a time across processes, whoever asked finds the other's, a process that died holds nothing, and a server that has the document open shows what a command compiled.

The lock and what stands as it was compiled are tested against a stand-in for latexmk that the test lets end; the commands against the real one.
"""

from __future__ import annotations

import contextlib
import http.client
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from conftest import drawn, needs_tex, serving
from loom import records, tex
from loom.cli import main
from loom.serve import Session
from loom.tex import Build, Outcome
from test_serve import _until, loom_file

PAPER = "\\documentclass{article}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n\\begin{lemma}\\label{one}\nEvery tree has a leaf.\n\\end{lemma}\n\\end{document}\n"
#: Writes a PDF and a report as latexmk and loom's hooks would, once the file `go` is there, and says when it begins; where the file `reads` names files, the PDF holds them and its record says it read them, as TeX's does. One never let go ends by itself after some `$STAND_IN_LOOKS` looks, or once the test's folder is gone, so that none outlives the tests by more than a minute.
LATEXMK = """#!/bin/sh
for a in "$@"; do case "$a" in -outdir=*) out="${a#-outdir=}";; -jobname=*) job="${a#-jobname=}";; esac; done
echo $$ > "$STAND_IN/pid"
echo began >> "$STAND_IN/log"
looks=0
while [ ! -e "$STAND_IN/go" ]; do
  looks=$((looks + 1))
  [ -d "$STAND_IN" ] && [ "$looks" -le "${STAND_IN_LOOKS:-1500}" ] || exit 1
  sleep 0.02
done
files="$job.tex"
[ ! -e "$STAND_IN/reads" ] || files=$(cat "$STAND_IN/reads")
grep -q broken $files && exit 1
{ echo %PDF; cat $files; } > "$out/$job.pdf"
cp "$STAND_IN/report" "$out/$job.loom"
[ ! -e "$STAND_IN/reads" ] || sed "s|^|INPUT $PWD/|" "$STAND_IN/reads" > "$out/$job.fls"
"""


class StandIn:
    """A quilt of PAPER whose latexmk is LATEXMK: `go` lets its compiles end, and `began` counts them."""

    def __init__(self, tmp: Path) -> None:
        self.at, self.quilt = tmp / "bin", tmp / "quilt"
        self.at.mkdir()
        self.quilt.mkdir()
        (self.at / "latexmk").write_text(LATEXMK)
        (self.at / "latexmk").chmod(0o755)
        (self.at / "report").write_text(loom_file(1))
        (self.quilt / "main.tex").write_text(PAPER)

    def go(self) -> None:
        (self.at / "go").touch()

    def hold(self) -> None:
        (self.at / "go").unlink()

    @property
    def began(self) -> int:
        return (self.at / "log").read_text().count("began") if (self.at / "log").is_file() else 0

    def build(self) -> Build:
        return Build(self.quilt, "main.tex", carry=records.carry(self.quilt, "main.tex"))


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[StandIn]:
    """Its compiles let go when the test ends, however it ends."""
    made = StandIn(tmp_path)
    monkeypatch.setenv("PATH", f"{made.at}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("STAND_IN", str(made.at))
    monkeypatch.setattr(tex.fence, "state", lambda: "absent")
    yield made
    made.go()


def until(test: Callable[[], object], seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end
        time.sleep(0.01)


class Asked(threading.Thread):
    """A compile asked for in a thread, with its outcome and whether it waited for another."""

    def __init__(self, build: Build, anew: bool = False) -> None:
        super().__init__(daemon=True)
        self.build, self.anew, self.waited, self.outcome = build, anew, False, Outcome(False, 0.0, "not ended")
        self.start()

    def run(self) -> None:
        self.outcome = self.build.compile(anew=self.anew, waits=lambda: setattr(self, "waited", True))


def test_a_compile_stands_until_a_file_it_read_or_tex_would_read_changes(stand_in: StandIn) -> None:
    stand_in.go()
    b, q = stand_in.build(), stand_in.quilt
    assert not b.current()
    assert b.compile().ok and b.current() and stand_in.build().current()
    (q / "notes.md").write_text("x")
    (q / "other.tex").write_text(PAPER)  # a document of its own
    assert b.current() and b.compile(anew=False) == Outcome(True, 0.0, by_another=True) and stand_in.began == 1
    (q / "own.sty").write_text("")
    assert not b.current() and b.compile(anew=False).new_pdf is False and b.current()
    (q / "main.tex").write_text(PAPER + "% broken\n")
    assert not b.current() and not b.compile(anew=False).ok and not b.current()
    (q / "main.tex").write_text(PAPER + "% mended\n")
    assert b.compile(anew=False).ok and b.current()
    (q / "quilt.toml").write_text('[tex]\nengine = "xelatex"\n')
    assert not b.current()


def test_two_compiles_asked_at_once_are_one_and_the_other_finds_it(stand_in: StandIn) -> None:
    first = Asked(stand_in.build())
    until(lambda: stand_in.began)
    second, server = Asked(stand_in.build()), Asked(stand_in.build(), anew=True)
    until(lambda: second.waited and server.waited)
    stand_in.go()
    for t in (first, second, server):
        t.join(20)
        assert t.outcome.ok
    assert not first.outcome.by_another and second.outcome.by_another and server.outcome.by_another
    assert stand_in.began == 1


def test_a_save_while_another_compiles_is_compiled_after_it(stand_in: StandIn) -> None:
    first = Asked(stand_in.build())
    until(lambda: stand_in.began)
    (stand_in.quilt / "main.tex").write_text(PAPER + "% saved since\n")
    second = Asked(stand_in.build())
    until(lambda: second.waited)
    stand_in.go()
    first.join(20)
    second.join(20)
    assert second.outcome.ok and not second.outcome.by_another and stand_in.began == 2
    assert b"saved since" in second.build.pdf.read_bytes() and second.build.current()


def test_a_wait_ends_when_it_is_stopped_or_has_lasted_too_long_and_says_so(stand_in: StandIn, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    first = Asked(stand_in.build())
    until(lambda: stand_in.began)
    second = Asked(stand_in.build())
    until(lambda: second.waited)
    second.build.stop()
    second.join(5)
    assert second.outcome.message == "the compile was stopped"
    monkeypatch.setattr(tex, "PATIENCE", 0.2)
    late = stand_in.build().compile()
    assert not late.ok and late.message.startswith("another loom has been compiling main.tex for 0.2 s")
    stand_in.go()
    first.join(20)
    assert first.outcome.ok and stand_in.began == 1


def test_a_process_that_died_compiling_holds_nothing(stand_in: StandIn) -> None:
    # a shell's background job ignores the interrupt, and its children would too
    code = "import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); from pathlib import Path; from loom import fence; from loom.tex import Build; fence.state = lambda: 'absent'; Build(Path(sys.argv[1]), 'main.tex').compile()"
    for how in (signal.SIGKILL, signal.SIGINT):
        began = stand_in.began
        died = subprocess.Popen([sys.executable, "-c", code, str(stand_in.quilt)], stderr=subprocess.DEVNULL)
        try:
            until(lambda began=began: stand_in.began > began)  # type: ignore[misc]
            died.send_signal(how)
            died.wait(20)
        finally:
            died.kill()
    stand_in.go()
    done = Asked(stand_in.build())
    done.join(20)
    assert done.outcome.ok and not done.waited


def running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGHUP], ids=["told to end", "its terminal closed"])
@pytest.mark.parametrize("command", ["comment", "serve"])
def test_a_loom_that_is_ended_stops_the_compile_it_runs(stand_in: StandIn, command: str, how: signal.Signals) -> None:
    """A command's and the server's, latexmk being in a session of its own, which no signal to loom reaches; under nohup, which ignores the terminal's closing, loom and its compile go on."""
    asked = {"comment": ["comment", "Lemma 1", "--says", "x", "--quilt"], "serve": ["serve", "--port", "0"]}[command]
    for disposition in ("SIG_DFL", "SIG_IGN") if how == signal.SIGHUP else ("SIG_DFL",):
        code = f"import signal, sys; signal.signal(signal.SIGHUP, signal.{disposition}); from loom import fence; from loom.cli import main; fence.state = lambda: 'absent'; main(sys.argv[1:])"
        began = stand_in.began
        loom = subprocess.Popen([sys.executable, "-c", code, *asked, str(stand_in.quilt)], stderr=subprocess.PIPE, text=True)  # fmt: skip
        try:
            if command == "serve":
                assert loom.stderr is not None
                line = next(x for x in loom.stderr if "http://127.0.0.1:" in x)
                port = int(line.split("http://127.0.0.1:")[1].split("/")[0])
                http.client.HTTPConnection("127.0.0.1", port).request("GET", "/api/state?viewer=v&open=main.tex&shown=main.tex&said=1", headers={"Sec-Fetch-Site": "same-origin"})  # fmt: skip
            until(lambda began=began: stand_in.began > began)  # type: ignore[misc]
            latexmk = int((stand_in.at / "pid").read_text())
            loom.send_signal(how)
            if disposition == "SIG_IGN":
                time.sleep(0.5)
                assert loom.poll() is None and running(latexmk)
                loom.send_signal(signal.SIGTERM)
            ended = signal.SIGTERM if disposition == "SIG_IGN" else how
            assert loom.wait(20) == (0 if command == "serve" else 128 + ended)
            until(lambda latexmk=latexmk: not running(latexmk), 5)  # type: ignore[misc]
        finally:
            loom.kill()
            loom.communicate()
    assert not (stand_in.quilt / records.COMMENTS).exists()


def test_a_stand_in_never_let_go_ends_by_itself(stand_in: StandIn, monkeypatch: pytest.MonkeyPatch) -> None:
    """After its looks, as where a test was killed; and once the test's folder is gone."""
    monkeypatch.setenv("STAND_IN_LOOKS", "3")
    assert not stand_in.build().compile().ok and stand_in.began == 1
    monkeypatch.delenv("STAND_IN_LOOKS")
    left = subprocess.Popen([stand_in.at / "latexmk", "main.tex"], stderr=subprocess.DEVNULL)
    until(lambda: stand_in.began == 2)
    stand_in.at.rename(stand_in.at.with_name("gone"))
    assert left.wait(5) == 1
    stand_in.at.with_name("gone").rename(stand_in.at)


@contextlib.contextmanager
def served(stand_in: StandIn) -> Iterator[Session]:
    session = serving(stand_in.build(), poll=0.02, look=0.05)
    session.start()
    try:
        yield session
    finally:
        session.stop()


def save(path: Path, text: str) -> None:
    """Save a file whole, as an editor does: one written in place is first empty, and a look may take that for a save of its own."""
    beside = path.parent.parent / f"{path.name}.saving"
    beside.write_text(text)
    beside.replace(path)


def looked(session: Session) -> None:
    """Wait until the server has looked at the folder as it stands."""
    doc = session.named("main.tex")
    until(lambda: doc.seen == doc.build.files())


def stopped(session: Session, stand_in: StandIn) -> int:
    """How many compiles have begun once no more begins, half a second long."""
    while True:
        _until(session, lambda s: not s["compiling"])
        began = stand_in.began
        time.sleep(0.5)
        if stand_in.began == began:
            return began


@pytest.mark.parametrize("name", ["figure.pdf", "refs.bib", "data.csv"])
def test_a_file_first_read_by_a_compile_and_saved_during_it_is_compiled_again(stand_in: StandIn, name: str) -> None:
    """The look that sees the save knows the file by no compile yet: the one under way is the first to read it. The save reaches the PDF, and the compiles stop, one to spare at most: a save between two looks may be staged by a compile and asked for again after."""
    q, reads = stand_in.quilt, stand_in.at / "reads"
    (q / name).write_text("the first save")
    reads.write_text("main.tex\n")
    stand_in.go()
    with served(stand_in) as session:
        pdf = session.named("main.tex").build.pdf
        until(pdf.is_file)
        began = stopped(session, stand_in)
        stand_in.hold()
        reads.write_text(f"main.tex\n{name}\n")
        save(q / "main.tex", PAPER + f"% now reads {name}\n")
        until(lambda: stand_in.began == began + 1)
        save(q / name, "the last save")
        looked(session)
        stand_in.go()
        until(lambda: pdf.is_file() and b"the last save" in pdf.read_bytes())
        assert stopped(session, stand_in) - began in (2, 3)
        assert b"the last save" in pdf.read_bytes() and stand_in.build().current()


def test_a_compile_that_failed_on_a_file_mended_during_it_is_made_again(stand_in: StandIn) -> None:
    """What a failed compile read is not known whole, so whatever was saved during it is tried."""
    q, reads = stand_in.quilt, stand_in.at / "reads"
    (q / "data.csv").write_text("broken")
    reads.write_text("main.tex\n")
    stand_in.go()
    with served(stand_in) as session:
        pdf = session.named("main.tex").build.pdf
        until(pdf.is_file)
        began = stopped(session, stand_in)
        stand_in.hold()
        reads.write_text("main.tex\ndata.csv\n")
        save(q / "main.tex", PAPER + "% now reads data.csv\n")
        until(lambda: stand_in.began == began + 1)
        save(q / "data.csv", "mended")
        looked(session)
        stand_in.go()
        until(lambda: pdf.is_file() and b"mended" in pdf.read_bytes())
        assert stopped(session, stand_in) - began in (2, 3)
        assert _until(session, lambda s: not s["compiling"])["last"]["ok"]


def test_a_file_no_compile_reads_saved_during_each_asks_for_none(stand_in: StandIn) -> None:
    """Three times over, so that a compile to spare is not taken for one the file asked for."""
    q = stand_in.quilt
    (stand_in.at / "reads").write_text("main.tex\n")
    (q / "unread.csv").write_text("0")
    stand_in.go()
    with served(stand_in) as session:
        until(session.named("main.tex").build.pdf.is_file)
        first = stopped(session, stand_in)
        for n in range(3):
            began = stopped(session, stand_in)
            stand_in.hold()
            save(q / "main.tex", PAPER + f"% save {n}\n")
            until(lambda began=began: stand_in.began > began)  # type: ignore[misc]
            save(q / "unread.csv", "x" * (n + 2))
            looked(session)
            stand_in.go()
        assert stopped(session, stand_in) - first < 6


@needs_tex
def test_a_document_that_writes_a_file_and_reads_it_back_is_compiled_once(tmp_path: Path) -> None:
    """TeX writes in loom's folders, never the document's, so what it writes is no save, though it differs each time."""
    q = tmp_path / "quilt"
    q.mkdir()
    (q / "main.tex").write_text(
        "\\documentclass{article}\n\\newwrite\\w\n\\begin{document}\n\\immediate\\openout\\w=own.tex\n"
        "\\immediate\\write\\w{\\pdfuniformdeviate1000000}\\immediate\\closeout\\w\n\\input{own}\n\\end{document}\n"
    )
    done: list[Outcome] = []
    session = Session(q, poll=0.02, look=0.05, told=lambda d, o: done.append(o))
    session.attend("viewer", ["main.tex"], ["main.tex"], 1)
    session.start()
    try:
        _until(session, lambda s: s.get("pdf") and not s["compiling"], 60)
        time.sleep(1)
        assert (
            len(done) == 1 and done[0].ok and sorted(p.name for p in q.iterdir() if p.name != ".loom") == ["main.tex"]
        )
    finally:
        session.stop()


def test_the_server_shows_a_compile_a_command_made_and_makes_none_of_its_own(stand_in: StandIn) -> None:
    """A viewer waiting on the state hears of the new PDF as it lands, not when its wait runs out."""
    stand_in.go()
    session = serving(stand_in.build(), poll=0.02, look=0.05)
    session.start()
    try:
        first = _until(session, lambda s: s.get("pdf") and not s["compiling"])
        time.sleep(0.5)  # what follows a compile is done, and nothing else raises the state's version
        began, quiet = stand_in.began, session.state()["version"]
        # made with no save for the server to see: the record of the last compile's files goes, and the next PDF differs
        (stand_in.at / "report").write_text(loom_file(7))
        stand_in.build().out.joinpath(tex.MADE).unlink()
        (stand_in.at / "latexmk").write_text(LATEXMK.replace("echo %PDF;", "echo %PDF again;"))
        assert stand_in.build().compile(anew=False).new_pdf
        asked = time.monotonic()
        session.state(quiet, 20)
        assert time.monotonic() - asked < 10
        _until(session, lambda s: s["pdf"] != first["pdf"] and not s["compiling"] and s["last"]["ok"])
        got = session.named("main.tex").pdf()
        assert got is not None and got[0].startswith(b"%PDF again")
        time.sleep(0.2)
        assert stand_in.began == began + 1
    finally:
        session.stop()


def test_a_command_s_compile_while_the_server_makes_one_waits_for_it(stand_in: StandIn) -> None:
    session = serving(stand_in.build(), poll=0.02, look=0.05)
    session.start()
    try:
        until(lambda: stand_in.began)
        asked = Asked(stand_in.build())
        until(lambda: asked.waited)
        stand_in.go()
        asked.join(20)
        _until(session, lambda s: s.get("pdf") and not s["compiling"])
        assert asked.outcome.by_another and stand_in.began == 1
    finally:
        session.stop()


# ---------------------------------------------------------------- the commands, with the real latexmk


def run(quilt: Path, *words: str) -> Result:
    return CliRunner().invoke(main, [*words, "--quilt", str(quilt)])


@pytest.fixture
def unserved(tmp_path: Path) -> Path:
    """A quilt of PAPER, never served nor compiled."""
    (tmp_path / "quilt").mkdir()
    (tmp_path / "quilt" / "main.tex").write_text(PAPER)
    return tmp_path / "quilt"


@needs_tex
def test_an_agent_s_comment_on_a_paper_never_served_lands_and_shows_when_the_person_opens_it(unserved: Path) -> None:
    """And a save no server saw is compiled by the next command, the comment carried with its words."""
    said = run(unserved, "comment", "Lemma 1", "--quote", "has a leaf", "--says", "Two, in fact.")
    assert said.exit_code == 0 and said.stdout == "Filed a comment on Lemma 1 (main.tex:4), on the words quoted.\n"
    assert said.stderr.startswith("loom: compiling main.tex, ") and "\nloom: compiled main.tex in " in said.stderr
    again = run(unserved, "suggest", "Lemma 1", "--old", "a leaf", "--new", "two leaves")
    assert again.exit_code == 0 and again.stderr == ""
    text = PAPER.replace("\\begin{lemma}", "\\begin{lemma}\nNew.\n\\end{lemma}\n\\begin{lemma}", 1)
    (unserved / "main.tex").write_text(text.replace("Every tree", "Each tree"))
    assert run(unserved, "resolve", "Lemma 2").stdout.startswith("Lemma 2, main.tex lines 7–9")
    session = Session(unserved)
    session.attend("viewer", ["main.tex"], ["main.tex"], 1)
    session.start()
    try:
        _until(session, lambda s: s.get("pdf") and not s["compiling"], 60)
        [comment] = drawn(session)["comments"]
        assert (comment["state"], comment["result"], comment["now"]) == ("placed", 2, "has a leaf"), comment
    finally:
        session.stop()


@needs_tex
def test_a_compile_that_fails_gives_tex_s_error_files_nothing_and_leaves_reading_to_the_last(unserved: Path) -> None:
    broken = PAPER.replace("Every tree", "\\nosuch tree")
    (unserved / "main.tex").write_text(broken)
    words = ["comment", "Lemma 1", "--says", "x"], ["suggest", "Lemma 1", "--old", "leaf", "--new", "root"]
    for asked in (*words, ["resolve", "Lemma 1"], ["blueprint"], ["library", "rests"]):
        got = run(unserved, *asked)
        assert got.exit_code == 1 and "main.tex did not compile (main.tex, line 5):\n  Undefined control sequence." in got.stderr, asked  # fmt: skip
    (unserved / "main.tex").write_text(PAPER)
    assert run(unserved, "library", "rests").stdout == "main.tex cites no work the library holds.\n"
    (unserved / "main.tex").write_text(broken)
    for asked in words:
        got = run(unserved, *asked)
        assert got.exit_code == 1 and "Nothing was filed" in got.stderr and got.stdout == ""
    got = run(unserved, "resolve", "Lemma 1")
    assert got.exit_code == 0 and got.stdout.startswith("Lemma 1, main.tex") and "Undefined control" in got.stderr
    assert "This answers from its last good compile." in got.stderr and not (unserved / records.COMMENTS).exists()


@needs_tex
def test_two_commands_at_once_make_one_compile_and_both_file(unserved: Path) -> None:
    asked = [sys.executable, "-m", "loom", "comment", "Lemma 1", "--quilt", str(unserved), "--says"]
    both = [subprocess.Popen([*asked, n], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for n in "ab"]
    said = [p.communicate(timeout=120) for p in both]
    assert [p.returncode for p in both] == [0, 0], said
    assert sum(" main.tex in " in err for _, err in said) == 1, said
    assert sorted(c.body for c in records.read(unserved).comments.values()) == ["a", "b"]


@needs_tex
def test_a_note_asked_for_and_where_the_person_reads_compile_nothing(unserved: Path) -> None:
    (unserved / "notes").mkdir()
    (unserved / "notes" / "todo.md").write_text("# Things to do\n")
    got = run(unserved, "resolve", "Things to do")
    assert got.exit_code == 0 and got.stderr == "" and not Build(unserved, "main.tex").out.exists()
    assert run(unserved, "here").exit_code == 1 and not Build(unserved, "main.tex").out.exists()


#: A folder's mode keeps no one out who runs as root, as the TeX Live container of CI does.
unwritable = pytest.mark.skipif(os.geteuid() == 0, reason="root writes a folder whatever its mode")


@unwritable
def test_builds_go_under_the_temporary_folder_where_loom_s_cache_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    locked, temporary = tmp_path / "locked", tmp_path / "tmp"
    locked.mkdir(mode=0o500)
    temporary.mkdir()
    monkeypatch.setenv("XDG_CACHE_HOME", str(locked))
    monkeypatch.setattr("tempfile.tempdir", str(temporary))
    (tmp_path / "q").mkdir()
    assert Build(tmp_path / "q", "main.tex").folder.is_relative_to(temporary / f"loom-{os.getuid()}")


@unwritable
def test_a_cache_that_cannot_be_written_is_said_so_and_never_that_the_document_did_not_compile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("locked", "tmp"):
        (tmp_path / name).mkdir(mode=0o500)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "locked"))
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path / "tmp"))
    (tmp_path / "q").mkdir()
    (tmp_path / "q" / "main.tex").write_text(PAPER)
    done = CliRunner().invoke(main, ["resolve", "--quilt", str(tmp_path / "q"), "one"])
    assert done.exit_code == 1 and "loom's cache cannot be written at" in done.stderr
    assert "did not compile" not in done.output
