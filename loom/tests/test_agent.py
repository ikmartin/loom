"""An agent's commands: `loom comment` and `loom suggest` file on the words of a result, a proof or the prose that `loom resolve` names, marked as an agent's, and no route an agent has keeps or undoes a suggestion, or confirms a result's Lean.

The compiles are written by hand where `tex.Build` keeps them, as `test_records.Quilt` writes them, so the commands find them as they find a compile `loom serve` made.
"""

from __future__ import annotations

import ast
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import serving
from loom import cli, confirmations, records, resolve, waiting
from loom.cli import AGENT, AGENT_COMMANDS, main
from loom.serve import listen
from loom.tex import Build, Outcome
from test_formal import ran
from test_lean import _project
from test_records import LEMMA, PROSE, SOURCE, Quilt, Served
from test_resolve import document
from test_serve import _post

PROOF = "\\begin{proof}\nCount the vertices of odd degree twice.\n\\end{proof}\n"


@pytest.fixture
def q(tmp_path: Path) -> Quilt:
    """SOURCE with a proof after its first lemma, compiled where `loom serve` would have compiled it."""
    text = SOURCE.replace("\\end{lemma}\n", "\\end{lemma}\n" + PROOF, 1)
    return Quilt(tmp_path, text, out=Build(tmp_path / "quilt", "main.tex").out)


def run(q: Quilt, *words: str, stdin: str | None = None) -> tuple[int, str, str]:
    done = CliRunner().invoke(main, [words[0], "--quilt", str(q.root), *words[1:]], input=stdin)
    return done.exit_code, done.stdout, done.stderr


def logged(q: Quilt, log: Path) -> list[dict[str, object]]:
    path = q.root / log
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def test_an_agent_comments_words_of_a_result_or_the_whole_result_named_as_resolve_names_it(q: Quilt) -> None:
    before = q.main.read_bytes()
    assert run(q, "comment", "Lemma", "1", "--quote", "an even cycle", "--says", "Why even?") == (
        0,
        "Filed a comment on Lemma 1 (main.tex:4), on the words quoted.\n",
        "",
    )
    assert run(q, "comment", "cycle", "--says", "State the girth.")[1].endswith("on the whole result.\n")
    assert run(q, "comment", "main.tex:14", "--says", "-", stdin="Which $n$?\n")[1].startswith(
        "Filed a comment on Lemma 3 "
    )
    filed = logged(q, records.COMMENTS)
    assert [(e["by"], e["on"]["statement"], e["quote"], e["body"]) for e in filed] == [  # type: ignore[index]
        (AGENT, 0, "an even cycle", "Why even?"),
        (AGENT, 0, "", "State the girth."),
        (AGENT, 2, "", "Which $n$?"),
    ]
    spots = q.spots()
    assert [spots[str(e["id"])].state for e in filed] == ["placed", "whole", "whole"]
    assert q.main.read_bytes() == before


def test_an_agent_names_a_variant_by_its_name_and_one_the_quilt_lacks_for_that_kind_is_refused_with_its_names(
    q: Quilt,
) -> None:
    assert run(q, "comment", "Lemma 1", "--says", "Reword.", "--variant", "revision")[0] == 0
    assert run(q, "suggest", "Lemma 1", "--old", "an even cycle", "--new", "a cycle", "--variant", "Suggestion")[0] == 0
    assert [e.get("variant") for e in logged(q, records.COMMENTS) + logged(q, records.SUGGESTIONS)] == [
        "revision",
        "suggestion",
    ]
    code, _, err = run(q, "comment", "Lemma 1", "--says", "x", "--variant", "Suggestion")
    assert code == 2 and "no variant 'Suggestion' for comments" in err and "Name one of Comment, Revision" in err
    assert len(logged(q, records.COMMENTS)) == 1


def test_an_agent_suggests_an_edit_that_waits_for_the_person(q: Quilt) -> None:
    code, out, _ = run(
        q,
        "suggest",
        "lem",
        "1",
        "--old",
        "an even cycle",
        "--new",
        "a cycle of even length",
        "--why",
        "-",
        stdin="Clearer.",
    )
    assert (
        code == 0
        and out == "Filed a suggestion on Lemma 1 (main.tex:4); the person keeps or leaves it in loom's viewer.\n"
    )
    (e,) = logged(q, records.SUGGESTIONS)
    assert (e["by"], e["old"], e["new"], e["body"]) == (AGENT, "an even cycle", "a cycle of even length", "Clearer.")
    assert q.spots()[str(e["id"])].state == "placed" and LEMMA in q.main.read_text()


def test_an_agent_files_on_a_proof_s_words_and_on_prose_named_by_its_section_or_a_line(tmp_path: Path) -> None:
    q = Quilt(tmp_path, PROSE, out=Build(tmp_path / "quilt", "main.tex").out)
    asked = [
        (
            ["comment", "cycle", "--quote", "its last vertex", "--says", "Why?"],
            "the proof of Lemma 1 (main.tex:13), on the words quoted",
        ),
        (
            ["suggest", "Lemma 1", "--old", "a longest path", "--new", "a maximal path"],
            "the proof of Lemma 1 (main.tex:13)",
        ),
        (
            ["comment", "sec:graphs", "--quote", "finite and simple", "--says", "x"],
            "Section 1 (Graphs) (main.tex:7), on the words quoted",
        ),
        (
            ["comment", "Section 2", "--quote", "no cycle at all", "--says", "x"],
            "Section 2 (Trees) (main.tex:18), on the words quoted",
        ),
        (["suggest", "graphs", "--old", "their lengths", "--new", "their parities"], "Section 1 (Graphs) (main.tex:9)"),
        (["comment", "main.tex:4", "--says", "x"], "the front matter (main.tex:4), on the whole paragraph"),
        (["comment", "main.tex:14", "--says", "x"], "the proof of Lemma 1 (main.tex:13), on the whole proof"),
    ]
    for words, on in asked:
        code, out, err = run(q, *words)
        assert code == 0 and on in out, (words, out, err)
    spots = q.spots()
    filed = [*logged(q, records.COMMENTS), *logged(q, records.SUGGESTIONS)]
    assert all(spots[str(e["id"])].state in ("placed", "whole") for e in filed)
    assert [spots[str(e["id"])].statement for e in filed] == ["0/0", "p1", "p3", "p0", "0/0", "0/0", "p2"]
    code, _, err = run(q, "comment", "sec:graphs", "--says", "x")
    assert code == 2 and "a comment on Section 1 (Graphs) quotes its words" in err
    code, out, _ = run(q, "resolve", "Section", "1")
    assert code == 0 and out.startswith("Section 1 (Graphs), main.tex line 6\n  label sec:graphs\n")
    code, out, _ = run(q, "resolve", "main.tex:7")
    assert code == 0 and out.startswith("A paragraph of Section 1 (Graphs), main.tex lines 7–7")


@pytest.mark.parametrize(
    "words, said",
    [
        (
            ["comment", "Lemma 1", "--quote", "an odd cycle"],
            "Lemma 1 (main.tex:4) does not hold those words.\n"
            "  Copy them exactly from its source, main.tex lines 4–6, main.tex lines 7–9.",
        ),
        (
            ["comment", "Lemma 1", "--quote", "e"],
            "those words stand 19 times in Lemma 1 (main.tex:4).\n  Give more of them, so that they stand once.",
        ),
        (
            ["comment", "Lemma 1", "--quote", "degree"],
            "those words stand 2 times in Lemma 1 (main.tex:4).\n  Give more of them, so that they stand once.",
        ),
        (
            ["comment", "main.tex:8", "--quote", "an even cycle"],
            "the proof of Lemma 1 (main.tex:7) does not hold those words.\n"
            "  Copy them exactly from its source, main.tex lines 7–9.",
        ),
        (["comment", "Lemma 1"], "a comment with no words and no quote says nothing."),
        (
            ["suggest", "Lemma 1", "--old", "cycle", "--new", "cycle"],
            "a suggestion whose old text is empty or whose new text is the same says nothing.\n"
            "  Give --old the words to replace and --new what they become; to add words, include those beside them in both.",
        ),
        (
            ["comment", "main.tex", "--quote", "an even cycle"],
            "main.tex is a file, not what the words stand in.\n"
            "  Ask with --document main.tex, and name what the words stand in as WHAT, a result, a section or FILE:LINE.",
        ),
    ],
)
def test_words_a_statement_lacks_or_holds_twice_are_refused_with_what_to_do_and_nothing_is_filed(
    q: Quilt, words: list[str], said: str
) -> None:
    assert run(q, *words) == (2, "", f"Refused: {said}\n")
    assert not (q.root / records.COMMENTS).exists() and not (q.root / records.SUGGESTIONS).exists()


def test_a_result_named_by_none_or_by_several_is_refused_as_resolve_refuses_it(q: Quilt, tmp_path: Path) -> None:
    code, _, err = run(q, "suggest", "Lemma 9", "--old", "a", "--new", "b")
    assert code == 2 and err.startswith("'Lemma 9' names no result or section of main.tex")
    assert not (q.root / records.COMMENTS).exists() and not (q.root / records.SUGGESTIONS).exists()
    (tmp_path / "several").mkdir()
    results, rep = document(tmp_path / "several")
    said = resolve.refusal("Remark", resolve.find(results, rep, "Remark"), "main.tex", "", "loom comment")
    assert said.splitlines()[1:] == ["  Remark  loom comment main.tex:8", "  Remark  loom comment main.tex:9"]


def test_what_changed_since_the_last_compile_or_never_compiled_is_refused_where_it_does_not_compile(
    q: Quilt, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Build, "compile", lambda self, **how: Outcome(False, 0.1, "Undefined.\nl.3", "main.tex", 3))
    said = "Error: main.tex did not compile (main.tex, line 3):\n  Undefined.\n  l.3\nNothing was filed; "
    q.edit("\\end{document}", "\\begin{lemma}\nA new lemma.\n\\end{lemma}\n\\end{document}")
    code, _, err = run(q, "comment", "main.tex:16", "--says", "x")
    assert code == 1 and said in err
    monkeypatch.setattr(Build, "current", lambda self: True)  # saved just after the compile
    code, _, err = run(q, "comment", "main.tex:16", "--says", "x")
    assert code == 1 and "the lemma at main.tex:16 was written since the last good compile" in err
    monkeypatch.undo()
    monkeypatch.setattr(Build, "compile", lambda self, **how: Outcome(False, 0.1, "Undefined.\nl.3", "main.tex", 3))
    (tmp_path / "bare").mkdir()
    bare = Quilt(tmp_path / "bare", SOURCE)  # its compile is not where Build looks
    code, _, err = run(bare, "comment", "Lemma 1", "--says", "x")
    assert code == 1 and said in err and not (bare.root / records.COMMENTS).exists()


def test_only_one_text_is_read_from_stdin(q: Quilt) -> None:
    code, _, err = run(q, "suggest", "Lemma 1", "--old", "-", "--new", "-", stdin="x")
    assert code == 2 and "only one text can be read from stdin, and old and new both ask for it" in err


def test_the_help_lists_the_person_s_commands_first_then_the_agent_s() -> None:
    said = CliRunner().invoke(main, ["--help"]).stdout
    person, agent = said.split("Commands:\n")[1].split("An agent's commands:\n")
    listed = sorted(line.split()[0] for line in agent.splitlines() if line.strip())
    assert listed == sorted({c.split()[0] for c in AGENT_COMMANDS})
    assert {"serve", "add-modes"} <= {line.split()[0] for line in person.splitlines() if line.strip()}
    # a group's own help, by each subcommand's whole path
    done = CliRunner().invoke(main, ["lean", "--help"])
    person, agent = done.stdout.split("Commands:\n")[1].split("An agent's commands:\n")
    assert done.exit_code == 0 and person.split()[0] == "fetch" and agent.split()[0] == "check"


@pytest.mark.parametrize(
    "words",
    [
        ["serve", "/no/such/quilt"],
        ["add-modes", "/no/such/quilt"],
        ["lean", "fetch", "--quilt", "/no/such"],
        ["serve", "--help"],
    ],
)
def test_under_an_agent_marker_a_command_outside_the_table_refuses_before_reading_anything(
    words: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    unmarked = CliRunner().invoke(main, words)
    assert "is set, as an agent's client sets it" not in unmarked.output
    monkeypatch.setenv("CURSOR_AGENT", "1")
    done = CliRunner().invoke(main, words)
    path = " ".join(w for w in words if not w.startswith(("/", "-")))
    assert (
        done.exit_code == 2 and done.stdout == "" and "CURSOR_AGENT is set, as an agent's client sets it" in done.stderr
    )
    assert f"Ask the person to run loom {path}; an agent runs loom resolve, comment, comments, suggest" in done.stderr
    for command in AGENT_COMMANDS:  # the table's own run, and fail on the missing quilt instead
        words = [*command.split(), "--quilt", "/no/such", "x"][: 4 if "lean" in command else 5]
        got = CliRunner().invoke(main, ["mcp", "/no/such"] if command == "mcp" else words)
        assert "as an agent's client sets it" not in got.output and "/no/such" in got.output


@pytest.mark.parametrize("marker", ["CODEX_SANDBOX", "CODEX_THREAD_ID"])
def test_codex_is_known_by_the_thread_it_sets_in_every_shell_not_only_by_its_sandbox(
    marker: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(marker, "019d")
    done = CliRunner().invoke(main, ["add-modes", str(tmp_path)])
    assert done.exit_code == 2 and f"{marker} is set" in done.stderr and not list(tmp_path.iterdir())


def test_no_string_in_loom_turned_a_tex_command_into_a_control_character() -> None:
    """A \\todo, \\begin or \\frac in a string that is not raw is a tab, a backspace or a form feed; Python 3.13 then prints a docstring's tab in --help as spaces."""
    found = [
        f"{p.name}:{n.lineno}"
        for p in sorted(Path(cli.__file__).parent.rglob("*.py"))
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and set(n.value) & set("\t\a\b\f\v")
    ]
    assert found == []


# ---------------------------------------------------------------- keep and undo are the person's


@pytest.fixture
def served(q: Quilt) -> Iterator[tuple[Quilt, int]]:
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield q, server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


#: Every way a command or a script sends a POST that is not the viewer's page: no Origin, another site's, the server's own written by hand with no browser's word or another site's.
FORGED = [
    {"origin": None, "site": None},
    {"origin": "http://attacker.example", "site": "cross-site"},
    {"origin": "own", "site": None},
    {"origin": "own", "site": "cross-site"},
    {"origin": "own", "site": "none"},
]
#: Names an agent might declare.
DECLARED = [{}, {"by": "person"}, {"by": "Ada Author"}, {"as": "person", "author": "person"}]


def test_an_agent_cannot_keep_or_undo_by_any_route_whatever_name_it_declares(
    served: tuple[Quilt, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    q, port = served
    own = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("CLAUDECODE", "1")  # a marker changes nothing: no route takes a name
    assert run(q, "suggest", "Lemma 1", "--old", "an even cycle", "--new", "a cycle")[0] == 0
    sid = str(logged(q, records.SUGGESTIONS)[0]["id"])
    for verb in ("keep", "undo", "accept"):
        code, _, err = run(q, verb, sid)
        assert code == 2 and f"No such command '{verb}'" in err
    assert {c.split()[0] for c in AGENT_COMMANDS} <= set(main.commands) and not {"keep", "undo"} & set(main.commands)
    assert run(q, "suggest", "Lemma 1", "--as", "person", "--old", "x", "--new", "y")[0] == 2  # no name is taken
    assert run(q, "comment", "Lemma 1", "--as", "person", "--says", "x")[0] == 0  # nor here: what it calls itself
    assert [(c.by, c.name, c.called) for c in records.read(q.root).comments.values()] == [("agent", "", "person")]

    def tried(path: str) -> None:
        for how in FORGED:
            for name in DECLARED:
                origin = own if how["origin"] == "own" else how["origin"]
                body = json.dumps({"id": sid, **name}).encode()
                assert _post(port, path, body, origin, site=how["site"])[0] == 403, (path, how, name)

    before, log = q.main.read_bytes(), (q.root / records.SUGGESTIONS).read_bytes()
    tried("/api/keep")
    assert q.main.read_bytes() == before and (q.root / records.SUGGESTIONS).read_bytes() == log
    assert (
        _post(port, "/api/keep", json.dumps({"document": "main.tex", "id": sid}).encode(), own)[0] == 200
    )  # the person, from the page
    kept, log = q.main.read_bytes(), (q.root / records.SUGGESTIONS).read_bytes()
    assert kept == before.replace(b"an even cycle", b"a cycle")
    tried("/api/undo")
    for words in (
        ["suggest", "Lemma 1", "--old", "a cycle", "--new", "an even cycle"],
        ["comment", "Lemma 1", "--says", "undo it"],
    ):
        run(q, *words)
    assert q.main.read_bytes() == kept and records.read(q.root).suggestions[sid].kept
    assert _post(port, "/api/undo", json.dumps({"id": sid}).encode(), own)[0] == 200
    assert q.main.read_bytes() == before


def test_an_agent_cannot_confirm_a_result_s_lean_by_any_route_whatever_name_it_declares_and_reads_the_person_s(
    served: tuple[Quilt, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    q, port = served
    own = f"http://127.0.0.1:{port}"
    q.edit(LEMMA, LEMMA + " \\lean{G.cycle}")
    q.compile()
    q.out.joinpath("main.pdf").write_bytes(b"%PDF 2")
    _project(q.root / "lean", "g", "G", "theorem G.cycle : True := trivial\n")
    ran(q.root, [{"name": "G.cycle", "module": "G", "verdict": "accepted"}])
    monkeypatch.setenv("CLAUDECODE", "1")
    lemma = q.now().results[0].report.id  # type: ignore[union-attr]
    for verb in ("check", "checked", "confirm"):
        code, _, err = run(q, verb, "Lemma 1")
        assert code == 2 and f"No such command '{verb}'" in err
    assert run(q, "resolve", "Lemma 1", "--confirm")[0] == 2
    for command in AGENT_COMMANDS:
        run(q, command, "Lemma 1", "--says", "confirmed")
    for how in FORGED:
        for name in DECLARED:
            origin = own if how["origin"] == "own" else how["origin"]
            body = json.dumps({"document": "main.tex", "v": 1, "result": lemma, **name}).encode()
            assert _post(port, "/api/confirm", body, origin, site=how["site"])[0] == 403, (how, name)
    assert not (q.root / confirmations.CONFIRMATIONS).exists()
    assert run(q, "resolve", "Lemma 1")[1].split("\n")[4].startswith("  the person's confirmation: none")
    assert (
        _post(port, "/api/confirm", json.dumps({"document": "main.tex", "v": 2, "result": lemma}).encode(), own)[0]
        == 201
    )  # the person
    (made,) = logged(q, confirmations.CONFIRMATIONS)
    said = run(q, "resolve", "Lemma 1")[1].split("\n")[4]
    assert made["by"] == "person" and said.startswith(f"  the person's confirmation of {confirmations.day(str(made['time']))}: current")  # fmt: skip
    q.edit("contains an even cycle", "contains a cycle")
    assert run(q, "resolve", "cycle")[1].split("\n")[4].endswith(": stale, since its statement changed")
    assert logged(q, confirmations.CONFIRMATIONS) == [made]


def test_an_agent_cannot_resolve_reopen_discard_drop_or_ask_a_redo_by_any_route_whatever_name_it_declares(
    served: tuple[Quilt, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    q, port = served
    own = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("CLAUDECODE", "1")
    run(q, "comment", "Lemma 1", "--says", "Why even?")
    run(q, "suggest", "Lemma 1", "--old", "an even cycle", "--new", "a cycle")
    nid, sid = str(logged(q, records.COMMENTS)[0]["id"]), str(logged(q, records.SUGGESTIONS)[0]["id"])
    logs = [records.COMMENTS, records.SUGGESTIONS, records.TASKS, confirmations.CONFIRMATIONS]
    before = q.main.read_bytes(), [logged(q, log) for log in logs]
    for verb in ("discard", "dismiss", "reopen", "drop", "close", "done", "redo", "ask", "accept", "withdraw"):
        for rid in (nid, sid, "c-aaaaaaaa", "t-aaaaaaaa"):
            code, _, err = run(q, verb, rid)
            assert code == 2 and f"No such command '{verb}'" in err
    assert run(q, "resolve", nid)[0] == 2  # resolve names a result; it resolves no note
    assert run(q, "comment", "Lemma 1", "--says", "x", "--resolve", nid)[0] == 2
    assert run(q, "suggest", "Lemma 1", "--old", "a", "--new", "b", "--discard", sid)[0] == 2
    code, _, err = run(q, "suggest", "Lemma 1", "--old", "Every finite", "--new", "Each finite", "--redoes", sid)
    assert code == 2 and "has not asked for" in err  # replacing closes only what the person asked to redo
    for path, rid in [
        ("/api/resolve", nid),
        ("/api/reopen", nid),
        ("/api/discard", sid),
        ("/api/discard", "c-aaaaaaaa"),
        ("/api/redo", sid),
        ("/api/drop", "t-aaaaaaaa"),
        ("/api/withdraw", "c-aaaaaaaa"),
    ]:
        for how in FORGED:
            for name in DECLARED:
                origin = own if how["origin"] == "own" else how["origin"]
                body = json.dumps({"id": rid, **name}).encode()
                assert _post(port, path, body, origin, site=how["site"])[0] == 403, (path, how, name)
    assert (q.main.read_bytes(), [logged(q, log) for log in logs]) == before
    assert _post(port, "/api/resolve", json.dumps({"id": nid}).encode(), own)[0] == 200  # the person, from the page
    assert logged(q, records.COMMENTS)[-1] | {"time": ""} == {
        "id": nid,
        "event": "resolved",
        "time": "",
        "by": "person",
    }


def test_a_file_and_line_is_found_from_the_document_s_folder_and_by_a_name_one_file_of_the_quilt_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    q = tmp_path / "q"
    for rel in ("drafting/draft6.tex", "drafting/sec/proofs.tex", "a/notes.md", "b/notes.md"):
        (q / rel).parent.mkdir(parents=True, exist_ok=True)
        (q / rel).write_text("x\n")
    monkeypatch.chdir(tmp_path)
    assert cli._query(q, ("draft6.tex:977",), "drafting/draft6.tex") == "drafting/draft6.tex:977"
    assert cli._query(q, ("sec/proofs.tex:3",), "drafting/draft6.tex") == "drafting/sec/proofs.tex:3"
    assert cli._query(q, ("proofs.tex:3",)) == "drafting/sec/proofs.tex:3"
    assert cli._query(q, ("drafting/draft6.tex:9",), "drafting/draft6.tex") == "drafting/draft6.tex:9"
    with pytest.raises(SystemExit):
        cli._query(q, ("notes.md:2",))
    assert "notes.md names 2 files of the quilt" in (err := capsys.readouterr().err) and "a/notes.md, b/notes.md" in err


def test_an_agent_lists_what_is_suggested_with_its_state_and_whether_its_old_text_stands(
    q: Quilt, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", "019d")
    assert run(q, "suggestions") == (0, "0 suggestions filed.\n", "")
    run(q, "suggest", "Lemma", "1", "--old", "even cycle", "--new", "cycle of even length")
    run(q, "suggest", "Lemma", "2", "--old", "at most five", "--new", "at most 5", "--why", "Digits.")
    first, second = records.read(q.root).suggestions
    code, said, _ = run(q, "suggestions")
    assert code == 0 and said.startswith("2 suggestions filed:\n\n" + first)
    assert said.count("waiting for the person, its old text standing once, as Keep needs") == 2
    q.edit("an even cycle", "a cycle")
    records.act(q.root, second, "discarded", by=records.PERSON)
    said = run(q, "suggestions", "--document", "main.tex")[1]
    assert f"{first}  Lemma 1" in said and "stale: its old text no longer stands once" in said
    assert f"{second}  Lemma 2" in said and "discarded by the person" in said and "Digits." in said
    code, said, _ = run(q, "suggestions", "Lemma", "2")
    assert code == 0 and said.startswith("1 suggestion filed on 'Lemma 2' of main.tex:") and first not in said
    code, _, err = run(q, "suggestions", "Lemma", "9")
    assert code == 2 and "'Lemma 9' names nothing" in err
    assert not (q.root / ".loom" / "tasks.jsonl").exists()


def test_an_agent_reads_a_suggestion_the_person_kept_with_their_edit_beside_what_it_proposed(q: Quilt) -> None:
    run(q, "suggest", "Lemma", "2", "--old", "at most five", "--new", "at most 5")
    (s,) = records.read(q.root).suggestions
    records.keep(q.root, "main.tex", q.out, s, by=records.PERSON, new="at most six")
    said = run(q, "suggestions")[1]
    assert "kept by the person, with their edit" in said and "to become:\n    at most 5\n" in said
    assert "kept as the person edited it:\n    at most six\n" in said


@pytest.mark.parametrize(("marker", "client"), [("CODEX_THREAD_ID", "Codex"), ("CLAUDECODE", "Claude Code")])
def test_what_an_agent_files_records_its_client_from_the_marker_and_review_shows_it(
    q: Quilt, monkeypatch: pytest.MonkeyPatch, marker: str, client: str
) -> None:
    run(q, "comment", "Lemma", "1", "--says", "Unmarked.")
    monkeypatch.setenv(marker, "1")
    run(q, "comment", "Lemma", "1", "--says", "Why even?", "--for", "agents")
    run(q, "suggest", "Lemma", "2", "--old", "at most five", "--new", "at most 5")
    unmarked, mid = list(records.read(q.root).comments)
    run(q, "comment", "--reply", mid, "--says", "Still open.")
    logs = records.read(q.root)
    [sid] = logs.suggestions
    assert logs.comments[unmarked].client == "" and logs.comments[mid].client == client
    assert logs.suggestions[sid].client == client and logs.comments[mid].thread[0].client == client
    assert f"an agent ({client}), " in run(q, "comments")[1]
    items, _ = waiting.listed(q.root, {"main.tex": q.out})
    assert {i["id"]: i["client"] for i in items if i["kind"] == "suggestion"} == {sid: client}
    assert set(cli.AGENT_MARKERS) == {"AI_AGENT", *records.CLIENTS}
