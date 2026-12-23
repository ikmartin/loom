"""Comments filed for agents (V062): an agent files, lists, resolves and passes them on with `loom comment` and `loom comments`, on the shell and over MCP; every other comment is the person's, whoever asks and whatever it calls itself; and what an agent resolved stands in Decided with its reason, where the person reopens it."""

# ruff: noqa: F811 -- q and quilt, fixtures, are imported and then named by the tests that take them
from __future__ import annotations

import json
import multiprocessing
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from conftest import drawn, serving
from loom import confirmations, lean, records, waiting
from loom.cli import main
from loom.records import AGENTS, PERSON, Refused
from loom.serve import record
from loom.tex import Build
from test_agent import logged, run
from test_agent import q as plain  # noqa: F401
from test_blocks import quilt, save  # noqa: F401
from test_mcp import calling, talk
from test_records import PROSE, Quilt, Served


@pytest.fixture
def q(plain: Quilt) -> Quilt:
    """The agent tests' quilt with its one document kept from agents, as `[agents] deny` does: an agent resolves there only what is filed for agents."""
    (plain.root / "quilt.toml").write_text('[agents]\ndeny = ["/main.tex"]\n', encoding="utf-8")
    return plain


def listed(q: Quilt) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return waiting.listed(q.root, {"main.tex": q.out})


def filed(q: Quilt, *more: str, what: str = "Lemma 1") -> str:
    """An agent's comment, by its command; its id."""
    code, said, err = run(q, "comment", what, "--says", "Check the bound.", *more)
    assert code == 0, err
    return list(records.read(q.root).comments)[-1]


def test_an_agent_s_round_of_finding_fix_and_resolution_leaves_nothing_with_the_person_and_all_of_it_in_decided(
    q: Quilt,
) -> None:
    code, said, _ = run(q, "comment", "Lemma 1", "--quote", "an even cycle", "--says", "Cite it.", "--for", "agents", "--as", "referee")  # fmt: skip
    [rid] = records.read(q.root).comments
    assert (code, said) == (0, f"Filed a comment on Lemma 1 (main.tex:4), on the words quoted, for agents, as {rid}.\n")
    [item], _ = listed(q)
    assert (item["id"], item["agents"], item["called"]) == (rid, True, "referee")
    # a fresh agent finds it, its words and its place as the source stands now
    q.edit("\\begin{lemma}\\label{cycle}", "A line above.\n\n\\begin{lemma}\\label{cycle}")
    code, said, err = run(q, "comments")
    day = time.strftime("%Y-%m-%d")
    assert (code, err) == (0, "") and said.split("\n\n")[:2] == [
        "1 open comment for agents to settle:",
        f"{rid}  Lemma 1, main.tex lines 6–8\n  on the words:\n    an even cycle\n  an agent calling itself 'referee', {day}:\n    Cite it.",
    ]
    assert run(q, "comment", "--reply", rid, "--says", "Diestel has it.")[0] == 0
    assert "  an agent replied, " in run(q, "comments", "--document", "main.tex")[1]
    code, said, _ = run(q, "comment", "--resolve", rid, "--says", "Cited Diestel.", "--as", "fixer")
    assert (code, said) == (0, f"Resolved {rid}; the person reads why under Decided in loom's viewer.\n")
    assert run(q, "comments")[1].startswith("No open comment is for agents to settle")
    waits, [done] = listed(q)
    assert waits == [] and drawn(serving(Served(q)))["comments"] == []
    assert (done["id"], done["done"], done["agents"], [r["body"] for r in done["thread"]]) == (rid, "resolved", True, ["Diestel has it."])  # fmt: skip
    assert {k: done["closing"][k] for k in ("by", "body", "called")} == {"by": "agent", "body": "Cited Diestel.", "called": "fixer"}  # fmt: skip
    # the person reopens it: it is theirs from then on, the reason it was resolved for in its thread, and no agent resolves it again
    records.act(q.root, rid, "reopened", by=PERSON)
    [item], decided = listed(q)
    assert decided == [] and (item["agents"], [(r["body"], r["closed"]) for r in item["thread"]]) == (False, [("Diestel has it.", False), ("Cited Diestel.", True)])  # fmt: skip
    assert run(q, "comments")[1].startswith("No open comment is for agents to settle")
    said = run(q, "comments", "--for", "person")[1]
    assert f"  an agent calling itself 'fixer' resolved it, {day}:\n    Cited Diestel.\n  reopened by the person, {day}" in said  # fmt: skip
    code, _, err = run(q, "comment", "--resolve", rid, "--says", "Cited Diestel.")
    assert code == 2 and "since the person reopened it" in err


def test_a_comment_is_the_person_s_unless_it_is_filed_for_agents_and_one_from_before_is_too(q: Quilt) -> None:
    rid = filed(q)
    [event] = logged(q, records.COMMENTS)
    assert "for" not in event and "as" not in event  # as every comment filed before this
    assert not records.read(q.root).comments[rid].agents and listed(q)[0][0]["agents"] is False
    assert run(q, "comments")[1].startswith("No open comment is for agents to settle in ")
    said = run(q, "comments", "--for", "person")[1]
    assert said.startswith("1 open comment for the person alone:") and rid in said
    assert run(q, "comment", "--resolve", rid, "--says", "Done.")[0] == 2
    assert logged(q, records.COMMENTS) == [event]


def test_each_comment_that_is_the_person_s_refuses_an_agent_on_the_shell_and_over_mcp(q: Quilt) -> None:
    theirs = filed(q)
    own = q.comment()
    written = filed(q, "--for", "agents")
    records.reply(q.root, written, "Leave this to me.", by=PERSON)
    passed = filed(q, "--for", "agents")
    code, said, _ = run(q, "comment", "--reply", passed, "--says", "A choice of yours.", "--for", "person")
    assert code == 0 and "It is theirs, and waits" in said
    closed = filed(q, "--for", "agents")
    assert run(q, "comment", "--resolve", closed, "--says", "Done.")[0] == 0
    bare = filed(q, "--for", "agents")
    edit = q.suggest()
    was = logged(q, records.COMMENTS), logged(q, records.SUGGESTIONS), logged(q, records.TASKS)
    refusals = [
        (theirs, "Done.", "is the person's to resolve, since it is for the person"),
        (own, "Done.", "is the person's to resolve, since the person filed it"),
        (written, "Done.", "is the person's to resolve, since the person has written in its thread"),
        (passed, "Done.", "is the person's to resolve, since it is for the person"),
        (closed, "Again.", "this comment is resolved already"),
        (bare, " ", "a resolution says why"),
        (edit, "Done.", "is a suggestion, which the person keeps or discards"),
        ("m-aaaaaaaa", "Done.", "loom holds no such comment"),
    ]
    for rid, why, because in refusals:
        # the name an agent gives decides nothing, the person's own word for themselves among them
        code, _, err = run(q, "comment", "--resolve", rid, "--says", why, "--as", "person")
        assert code == 2 and because in err, rid
    calls = [calling(n, "loom_comment", **{"resolve": rid, "says": why, "as": "person"}) for n, (rid, why, _) in enumerate(refusals)]  # fmt: skip
    for answer, (rid, _, because) in zip(talk(q.root, *calls), refusals, strict=True):
        assert answer["result"]["isError"] and because in answer["result"]["content"][0]["text"], rid
    # none is made one for agents, by a reply or by resolving it so
    for words in (["--reply", theirs, "--for", "agents"], ["--reply", own, "--for", "agents"], ["--resolve", bare, "--for", "agents"], ["--resolve", bare, "--reply", bare], ["Lemma 1", "--resolve", bare]):  # fmt: skip
        assert run(q, "comment", *words, "--says", "Mine.")[0] == 2
    assert (logged(q, records.COMMENTS), logged(q, records.SUGGESTIONS), logged(q, records.TASKS)) == was
    # over MCP an agent lists, replies and resolves what is for agents, as on the shell
    done = talk(
        q.root,
        calling(1, "loom_comments"),
        calling(2, "loom_comments", **{"for": "person", "document": "main.tex"}),
        calling(3, "loom_comment", resolve=bare, says="Done.", **{"as": "fixer"}),
        calling(4, "loom_comments"),
    )
    said = [a["result"]["content"][0]["text"] for a in done]
    assert bare in said[0] and theirs not in said[0] and all(x in said[1] for x in (theirs, own, written, passed))
    assert bare not in said[1] and said[3] == f"No open comment is for agents to settle in {q.root.resolve()}."
    assert records.read(q.root).comments[bare].closing == records.Reply("agent", str(logged(q, records.COMMENTS)[-1]["time"]), "Done.", called="fixer")  # fmt: skip


def test_a_comment_passed_to_the_person_or_written_in_by_them_waits_in_their_list_with_its_whole_thread(
    q: Quilt,
) -> None:
    rid = filed(q, "--for", "agents")
    run(q, "comment", "--reply", rid, "--says", "First thought.")
    run(q, "comment", "--reply", rid, "--says", "For you to judge.", "--for", "person", "--as", "referee")
    [item], _ = listed(q)
    assert (item["kind"], item["agents"], [r["body"] for r in item["thread"]]) == ("comment", False, ["First thought.", "For you to judge."])  # fmt: skip
    assert [r["called"] for r in item["thread"]] == ["", "referee"]
    # so it stays whatever becomes of a reply of theirs made before the pass
    both = filed(q, "--for", "agents")
    records.reply(q.root, both, "Mine?", by=PERSON)
    run(q, "comment", "--reply", both, "--says", "Yes.", "--for", "person")
    records.withdraw(q.root, both, records.read(q.root).comments[both].thread[0].id, by=PERSON)
    assert not records.read(q.root).comments[both].agents
    assert run(q, "comment", "--resolve", both, "--says", "Done.")[0] == 2
    records.act(q.root, both, "deleted", by=PERSON)
    # one the person writes in is theirs, an agent asked to answer it, and again once it has; a reply they take back gives it back
    other = filed(q, "--for", "agents")
    task = records.reply(q.root, other, "Why?", by=PERSON)
    assert records.read(q.root).tasks[task].kind == "reply" and not records.read(q.root).comments[other].agents
    records.withdraw(q.root, other, records.read(q.root).comments[other].thread[-1].id, by=PERSON)
    assert records.read(q.root).comments[other].agents
    records.reply(q.root, other, "Why?", by=PERSON)
    run(q, "comment", "--reply", other, "--says", "As (2) gives.")
    assert {i["id"]: i["agents"] for i in listed(q)[0]} == {rid: False, other: False}


def test_a_name_an_agent_gives_is_one_short_line_kept_apart_from_the_person_s(q: Quilt) -> None:
    for name in ("x" * 41, "two\nlines", "\u202eeeferer"):
        code, _, err = run(q, "comment", "Lemma 1", "--says", "Why?", "--as", name)
        assert code == 2 and "one line of at most 40 characters" in err
    assert logged(q, records.COMMENTS) == []
    rid = filed(q, "--as", " Ada ")
    comment = records.read(q.root).comments[rid]
    assert (comment.by, comment.name, comment.called) == ("agent", "", "Ada")
    [shown] = drawn(serving(Served(q)))["comments"]
    assert (shown["name"], shown["called"], shown["agents"]) == ("", "Ada", False)


def test_a_log_line_that_would_take_a_comment_from_the_person_is_reported_and_changes_nothing(q: Quilt) -> None:
    rid, mine = filed(q, "--for", "agents"), filed(q)
    log = q.root / records.COMMENTS
    at = {"time": "2026-12-15T10:00:00+00:00", "by": "agent", "body": "x"}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"id": mine, "event": "replied", **at, "for": "agents"}) + "\n")
        f.write(json.dumps({"id": mine, "event": "resolved", **at}) + "\n")
        f.write(json.dumps({"id": rid, "event": "replied", **at, "for": "everyone"}) + "\n")
    logs = records.read(q.root)
    assert len(logs.problems) == 2 and logs.comments[rid].agents and not logs.comments[rid].thread
    assert not logs.comments[mine].agents and not logs.comments[mine].resolved
    assert [x.closed for x in logs.comments[mine].thread] == [True]  # what an agent said of it, the comment open still
    code, said, err = run(q, "comments")
    assert code == 0 and rid in said and "2 lines of .loom/comments.jsonl did not read" in said


def _at(start: float, act: Any, *args: Any, **how: Any) -> None:
    """In a process of its own: do `act` at `start`; a refusal is an answer like any other."""
    time.sleep(max(0.0, start - time.time()))
    try:
        act(*args, **how)
    except Refused:
        pass


def test_a_reply_of_the_person_s_and_an_agent_s_resolution_made_at_once_never_leave_both(q: Quilt) -> None:
    """Each in a process of its own, over and over: whichever is logged first stands and the other is refused, judged by the log itself and not by its replay."""
    spawn = multiprocessing.get_context("spawn")
    ids = [records.file_comment(q.root, "main.tex", q.now(), "0", "Check.", by="agent", to=AGENTS).id for _ in range(12)]  # fmt: skip
    start = time.time() + 2.5
    both = []
    for n, rid in enumerate(ids):
        both.append(spawn.Process(target=_at, args=(start + n * 0.05, records.reply, q.root, rid, "Wait."), kwargs={"by": PERSON}))  # fmt: skip
        both.append(spawn.Process(target=_at, args=(start + n * 0.05, records.resolve_own, q.root, rid, "Done."), kwargs={"by": "agent"}))  # fmt: skip
    for p in both:
        p.start()
    for p in both:
        p.join(60)
        assert p.exitcode == 0
    for rid in ids:
        assert len([e for e in logged(q, records.COMMENTS) if e["id"] == rid and e["event"] != "filed"]) == 1, rid


def _resolving(root: Path, rid: str, reached: Any, answered: Any) -> None:
    """An agent's process: `reached` is set as it comes to the lock, and `answered` is told why it was refused, '' where it was not."""
    real = records.door.lock

    def lock(quilt: Path) -> Any:
        reached.set()
        return real(quilt)

    records.door.lock = lock
    try:
        records.resolve_own(root, rid, "Done.", by="agent")
    except Refused as no:
        return answered.put(str(no))
    answered.put("")


def test_a_reply_logged_while_an_agent_s_process_waits_for_the_lock_wins(q: Quilt) -> None:
    rid = filed(q, "--for", "agents")
    spawn = multiprocessing.get_context("spawn")
    reached, answered = spawn.Event(), spawn.Queue()
    agent = spawn.Process(target=_resolving, args=(q.root, rid, reached, answered))
    with records.door.lock(q.root):
        agent.start()
        assert reached.wait(60)
        records.reply(q.root, rid, "Wait.", by=PERSON)
    assert "the person has written in its thread" in answered.get(timeout=60)
    agent.join(60)
    assert [e["event"] for e in logged(q, records.COMMENTS)] == ["filed", "replied"]


def test_the_list_gives_each_document_its_own_and_says_what_has_lost_its_place(tmp_path: Path) -> None:
    q = Quilt(tmp_path, PROSE, out=Build(tmp_path / "quilt", "main.tex").out)
    last = filed(q, "--for", "agents", "--quote", "has leaves", what="Trees")
    first = filed(q, "--for", "agents", "--quote", "finite and simple", what="Graphs")
    whole = filed(q, "--for", "agents", what="Lemma 1")
    (q.root / "notes").mkdir()
    save(
        q.root, "notes/a.md", "# One\n\nA walk starts at the origin, one step at a time.\n\nA second paragraph of it.\n"
    )
    on = filed(q, "--for", "agents", "--document", "notes/a.md", "--quote", "one step", what="One")
    said = run(q, "comments")[1]
    assert said.startswith("4 open comments for agents to settle:")
    assert [said.index(x) for x in (first, whole, last, on)] == sorted(said.index(x) for x in (first, whole, last, on))
    assert "  on the whole result\n" in said and f"{on}  Heading" not in said and "notes/a.md lines 3–3" in said
    assert on in run(q, "comments", "--document", "notes/a.md")[1] and first not in run(q, "comments", "--document", "notes/a.md")[1]  # fmt: skip
    save(q.root, "notes/a.md", "# One\n\nAll of it was written again, in other words.\n")
    lost = run(q, "comments", "--document", "./notes/a.md")[1]
    assert f"{on}  notes/a.md: it has lost its place, as what it stood on, a paragraph, is gone" in lost
    assert "  filed on the words:\n    one step\n" in lost
    (q.root / "notes/a.md").unlink()
    assert f"{on}  notes/a.md, which is no document of the quilt now" in run(q, "comments", "--document", "notes/a.md")[1]  # fmt: skip
    # a document another machine compiled, and not this one
    os.rename(q.out, q.out.with_name("elsewhere"))
    said = run(q, "comments", "--document", "main.tex")[1]
    assert f"{whole}  a lemma (cycle) of main.tex, which is not compiled here, so its place is not known" in said
    assert run(q, "comments", "--document", "nowhere.tex")[0] == 2


def test_listing_writes_nothing_in_the_quilt(q: Quilt) -> None:
    filed(q, "--for", "agents")
    before = {p: p.read_bytes() for p in q.root.rglob("*") if p.is_file()}
    assert CliRunner().invoke(main, ["comments", "--quilt", str(q.root)]).exit_code == 0
    assert {p: p.read_bytes() for p in q.root.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("sep", ["\u2028", "\u2029", "\x85", "\x0c", "\x1e", "\r"])
def test_words_that_hold_a_line_break_of_another_kind_are_read_back_as_they_were_filed(q: Quilt, sep: str) -> None:
    """Characters `str.splitlines` breaks at, JSON writing some as they are, stand in a log's line like any other."""
    words = f"one{sep}two"
    ids = [records.file_comment(q.root, "main.tex", q.now(), "0", words, by="agent", to=AGENTS).id for _ in range(2)]
    records.reply(q.root, ids[0], words, by="agent", to=PERSON)
    records.resolve_own(q.root, ids[1], words, by="agent")
    edit = q.suggest(new=f"an even{sep}cycle")
    records.keep(q.root, "main.tex", q.out, edit, by=PERSON)
    records.undo(q.root, edit, by=PERSON)  # which reads the journal's line
    logs = records.read(q.root)
    assert logs.problems == [] and logs.suggestions[edit].pending
    passed, done = (logs.comments[i] for i in ids)
    assert (passed.body, passed.thread[0].body, passed.agents) == (words, words, False)
    assert done.resolved and done.closing is not None and done.closing.body == words


@pytest.mark.parametrize("log", [".loom/comments.jsonl", ".loom/confirmations.jsonl", ".loom/lean.jsonl"])
def test_each_log_s_line_ends_at_a_line_feed_alone(tmp_path: Path, log: str) -> None:
    (tmp_path / ".loom").mkdir()
    records.door.append(tmp_path / log, {"event": "one\u2028two\x85three"})
    problems = [*records.read(tmp_path).problems, *confirmations.read(tmp_path)[1], *lean.read(tmp_path)[1]]
    assert [p.split(":")[0] for p in problems] == [f"{log} line 1"]


def _event(by: str, event: str, **more: Any) -> dict[str, Any]:
    return {"event": event, "time": "2026-12-15T10:00:00+00:00", "by": by, **more}


#: What the person does, or an agent does for them, on one branch of a quilt, each leaving the comment theirs.
WORDS = {
    "a reply": [_event(PERSON, "replied", body="Mine.")],
    "a pass": [_event("agent", "replied", body="Yours to judge.", **{"for": PERSON})],
    "two replies": [_event("agent", "replied", body="Hm."), _event(PERSON, "replied", body="Mine.")],
}


@pytest.mark.parametrize("words", WORDS)
@pytest.mark.parametrize("at", [0, 1, 2])
def test_a_merge_s_order_never_puts_an_agent_s_resolution_over_the_person_s_word(q: Quilt, words: str, at: int) -> None:
    """The resolution on the other branch, put before, among or after these lines: the comment is open and theirs, and says what the agent said."""
    rid, theirs = filed(q, "--for", "agents"), WORDS[words]
    lines = [*theirs[:at], _event("agent", "resolved", body="Done."), *theirs[at:]]
    for e in lines:
        records.door.append(q.root / records.COMMENTS, {"id": rid, **e})
    logs = records.read(q.root)
    c = logs.comments[rid]
    assert logs.problems == [] and records.standing(c) and not c.agents
    assert sorted(x.body for x in c.thread) == sorted([*(str(e["body"]) for e in theirs), "Done."])
    assert [i["id"] for i in listed(q)[0]] == [rid] and listed(q)[1] == []
    # an agent asked for an answer is still asked, what another said in closing it being none
    records.door.append(q.root / records.TASKS, {**_event(PERSON, "asked"), "id": "t-aaaaaaaa", "document": "main.tex", "kind": "reply", "record": rid})  # fmt: skip
    assert (records.read(q.root).answering(rid) is not None) == (words != "a pass")


def test_what_the_person_closed_stays_closed_by_them_whatever_an_agent_s_branch_says(q: Quilt) -> None:
    rid = filed(q, "--for", "agents")
    records.act(q.root, rid, "resolved", by=PERSON)
    records.door.append(q.root / records.COMMENTS, {"id": rid, **_event("agent", "resolved", body="Done.")})
    [done] = listed(q)[1]
    assert done["done"] == "resolved" and "closing" not in done
    # a comment they delete and take back is as it was, where one they reopen is theirs
    other = filed(q, "--for", "agents")
    records.act(q.root, other, "deleted", by=PERSON)
    records.act(q.root, other, "reopened", by=PERSON)
    records.act(q.root, rid, "reopened", by=PERSON)
    assert {k: c.agents for k, c in records.read(q.root).comments.items()} == {rid: False, other: True}


def test_the_person_s_reply_on_a_comment_an_agent_resolved_meanwhile_reopens_it_in_one_act(q: Quilt) -> None:
    rid = filed(q, "--for", "agents")
    records.resolve_own(q.root, rid, "Done.", by="agent", called="fixer")
    shown = drawn(serving(Served(q)))
    assert shown["comments"] == [] and {k: (c["body"], c["called"]) for k, c in shown["closed"].items()} == {rid: ("Done.", "fixer")}  # fmt: skip
    session = Served(q)
    assert record(session, "/api/reply", {"id": rid, "body": "Not yet."})[0] == 409
    code, answer = record(session, "/api/reply", {"id": rid, "body": "Not yet.", "reopen": True})
    assert code == 201 and answer["reply"]["body"] == "Not yet." and answer["task"]
    c = records.read(q.root).comments[rid]
    assert records.standing(c) and not c.agents and [x.body for x in c.thread] == ["Done.", "Not yet."]


def test_what_agents_settled_on_a_document_review_cannot_list_is_counted(q: Quilt) -> None:
    done, left = filed(q, "--for", "agents"), filed(q, "--for", "agents")
    filed(q)
    records.resolve_own(q.root, done, "Done.", by="agent")
    assert waiting.unplaced(q.root, {"main.tex": q.out})[2] == {}
    here = {"main.tex": {"agents": 1, "resolved": 1}}
    assert waiting.unplaced(q.root, {"main.tex": q.out / "none"}) == ({"main.tex": 2}, {}, here)
    assert waiting.unplaced(q.root, {}) == ({}, {"main.tex": 2}, here) and left


def test_an_empty_list_names_the_quilt_and_the_document_and_counts_what_is_elsewhere(
    q: Quilt, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Asked from a folder of the quilt, by a path from there; an empty answer is of the quilt it names."""
    assert run(q, "comments")[1] == f"No open comment is for agents to settle in {q.root.resolve()}.\n"
    (q.root / "notes").mkdir()
    save(q.root, "notes/a.md", "# A\n\nOne even cycle.\n")
    rid = filed(q, "--for", "agents")
    monkeypatch.chdir(q.root / "notes")
    done = CliRunner().invoke(main, ["comments"])
    assert done.exit_code == 0 and rid in done.output
    said = CliRunner().invoke(main, ["comments", "--document", "a.md"]).stdout
    assert (
        said
        == f"No open comment is for agents to settle on notes/a.md in {q.root.resolve()}. 1 on its other documents.\n"
    )
    assert rid in CliRunner().invoke(main, ["comments", "--document", "../main.tex"]).stdout


def test_a_document_named_in_another_case_is_the_file_the_disk_has(q: Quilt) -> None:
    if not (q.root / "Main.TEX").exists():
        pytest.skip("this disk tells the two names apart")
    rid = filed(q, "--for", "agents", "--document", "MAIN.tex")
    assert records.read(q.root).comments[rid].document == "main.tex"
    assert rid in run(q, "comments", "--document", "Main.tex")[1]
    assert "Lemma 1" in run(q, "resolve", "Main.tex:4")[1]


def test_a_log_with_a_line_that_does_not_read_never_answers_that_none_is_open(q: Quilt) -> None:
    rid = filed(q, "--for", "agents")
    log = q.root / records.COMMENTS
    log.write_text(log.read_text() * 2)  # as a merge that keeps both sides leaves it
    code, said, _ = run(q, "comments")
    assert (
        code == 0 and "No open comment" not in said and "is not all known in" in said and f"{rid} filed twice" in said
    )


def test_a_comment_s_id_or_a_document_given_where_it_does_nothing_is_refused_and_a_suggestion_is_passed_to_no_one(
    q: Quilt,
) -> None:
    rid, edit = filed(q, "--for", "agents"), q.suggest()
    code, _, err = run(q, "resolve", rid)
    assert code == 2 and f"loom comment --resolve {rid} --says" in err
    for flag in ("--resolve", "--reply"):
        code, _, err = run(q, "comment", flag, rid, "--says", "Done.", "--document", "main.tex")
        assert code == 2 and f"{flag} takes --says alone" in err
    code, said, _ = run(q, "comment", "--reply", edit, "--says", "See the proof.", "--for", "person")
    assert code == 0 and "It is theirs" not in said
    assert "It is theirs, and waits" in run(q, "comment", "--reply", rid, "--says", "Yours.", "--for", "person")[1]


#: What an agent does on the other branch of a quilt.
THEIRS = {
    "a reply": _event("agent", "replied", body="It is false.", reply="r-bbbbbbbb"),
    "a pass": _event("agent", "replied", body="It is false.", reply="r-bbbbbbbb", **{"for": PERSON}),
    "a resolution": _event("agent", "resolved", body="It is false."),
}


@pytest.mark.parametrize("theirs", THEIRS)
@pytest.mark.parametrize("at", [0, 1, 2])
def test_a_reply_the_person_took_back_is_the_one_gone_after_a_merge_whatever_the_order(
    q: Quilt, theirs: str, at: int
) -> None:
    rid = filed(q, "--for", "agents")
    mine = [_event(PERSON, "replied", body="Mine.", reply="r-aaaaaaaa"), _event(PERSON, "withdrawn", reply="r-aaaaaaaa")]  # fmt: skip
    for e in [*mine[:at], THEIRS[theirs], *mine[at:]]:
        records.door.append(q.root / records.COMMENTS, {"id": rid, **e})
    logs = records.read(q.root)
    c = logs.comments[rid]
    assert logs.problems == [] and "Mine." not in [x.body for x in c.thread]
    assert "It is false." in [x.body for x in (*c.thread, *([c.closing] if c.closing else []))]


def test_a_withdrawal_by_number_from_before_replies_had_ids_is_read_and_never_takes_another_s_reply(q: Quilt) -> None:
    def log(*events: dict[str, Any]) -> tuple[list[str], list[str]]:
        rid = filed(q, "--for", "agents")
        for e in events:
            records.door.append(q.root / records.COMMENTS, {"id": rid, **e})
        logs = records.read(q.root)
        return [x.body for x in logs.comments[rid].thread], [p.split(": ", 1)[1].replace(rid, "ID") for p in logs.problems]  # fmt: skip

    mine, back = _event(PERSON, "replied", body="Mine."), _event(PERSON, "withdrawn", reply=0)
    theirs = _event("agent", "replied", body="It is false.")
    assert log(mine, back, theirs) == (["It is false."], [])
    assert log(mine, theirs, back) == (["It is false."], [])
    stands = "withdrawn reply 0 of ID, which is another's, so it stands"
    assert log(theirs, mine, back) == (["It is false.", "Mine."], [stands])
    # a co-author's, who is the person too, by another name; and one that has an id, which no number names
    assert log({**mine, "name": "Ada"}, {**back, "name": "Bo"})[0] == ["Mine."]
    assert log({**mine, "reply": "r-aaaaaaaa"}, back)[0] == ["Mine."]


def test_a_reply_sent_again_is_filed_once_and_answered_with_what_was_filed(q: Quilt) -> None:
    """As the page does where the answer to its first Send is lost: plain, and where Send reopened a comment an agent had resolved."""
    session = Served(q)
    for reopen in (False, True):
        rid = filed(q, "--for", "agents")
        if reopen:
            records.resolve_own(q.root, rid, "Done.", by="agent")
        asked = {"id": rid, "body": "Not yet.", "reply": "r-abcdefgh", "reopen": reopen}
        first = record(session, "/api/reply", asked)
        logs = [(q.root / log).read_bytes() for log in (records.COMMENTS, records.TASKS)]
        assert (
            record(session, "/api/reply", asked) == first == record(session, "/api/reply", {**asked, "body": "Other."})
        )
        assert first[0] == 201 and first[1]["reply"]["id"] == "r-abcdefgh" and first[1]["task"]
        assert [(q.root / log).read_bytes() for log in (records.COMMENTS, records.TASKS)] == logs
    records.withdraw(q.root, rid, "r-abcdefgh", by=PERSON)
    assert record(session, "/api/reply", asked)[0] == 409
    for bad in ("r-ABCDEFGH", "r-abc", "m-abcdefgh", 3, ["r-abcdefgh"]):
        assert record(session, "/api/reply", {**asked, "reply": bad})[0] == 400
    # a merge that keeps one line twice leaves one reply, and is no problem; another line of the same id is one
    [line] = [e for e in logged(q, records.COMMENTS) if e["id"] == rid and e["event"] == "replied"]
    thread = records.read(q.root).comments[rid].thread
    records.door.append(q.root / records.COMMENTS, line)
    assert records.read(q.root).comments[rid].thread == thread and records.read(q.root).problems == []
    records.door.append(q.root / records.COMMENTS, {**line, "body": "Other."})
    assert records.read(q.root).comments[rid].thread == thread
    assert records.read(q.root).problems[-1].endswith("filed twice; the first stands")
    # an agent's command draws its own
    run(q, "comment", "--reply", rid, "--says", "Then why?")
    assert records.REPLY_ID.fullmatch(str(logged(q, records.COMMENTS)[-1]["reply"]))


@pytest.mark.parametrize("log", [records.COMMENTS, confirmations.CONFIRMATIONS, lean.LOG])
def test_a_blank_line_in_a_log_is_no_problem(tmp_path: Path, log: Path) -> None:
    (tmp_path / ".loom").mkdir()
    (tmp_path / log).write_text("\n  \n\r\n")
    assert [*records.read(tmp_path).problems, *confirmations.read(tmp_path)[1], *lean.read(tmp_path)[1]] == []


def test_a_text_that_is_not_utf_8_is_refused_with_no_traceback(q: Quilt) -> None:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    words = [sys.executable, "-m", "loom", "comment", "--quilt", str(q.root), "Lemma 1", "--says"]
    before = q.main.read_bytes()
    for given, stdin in ((b"caf\xe9", b""), (b"-", b"caf\xe9")):
        done = subprocess.run([*map(os.fsencode, words), given], input=stdin, capture_output=True, env=env)
        assert done.returncode == 2 and b"--says" in done.stderr and b"is not UTF-8" in done.stderr
        assert b"Traceback" not in done.stderr
    # over MCP half a character, which JSON can spell, is refused and the server goes on
    half = talk(q.root, calling(1, "loom_comment", what="Lemma 1", says="caf\ud800"), calling(2, "loom_comments"))
    assert "is not UTF-8" in half[0]["error"]["message"] and "result" in half[1]
    assert records.read(q.root).comments == {} and q.main.read_bytes() == before


# ---------------------------------------------------------------- documents agents may write


def test_an_agent_resolves_any_comment_on_a_document_agents_may_write_and_lists_it(plain: Quilt) -> None:
    q = plain
    own, theirs = q.comment(), filed(q)
    written = filed(q)
    records.reply(q.root, written, "Leave this to me.", by=PERSON)
    assert all(not records.read(q.root).comments[r].agents for r in (own, theirs, written))
    listing = run(q, "comments")[1]
    assert listing.startswith("3 open comments for agents to settle:") and all(
        r in listing for r in (own, theirs, written)
    )
    assert run(q, "comments", "--for", "person")[1].startswith("No open comment is for the person alone")
    code, said, err = run(q, "comment", "--resolve", own, "--says", "Fixed the bound.", "--as", "fixer")
    assert (code, said, err) == (0, f"Resolved {own}; the person reads why under Decided in loom's viewer.\n", "")
    [event] = [e for e in logged(q, records.COMMENTS) if e["event"] == "resolved"]
    assert event["by"] == "agent" and event["open"] is True and event["body"] == "Fixed the bound."
    c = records.read(q.root).comments[own]
    assert c.resolved and c.closing is not None and c.closing.by == "agent"
    # what an agent filed for the person, or the person wrote in, is as open to it here, and over MCP
    answers = talk(q.root, calling(1, "loom_comment", resolve=theirs, says="Done."), calling(2, "loom_comments"))
    assert not answers[0]["result"].get("isError") and written in answers[1]["result"]["content"][0]["text"]
    assert run(q, "comment", "--resolve", written, "--says", "Done.")[0] == 0
    # the person reopens it, their word reaching the log after: it is open again, the resolution in its thread
    records.act(q.root, own, "reopened", by=PERSON)
    assert records.standing(records.read(q.root).comments[own])


def test_a_resolution_on_a_document_agents_may_write_stands_when_the_document_is_kept_from_them_later(
    plain: Quilt,
) -> None:
    q = plain
    rid = q.comment()
    assert run(q, "comment", "--resolve", rid, "--says", "Done.")[0] == 0
    (q.root / "quilt.toml").write_text('[agents]\ndeny = ["/main.tex"]\n', encoding="utf-8")
    assert records.read(q.root).comments[rid].resolved
    again = q.comment()
    code, _, err = run(q, "comment", "--resolve", again, "--says", "Done.")
    assert code == 2 and f"{again} is the person's to resolve, since the person filed it and main.tex is kept from agents by /main.tex" in err  # fmt: skip
    assert records.standing(records.read(q.root).comments[again])


def test_an_agent_resolution_that_claims_a_document_agents_may_write_is_read_as_the_log_says_not_as_the_settings_do(
    plain: Quilt,
) -> None:
    q = plain
    rid, bare = q.comment(), q.comment()
    for r, flag in ((rid, {}), (bare, {"open": True})):
        line = {
            "id": r,
            "event": "resolved",
            "time": "2026-12-20T10:00:00+00:00",
            "by": "agent",
            "body": "Done.",
            **flag,
        }
        with (q.root / records.COMMENTS).open("a", encoding="utf-8") as log:
            log.write(json.dumps(line) + "\n")
    comments = records.read(q.root).comments
    # without the field a resolution of a comment that is not for agents is the person's to decide, as any before it was
    assert records.standing(comments[rid]) and comments[bare].resolved


def test_an_agent_discards_a_pending_suggestion_on_a_document_agents_may_write_and_the_person_reopens_it(
    plain: Quilt,
) -> None:
    q = plain
    sid, other, rid = q.suggest(), q.suggest(), q.comment()
    code, said, err = run(q, "comment", "--discard", sid, "--says", "Its old text is gone.")
    assert (code, err) == (0, "") and said == f"Discarded {sid}; the person reads why in its thread, under Decided in loom's viewer.\n"  # fmt: skip
    [event] = [e for e in logged(q, records.SUGGESTIONS) if e["event"] == "discarded"]
    assert event["by"] == "agent" and event["open"] is True
    s = records.read(q.root).suggestions[sid]
    assert s.discarded and [(r.by, r.body) for r in s.thread] == [("agent", "Its old text is gone.")]
    # what is no pending suggestion is refused, and nothing is written for it
    was = logged(q, records.SUGGESTIONS), logged(q, records.COMMENTS)
    for target, because in (
        (sid, "is discarded already"),
        (rid, "is a comment, which an agent resolves"),
        ("s-aaaaaaaa", "no such suggestion"),
    ):
        code, _, err = run(q, "comment", "--discard", target, "--says", "Again.")
        assert code == 2 and because in err, target
    assert run(q, "comment", "--discard", other, "--says", " ")[0] == 2
    for words in (["--resolve", rid], ["--reply", other], ["--for", "person"], ["Lemma 1"]):
        assert run(q, "comment", "--discard", other, *words, "--says", "x")[0] == 2
    assert (logged(q, records.SUGGESTIONS), logged(q, records.COMMENTS)) == was
    # and over MCP
    answer = talk(q.root, calling(1, "loom_comment", discard=other, says="Superseded."))[0]
    assert not answer["result"].get("isError") and records.read(q.root).suggestions[other].discarded
    # the person reopens it, and it waits for them again
    records.act(q.root, sid, "reopened", by=PERSON)
    assert records.read(q.root).suggestions[sid].pending


def test_an_agent_cannot_discard_a_suggestion_on_a_document_kept_from_agents(q: Quilt) -> None:
    sid = q.suggest()
    was = logged(q, records.SUGGESTIONS)
    code, _, err = run(q, "comment", "--discard", sid, "--says", "Stale.")
    assert code == 2 and f"{sid} is the person's to discard, since main.tex is kept from agents by /main.tex" in err
    assert logged(q, records.SUGGESTIONS) == was and records.read(q.root).suggestions[sid].pending
    # nor does a line that says an agent did, with no word that the document was open to it
    line = {"id": sid, "event": "discarded", "time": "2026-12-20T10:00:00+00:00", "by": "agent"}
    with (q.root / records.SUGGESTIONS).open("a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")
    logs = records.read(q.root)
    assert logs.suggestions[sid].pending and any("discarded by an agent" in p for p in logs.problems)
