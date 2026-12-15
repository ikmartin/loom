"""The person's notes (`loom.notes`): what they link to, read from the quilt alone; New note, the person's command run with no shell and set only through loom's dialog, or a note written in the folder; a label suggested for a result a note cannot link to; and agents finding a note through `loom resolve`."""

from __future__ import annotations

import json
import shlex
import sys
import threading
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import serving, unplaced
from loom import allow, markup, notes, org, person, quiltfile, records
from loom.cli import main
from loom.notes import Refused
from loom.serve import listen
from loom.tex import Build
from test_records import Quilt, Served
from test_serve import _get, _post

#: A stand-in for the person's editor: it records the arguments it was given, the request file's contents where its first argument names one, and writes a note where its second names a folder.
STAND_IN = """
import json, sys
from pathlib import Path
args = sys.argv[1:]
out = {"argv": args}
if args and args[0].endswith(".json"):
    out["request"] = json.loads(Path(args[0]).read_text(encoding="utf-8"))
Path(sys.argv[0]).with_name("ran.json").write_text(json.dumps(out), encoding="utf-8")
"""
#: Words a shell, or an editor evaluating them, would act on.
HOSTILE = 'it\'s "x" $(touch pwned) `touch pwned2`; touch pwned3 ") (shell-command "touch pwned4") ("'


def stand_in(tmp_path: Path) -> tuple[str, Path]:
    script = tmp_path / "editor" / "new_note.py"
    script.parent.mkdir()
    script.write_text(STAND_IN, encoding="utf-8")
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}", script.with_name("ran.json")


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The person chooses Set in loom's dialog each time it is raised; what it was raised with. No real dialog opens."""
    raised: list[str] = []
    monkeypatch.setattr(notes, "confirm", lambda command: raised.append(command) is None)
    return raised


def test_each_placeholder_is_replaced_inside_its_own_argument() -> None:
    req = notes.Request(link="loom:lem:a", quote=HOSTILE, title="Lemma 2", dir="/q/notes", quilt="/q")
    argv = notes.argv_for(
        "ed --link={link} '{quote}' -e '(f \"{request}\")' {title} {dir} {quilt} {other}", req, "/r.json"
    )
    assert argv == ["ed", "--link=loom:lem:a", HOSTILE, "-e", '(f "/r.json")', "Lemma 2", "/q/notes", "/q", "{other}"]
    for bad, why in (
        ("emacsclient -e '(unclosed", "cannot be split"),
        ("ed\nrm -rf x", "one line"),
        ("ed\x7f", "one line"),
    ):
        with pytest.raises(Refused, match=why):
            notes.check_command(bad)


def test_a_command_is_set_only_once_the_person_chooses_set_and_never_through_the_settings_a_page_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page, or an agent forging its request, can raise the dialog but never answer it: Cancel keeps nothing, and the settings the page writes refuse the command outright."""
    answer = {"set": False}
    raised: list[str] = []
    monkeypatch.setattr(notes, "confirm", lambda command: raised.append(command) is None and answer["set"])
    with pytest.raises(Refused, match="choose Set") as got:
        notes.set_command("sh -c 'touch pwned'")
    assert got.value.code == "not-confirmed" and notes.command() == "" and not person.path().exists()
    with pytest.raises(person.Refused, match="Set in the dialog"):
        person.save({"notes": {"command": "sh -c 'touch pwned'"}})
    answer["set"] = True
    notes.set_command("ed {link}")
    notes.set_command("ed {link}")  # unchanged: asked once
    assert notes.command() == "ed {link}" and raised == ["sh -c 'touch pwned'", "ed {link}"]
    assert "[notes]\ncommand = " in person.path().read_text(encoding="utf-8")
    notes.set_command("")
    assert notes.command() == "" and len(raised) == 2
    monkeypatch.setattr(notes.shutil, "which", lambda name: None)
    monkeypatch.setattr(notes, "confirm", notes.ask_in_dialog)
    with pytest.raises(Refused, match="set \\[notes\\] command in") as no:
        notes.set_command("ed {link}")
    assert no.value.code == "no-dialog"


def test_the_command_runs_with_no_shell_handed_the_request_file(tmp_path: Path, asked: list[str]) -> None:
    q = tmp_path / "q"
    q.mkdir()
    command, ran = stand_in(tmp_path)
    notes.set_command(command + " {request} {quote}")
    req = notes.request(q, "lem:a", HOSTILE, "Lemma 2  (Existence)")
    assert notes.run(q, req, []).how == "ran"
    said = json.loads(ran.read_text(encoding="utf-8"))
    assert said["argv"][1] == HOSTILE and len(said["argv"]) == 2
    assert said["request"] == {"link": "loom:lem:a", "quote": HOSTILE, "title": "Lemma 2 (Existence)", "dir": str((q / "notes").resolve()), "quilt": str(q.resolve())}  # fmt: skip
    assert not any(tmp_path.rglob("pwned*")), "nothing in the quoted words ran"
    notes.set_command(f"{shlex.quote(sys.executable)} -c 'import sys; print(\"no capture\"); sys.exit(3)'")
    with pytest.raises(Refused, match="stopped with an error \\(status 3\\)") as failed:
        notes.run(q, req, [])
    assert "no capture" not in failed.value.message and "/" not in failed.value.message
    notes.set_command("/no/such/editor-anywhere {link}")
    with pytest.raises(Refused, match="did not run: editor-anywhere is not a program on this computer") as missing:
        notes.run(q, req, [])
    assert "/no/such" not in missing.value.message and "Errno" not in missing.value.message
    with pytest.raises(Refused, match="cannot stand in a link"):
        notes.request(q, "a label with spaces")


def test_with_no_command_a_note_is_written_in_the_folder_as_its_notes_are_written(tmp_path: Path) -> None:
    q = tmp_path / "q"
    q.mkdir()
    req = notes.request(q, "lem:a", "Every $x$ is\n* odd", "Lemma 2 [x]")
    first, second = notes.run(q, req, ["notes/old.md"]), notes.run(q, req, [])
    assert first.how == "wrote" and first.path.startswith("notes/") and first.path.endswith("-lemma-2-x.md")
    assert second.path.endswith("-lemma-2-x-2.md")
    assert (q / first.path).read_text() == "# Lemma 2 [x]\n\n> Every $x$ is\n> * odd\n\n<loom:lem:a>\n"
    (q / "quilt.toml").write_text('[notes]\nfolder = "zk"\n', encoding="utf-8")
    made = notes.run(
        q, notes.request(q, "lem:a", "Every $x$ is\n* odd", "Lemma 2 [x]"), ["zk/a.org", "zk/b.org", "c.md"]
    )
    text = (q / made.path).read_text()
    assert made.path.startswith("zk/") and made.path.endswith(".org")
    assert text.startswith(":PROPERTIES:\n:ID:       ") and text.endswith("#+title: Lemma 2 [x]\n\n#+begin_quote\nEvery $x$ is\n * odd\n#+end_quote\n\n[[loom:lem:a]]\n")  # fmt: skip
    assert notes.run(q, notes.request(q, ""), []).path.endswith("-note.md")
    assert "loom:" not in (q / notes.run(q, notes.request(q, "", "", "Prose"), []).path).read_text()


def test_the_notes_folder_is_a_folder_inside_the_quilt(tmp_path: Path) -> None:
    for bad in ("../elsewhere", "/abs", "~/notes", ".hidden", "", "a/../../b"):
        assert quiltfile.why_not("notes", "folder", bad), bad
    assert quiltfile.why_not("notes", "folder", "zettel/inbox/") is None
    assert quiltfile.read(tmp_path).settings["notes"]["folder"] == "notes"


def test_the_index_reads_each_note_s_title_ids_and_links_from_the_quilt_alone(tmp_path: Path) -> None:
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes/a.org").write_text(
        ":PROPERTIES:\n:ID: AAA-1\n:END:\n#+title: On the lemma\n\nSee [[loom:lem:a][Lemma 2]], and loom:thm:b. Also [[id:bbb-2][b]] and [[file:../c.md]].\n* Part\n:PROPERTIES:\n:ID: aaa-part\n:END:\n",  # fmt: skip
        encoding="utf-8",
    )
    (tmp_path / "notes/b.org").write_text(
        ":PROPERTIES:\n:ID: BBB-2\n:END:\n* A heading as its title\n", encoding="utf-8"
    )
    (tmp_path / "notes/c.md").write_text("Words first\n\n# C\n\n[back](a.org#part) and <loom:lem:a>.\n* not a heading\n", encoding="utf-8")  # fmt: skip
    (tmp_path / "AGENTS.md").write_text("# Agents\n\nSee loom:lem:a and [the note](notes/a.org).\n", encoding="utf-8")
    listed = ["notes/a.org", "notes/b.org", "notes/c.md", "AGENTS.md", "paper.tex"]
    found = {n.path: n for n in notes.index(tmp_path, listed)}
    assert found["notes/a.org"] == notes.Note("notes/a.org", "On the lemma", ("aaa-1", "aaa-part"), ("lem:a", "thm:b"), ("notes/b.org",))  # fmt: skip
    assert (found["notes/b.org"].title, found["notes/c.md"].title, found["notes/c.md"].labels) == ("A heading as its title", "C", ("lem:a",))  # fmt: skip
    assert "AGENTS.md" not in found, "a file outside the notes folder is not the person's note"
    every = list(found.values())
    assert [n.path for n in notes.linking(every, label="lem:a")] == ["notes/a.org", "notes/c.md"]
    assert [n.path for n in notes.linking(every, path="notes/a.org")] == ["notes/c.md"]
    assert [n.path for n in notes.found(every, "'on the LEMMA'")] == ["notes/a.org"]
    assert [n.path for n in notes.found(every, "AAA-PART")] == ["notes/a.org"]
    assert [n.path for n in notes.found(every, "notes/c.md")] == ["notes/c.md"]


def test_a_link_to_a_result_shows_its_head_and_one_to_no_label_is_its_words() -> None:
    page = markup.markdown("[the lemma](loom:lem:a), <loom:lem:a>, [gone](loom:lem:gone) and [js](javascript:x)")
    shown = allow.clean(notes.links(page, {"lem:a": "Lemma 2"}), "n.md", {"n.md"})
    assert '<a href="loom:lem:a" data-label="lem:a" title="Lemma 2">the lemma</a>' in shown
    assert '<a href="loom:lem:a" data-label="lem:a" title="Lemma 2">Lemma 2</a>' in shown
    assert '<span class="m-loomlink" data-why="no-label">gone</span>' in shown
    assert 'href="javascript' not in shown


@pytest.mark.skipif(org.emacs() is None, reason="no Emacs on this machine")
def test_an_org_note_s_link_to_a_result_resolves_by_its_label(tmp_path: Path) -> None:
    (tmp_path / "n.org").write_text(
        "#+title: N\n\nSee [[loom:lem:a][the lemma]] and [[loom:lem:a]].\n", encoding="utf-8"
    )
    page = markup.render(tmp_path, "n.org", ["n.org"], {"lem:a": "Lemma 2"})
    assert page.html is not None
    assert '<a href="loom:lem:a" data-label="lem:a" title="Lemma 2">the lemma</a>' in unplaced(page.html)
    assert '<a href="loom:lem:a" data-label="lem:a" title="Lemma 2">Lemma 2</a>' in unplaced(page.html)


def test_a_result_s_own_name_reads_as_the_pdf_prints_it() -> None:
    assert notes.named("(Existence of embedding data.)", {}) == "Existence of embedding data"
    assert notes.named("\\cite [Prop. 2]{eg98, man12}", {"eg98": "EG98"}) == "[EG98, man12, Prop. 2]"
    assert notes.named("Residue for \\emph{honest} bundles", {}) == "Residue for honest bundles"


def test_a_label_is_suggested_after_a_result_s_note_else_before_its_first_words_and_never_twice() -> None:
    assert notes.proposed("lemma", "Existence of embedding data", "", set()) == "lem:existence-embedding-data"
    assert notes.proposed("theorem", "", "\n Let $M$ be a \\emph{closed} manifold of dimension n.", {"thm:closed-manifold-dimension"}) == "thm:closed-manifold-dimension-2"  # fmt: skip
    assert notes.label_edit("[Existence]\nEvery cycle.", "lem:x", set()) == ("[Existence]", "[Existence]\\label{lem:x}")
    assert notes.label_edit("\nEvery graph has a cycle.\nEvery graph", "lem:x", set()) == (
        "Every graph has",
        "\\label{lem:x} Every graph has",
    )
    assert notes.label_edit("Suppose $p \\in X$ is a point. Suppose", "lem:x", set())[0] == "Suppose $p \\in X$"  # fmt: skip
    for label, taken in (("lem:x", {"lem:x"}), ("two words", set()), ("loom:x", set())):
        with pytest.raises(Refused) as no:
            notes.label_edit("Every graph.", label, taken)
        assert no.value.code == "bad-label"


def test_new_note_and_add_a_label_through_the_server(tmp_path: Path, asked: list[str]) -> None:
    """A note on the labelled lemma links back to it; the unlabelled one takes a label as the person's suggestion, which Keep alone writes."""
    q = Quilt(tmp_path)
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def post(path: str, body: dict[str, object], origin: str | None = own) -> tuple[int, dict[str, str]]:
        status, answer = _post(port, path, json.dumps(body).encode(), origin)
        return status, json.loads(answer) if answer else {}

    try:
        first, second = (r.report.id for r in q.now().results[:2] if r.report is not None)
        status, made = post("/api/note", {"document": "main.tex", "v": 1, "result": first, "quote": "an even cycle"})
        assert status == 200 and made["how"] == "wrote" and (made["link"], made["suggested"]) == ("loom:cycle", "")
        assert (q.root / made["path"]).read_text() == "# cycle\n\n> an even cycle\n\n<loom:cycle>\n"
        listed = json.loads(_get(port, "/api/notes")[2])
        assert listed["folder"] == "notes" and [(n["path"], n["labels"]) for n in listed["notes"]] == [(made["path"], ["cycle"])]  # fmt: skip
        assert post("/api/note", {"document": "main.tex", "v": 2, "result": first})[1]["error"] == "stale-pdf"
        assert (
            post("/api/note", {"document": "main.tex", "v": 1, "result": first}, origin="http://attacker.example")[0]
            == 403
        )
        assert json.loads(_get(port, f"/api/label?document=main.tex&v=1&result={second}")[2]) == {
            "label": "lem:every-planar-graph-has"
        }
        assert json.loads(_get(port, f"/api/label?document=main.tex&v=1&result={first}")[2]) == {"label": "cycle"}
        assert _get(port, f"/api/label?document=main.tex&v=2&result={first}")[0] == 409
        before = q.main.read_text()
        status, bare = post("/api/note", {"document": "main.tex", "v": 1, "result": second, "title": "Planar"})
        assert (bare["link"], bare["suggested"]) == ("loom:lem:every-planar-graph-has", "lem:every-planar-graph-has")
        assert q.main.read_text() == before and (q.root / bare["path"]).read_text().endswith(
            "<loom:lem:every-planar-graph-has>\n"
        )
        status, again = post("/api/note", {"document": "main.tex", "v": 1, "result": second})
        assert again["suggested"] == "lem:every-planar-graph-has", (
            "the label waiting is linked to again, not proposed anew"
        )
        waiting = [x for x in records.read(q.root).suggestions.values() if "\\label{" in x.new]
        assert [x.new.split("}")[0] for x in waiting] == ["\\label{lem:every-planar-graph-has"]
        assert json.loads(_get(port, f"/api/label?document=main.tex&v=1&result={second}")[2]) == {
            "label": "lem:every-planar-graph-has"
        }
        assert post("/api/discard", {"id": waiting[0].id})[0] == 200
        written = sorted((q.root / "notes").iterdir())
        assert (
            post("/api/note", {"document": "main.tex", "v": 1, "result": second, "label": "cycle"})[1]["error"]
            == "bad-label"
        )
        assert sorted((q.root / "notes").iterdir()) == written, "a label refused writes no note"
        status, filed = post("/api/label", {"document": "main.tex", "v": 1, "result": second, "label": "lem:planar"})
        assert status == 201 and q.main.read_text() == before
        assert (
            post("/api/label", {"document": "main.tex", "v": 1, "result": second, "label": "cycle"})[1]["error"]
            == "bad-label"
        )
        assert post("/api/keep", {"document": "main.tex", "id": filed["id"]})[0] == 200
        assert "\\begin{lemma}\n\\label{lem:planar} Every planar graph" in q.main.read_text()
        status, said = post("/api/settings", {"notes": {"command": "ed {link}"}})
        assert status == 200 and asked == ["ed {link}"] and notes.command() == "ed {link}"
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_an_agent_finds_a_note_by_its_title_id_or_path_and_a_result_lists_the_notes_linking_to_it(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, out=Build(tmp_path / "quilt", "main.tex").out)
    (q.root / "notes").mkdir()
    (q.root / "notes/even.org").write_text(":PROPERTIES:\n:ID: 0e1f\n:END:\n#+title: Even cycles\n\n[[loom:cycle][Lemma 1]]\n", encoding="utf-8")  # fmt: skip
    (q.root / "notes/two.md").write_text("# Even cycles\n", encoding="utf-8")
    (q.root / "notes/other.md").write_text("# Other\n\n[x](even.org)\n", encoding="utf-8")
    run = CliRunner()
    got = run.invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "0E1F"])
    assert got.exit_code == 0 and got.output.startswith(
        "notes/even.org: Even cycles\n  id 0e1f\n  links to Lemma 1 (cycle)"
    )
    assert "linked from notes/other.md: Other" in got.output
    got = run.invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "Even cycles"])
    assert got.exit_code == 2 and "names 2 of the person's notes" in got.output
    got = run.invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "OTHER"])
    assert got.exit_code == 0 and "links to notes/even.org: Even cycles" in got.output
    got = run.invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "no such note"])
    assert (
        got.exit_code == 2
        and "none of the person's notes" in got.output
        and "its exact title or its path" in got.output
    )
    got = run.invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "Lemma 1"])
    assert got.exit_code == 0 and got.output.endswith(
        "Linked from 1 of the person's notes:\n  notes/even.org  Even cycles\n"
    )
