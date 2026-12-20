"""What waits for the person (`loom.waiting`), and the person's acts on it (`records.act`, `records.ask`, `confirmations.withdraw`): one list in the paper's order, each act an event appended to its log, nothing closed listed or drawn, and the person's file untouched.

The compiles are written by hand, as `test_records.Quilt` writes them, where `tex.Build` keeps them, so `loom suggest` finds them as it finds a compile `loom serve` made.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import drawn, serving
from loom import confirmations, records, texsource, waiting
from loom.cli import main
from loom.library import store, tasks
from loom.library.node import Node
from loom.records import Refused
from loom.serve import listen
from loom.tex import Build
from test_confirmations import LEAN, MAIN, PLAIN, SOURCE, lean_ran
from test_lean import _project
from test_records import Quilt, Served
from test_serve import _get, _post


class Review(Quilt):
    """test_confirmations' document and its Lean, compiled where `loom serve` keeps it, with something of each kind waiting on it."""

    def confirm(self, i: int) -> confirmations.Confirmation:
        now = texsource.read(self.main, self.now().report, self.out / ".sources")
        return confirmations.confirm(self.root, "main.tex", self.now(), now, i, by="person")

    def listed(self) -> list[dict[str, object]]:
        return waiting.listed(self.root, {"main.tex": self.out})[0]

    def decided(self) -> list[tuple[object, ...]]:
        return [(d["kind"], d["id"], d["done"]) for d in waiting.listed(self.root, {"main.tex": self.out})[1]]

    def kinds(self) -> list[tuple[object, ...]]:
        return [(i["kind"], i["head"], i["state"]) for i in self.listed()]


@pytest.fixture
def q(tmp_path: Path) -> Review:
    q = Review(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    _project(q.root / "lean", "g", "G", LEAN)
    lean_ran(q)
    q.ids = {  # type: ignore[attr-defined]
        "agent": records.file_comment(
            q.root, "main.tex", q.now(), "1", "Why three?", quote="minimum degree three", by="agent"
        ).id,
        "mine": records.file_comment(
            q.root, "main.tex", q.now(), f"{MAIN}/0", "Say which.", quote="Its minimum degree", by="person"
        ).id,
        "gone": records.file_comment(q.root, "main.tex", q.now(), "2", "Why?", quote="at most five", by="agent").id,
        "edit": records.file_suggestion(
            q.root, "main.tex", q.now(), "1", "has a cycle", "has an even cycle", by="agent"
        ).id,
        "stale": q.suggest(0, old="no cycle", new="no cycles"),
    }
    q.confirm(MAIN)
    q.confirm(PLAIN)
    q.edit("Every finite graph", "Every graph")  # Lemma 2, which the main lemma's statement uses
    q.edit("with no cycle is", "without cycles is")  # the stale suggestion's words
    q.edit("\\begin{lemma}\\label{other}\nEvery planar graph has a vertex of degree at most five.\n\\end{lemma}\n", "")
    q.edit(
        "n minus one edges. \\lean{G.tree}\n\\end{lemma}\n\\begin{proof}\nInduct on n.",
        "n - 1 edges. \\lean{G.tree}\n\\end{lemma}\n\\begin{proof}\nInduct.\\todo{base}",
    )
    q.compile()
    return q


def test_review_lists_what_waits_in_the_paper_s_order_and_items_on_nothing_now_last(q: Review) -> None:
    before = q.main.read_bytes()
    assert q.kinds() == [
        ("suggestion", "Lemma 1", "stale"),
        ("comment", "Lemma 2", "placed"),
        ("suggestion", "Lemma 2", "placed"),
        ("confirmation", "Lemma 3", "stale"),
        ("todo", "Lemma 4", "blocked"),
        ("confirmation", "Lemma 4", "stale"),
        ("comment", "", "removed"),
    ]
    items = q.listed()
    note, edit, check, gap, plain, gone = items[1], items[2], items[3], items[4], items[5], items[6]
    assert (note["by"], note["now"], note["file"], note["lines"]) == (
        "agent",
        "minimum degree three",
        "main.tex",
        [7, 9],
    )
    assert str(note["text"])[slice(*note["span"])] == "minimum degree three"  # type: ignore[misc]
    assert (edit["old"], edit["new"], edit["record"]) == ("has a cycle", "has an even cycle", edit["id"])
    assert check["changed"] == ["Lemma 2, which it uses, changed", "Lemma 1, which Lemma 2 uses, changed"] and check["proofs"] == []  # fmt: skip
    assert check["lean"][0]["text"] == "theorem cubic : Cubic 3" and check["unready"] == ""  # type: ignore[index]
    assert gap["todos"] == [{"file": "main.tex", "line": 21, "text": "base"}] and gap["id"] == "main.tex#main.tex:17"
    assert plain["changed"] == ["its statement changed"] and plain["id"] != gap["id"]
    assert gone["gone"] == {"env": "lemma", "label": "other"} and gone["quote"] == "at most five"
    # a stale confirmation says what changed, each part as confirmed and as it stands
    assert [(p["name"], p["was"], p["now"]) for p in check["parts"]] == [  # type: ignore[attr-defined]
        (
            "Lemma 2",
            "\\label{base}\nEvery finite graph of minimum degree three has a cycle, which is no forest by Lemma~\\ref{girth}.\n",
            "\\label{base}\nEvery graph of minimum degree three has a cycle, which is no forest by Lemma~\\ref{girth}.\n",
        ),
        (
            "Lemma 1",
            "\\label{girth}\nA graph with no cycle is a forest.\n",
            "\\label{girth}\nA graph without cycles is a forest.\n",
        ),
    ]
    assert items[0]["made"] is False and items[0]["place"] == 27  # where its old words stood
    assert [p["via"] for p in check["parts"]] == ["", "Lemma 2"]  # type: ignore[index]
    assert q.main.read_bytes() == before


def test_a_stale_edit_whose_new_text_was_made_by_hand_is_said_so_and_left_to_no_agent(q: Review) -> None:
    edit = records.file_suggestion(q.root, "main.tex", q.now(), "2", "a cycle,", "an even cycle,", by="agent").id
    q.edit("A cubic graph has a cycle,", "A cubic graph has an even cycle,")
    q.compile()
    (item,) = [i for i in q.listed() if i["id"] == edit]
    assert (item["state"], item["made"]) == ("stale", True)
    with pytest.raises(Refused) as no:
        records.ask(q.root, "main.tex", q.out, edit, by="person")
    assert no.value.code == "made"
    (shown,) = [s for s in drawn(serving(Served(q)))["suggestions"] if s["id"] == edit]  # type: ignore[arg-type]
    assert shown["made"] is True


def test_each_act_is_an_event_appended_to_its_log_and_a_closed_record_is_listed_and_drawn_nowhere(q: Review) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]
    logs = {log: (q.root / log).read_text() for log in (records.COMMENTS, records.SUGGESTIONS)}
    records.act(q.root, ids["agent"], "resolved", by="person")
    records.act(q.root, ids["edit"], "discarded", by="person")
    for log, was in logs.items():
        now = (q.root / log).read_text()
        assert now.startswith(was) and [json.loads(line)["event"] for line in now[len(was) :].splitlines()] == [
            "resolved" if log == records.COMMENTS else "discarded"
        ]
    read = records.read(q.root)
    assert read.comments[ids["agent"]].resolved and read.suggestions[ids["edit"]].discarded and read.problems == []
    assert [i["id"] for i in q.listed() if i["head"] == "Lemma 2"] == []
    shown = drawn(serving(Served(q)))  # type: ignore[arg-type]
    assert ids["agent"] not in {n["id"] for n in shown["comments"]} and ids["edit"] not in {
        s["id"] for s in shown["suggestions"]
    }
    with pytest.raises(Refused) as no:
        records.keep(q.root, "main.tex", q.out, ids["edit"], by="person")
    assert no.value.code == "closed"
    for rid, event in [
        (ids["agent"], "resolved"),
        (ids["mine"], "reopened"),
        (ids["edit"], "discarded"),
        (ids["mine"], "dropped"),
        ("m-aaaaaaaa", "resolved"),
    ]:
        with pytest.raises(Refused) as no:
            records.act(q.root, rid, event, by="person")
        assert no.value.code == ("no-such-record" if rid == "m-aaaaaaaa" else "not-now")
    # what was decided lately is listed, newest first, the confirmations made with it, until taken back
    decided = [d for d in q.decided() if d[0] != "confirmation"]
    assert set(decided) == {
        ("suggestion", ids["edit"], "discarded"),
        ("comment", ids["agent"], "resolved"),
    }  # one second
    assert {d[2] for d in q.decided() if d[0] == "confirmation"} == {"confirmed"}
    records.act(q.root, ids["agent"], "reopened", by="person")
    records.act(q.root, ids["edit"], "reopened", by="person")
    assert [i["kind"] for i in q.listed() if i["head"] == "Lemma 2"] == ["comment", "suggestion"]
    assert q.main.read_bytes() == before


def test_the_person_s_own_comment_never_waits_and_a_deleted_one_is_shown_only_among_the_decisions_for_seven_days(
    q: Review,
) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]

    def shown() -> set[str]:
        return {str(n["id"]) for n in drawn(serving(Served(q)))["comments"]}  # type: ignore[arg-type]

    assert ids["mine"] not in {i["id"] for i in q.listed()} and {ids["mine"], ids["agent"]} <= shown()
    records.act(q.root, ids["agent"], "deleted", by="person")
    records.act(q.root, ids["mine"], "deleted", by="person")
    assert ids["agent"] not in {i["id"] for i in q.listed()} and not {ids["mine"], ids["agent"]} & shown()
    assert {d for d in q.decided() if d[0] == "comment"} == {
        ("comment", ids["agent"], "deleted"),
        ("comment", ids["mine"], "deleted"),
    }
    for event in ("deleted", "resolved"):
        with pytest.raises(Refused, match="deleted already"):
            records.act(q.root, ids["agent"], event, by="person")
    records.act(q.root, ids["agent"], "reopened", by="person")
    assert ids["agent"] in {i["id"] for i in q.listed()} and ids["agent"] in shown()
    # a comment deleted over seven days ago stays deleted, and is listed nowhere
    log = q.root / records.COMMENTS
    lines = log.read_text().splitlines()
    last = json.loads(lines[-2])
    assert (last["id"], last["event"]) == (ids["mine"], "deleted")
    lines[-2] = json.dumps({**last, "time": "2026-01-01T00:00:00+00:00"})
    log.write_text("\n".join(lines) + "\n")
    with pytest.raises(Refused, match="over seven days ago"):
        records.act(q.root, ids["mine"], "reopened", by="person")
    assert ("comment", ids["mine"], "deleted") not in q.decided() and ids["mine"] not in shown()
    assert q.main.read_bytes() == before


def test_an_agent_asked_to_redo_a_stale_suggestion_closes_the_task_with_its_replacement_and_a_dropped_one_reopens_it(
    q: Review,
) -> None:
    ids = q.ids  # type: ignore[attr-defined]
    with pytest.raises(Refused) as no:
        records.ask(q.root, "main.tex", q.out, ids["edit"], by="person")
    assert no.value.code == "not-stale"
    task = records.ask(q.root, "main.tex", q.out, ids["stale"], by="person")
    assert q.kinds()[0] == ("task", "Lemma 1", "stale") and q.listed()[0]["record"] == ids["stale"]
    assert (
        records.read(q.root).tasks[task].kind == "redo"
        and json.loads((q.root / records.TASKS).read_text())["by"] == "person"
    )
    with pytest.raises(Refused) as no:
        records.ask(q.root, "main.tex", q.out, ids["stale"], by="person")
    assert no.value.code == "asked"

    records.act(q.root, task, "dropped", by="person")
    assert q.kinds()[0] == ("suggestion", "Lemma 1", "stale")
    words = [
        "suggest",
        "girth",
        "--quilt",
        str(q.root),
        "--old",
        "without cycles",
        "--new",
        "with no cycles",
        "--redoes",
        ids["stale"],
    ]
    done = CliRunner().invoke(main, words)
    assert done.exit_code == 2 and "has not asked for" in done.stderr  # a dropped task closes nothing

    again = records.ask(q.root, "main.tex", q.out, ids["stale"], by="person")
    assert CliRunner().invoke(main, words).exit_code == 0
    read = records.read(q.root)
    new = next(s for s in read.suggestions.values() if s.redoes == ids["stale"])
    assert read.suggestions[ids["stale"]].redone == new.id and read.asked(ids["stale"]) is None and again in read.tasks
    assert q.kinds()[:2] == [("suggestion", "Lemma 1", "placed"), ("comment", "Lemma 2", "placed")]
    assert q.listed()[0]["id"] == new.id and new.by == "agent" and q.listed()[0]["redoes"] == ids["stale"]
    for rid, event in ((again, "dropped"), (ids["stale"], "discarded")):  # acts on what the agent's redo closed
        with pytest.raises(Refused, match="^an agent already redid this edit$") as no:
            records.act(q.root, rid, event, by="person")
        assert no.value.code == "not-now"


def test_a_reply_to_an_agent_waits_for_an_agent_in_its_record_s_place_until_an_agent_answers_in_the_thread(
    q: Review,
) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]

    def waits(rid: str) -> list[tuple[object, ...]]:
        got = [i for i in q.listed() if rid in (i["id"], i.get("record"))]
        return [(i["kind"], i.get("asks"), [r["by"] for r in i["thread"]]) for i in got]  # type: ignore[attr-defined]

    def agent(rid: str, *more: str) -> str:
        done = CliRunner().invoke(main, ["comment", "--quilt", str(q.root), "--reply", rid, "--says", "As (2) gives.", *more])  # fmt: skip
        return f"{done.exit_code} {done.output}"

    task = records.reply(q.root, ids["agent"], "Why three?", by="person")
    assert waits(ids["agent"]) == [("task", "reply", ["person"])] and records.read(q.root).tasks[task].kind == "reply"
    assert records.reply(q.root, ids["agent"], "Or four?", by="person") == ""  # one task waits already
    assert agent(ids["agent"]).startswith("0 Replied in the thread of m-")
    assert waits(ids["agent"]) == [("comment", None, ["person", "person", "agent"])]  # it waits for the person again
    with pytest.raises(Refused, match="^this task is closed$"):
        records.act(q.root, task, "dropped", by="person")
    # the person's own comment waits for them once an agent replies in it; their reply asks an agent, and a Drop of that task puts it back with them
    assert waits(ids["mine"]) == [] and agent(ids["mine"]).startswith("0 ")
    assert waits(ids["mine"]) == [("comment", None, ["agent"])]
    dropped = records.reply(q.root, ids["mine"], "Which (2)?", by="person")
    assert waits(ids["mine"]) == [("task", "reply", ["agent", "person"])]
    records.act(q.root, dropped, "dropped", by="person")
    assert waits(ids["mine"]) == [("comment", None, ["agent", "person"])] and not records.read(q.root).answering(ids["mine"])  # fmt: skip
    assert q.main.read_bytes() == before
    # a suggestion the person asks an agent about still waits to be kept or discarded, its task beside it, which a Keep closes
    asked = records.reply(q.root, ids["edit"], "Why even?", by="person")
    assert waits(ids["edit"]) == [("task", "reply", ["person"]), ("suggestion", None, ["person"])]
    records.keep(q.root, "main.tex", q.out, ids["edit"], by="person")
    assert waits(ids["edit"]) == [] and records.read(q.root).answering(ids["edit"]) is None
    with pytest.raises(Refused, match="^this edit is kept already$"):
        records.act(q.root, asked, "dropped", by="person")
    assert "is kept, so no one would read a reply" in agent(ids["edit"])
    assert agent("m-aaaaaaaa").startswith("2 ") and "no such comment or suggestion" in agent("m-aaaaaaaa")
    assert "takes --says alone" in agent(ids["agent"], "--quote", "three")
    alone = CliRunner().invoke(main, ["comment", "--quilt", str(q.root), "--says", "Why?"])
    assert alone.exit_code == 2 and "or --reply ID" in alone.output


def test_an_agent_revises_its_suggestion_in_answer_to_the_person_s_reply_which_closes_the_reply_and_retires_the_old_one(
    q: Review,
) -> None:
    ids = q.ids  # type: ignore[attr-defined]

    def revise(rid: str, what: str = "base", old: str = "has a cycle") -> tuple[int, str]:
        done = CliRunner().invoke(main, ["suggest", what, "--quilt", str(q.root), "--old", old, "--new", "contains a cycle", "--redoes", rid])  # fmt: skip
        return done.exit_code, done.output

    code, said = revise(ids["edit"])
    assert code == 2 and "has not asked for" in said and f"loom comment --reply {ids['edit']}" in said  # no reply waits
    task = records.reply(q.root, ids["edit"], "Say contains, not has.", by="person")
    assert f"--redoes {ids['edit']}" in CliRunner().invoke(main, ["tasks", "--quilt", str(q.root)]).output
    assert revise(ids["edit"])[0] == 0
    read = records.read(q.root)
    new = next(s for s in read.suggestions.values() if s.redoes == ids["edit"])
    assert read.suggestions[ids["edit"]].redone == new.id and read.answering(ids["edit"]) is None
    item = next(i for i in q.listed() if ids["edit"] in (i["id"], i.get("record"), i.get("redoes")))
    assert (item["kind"], item["id"], item["new"]) == ("suggestion", new.id, "contains a cycle")
    (card,) = [x for x in drawn(serving(Served(q)))["suggestions"] if x["id"] == new.id]  # type: ignore[arg-type]
    for shown in (item, card):  # the new one names the old, whose thread the person reads from it
        assert (shown["revises"]["id"], shown["revises"]["new"]) == (ids["edit"], "has an even cycle")
        assert [r["body"] for r in shown["revises"]["thread"]] == ["Say contains, not has."]
    assert not any(x["id"] == ids["edit"] for x in drawn(serving(Served(q)))["suggestions"])  # type: ignore[arg-type]
    with pytest.raises(Refused, match="^an agent already redid this edit$"):
        records.act(q.root, task, "dropped", by="person")
    # what cannot be revised: one revised already, one kept, one discarded, another document's, none at all
    assert "is no longer pending: the person has it redone as " + new.id in revise(ids["edit"])[1]
    records.act(q.root, ids["stale"], "discarded", by="person")
    assert "is no longer pending: the person discarded it already" in revise(ids["stale"], "girth", "is a forest")[1]
    records.reply(q.root, new.id, "Better.", by="person")
    with pytest.raises(Refused, match=f"^{new.id} is on main.tex, not other.tex$"):
        records.file_suggestion(q.root, "other.tex", q.now(), "1", "has a cycle", "x", redoes=new.id, by="agent")
    assert "loom holds no suggestion s-aaaaaaaa" in revise("s-aaaaaaaa")[1]
    records.keep(q.root, "main.tex", q.out, new.id, by="person")
    with pytest.raises(Refused, match="is no longer pending: the person kept it already$"):
        records.file_suggestion(q.root, "main.tex", q.now(), "1", "has a cycle", "x", redoes=new.id, by="agent")


def test_a_confirmation_made_by_mistake_is_withdrawn_the_one_before_standing_again_and_is_named_as_its_result_prints_now(
    q: Review,
) -> None:
    stale = next(i for i in q.listed() if i["kind"] == "confirmation")
    decided = next(d for d in waiting.listed(q.root, {"main.tex": q.out})[1] if d["id"] == stale["id"])
    was = next(c for c in confirmations.read(q.root)[0] if c.id == stale["id"]).texts["head"]
    assert decided["head"] == stale["head"] == "Lemma 3" != was
    again = q.confirm(MAIN - 1)
    assert [i for i in q.listed() if i["kind"] == "confirmation" and i["head"] == "Lemma 3"] == []
    assert again.texts["head"] == "Lemma 3" and again.texts["lean"] == {"G.cubic": "theorem cubic : Cubic 3"}
    confirmations.withdraw(q.root, again.id, by="person")
    assert next(i for i in q.listed() if i["kind"] == "confirmation")["id"] == stale["id"]
    assert json.loads((q.root / confirmations.CONFIRMATIONS).read_text().splitlines()[-1])["event"] == "withdrawn"
    with pytest.raises(Refused) as no:
        confirmations.withdraw(q.root, again.id, by="person")
    assert no.value.code == "no-such-record"


def test_the_person_acts_through_the_server_from_its_own_page_and_the_records_version_rises(q: Review) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def post(path: str, rid: str) -> tuple[int, dict[str, str]]:
        status, answer = _post(port, path, json.dumps({"document": "main.tex", "id": rid}).encode(), own)
        return status, json.loads(answer)

    try:
        listed = json.loads(_get(port, "/api/waiting")[2])
        assert listed["pdfs"]["main.tex"]["v"] == 1 and [i["kind"] for i in listed["items"]] == [
            k for k, *_ in q.kinds()
        ]
        version = session.state()["records"]
        assert post("/api/resolve", ids["agent"]) == (200, {})
        assert post("/api/discard", ids["edit"]) == (200, {})
        status, made = post("/api/redo", ids["stale"])
        assert status == 201 and post("/api/drop", made["id"]) == (200, {})
        assert post("/api/reopen", ids["agent"]) == (200, {})
        assert post("/api/discard", ids["edit"])[1]["error"] == "not-now"
        assert post("/api/delete", ids["agent"]) == (200, {})
        assert post("/api/reopen", ids["agent"]) == (200, {})
        assert post("/api/resolve", "m-aaaaaaaa")[0] == 404
        deadline = time.monotonic() + 5
        while session.state()["records"] == version and time.monotonic() < deadline:
            time.sleep(0.05)
        assert session.state()["records"] > version
        got = json.loads(_get(port, "/api/waiting")[2])["items"]
        assert [i["kind"] for i in got] == [
            "suggestion",
            "comment",
            "confirmation",
            "todo",
            "confirmation",
            "comment",
        ]
        assert q.main.read_bytes() == before
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_the_person_takes_a_reply_back_which_leaves_the_thread_and_drops_the_task_it_asked(q: Review) -> None:
    ids = q.ids  # type: ignore[attr-defined]
    first = records.reply(q.root, ids["agent"], "Why three?", by="person")
    assert records.reply(q.root, ids["agent"], "Or four?", by="person") == ""
    one, two = (r.id for r in records.read(q.root).comments[ids["agent"]].thread)
    records.withdraw(q.root, ids["agent"], two, by="person")  # the second: the first still waits for an answer
    read = records.read(q.root)
    assert [(r.id, r.body) for r in read.comments[ids["agent"]].thread] == [(one, "Why three?")]
    assert read.answering(ids["agent"]) is read.tasks[first]
    records.withdraw(
        q.root, ids["agent"], one, by="person"
    )  # the one that asked: its task is dropped, the comment back with the person
    read = records.read(q.root)
    assert read.comments[ids["agent"]].thread == () and read.tasks[first].dropped
    assert [i["kind"] for i in q.listed() if ids["agent"] in (i["id"], i.get("record"))] == ["comment"]
    before = (q.root / records.COMMENTS).read_bytes()
    records.withdraw(q.root, ids["agent"], one, by="person")  # asked again, its answer lost: taken back already
    assert (q.root / records.COMMENTS).read_bytes() == before
    for key in ("r-aaaaaaaa", "0"):  # never made, and no reply's id
        with pytest.raises(Refused, match="no such reply of yours"):
            records.withdraw(q.root, ids["agent"], key, by="person")
    records.reply(q.root, ids["agent"], "Three.", by="agent")
    [theirs] = records.read(q.root).comments[ids["agent"]].thread
    with pytest.raises(Refused, match="no such reply of yours"):
        records.withdraw(q.root, ids["agent"], theirs.id, by="person")  # an agent's
    again = records.reply(q.root, ids["agent"], "Thanks.", by="person")
    assert [r.body for r in records.read(q.root).comments[ids["agent"]].thread] == ["Three.", "Thanks."] and again
    with open(q.root / records.COMMENTS, "a") as log:
        log.write(
            json.dumps({"id": ids["agent"], "event": "withdrawn", "time": "t", "by": "person", "reply": 9}) + "\n"
        )
    assert (
        records.read(q.root)
        .problems[-1]
        .endswith("withdrawn reply 9 of " + ids["agent"] + ", which stands in no thread")
    )


def test_the_person_replies_through_the_server_and_the_card_shows_the_thread_and_the_task_it_asked(q: Review) -> None:
    ids = q.ids  # type: ignore[attr-defined]
    session = serving(Served(q))
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(body: dict[str, str]) -> tuple[int, dict[str, str]]:
        status, answer = _post(port, "/api/reply", json.dumps(body).encode(), f"http://127.0.0.1:{port}")
        return status, json.loads(answer)

    try:
        status, made = post({"id": ids["agent"], "body": "Why three?"})
        assert status == 201 and made["task"] in records.read(q.root).tasks
        status, said = post({"id": ids["mine"], "body": "A note to self."})
        assert (status, said["task"], said["reply"]["by"], said["reply"]["body"]) == (
            201,
            None,
            "person",
            "A note to self.",
        )
        assert post({"id": ids["agent"], "body": " "})[1]["error"] == "says-nothing"
        assert post({"id": ids["agent"]})[0] == 400 and post({"id": "m-aaaaaaaa", "body": "?"})[0] == 404
        key = said["reply"]["id"]
        back = _post(
            port, "/api/unreply", json.dumps({"id": ids["mine"], "reply": key}).encode(), f"http://127.0.0.1:{port}"
        )
        assert back[0] == 200 and records.read(q.root).comments[ids["mine"]].thread == ()
        shown = {n["id"]: n for n in json.loads(_get(port, "/api/records?document=main.tex")[2])["comments"]}
        said = shown[ids["agent"]]["thread"]
        assert [(r["by"], r["body"]) for r in said] == [("person", "Why three?")] and set(said[0]) == {"by", "time", "body", "name", "id", "called", "closed", "client"}  # fmt: skip
        assert shown[ids["agent"]]["answering"] == made["task"] and shown[ids["mine"]]["answering"] is None
    finally:
        server.shutdown()
        server.server_close()


def test_a_library_task_waits_for_an_agent_last_naming_its_work_until_dropped(q: Review) -> None:
    ref = Node("q-0001-ref", "reference", "@article{Smi24,\n  author = {Smith, Jane},\n  title = {Widgets},\n  date = {2024-03-01},\n}\n")  # fmt: skip
    store.write(q.root, [ref, Node("q-0002", "lemma", number="2.1", source=ref.id)], how="stub", by="loom")
    asked = tasks.ask(q.root, "stubs", ref.id, by="person")
    last = q.listed()[-1]
    assert (last["kind"], last["id"], last["asks"], last["state"], last["at"]) == ("task", asked, "stubs", "open", None)
    assert last["work"] == {"id": ref.id, "key": "Smi24", "title": "Widgets", "author": "Smith, Jane", "year": "2024"}
    records.act(q.root, asked, "dropped", by="person")
    assert all(i["id"] != asked for i in q.listed())


def test_a_suggestion_kept_with_the_person_s_edit_is_listed_under_decided_with_their_text_beside_the_agent_s(
    q: Review,
) -> None:
    ids = q.ids  # type: ignore[attr-defined]
    records.keep(q.root, "main.tex", q.out, ids["edit"], by="person", new="has an odd cycle")
    (kept,) = (d for d in waiting.listed(q.root, {"main.tex": q.out})[1] if d["id"] == ids["edit"])
    assert (kept["done"], kept["new"], kept["edited"]) == ("kept", "has an even cycle", "has an odd cycle")
