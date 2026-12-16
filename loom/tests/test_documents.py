"""A quilt of several documents (`loom.documents`), none of them the main one: which a file, a label or a command means; what each request names; which compile, and when; and that nothing filed on one of two drafts sharing every label lands on the other."""

from __future__ import annotations

import http.client
import json
import re
import shutil
import socket
import struct
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result

from conftest import needs_tex, stands
from loom import confirmations, documents, formal, here, notes, records, review, serve, texreport, texsource, waiting
from loom.cli import main
from loom.library import gather
from loom.serve import Session, listen
from loom.tex import Build, Outcome
from test_formal import PAPER, ran
from test_lean import _project
from test_org import needs_emacs
from test_records import SOURCE, Quilt
from test_serve import _get, _post, loom_file

#: The two drafts: the second has a lemma before the first's, so the label they share heads another number.
DRAFTS = ("draft1.tex", "draft2.tex")
SECOND = SOURCE.replace(
    "\\begin{document}\n", "\\begin{document}\n\\begin{lemma}\\label{new}\nA new first lemma.\n\\end{lemma}\n"
)
DOC = "\\documentclass{article}\n\\begin{document}\n%s\n\\end{document}\n"


@pytest.fixture
def drafts(tmp_path: Path) -> list[Quilt]:
    """Two drafts of one paper in one quilt, each compiled where `tex.Build` keeps it, with a note linking to their label."""
    made = []
    for name, text in zip(DRAFTS, (SOURCE, SECOND), strict=True):
        made.append(Quilt(tmp_path, text, out=Build(tmp_path / "quilt", name).out, document=name))
        made[-1].out.joinpath(name).with_suffix(".pdf").write_bytes(b"%PDF " + name.encode())
    (made[0].root / "notes").mkdir()
    (made[0].root / "notes/a.md").write_text("# A note\n\n<loom:cycle> and <loom:new>\n", encoding="utf-8")
    return made


class Viewer:
    """The quilt served, and a viewer of it that says what it has open."""

    def __init__(self, root: Path, **how: Any) -> None:
        self.root = root
        self.session = Session(root, poll=0.02, look=0.05, **how)
        self.session.start()
        self.server = listen(self.session, root, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.announced = here.announce(root, self.port)
        self.said = 0

    def open(self, *names: str, shown: str | None = None, window: str = "v", view: str = "docs") -> None:
        """Open `names` in tabs of a window, `shown` on screen, or last in Docs where another `view` is."""
        self.said += 1
        self.session.attend(window, names, [shown] if shown in names else [], self.said)
        self.session.tell(window, here.place({"view": view, "opened": shown}))

    def get(self, path: str) -> tuple[int, Any]:
        status, _, body = _get(self.port, path)
        return status, json.loads(body) if body[:1] in (b"{", b"[", b"n") and body != b"no PDF yet" else body

    def post(self, path: str, **body: Any) -> tuple[int, Any]:
        status, answer = _post(self.port, path, json.dumps(body).encode(), f"http://127.0.0.1:{self.port}")
        return status, json.loads(answer) if answer else None

    def until(self, test: Callable[[dict[str, Any]], bool], timeout: float = 10) -> dict[str, Any]:
        end, state = time.monotonic() + timeout, self.session.state()
        while not test(state["docs"]):
            assert time.monotonic() < end, state
            state = self.session.state(state["version"], wait=0.5)
        return state["docs"]  # type: ignore[no-any-return]

    def close(self) -> None:
        here.withdraw(self.announced)
        self.server.shutdown()
        self.server.server_close()
        self.session.stop()


@pytest.fixture
def viewing() -> Iterator[Callable[..., Viewer]]:
    made: list[Viewer] = []

    def start(root: Path, **how: Any) -> Viewer:
        made.append(Viewer(root, **how))
        return made[-1]

    yield start
    for v in made:
        v.close()


class Still(Build):
    """A build that compiles nothing: its last good compile stands."""

    def compile(self, **how: object) -> Outcome:
        return Outcome(True, 0.0)


def still(root: Path) -> Callable[[str], Build]:
    return lambda document: Still(root, document)


def run(root: Path, command: str, *args: str) -> Result:
    return CliRunner().invoke(main, [command, "--quilt", str(root), *args])


# ---------------------------------------------------------------- what is a document, and what it reads and holds


def test_a_document_is_listed_where_the_viewer_lists_it_and_named_only_by_its_own_path(tmp_path: Path) -> None:
    for rel in ("a.tex", "sub/b.tex", ".hidden/c.tex"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(DOC % "x", encoding="utf-8")
    (tmp_path / "part.tex").write_text("words", encoding="utf-8")
    (tmp_path / "note.md").write_text(DOC % "x", encoding="utf-8")
    outside = tmp_path.parent / f"{tmp_path.name}-outside.tex"
    outside.write_text(DOC % "x", encoding="utf-8")
    (tmp_path / "link.tex").symlink_to(outside)
    assert documents.listed(tmp_path) == ["a.tex", "sub/b.tex"]
    assert documents.holds(tmp_path, "a.tex") and documents.holds(tmp_path, "sub/b.tex")
    for no in ("part.tex", "note.md", "none.tex", ".hidden/c.tex", "link.tex", "sub/../a.tex", f"../{outside.name}", str(tmp_path / "a.tex"), ""):  # fmt: skip
        assert not documents.holds(tmp_path, no), no


def test_what_a_document_reads_and_the_labels_it_holds_are_known_before_it_compiles(tmp_path: Path) -> None:
    (tmp_path / "p/sec").mkdir(parents=True)
    (tmp_path / "p/a.tex").write_text(DOC % "\\input{sec/one} % \\input{sec/no}\n\\label{own}", encoding="utf-8")
    (tmp_path / "p/sec/one.tex").write_text("\\include{sec/two}\\label{one} % \\label{no}", encoding="utf-8")
    (tmp_path / "p/sec/two.tex").write_text("\\input sec/one.tex \\label{two}", encoding="utf-8")
    (tmp_path / "p/sec/no.tex").write_text("", encoding="utf-8")
    assert documents.reads(tmp_path, "p/a.tex") == {"p/a.tex", "p/sec/one.tex", "p/sec/two.tex"}
    assert documents.labels(tmp_path, "p/a.tex") == {"own": "", "one": "", "two": ""}


def test_the_document_on_screen_settles_which_is_meant_then_the_only_one_open_and_nothing_else() -> None:
    a, b, c = "a.tex", "b.tex", "c.tex"
    assert documents.settled([a], [], None) == a
    assert documents.settled([a, b], [a, b], b) == b
    assert documents.settled([a, b], [b, c], c) == b  # the one on screen is none of them
    assert documents.settled([a, b], [a, b], c) is None and documents.settled([a, b], [c], c) is None
    assert documents.settled([], [a], a) is None


def test_a_document_s_class_may_stand_in_a_file_it_reads_at_any_depth_and_a_save_of_any_of_them_tells(tmp_path: Path) -> None:  # fmt: skip
    body = "\\begin{document}\nx\n\\end{document}\n"
    (tmp_path / "p/set").mkdir(parents=True)
    (tmp_path / "p/a.tex").write_text("\\input{set/one}\n\\input{none}\n" + body, encoding="utf-8")
    (tmp_path / "p/set/one.tex").write_text("\\input a.tex \\include{set/two}\n", encoding="utf-8")  # a loop
    (tmp_path / "p/set/two.tex").write_text("% \\documentclass{article}\n", encoding="utf-8")
    (tmp_path / "p/b.tex").write_text("% \\input{set/three}\n" + body, encoding="utf-8")
    (tmp_path / "p/set/three.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    assert documents.listed(tmp_path) == [] and not documents.holds(tmp_path, "p/a.tex")
    (tmp_path / "p/set/two.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    assert documents.listed(tmp_path) == ["p/a.tex"] and documents.holds(tmp_path, "p/a.tex")
    (tmp_path / "p/set/one.tex").write_text("", encoding="utf-8")
    assert documents.listed(tmp_path) == []


@needs_tex
def test_a_paper_whose_class_stands_in_a_file_it_reads_compiles_has_a_review_copy_and_is_offered_lean(tmp_path: Path) -> None:  # fmt: skip
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    preamble, _, rest = (PAPER % "").partition("\\begin{document}")
    (quilt / "preamble.tex").write_text(preamble, encoding="utf-8")
    (quilt / "paper.tex").write_text("\\input{preamble}\n\\begin{document}" + rest, encoding="utf-8")
    assert documents.listed(quilt) == ["paper.tex"]
    build = Build(quilt, "paper.tex", carry=records.carry(quilt, "paper.tex"))
    assert build.compile().ok
    report = texreport.read(build.report)
    assert report.results and report.provided == ["lean", "uses"]  # the hooks were there before the class
    offer = formal.offer(quilt, "paper.tex", build.out)
    assert offer is not None and offer.old == "\\begin{document}"
    made = review.build(build)
    assert made.pdf is not None and [*made.red, *made.unmarked] == [offer.id] and not made.left
    records.keep(quilt, "paper.tex", build.out, offer.id, by="person")
    assert build.compile().ok and texreport.read(build.report).provided == []


# ---------------------------------------------------------------- the commands


def test_a_window_or_a_tab_the_person_closed_settles_nothing_and_is_not_said_to_be_read(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root, (one, two) = drafts[0].root, DRAFTS
    v = viewing(root, make=still(root))
    filed = ["cycle", "--quote", "an even cycle", "--says", "Why?"]

    def said() -> list[str]:
        return run(root, "here").output.splitlines()

    v.open(two, shown=two, window="w2")
    v.open(one, shown=one, window="w1")  # the window last used
    assert said()[0].startswith(f"The person is reading {one}") or f"has {one} open" in said()[0]
    assert v.post("/api/here", viewer="w1", gone=True)[0] == 204
    assert two in said()[0] and not any(one in x for x in said())
    assert run(root, "comment", *filed).exit_code == 0
    assert [r.document for r in records.read(root).comments.values()] == [two]

    v.said += 1
    v.session.attend("w2", [], [], v.said)  # its tab closed, before the window says where the person is now
    assert said() == ["The person is in loom's Docs view with no file open."]
    got = run(root, "comment", *filed)
    assert got.exit_code == 2 and "has none of them open" in got.stderr
    v.session.leave("w2")
    v.open(one, shown=one, window="w3")
    v.session._viewers["w3"] = replace(v.session._viewers["w3"], heard=time.monotonic() - serve.LAPSE)  # went silent
    assert "its page is not open" in run(root, "here").output
    assert run(root, "comment", *filed).exit_code == 2 and len(records.read(root).comments) == 1


def test_of_two_side_by_side_loom_here_says_the_one_last_used_and_the_other_settles_what_it_does_not(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root, (one, two) = drafts[0].root, DRAFTS
    v = viewing(root, make=still(root))
    filed = ["cycle", "--quote", "an even cycle", "--says"]

    def attend(said: int, on_screen: str) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", v.port, timeout=10)
        query = f"viewer=v&said={said}&open={one}&open={two}&{on_screen}"
        conn.request("GET", f"/api/state?{query}", headers={"Sec-Fetch-Site": "same-origin"})
        assert conn.getresponse().status == 200
        conn.close()

    v.session.tell("v", here.place({"view": "docs", "opened": "notes/a.md"}))
    attend(1, f"beside={two}")  # a note in use, a draft beside it
    assert run(root, "here").output.splitlines() == [
        "The person has notes/a.md open in loom's viewer.",
        f"On screen beside it: {two}.",
        f"Also open in a tab: {one}.",
    ]
    assert run(root, "comment", *filed, "One.").exit_code == 0
    attend(2, f"shown={one}&beside={two}")  # both drafts, the first in use
    assert one in run(root, "here").output.splitlines()[0]
    assert run(root, "comment", *filed, "Two.").exit_code == 0
    assert [r.document for r in records.read(root).comments.values()] == [two, one]
    attend(3, f"shown={one}&beside=figures/plot.pdf")
    assert run(root, "here").output.splitlines()[-2:] == [
        "On screen beside it: figures/plot.pdf.",
        f"Also open in a tab: {two}.",
    ]


def test_loom_here_names_the_document_last_on_screen_as_open_while_another_view_shows(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root = drafts[0].root
    viewing(root, make=still(root)).open(*DRAFTS, shown="draft1.tex", view="review")
    assert run(root, "here").output.splitlines() == [
        "The person is in loom's Review view, reading no document.",
        "Also open in tabs: draft1.tex, draft2.tex.",
    ]


def test_a_command_on_words_of_a_file_several_documents_read_names_the_document_it_took(tmp_path: Path) -> None:
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    (quilt / "cycles.tex").write_text("\\begin{lemma}\\label{cycle}\nEvery graph contains an even cycle.\n\\end{lemma}\n", encoding="utf-8")  # fmt: skip
    for name in DRAFTS:
        (quilt / name).write_text("\\input{cycles}\n" + DOC % "\\input{cycles}", encoding="utf-8")
        out = Build(quilt, name).out
        (out / ".sources").mkdir(parents=True)
        for f in (name, "cycles.tex"):
            shutil.copy(quilt / f, out / ".sources" / f)
        out.joinpath(name).with_suffix(".loom").write_text("loom|1\nenv|lemma\nbegin|1|0|./cycles.tex|1|lemma\nnumber|1|1\nname|1|Lemma\nhead|1|1|1\nlabel|1|./cycles.tex|1|cycle|1\nend|1|3\n")  # fmt: skip
        stands(quilt, name, out)
    to = ["--document", "draft2.tex", "cycle"]
    assert run(quilt, "resolve", *to).output.startswith("Lemma 1, cycles.tex lines 1–3, in draft2.tex\n")
    assert run(quilt, "comment", *to, "--says", "Why?").output.startswith("Filed a comment on Lemma 1 (cycles.tex:1) in draft2.tex, ")  # fmt: skip
    edit = ["--old", "an even cycle", "--new", "a cycle"]
    assert run(quilt, "suggest", *to, *edit).output.startswith("Filed a suggestion on Lemma 1 (cycles.tex:1) in draft2.tex; ")  # fmt: skip


def test_a_printed_number_asked_before_a_compile_is_refused_naming_what_has_not_compiled_and_what_to_do(
    drafts: list[Quilt],
) -> None:
    root = drafts[0].root
    shutil.rmtree(drafts[1].out)
    for asked in (["resolve", "Lemma 9"], ["comment", "Lemma 9", "--says", "Why?"]):
        got = run(root, *asked)
        assert got.exit_code == 2 and got.stderr.splitlines()[0].startswith("'Lemma 9' names no result or section of draft1.tex")  # fmt: skip
        assert got.stderr.splitlines()[1].startswith("draft2.tex has not compiled here")
    shutil.rmtree(drafts[0].out)
    for asked in (["resolve", "Lemma 1"], ["comment", "Lemma 1", "--says", "Why?"]):
        got = run(root, *asked)
        assert got.exit_code == 2 and "names no" not in got.stderr
        assert got.stderr.startswith("draft1.tex, draft2.tex have not compiled here") and "name one with --document, and loom compiles it" in got.stderr  # fmt: skip


def test_a_label_both_drafts_hold_is_refused_with_both_listed_where_neither_is_open_and_nothing_is_filed(
    drafts: list[Quilt],
) -> None:
    root = drafts[0].root
    for command, args in (
        ("resolve", ["cycle"]),
        ("comment", ["cycle", "--quote", "an even cycle", "--says", "Why?"]),
        ("suggest", ["cycle", "--old", "an even cycle", "--new", "a cycle"]),
    ):
        got = run(root, command, *args)
        assert got.exit_code == 2, got.output
        lines = got.stderr.splitlines()
        assert lines[0] == f"Refused: 'cycle' may be in any of 2 documents, and the person has none of them open in loom's viewer. Ask again with one named, as loom {command} --document draft1.tex:"  # fmt: skip
        assert [x.split() for x in lines[1:]] == [["draft1.tex", "Lemma", "1"], ["draft2.tex", "Lemma", "2"]]
    assert not records.read(root).comments and not records.read(root).suggestions
    assert run(root, "resolve", "new").output.startswith("Lemma 1, draft2.tex")  # one draft alone holds it
    named = run(root, "resolve", "--document", "draft2.tex", "cycle")
    assert named.exit_code == 0 and named.output.startswith("Lemma 2, draft2.tex")
    for bad in ("none.tex", "../draft1.tex"):
        got = run(root, "resolve", "--document", bad, "cycle")
        assert got.exit_code == 2 and "that begins a document" in got.stderr.replace("\n", " "), got.stderr


@pytest.mark.parametrize("onto", DRAFTS)
def test_what_an_agent_files_by_a_shared_label_lands_on_the_draft_the_person_has_open(
    drafts: list[Quilt], viewing: Callable[..., Viewer], onto: str
) -> None:
    root, other = drafts[0].root, next(d for d in DRAFTS if d != onto)
    v = viewing(root, make=still(root))
    filed = ["cycle", "--quote", "an even cycle", "--says", "Why?"], ["cycle", "--old", "an even", "--new", "an odd"]

    v.open(onto, shown="notes/a.md")  # open in a tab, a note on screen
    assert run(root, "comment", *filed[0]).exit_code == 0
    v.open(*DRAFTS, shown=onto)  # both open, one on screen
    assert run(root, "suggest", *filed[1]).exit_code == 0
    logs = records.read(root)
    assert [r.document for r in (*logs.comments.values(), *logs.suggestions.values())] == [onto, onto]
    v.open(*DRAFTS, shown="notes/a.md")  # both open and neither on screen settles nothing
    got = run(root, "comment", *filed[0])
    assert got.exit_code == 2 and "has more than one of them open" in got.stderr
    v.open(*DRAFTS, shown=onto)
    assert run(root, "comment", "--document", other, *filed[0]).exit_code == 0  # a document named wins
    assert [r.document for r in records.read(root).comments.values()] == [onto, other]


def test_a_printed_number_is_not_filed_on_one_draft_while_another_has_never_compiled(drafts: list[Quilt]) -> None:
    root = drafts[0].root
    shutil.rmtree(drafts[1].out)
    assert run(root, "resolve", "Lemma 1").output.startswith("Lemma 1, draft1.tex")  # reading harms nothing
    got = run(root, "comment", "Lemma 1", "--says", "Why?")
    assert got.exit_code == 2 and "draft2.tex  not compiled here yet" in got.stderr
    got = run(root, "comment", "cycle", "--says", "Why?")  # a label is read from the source of both
    assert got.exit_code == 2 and "draft2.tex  not compiled here yet" in got.stderr
    got = run(root, "resolve", "--document", "draft2.tex", "cycle")
    assert got.exit_code == (0 if shutil.which("latexmk") else 1) and "loom: compiling draft2.tex, " in got.stderr


def test_a_file_two_documents_read_is_refused_by_its_lines_and_one_that_one_reads_is_not(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root = drafts[0].root
    for q in drafts:
        q.edit("\\begin{document}\n", "\\begin{document}\n\\input{shared}\n")
    drafts[1].edit("\\input{shared}\n", "\\input{shared}\\input{alone}\n")
    (root / "shared.tex").write_text("Words both read.\n", encoding="utf-8")
    (root / "alone.tex").write_text("Words one reads.\n", encoding="utf-8")
    every = documents.listed(root)
    assert documents.fitting(root, every, "shared.tex:1") == list(DRAFTS)
    assert documents.fitting(root, every, "alone.tex:1") == ["draft2.tex"]
    assert documents.fitting(root, every, "draft1.tex:4") == ["draft1.tex"]
    assert documents.fitting(root, every, "notes/a.md:1") == []
    got = run(root, "comment", "shared.tex:1", "--says", "Why?")
    assert got.exit_code == 2 and "'shared.tex:1' may be in any of 2 documents" in got.stderr
    v = viewing(root, make=still(root))
    listed = {f["path"]: (f["opens"], f.get("read_by")) for f in v.get("/api/files")[1]["files"]}
    assert listed["shared.tex"] == ("part", list(DRAFTS)) and listed["alone.tex"] == ("part", ["draft2.tex"])
    assert listed["draft1.tex"] == ("document", None)
    assert _get(v.port, "/api/source?path=shared.tex")[2] == b"Words both read.\n"


def test_a_redone_suggestion_goes_to_its_record_s_own_draft_and_a_reply_needs_no_document(drafts: list[Quilt]) -> None:
    root, second = drafts[0].root, drafts[1]
    was = records.file_suggestion(root, "draft2.tex", second.now(), "1", "an even cycle", "a cycle", by="agent").id
    second.edit("contains an even cycle", "contains an even closed walk")
    second.compile()
    records.ask(root, "draft2.tex", second.out, was, by="person")
    assert run(root, "comment", "--reply", was, "--says", "I will.").exit_code == 0
    redo = ["--old", "an even closed walk", "--new", "a closed walk", "--redoes", was]
    got = run(root, "suggest", "--document", "draft1.tex", "cycle", "--old", "an even cycle", "--new", "x", "--redoes", was)  # fmt: skip
    assert got.exit_code == 2 and f"{was} is on draft2.tex, not draft1.tex" in got.stderr
    assert run(root, "suggest", "cycle", *redo).exit_code == 0
    assert {s.document for s in records.read(root).suggestions.values()} == {"draft2.tex"}


def test_resolve_lists_a_note_s_links_in_every_document_that_holds_them(drafts: list[Quilt]) -> None:
    said = run(drafts[0].root, "resolve", "notes/a.md").output.splitlines()
    assert said[1:3] == [
        "  links to cycle, a label of 2 documents: draft1.tex (Lemma 1), draft2.tex (Lemma 2)",
        "  links to Lemma 1 (new)",
    ]


def test_with_several_documents_what_names_nothing_is_refused_naming_them_and_with_none_says_so(
    drafts: list[Quilt], tmp_path: Path
) -> None:
    got = run(drafts[0].root, "resolve", "Lemma 99")
    assert got.exit_code == 2 and "names no result or section of draft1.tex, draft2.tex and none of" in got.stderr
    (tmp_path / "bare").mkdir()
    got = run(tmp_path / "bare", "comment", "Lemma 1", "--says", "Why?")
    assert got.exit_code == 2 and "no .tex file in" in got.stderr
    got = run(drafts[0].root, "blueprint")
    assert got.exit_code == 2 and "Refused: the quilt has 2 documents, and the person has none of them open" in got.stderr  # fmt: skip


# ---------------------------------------------------------------- the server's requests


ASKING = [
    ("GET", "/api/pdf", {}),
    ("GET", "/api/report", {}),
    ("GET", "/api/records", {}),
    ("GET", "/api/place", {"page": "1", "y": "10"}),
    ("GET", "/api/label", {"v": "1", "result": "1"}),
    ("POST", "/api/label", {"v": 1, "result": 1, "label": "x"}),
    ("POST", "/api/note", {"v": 1, "result": 1}),
    ("POST", "/api/selection", {"v": 1, "page": 1, "x": 1, "y": 1, "text": "x"}),
    ("POST", "/api/comments", {"v": 1, "result": 1, "body": "x"}),
    ("POST", "/api/suggestions", {"v": 1, "result": 1, "old": "x", "new": "y"}),
    ("POST", "/api/confirm", {"v": 1, "result": 1}),
    ("POST", "/api/keep", {"id": "s-aaaaaaaa"}),
    ("POST", "/api/redo", {"id": "s-aaaaaaaa"}),
    ("POST", "/api/review", {}),
]

#: Those that take a Markdown or Org file too (`test_blocks_served.py`).
ON_NOTES = {
    "/api/records",
    "/api/note",
    "/api/selection",
    "/api/comments",
    "/api/suggestions",
    "/api/keep",
    "/api/redo",
}


def test_every_route_about_a_document_refuses_a_request_naming_none_or_what_is_no_document_of_the_quilt(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root = drafts[0].root
    (root / "part.tex").write_text("words", encoding="utf-8")
    (root.parent / "outside.tex").write_text(DOC % "x", encoding="utf-8")
    v = viewing(root, make=still(root))
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def ask(method: str, path: str, said: dict[str, Any]) -> tuple[int, Any]:
        if method == "POST":
            return v.post(path, **said)
        return v.get(f"{path}?" + "&".join(f"{k}={x}" for k, x in said.items()))

    for method, path, said in ASKING:
        status, answer = ask(method, path, said)
        assert (status, answer["error"]) == (400, "no-document"), path
        # a Markdown or Org file takes records, and is asked about as one; nothing else of a document's
        notes = () if path in ON_NOTES else ("notes/a.md",)
        for no in (*notes, "part.tex", "gone.tex", "../outside.tex", "../quilt/draft1.tex", str(root / "draft1.tex")):  # fmt: skip
            status, answer = ask(method, path, {**said, "document": no})
            assert (status, answer["error"]) == (404, "not-a-document"), (path, no)
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_what_the_person_files_keeps_and_confirms_lands_on_the_draft_the_request_names(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    """Both drafts hold the same lemma under the same label, and the second request is the first with the other document named."""
    root = drafts[0].root
    for q in drafts:
        q.edit("\\end{lemma}\n\\begin{lemma}\nEvery planar", "\\lean{G.x}\n\\end{lemma}\n\\begin{lemma}\nEvery planar")
        q.compile()
        q.out.joinpath(q.document).with_suffix(".pdf").write_bytes(b"%PDF")
    v = viewing(root, make=still(root))
    ids: dict[str, str] = {}
    for q, lemma in zip(drafts, (1, 2), strict=True):
        version = int(_get(v.port, f"/api/pdf?document={q.document}")[1]["X-Loom-Pdf"])
        on = {"document": q.document, "v": version, "result": lemma}
        assert v.post("/api/comments", **on, body=q.document, quote="an even cycle")[0] == 201
        status, made = v.post("/api/suggestions", **on, old="an even cycle", new=f"a cycle of {q.document}")
        assert status == 201
        ids[q.document] = made["id"]
    first, second = DRAFTS
    assert v.post("/api/keep", document=first, id=ids[second])[0] == 404  # not the draft it stands on
    assert v.post("/api/keep", document=second, id=ids[second])[0] == 200
    assert "a cycle of draft2.tex" in drafts[1].main.read_text() and "a cycle of" not in drafts[0].main.read_text()
    for name in DRAFTS:
        drawn = v.get(f"/api/records?document={name}")[1]
        assert [c["body"] for c in drawn["comments"]] == [name] and [s["id"] for s in drawn["suggestions"]] == [ids[name]]  # fmt: skip
    assert v.post("/api/undo", id=ids[second])[0] == 200 and "an even cycle" in drafts[1].main.read_text()

    # a confirmation, and the Lean it reads, of one draft's lemma says nothing of the other's
    def standing(q: Quilt) -> str:
        now = q.now()
        results = texsource.read(q.main, now.report, q.out / ".sources")
        ((_, status),) = confirmations.statuses(root, q.document, results, now.report).items()
        return status.state

    now = drafts[1].now()
    _project(root / "lean", "g", "G", "theorem G.x : True := trivial\n")
    ran(root, [{"name": "G.x", "module": "G", "statement": "h", "own": "h", "means": {}, "verdict": "accepted"}])
    results = texsource.read(drafts[1].main, now.report, drafts[1].out / ".sources")
    confirmations.confirm(root, second, now, results, 1, by="person")
    assert [standing(q) for q in drafts] == ["unconfirmed", "formalized"]


def test_review_lists_every_document_s_items_and_compiles_nothing(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root = drafts[0].root
    for q, lemma in zip(drafts, ("0", "1"), strict=True):
        records.file_comment(root, q.document, q.now(), lemma, "Why?", quote="an even cycle", by="agent")
    (root / "draft3.tex").write_text(SOURCE, encoding="utf-8")

    def refuse(document: str) -> Build:
        build = Build(root, document)
        build.compile = lambda: pytest.fail("Review compiled a document")  # type: ignore[method-assign]
        return build

    v = viewing(root, make=refuse)
    said = v.get("/api/waiting")[1]
    assert [(i["document"], i["head"], i["kind"]) for i in said["items"]] == [("draft1.tex", "Lemma 1", "comment"), ("draft2.tex", "Lemma 2", "comment")]  # fmt: skip
    assert set(said["pdfs"]) == set(DRAFTS) and said["unplaced"] == {}
    assert len({p["v"] for p in said["pdfs"].values()}) == 2  # no two PDFs share a version
    assert v.session.state()["docs"] == {}
    shutil.rmtree(drafts[1].out)  # as on a machine that never compiled it
    said = v.get("/api/waiting")[1]
    assert [i["document"] for i in said["items"]] == ["draft1.tex"] and said["unplaced"] == {"draft2.tex": 1}
    assert waiting.unplaced(root, {"draft1.tex": drafts[0].out}) == ({}, {"draft2.tex": 1}, {})


def test_review_counts_what_stands_on_a_document_renamed_or_deleted_and_names_it(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root = drafts[0].root
    for q, lemma in zip(drafts, ("0", "1"), strict=True):
        records.file_comment(root, q.document, q.now(), lemma, "Why?", quote="an even cycle", by="agent")
    (root / "draft2.tex").rename(root / "final.tex")
    said = viewing(root, make=still(root)).get("/api/waiting")[1]
    assert [i["document"] for i in said["items"]] == ["draft1.tex"]
    assert said["unplaced"] == {} and said["gone"] == {"draft2.tex": 1}


def test_an_edit_is_said_to_be_made_where_the_source_as_it_stands_holds_it_and_not_where_only_the_last_compile_did(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root, q = drafts[0].root, drafts[0]
    was = records.file_suggestion(root, q.document, q.now(), "0", "an even cycle", "an odd cycle", by="agent").id
    v = viewing(root, make=still(root))

    def made() -> tuple[bool, bool]:
        item = next(i for i in v.get("/api/waiting")[1]["items"] if i["id"] == was)
        assert item["state"] == "stale"
        shown = next(s for s in serve.shown(v.session, v.session.named(q.document))["suggestions"] if s["id"] == was)
        return item["made"], shown["made"]

    q.edit("an even cycle", "an odd cycle")
    q.compile()
    q.out.joinpath("draft1.pdf").write_bytes(b"%PDF")
    assert made() == (True, True)
    q.edit("an odd cycle", "a long cycle")  # saved since, its document closed and so not compiled
    assert made() == (False, False)
    assert records.ask(root, q.document, q.out, was, by="person")


def renumbered(q: Quilt, old: str = "\\begin{document}\n", new: str = "\\begin{document}\n\\begin{lemma}\nOne more.\n\\end{lemma}\n") -> None:  # fmt: skip
    """A save that changes `old` to `new`, by default putting a lemma before the rest, and its compile's PDF."""
    q.edit(old, new)
    q.compile()
    q.out.joinpath(q.document).with_suffix(".pdf").write_bytes(b"%PDF " + new.encode())


def test_what_is_filed_on_words_of_a_pdf_replaced_since_lands_on_those_words_or_is_refused_with_why(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    root, q = drafts[0].root, drafts[0]
    v = viewing(root, make=still(root))
    doc = v.session.named("draft1.tex")
    words = q.now().unit("1").text.index("at most five")  # type: ignore[union-attr]

    def chose(unit: str, span: tuple[int, int] | None) -> dict[str, Any]:
        at = q.now()
        r = at.unit(unit).result  # type: ignore[union-attr]
        return {"document": "draft1.tex", "v": doc.version(), "result": r.report.id, "span": span, "chosen": records.chosen(at, unit, span)}  # type: ignore[union-attr]  # fmt: skip

    was = chose("1", (words, words + 12))
    whole = chose("2", None)
    renumbered(q)  # each lemma one further on
    assert doc.version() != was["v"]
    bare = {k: x for k, x in was.items() if k != "chosen"}
    assert v.post("/api/comments", **bare, quote="at most five", body="Why?")[1]["error"] == "stale-pdf"
    assert v.post("/api/comments", **was, quote="at most five", body="Why?")[0] == 201
    assert v.post("/api/comments", **whole, quote="", body="Which tree?")[0] == 201
    assert v.post("/api/suggestions", **was, old="at most five", new="at most 5")[0] == 201
    assert v.post("/api/note", **whole, quote="", title="On trees")[0] == 200
    assert v.post("/api/label", **whole, label="lem:tree")[0] == 201
    logs = records.read(root)
    at, spots = records.place(root, "draft1.tex", q.out)
    assert at is not None
    heads = [at.unit(spots[k].statement).text for k in (*logs.comments, *logs.suggestions)]  # type: ignore[union-attr]
    assert ["planar" in t for t in heads] == [True, False, True, False, False]
    assert all("A tree" in heads[k] for k in (1, 3, 4))

    renumbered(q, "at most five", "at most six")
    renumbered(q, "n minus one", "n - 1")
    filed = len(records.read(root).comments)
    for asked, quote in ((was, "at most five"), (whole, "")):
        status, no = v.post("/api/comments", **asked, quote=quote, body="Why?")
        assert (status, no["error"]) == (409, "moved") and "since you chose these words" in no["message"]
    renumbered(q, "Every planar graph has a vertex of degree at most six, by counting edges.\n", "Gone.\n")
    assert v.post("/api/suggestions", **was, old="at most five", new="x")[1]["error"] == "moved"
    assert len(records.read(root).comments) == filed


def test_a_note_s_link_shows_the_open_draft_s_head_and_carries_every_document_that_holds_its_label(
    drafts: list[Quilt], viewing: Callable[..., Viewer]
) -> None:
    v = viewing(drafts[0].root, make=still(drafts[0].root))

    def shown(query: str) -> Any:
        return v.get(f"/api/page?path=notes/a.md{query}")[1]

    page = shown("")
    assert page["labels"] == {"cycle": [["draft1.tex", "Lemma 1"], ["draft2.tex", "Lemma 2"]], "new": [["draft2.tex", "Lemma 1"]]}  # fmt: skip
    assert ">cycle</a>" in page["html"] and ">Lemma 1</a>" in page["html"]  # unsettled, a link is its label
    assert ">Lemma 2</a>" in shown("&open=draft2.tex")["html"]
    assert ">cycle</a>" in shown("&open=draft1.tex&open=draft2.tex")["html"]
    assert notes.links("<p></p>", {}) == "<p></p>"


#: What the hooks write of a section, an unnumbered heading, a step and an equation; `%s` is the draft's section number.
MARKS = """section|1|./d.tex|9|section
secnum|1|%s
title|1|Walks in $\\Gamma $
mark|0|section|sec:walks|||%s
at|sec:walks|2|4736286|39465123
mark|0|section|id-7|||%s
at|id-7|2|4736286|39465123
mark|0|section|below|||%s
at|below|2|4736286|30000000
section|2|./d.tex|12|section
title|2|Notation
mark|2|section|sec:star|||%s
at|sec:star|2|4736286|9000000
mark|0|enumi|step||Step \\arabic *.|{4}
at|step|3|4736286|9000000
mark|0|equation|eq:a|||2.3
at|eq:a|3|4736286|39465123
mark|0|table|tab|||2
"""


@pytest.mark.parametrize("suffix", [".md", pytest.param(".org", marks=needs_emacs)])
def test_a_bare_link_to_any_label_shows_what_a_reference_prints_and_a_result_s_is_as_it_was(
    drafts: list[Quilt], viewing: Callable[..., Viewer], suffix: str
) -> None:
    root = drafts[0].root
    for q, n in zip(drafts, "35", strict=True):
        with Build(root, q.document).report.open("a") as report:
            report.write(MARKS % ((n,) * 5))
    drafts[0].edit("\\end{document}", "\\section{New}\\label{sec:new}\\label{step}\n\\end{document}")
    asked = ["sec:walks", "sec:star", "step", "eq:a", "tab", "sec:new", "new", "gone"]
    bare = "[[loom:%s]]" if suffix == ".org" else "<loom:%s>"
    (root / f"notes/b{suffix}").write_text("\n\n".join(bare % x for x in asked) + "\n", encoding="utf-8")
    v = viewing(root, make=still(root))
    page = v.get(f"/api/page?path=notes/b{suffix}&open=draft1.tex")[1]
    shown = re.findall(r'<a href="loom:[^"]*" data-label="([^"]*)"(?: title="([^"]*)")?[^>]*>(.*?)</a>', page["html"])
    assert shown == [
        ("sec:walks", "Section 3", "Section 3"),
        ("sec:star", "Notation", "Notation"),
        ("step", "Step 4", "Step 4"),
        ("eq:a", "(2.3)", "(2.3)"),
        ("tab", "Table 2", "Table 2"),
        ("sec:new", "", "sec:new"),  # only the source has it
        ("new", "Lemma 1", "Lemma 1"),  # a result, of the other draft
    ]
    assert 'data-why="no-label"' in page["html"] and "gone" not in page["labels"]
    assert page["labels"]["sec:walks"] == [["draft1.tex", "Section 3"], ["draft2.tex", "Section 5"]]
    assert page["labels"]["sec:new"] == [["draft1.tex", ""]]
    unsettled = v.get(f"/api/page?path=notes/b{suffix}")[1]["html"]
    assert ">sec:walks</a>" in unsettled and ">(2.3)</a>" in unsettled  # two that print one thing show it


def test_the_report_gives_each_placed_label_that_names_no_result_with_what_it_prints_and_where(drafts: list[Quilt]) -> None:  # fmt: skip
    report = Build(drafts[0].root, "draft1.tex").report
    with report.open("a") as out:
        out.write("page|52223713|4736286|30000000|4736286|42000000\n" + MARKS % ((3,) * 5))
    placed = serve.outlines(report)["labels"]
    # two labels of one heading are one place, the next one under it another; no table, which TeX placed on no page
    assert [x["labels"] for x in placed] == [["sec:walks", "id-7"], ["below"], ["sec:star"], ["step"], ["eq:a"]]
    found = {x["labels"][0]: x for x in placed if x["labels"] != ["below"]}
    assert [(x["printed"], x["number"], x["note"]) for x in found.values()] == [
        ("Section 3", "3", "Walks in \\(\\Gamma\\)"),
        ("Notation", "", ""),
        ("Step 4", "4", ""),
        ("(2.3)", "2.3", ""),
    ]
    assert found["sec:walks"]["start"] == pytest.approx({"page": 2, "x": 72, "y": 640}, abs=0.1)


def test_tabs_are_kept_for_the_quilt_and_a_page_another_quilt_s_server_left_open_writes_none(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a, b = viewing(tmp_path / "a"), viewing(tmp_path / "b")
    assert a.get("/api/tabs") == (200, None)
    mine = a.session.state()["quilt"]
    assert a.post("/api/tabs", quilt=mine, tabs={"docs": ["x.md"]})[0] == 204
    assert b.post("/api/tabs", quilt=mine, tabs={"docs": ["x.md"]}) == (409, {"error": "another-quilt"})
    assert b.get("/api/tabs") == (200, None)
    assert a.post("/api/tabs", quilt=mine, tabs="x" * serve.TABS_SIZE)[0] == 413
    again = viewing(tmp_path / "a")  # served again, on another port
    assert again.get("/api/tabs") == (200, {"docs": ["x.md"]})
    (tmp_path / "a/quilt.toml").write_text('[viewer]\nopen_on = "x.md"\n', encoding="utf-8")
    assert again.get("/api/tabs") == (200, {"docs": ["x.md"], "lands": True})


# ---------------------------------------------------------------- the queue


class Queue:
    """Builds of documents in one folder whose compiles the test lets end, in the order they began."""

    def __init__(self, root: Path, *names: str) -> None:
        self.root, self.out = root, root.parent / "outs"
        root.mkdir()
        for n in names:
            (root / n).write_text(DOC % n, encoding="utf-8")
        self.began: list[str] = []
        self.ended: list[str] = []
        self.running = 0
        self.gate = threading.Event()

    def make(self, document: str) -> Build:
        build, stop = Build(self.root, document, folder=self.out / document), threading.Event()

        def compile() -> Outcome:
            stop.clear()
            self.running += 1
            assert self.running == 1, "two compiles at once"
            self.began.append(document)
            while not self.gate.is_set() and not stop.is_set():
                time.sleep(0.002)
            self.running -= 1
            if stop.is_set():
                return Outcome(False, 0.0, "the compile was stopped")
            build.out.mkdir(parents=True, exist_ok=True)
            build.pdf.write_bytes(f"%PDF {document} {len(self.began)}".encode())
            build.report.write_text(loom_file(1).replace("main.tex", document), encoding="utf-8")
            self.ended.append(document)
            return Outcome(True, 0.0, new_pdf=True)

        build.compile, build.stop = compile, stop.set  # type: ignore[method-assign]
        return build

    def save(self, name: str) -> None:
        """Save a file once, as an editor does, so that no look finds it half written."""
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "saved").write_text(DOC % f"{name} {time.monotonic_ns()}", encoding="utf-8")
        (self.out / "saved").replace(self.root / name)

    def until(self, test: Callable[[], bool]) -> None:
        end = time.monotonic() + 10
        while not test():
            assert time.monotonic() < end, (self.began, self.ended)
            time.sleep(0.005)


def test_one_document_compiles_at_a_time_that_on_screen_first_and_each_keeps_its_own_pdf(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    q = Queue(tmp_path / "q", "a.tex", "b.tex", "c.tex", "closed.tex")
    v = viewing(q.root, make=q.make)
    time.sleep(0.1)
    assert q.began == []  # nobody has a document open
    v.open("a.tex", "b.tex", "c.tex", shown="c.tex")
    q.until(lambda: q.began[-1:] == ["c.tex"])  # a was stopped for it, if it had begun
    assert "b.tex" not in q.began
    q.gate.set()
    docs = v.until(lambda d: all(x["pdf"] and not x["compiling"] for x in d.values()) and len(d) == 3)
    assert q.ended[0] == "c.tex" and sorted(q.ended) == ["a.tex", "b.tex", "c.tex"]
    assert all(x["last"]["ok"] for x in docs.values())  # one stopped is no failure of its own
    q.began.clear()
    q.save("b.tex")
    q.save("closed.tex")
    q.until(lambda: "b.tex" in q.ended[3:])
    time.sleep(0.15)
    assert q.began == ["b.tex"]
    assert _get(v.port, "/api/pdf?document=a.tex")[2].startswith(b"%PDF a.tex")
    assert _get(v.port, "/api/pdf?document=b.tex")[2].startswith(b"%PDF b.tex")


def test_a_save_of_the_document_on_screen_stops_another_s_compile_which_runs_again_after_it(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    q = Queue(tmp_path / "q", "a.tex", "b.tex")
    v = viewing(q.root, make=q.make)
    q.gate.set()
    v.open("a.tex", "b.tex", shown="a.tex")
    v.until(lambda d: all(x["pdf"] and not x["compiling"] for x in d.values()) and len(d) == 2)
    q.gate.clear()
    q.began.clear()
    q.save("b.tex")
    q.until(lambda: q.began == ["b.tex"])
    q.save("a.tex")
    q.until(lambda: q.began == ["b.tex", "a.tex"])
    q.gate.set()
    q.until(lambda: q.began == ["b.tex", "a.tex", "b.tex"])
    assert q.ended[-2:] == ["a.tex", "b.tex"] or q.ended[-1:] == ["a.tex"]


def test_closing_a_tab_stops_its_compile_and_its_saves_compile_nothing_until_it_opens_again(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    q = Queue(tmp_path / "q", "a.tex")
    v = viewing(q.root, make=q.make)
    v.open("a.tex", shown="a.tex")
    q.until(lambda: q.began == ["a.tex"])
    v.open()
    q.until(lambda: q.running == 0)
    q.gate.set()
    q.save("a.tex")
    time.sleep(0.15)
    assert q.began == ["a.tex"] and q.ended == [] and v.session.state()["docs"] == {}
    v.open("a.tex", shown="a.tex")
    v.until(lambda d: not d["a.tex"]["compiling"] and bool((d["a.tex"]["last"] or {}).get("ok")))
    assert v.get("/api/pdf?document=a.tex")[0] == 200 and v.session.named("a.tex")._pdf is not None
    v.open()
    assert v.session.named("a.tex")._pdf is None and v.session.named("a.tex")._read is None  # nothing held once closed


def test_a_new_pdf_is_the_viewer_s_before_the_library_s_work_and_no_report_is_answered_against_another_s(
    drafts: list[Quilt], viewing: Callable[..., Viewer], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, q, began, go = drafts[0].root, drafts[0], threading.Event(), threading.Event()

    def heads(v: int) -> tuple[int, Any]:
        status, got = viewer.get(f"/api/report?document=draft1.tex&v={v}")
        return status, got["printed"]["heads"] if status == 200 else None

    def paged() -> None:
        report = q.out / "draft1.loom"
        report.write_text(report.read_text() + "page|1|1|1|1|1|1|1|1\n")

    def slow(*_: Any) -> list[str]:
        began.set()
        assert go.wait(10)
        return []

    monkeypatch.setattr(gather, "gather", slow)
    paged()
    viewer = viewing(root, make=still(root))
    viewer.open("draft1.tex", shown="draft1.tex")
    assert began.wait(5)
    try:
        state = viewer.session.state()["docs"]["draft1.tex"]  # the library's work not done
        assert state["compiling"] is False and state["last"]["ok"] and state["pdf"]
        assert heads(state["pdf"]) == (200, {"cycle": "Lemma 1"})
        renumbered(q)  # a PDF in the last one's place, before anything says so
        paged()
        assert heads(state["pdf"])[0] == 409
        now = viewer.session.named("draft1.tex").version()
        assert now is not None and now != state["pdf"] and heads(now) == (200, {"cycle": "Lemma 2"})
        assert viewer.get(f"/api/pdf?document=draft1.tex&v={now}")[1] == (q.out / "draft1.pdf").read_bytes()
    finally:
        go.set()


def test_a_document_opened_while_the_server_looks_for_saves_compiles_once(tmp_path: Path, viewing: Callable[..., Viewer]) -> None:  # fmt: skip
    q = Queue(tmp_path / "q", "a.tex")
    q.gate.set()

    def make(document: str) -> Build:
        build = q.make(document)
        files = build.files
        build.files = lambda: (time.sleep(0.1), files())[1]  # type: ignore[method-assign, func-returns-value]
        return build

    v = viewing(q.root, make=make)  # which looks every 20 ms
    v.open("a.tex", shown="a.tex")
    v.until(lambda d: bool(d["a.tex"]["pdf"]))
    time.sleep(0.4)
    assert q.began == ["a.tex"]


def test_a_file_two_documents_read_compiles_both_and_a_note_beside_them_neither(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    q = Queue(tmp_path / "q", "a.tex", "b.tex", "c.tex")
    for name in ("a.tex", "b.tex"):
        (q.root / name).write_text(DOC % "\\input{shared}", encoding="utf-8")
    (q.root / "shared.tex").write_text("x", encoding="utf-8")
    v = viewing(q.root, make=q.make)
    q.gate.set()
    v.open("a.tex", "b.tex", "c.tex", shown="c.tex")
    v.until(lambda d: len(d) == 3 and all(x["pdf"] and not x["compiling"] for x in d.values()))
    for name in ("a.tex", "b.tex", "c.tex"):  # what TeX would record of each
        (q.out / name / "out" / name).with_suffix(".fls").write_text(f"INPUT {q.out}/{name}/stage/{name}\n")
    q.began.clear()
    (q.out / "saved.tex").write_text("more words", encoding="utf-8")
    (q.out / "saved.tex").replace(q.root / "shared.tex")  # one save, as an editor's, never seen half written
    q.until(lambda: sorted(q.began) == ["a.tex", "b.tex"])
    (q.root / "note.md").write_text("a note", encoding="utf-8")
    time.sleep(0.15)
    assert sorted(q.began) == ["a.tex", "b.tex"]


def test_a_document_deleted_renamed_or_begun_no_longer_says_so_and_the_others_go_on(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    q = Queue(tmp_path / "q", "a.tex", "b.tex")
    v = viewing(q.root, make=q.make)
    q.gate.set()
    v.open("a.tex", "b.tex", "never.tex", shown="a.tex")
    docs = v.until(lambda d: len(d) == 3 and all(x["pdf"] and not x["compiling"] for n, x in d.items() if n != "never.tex"))  # fmt: skip
    assert docs["never.tex"]["gone"] == "missing" and docs["a.tex"]["gone"] is None
    (q.root / "a.tex").rename(q.root / "renamed.tex")
    docs = v.until(lambda d: d["a.tex"]["gone"] == "missing")
    assert docs["b.tex"]["gone"] is None and _get(v.port, "/api/pdf?document=a.tex")[0] == 404
    (q.root / "a.tex").write_text("no document now", encoding="utf-8")
    v.until(lambda d: d["a.tex"]["gone"] == "not-document")
    q.began.clear()
    q.save("b.tex")
    q.until(lambda: q.began == ["b.tex"])
    q.save("a.tex")  # and one that comes back compiles
    v.until(lambda d: d["a.tex"]["gone"] is None and not d["a.tex"]["compiling"])
    assert "a.tex" in q.began


def test_only_a_page_of_the_viewer_s_own_opens_documents_through_the_state(
    tmp_path: Path, viewing: Callable[..., Viewer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A state asked for by another site's page is refused, and one asked for by a command compiles nothing; a viewer not heard from for `LAPSE` has nothing open."""
    q = Queue(tmp_path / "q", "a.tex")
    q.gate.set()
    v = viewing(q.root, make=q.make)

    def ask(site: str | None) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", v.port, timeout=10)
        headers = {"Host": f"127.0.0.1:{v.port}"} | ({"Sec-Fetch-Site": site} if site else {})
        conn.request("GET", "/api/state?viewer=x&said=1&open=a.tex&shown=a.tex", headers=headers)
        got = conn.getresponse()
        said = got.status, got.read()
        conn.close()
        return said

    assert json.loads(ask(None)[1])["docs"] == {} and ask("cross-site") == (403, b"") and q.began == []
    assert list(json.loads(ask("same-origin")[1])["docs"]) == ["a.tex"]
    q.until(lambda: q.ended == ["a.tex"])
    monkeypatch.setattr(serve, "LAPSE", 0.1)
    v.until(lambda d: d == {})


@needs_tex
def test_two_papers_compile_each_on_its_own_save_with_its_own_message(
    tmp_path: Path, viewing: Callable[..., Viewer]
) -> None:
    root = tmp_path / "q"
    (root / "two").mkdir(parents=True)
    one, two = root / "one.tex", root / "two/two.tex"
    one.write_text(DOC % "One.", encoding="utf-8")
    two.write_text(DOC % "Two \\cite{k}.\\bibliographystyle{plain}\\bibliography{refs}", encoding="utf-8")
    (root / "two/refs.bib").write_text("@book{k, title={T}, author={A}, publisher={P}, year=1}", encoding="utf-8")
    v = viewing(root)
    v.open("one.tex", "two/two.tex", shown="two/two.tex")
    docs = v.until(lambda d: len(d) == 2 and all(x["pdf"] and not x["compiling"] for x in d.values()), 120)
    before = {k: d["pdf"] for k, d in docs.items()}
    assert "two/refs.bib" in v.session.named("two/two.tex").build.inputs()
    two.write_text(DOC % "\\nosuchmacro", encoding="utf-8")
    docs = v.until(lambda d: not d["two/two.tex"]["last"]["ok"], 60)
    assert docs["one.tex"]["last"]["ok"] and docs["two/two.tex"]["last"]["file"] == "two/two.tex"
    assert {k: d["pdf"] for k, d in docs.items()} == before
    one.write_text(DOC % "One, again.", encoding="utf-8")
    docs = v.until(lambda d: d["one.tex"]["pdf"] != before["one.tex"], 60)
    assert docs["two/two.tex"]["pdf"] == before["two/two.tex"] and not docs["two/two.tex"]["last"]["ok"]


def test_a_request_the_page_lets_go_is_dropped_without_a_word(
    tmp_path: Path, viewing: Callable[..., Any], capfd: pytest.CaptureFixture[str]
) -> None:
    v = viewing(tmp_path)
    since = v.session.state()["version"]
    for _ in range(3):  # as it does each time a tab opens or closes
        with socket.create_connection(("127.0.0.1", v.port)) as conn:
            conn.sendall(f"GET /api/state?since={since} HTTP/1.1\r\nHost: 127.0.0.1:{v.port}\r\n\r\n".encode())
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    time.sleep(0.1)
    (tmp_path / "a.md").write_text("a note", encoding="utf-8")  # answers them all
    v.session.state(since, 10)
    time.sleep(0.2)
    assert "Traceback" not in capfd.readouterr().err
