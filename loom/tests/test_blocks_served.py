"""Comments and suggestions on Markdown and Org files through loom's server and its commands: words of a page taken to their source or refused with why, the person's acts as the viewer sends them, Review's list, a note made from words, and an agent's `comment`, `suggest` and `resolve`."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from course import LESSON, NOTE, course
from loom import blocks, door, fence, org, records
from loom.cli import main
from loom.serve import Session, listen
from test_serve import _get, _post

MD, ORG = "course/01-walks.md", "stopping.org"


class Page:
    """The viewer of a course, over HTTP."""

    def __init__(self, quilt: Path, port: int) -> None:
        self.quilt, self.port = quilt, port

    def get(self, path: str) -> Any:
        status, _, body = _get(self.port, path)
        assert status == 200, body
        return json.loads(body)

    def post(self, path: str, **asked: Any) -> tuple[int, Any]:
        status, body = _post(self.port, path, json.dumps(asked).encode(), f"http://127.0.0.1:{self.port}")
        return status, json.loads(body)

    def select(self, rel: str, words: str, text: str) -> tuple[int, Any]:
        """`words` selected on the page of `rel` drawn from `text`."""
        a = text.index(words)
        digest = door.digest(text.encode())
        return self.post("/api/selection", document=rel, digest=digest, at=[a, a + len(words)])

    def file(self, path: str, rel: str, words: str, **more: Any) -> str:
        status, got = self.select(rel, words, (self.quilt / rel).read_text(encoding="utf-8"))
        assert status == 200, got
        old = {"old": got["quote"]} if "new" in more else {"quote": got["quote"]}
        said = {k: got[k] for k in ("v", "paragraph", "span", "chosen")}
        status, filed = self.post(path, document=rel, **said, **old, **more)
        assert status == 201, filed
        return str(filed["id"])

    def records(self, rel: str) -> Any:
        return self.get(f"/api/records?document={rel}")


@pytest.fixture
def page(tmp_path: Path) -> Iterator[Page]:
    quilt = course(tmp_path / "quilt")
    httpd = listen(Session(quilt), tmp_path, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield Page(quilt, httpd.server_port)
    httpd.shutdown()
    httpd.server_close()


def test_words_are_filed_on_their_source_and_stand_there_after_the_lesson_is_edited_above_and_around(
    page: Page,
) -> None:
    note = page.file("/api/comments", MD, "one step at a time", body="Which way?")
    edit = page.file("/api/suggestions", MD, "its first visit", new="the first time", body="")
    after = LESSON.replace("# Lesson 1", "Before all.\n\n# Lesson 1").replace("moves one", "then moves one")
    after = after.replace("This holds because", "It holds since")
    (page.quilt / MD).write_text(after, encoding="utf-8")
    got = page.records(MD)
    assert got["digest"] == door.digest(after.encode()) and got["confirmations"] == []
    [m], [s] = got["comments"], got["suggestions"]
    assert (m["id"], m["state"], after[slice(*m["place"])]) == (note, "placed", "one step at a time")
    assert (s["id"], s["state"], after[slice(*s["place"])]) == (edit, "placed", "its first visit")
    assert after[slice(*m["block"])].startswith("A walk starts") and after[slice(*m["block"])].endswith("chance.")
    assert page.post("/api/keep", document=MD, id=edit)[0] == 200
    assert (page.quilt / MD).read_text(encoding="utf-8") == after.replace("its first visit", "the first time")
    assert page.post("/api/undo", id=edit)[0] == 200
    assert (page.quilt / MD).read_text(encoding="utf-8") == after


def test_a_selection_takes_a_formula_whole_and_is_refused_where_its_place_is_not_one(page: Page) -> None:
    status, got = page.select(MD, "a$ and end", LESSON)
    assert (status, got["quote"], got["display"]) == (200, "$a$ and end", False)
    assert got["head"] == 'a paragraph under "The reflection principle"'
    assert page.select(MD, "mathbb{E}", LESSON)[1]["quote"] == "$$\n\\mathbb{E}[S_T] = 0\n$$"
    assert page.select(MD, "`n` steps", LESSON)[1]["quote"] == "`n` steps"
    assert page.select(ORG, "T$ is", NOTE)[1]["quote"] == "$T$ is"
    for words, why in {
        "equal chance.\n\n## The": "across",
        "\n\n": "no-place",
    }.items():
        status, got = page.select(MD, words, LESSON)
        assert (status, got["error"]) == (409, why)
    chosen = page.select(MD, "equal chance", LESSON)[1]["chosen"]
    (page.quilt / MD).write_text(LESSON + "\nMore.\n", encoding="utf-8")
    assert page.select(MD, "equal chance", LESSON)[1]["error"] == "changed"
    assert page.post("/api/selection", document="course/none.md", digest="", at=[0, 1])[0] == 404
    assert page.post("/api/selection", document=MD, digest=door.digest((LESSON + "\nMore.\n").encode()))[0] == 400
    for after, where in (
        (LESSON.replace("# Lesson 1", "New.\n\n# Lesson 1"), 200),
        (LESSON.replace("equal", "even"), 409),
    ):
        (page.quilt / MD).write_text(after, encoding="utf-8")
        status, got = page.post("/api/selection", document=MD, digest=door.digest(after.encode()), chosen=chosen)
        assert status == where and (status == 409 or after[slice(*got["at"])] == "equal chance")


def test_words_chosen_before_a_save_are_found_in_it_or_the_filing_is_refused(page: Page) -> None:
    _, got = page.select(MD, "equal chance", LESSON)
    said = {k: got[k] for k in ("v", "paragraph", "span", "chosen")} | {"document": MD, "quote": got["quote"]}
    (page.quilt / MD).write_text(changed := "New.\n\n" + LESSON, encoding="utf-8")
    assert page.post("/api/comments", **said, body="Fair?")[0] == 201
    [m] = page.records(MD)["comments"]
    assert changed[slice(*m["place"])] == "equal chance"
    (page.quilt / MD).write_text(LESSON.replace("equal chance", "even odds"), encoding="utf-8")
    status, no = page.post("/api/comments", **said, body="Again?")
    assert (status, no["error"]) == (409, "moved")


def test_review_lists_a_notes_records_with_its_file_and_says_of_one_deleted_that_it_is_gone(page: Page) -> None:
    page.file("/api/suggestions", ORG, "with certainty", new="almost surely", body="")
    page.file("/api/comments", MD, "equal chance", body="Mine alone, so it waits for nobody")
    got = page.get("/api/waiting")
    [item] = got["items"]
    assert (item["document"], item["file"], item["at"]) == (ORG, ORG, None)
    assert item["head"] == 'a paragraph under "Failure"' and got["pdfs"] == {} and got["gone"] == {}
    assert NOTE.splitlines()[item["lines"][0] - 1].startswith("The doubling")
    (page.quilt / ORG).unlink()
    assert page.get("/api/waiting")["gone"] == {ORG: 1}


def test_a_log_naming_a_file_outside_the_quilt_shows_none_of_it(page: Page, tmp_path: Path) -> None:
    (tmp_path / "secret.md").write_text("Secret words.\n", encoding="utf-8")
    page.file("/api/suggestions", MD, "equal chance", new="chance one half", body="")
    log = page.quilt / records.SUGGESTIONS
    log.write_text(log.read_text(encoding="utf-8").replace(MD, "../secret.md"), encoding="utf-8")
    got = page.get("/api/waiting")
    assert got["items"] == [] and got["gone"] == {"../secret.md": 1}
    assert _get(page.port, "/api/records?document=../secret.md")[0] == 404


def test_a_note_made_from_words_links_back_to_their_file(page: Page) -> None:
    _, got = page.select(MD, "equal chance", LESSON)
    said = {k: got[k] for k in ("v", "paragraph", "span", "chosen", "quote")}
    status, made = page.post("/api/note", document=MD, **said)
    assert status == 200 and made["link"] == "file:../course/01-walks.md"
    text = (page.quilt / made["path"]).read_text(encoding="utf-8")
    assert "> equal chance" in text and "[01-walks.md](../course/01-walks.md)" in text
    html = page.get(f"/api/page?path={made['path']}")["html"]
    assert 'data-path="course/01-walks.md"' in html


def run(quilt: Path, *words: str) -> tuple[int, str]:
    done = CliRunner().invoke(main, [words[0], "--quilt", str(quilt), *words[1:]])
    return done.exit_code, done.stdout + done.stderr


def test_an_agent_files_on_a_note_by_a_heading_an_id_a_line_or_the_words_alone(tmp_path: Path) -> None:
    q = course(tmp_path / "quilt")
    line = next(n for n, x in enumerate(LESSON.splitlines(), start=1) if x.startswith("This holds"))
    md, org = ("--document", MD), ("--document", ORG)
    for words, said in {
        ("comment", "Stopping times", *md, "--quote", "known when it comes", "--says", "By whom?"): "on the words quoted",
        ("comment", *md, "--quote", "equal chance", "--says", "Fair?"): "01-walks.md:3), on the words quoted",
        ("comment", f"{MD}:{line}", "--says", "Why a bijection?"): "on the whole paragraph",
        ("suggest", "0C9F-BB", *org, "--old", "is bounded then", "--new", "is bounded, then"): '"Statement"',
        ("suggest", *md, "--old", "its first visit", "--new", "the first time"): '"The reflection principle"',
    }.items():  # fmt: skip
        code, out = run(q, *words)
        assert code == 0 and said in out, out
    filed = records.read(q)
    assert {r.by for r in (*filed.comments.values(), *filed.suggestions.values())} == {"agent"}
    assert (q / MD).read_text(encoding="utf-8") == LESSON
    for words, said in {
        ("comment", *md, "--quote", "the", "--says", "x"): "stand",
        ("comment", *md, "--quote", "not in it", "--says", "x"): "no paragraph of course/01-walks.md holds those words",
        ("comment", *md, "--says", "x"): "Missing argument",
        ("suggest", "--old", "a", "--new", "b"): "Missing argument",
        ("comment", "No such heading", *md, "--quote", "walk", "--says", "x"): "names nothing in",
        ("comment", "Stopping times", *md, "--says", "x"): "quotes its words",
        ("comment", "--document", "course/none.md", "--quote", "x", "--says", "x"): "no file of",
        ("comment", "--document", "../away.md", "--quote", "x", "--says", "x"): "no file of",
        ("comment", *md, "--says", "y"): f"or --quote, words that stand once in {MD}",
        ("comment", MD, "--quote", "equal chance", "--says", "x"): f"Ask with --document {MD}, and leave WHAT out",
        ("suggest", MD, "--old", "equal chance", "--new", "x"): f"Ask with --document {MD}, and leave WHAT out",
        ("comment", "The reflection principle", "--quote", "x", "--says", "x"): f"Ask again with --document {MD}",
        ("suggest", "Statement", "--old", "x", "--new", "y"): f"Ask again with --document {ORG}",
        ("suggest", *md, "--old", "", "--new", "x"): "Give --old the words to replace",
        ("suggest", *md, "--old", "equal chance", "--new", "equal chance"): "Give --old the words to replace",
        ("comment", "--document", "plain.txt", "--quote", "x", "--says", "x"): "no .tex, Markdown or Org file",
        ("suggest", "--document", "plain.txt", "--old", "x", "--new", "y"): "no .tex, Markdown or Org file",
    }.items():
        code, out = run(q, *words)
        assert code == 2 and said in out, out


def test_an_agent_files_on_a_note_the_person_says_agents_may_not_write(tmp_path: Path) -> None:
    """`[agents] deny` governs who writes the file: a suggestion waits for the person's Keep, so it is filed as on a paper's."""
    q = course(tmp_path / "quilt")
    (q / "quilt.toml").write_text('[agents]\ndeny = ["course/"]\n', encoding="utf-8")
    assert run(q, "suggest", "--document", MD, "--old", "equal chance", "--new", "chance one half")[0] == 0


def test_resolve_finds_a_heading_a_paragraph_and_words_of_a_note(tmp_path: Path) -> None:
    q = course(tmp_path / "quilt")
    code, out = run(q, "resolve", "--document", ORG, "0c9f-bb")
    assert code == 0 and 'the heading "Statement", stopping.org line 8' in out and "label 0c9f-bb" in out
    code, out = run(q, "resolve", "--document", MD, "its", "first", "visit")
    assert code == 0 and "This holds because" in out and 'A paragraph under "The reflection principle"' in out
    code, out = run(q, "resolve", f"{MD}:3")
    assert code == 0 and "A walk starts" in out
    assert run(q, "resolve", "--document", MD, "nowhere at all")[0] == 2


def test_a_formula_is_taken_whole_wherever_the_words_cut_it_and_code_is_not_one() -> None:
    def taken(text: str, words: str, rel: str = "a.md") -> str:
        a = text.index(words)
        x, y = blocks.whole(text, rel, a, a + len(words))
        return text[x:y]

    assert taken("so \\(a+b\\) is", "b\\) is") == "\\(a+b\\) is"
    assert taken("so `$a$` and $b$", "a") == "a"
    assert taken("costs $5 and $6 more", "5 and") == "5 and"
    assert taken("=$a$= and $b c$", "c", "n.org") == "$b c$" and taken("=$a$= and $b$", "a", "n.org") == "a"
    assert taken("```\n$a+b$\n```", "a+") == "a+"
    assert taken("\\begin{align*}\na\n\\end{align*}", "a\n") == "\\begin{align*}\na\n\\end{align*}"


def test_an_org_note_emacs_cannot_export_says_why_and_takes_comments_on_its_source(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no Emacs, or one that fails, the page is none and says why; the source is served, and words of it are filed on."""
    monkeypatch.setattr(org, "emacs", lambda: None)
    got = page.get(f"/api/page?path={ORG}")
    assert (got["html"], got["why"], got["labels"]) == (None, "no-emacs", {})
    broken = page.quilt.parent / "emacs"
    broken.write_text("#!/bin/sh\necho 'Symbol’s value as variable is void: x' >&2\nexit 1\n", encoding="utf-8")
    broken.chmod(0o755)
    monkeypatch.setattr(org, "emacs", lambda: str(broken))
    monkeypatch.setattr(fence, "emacs", lambda argv, **_: argv)
    got = page.get(f"/api/page?path={ORG}")
    assert (got["html"], got["why"], got["message"]) == (None, "failed", "Symbol’s value as variable is void: x")
    assert _get(page.port, f"/api/source?path={ORG}")[2] == (page.quilt / ORG).read_bytes()
    made = page.file("/api/comments", ORG, "finitely many steps", body="How many?")
    assert [r["id"] for r in page.records(ORG)["comments"]] == [made]
