"""What waits for the person (`loom.waiting`), and the person's acts on it (`records.act`, `records.ask`, `checks.discard`): one list in the paper's order, each act an event appended to its log, nothing closed listed or drawn, and the person's file untouched.

The compiles are written by hand, as `test_records.Quilt` writes them, where `tex.Build` keeps them, so `loom suggest` finds them as it finds a compile `loom serve` made.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from loom import checks, records, serve, texsource, waiting
from loom.cli import main
from loom.records import Refused
from loom.serve import Session, listen
from loom.tex import Build
from test_checks import MAIN, PLAIN, SOURCE
from test_records import Quilt, Served
from test_serve import _get, _post


class Review(Quilt):
    """test_checks' document, compiled where `loom serve` keeps it, with something of each kind waiting on it."""

    def check(self, i: int) -> checks.Check:
        now = texsource.read(self.main, self.now().report, self.out / ".sources")
        return checks.check(self.root, "main.tex", self.now(), now, i, by="person")

    def listed(self) -> list[dict[str, object]]:
        return waiting.listed(self.root, "main.tex", self.out)[0]

    def decided(self) -> list[tuple[object, ...]]:
        return [(d["kind"], d["id"], d["done"]) for d in waiting.listed(self.root, "main.tex", self.out)[1]]

    def kinds(self) -> list[tuple[object, ...]]:
        return [(i["kind"], i["head"], i["state"]) for i in self.listed()]


@pytest.fixture
def q(tmp_path: Path) -> Review:
    q = Review(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    q.ids = {  # type: ignore[attr-defined]
        "agent": records.file_note(
            q.root, "main.tex", q.now(), "1", "Why three?", quote="minimum degree three", by="agent"
        ).id,
        "mine": records.file_note(
            q.root, "main.tex", q.now(), f"{MAIN}/0", "Say which.", quote="Its minimum degree", by="person"
        ).id,
        "gone": q.note(2, quote="at most five"),
        "edit": records.file_suggestion(
            q.root, "main.tex", q.now(), "1", "has a cycle", "has an even cycle", by="agent"
        ).id,
        "stale": q.suggest(0, old="no cycle", new="no cycles"),
    }
    q.check(MAIN)
    q.check(PLAIN)
    q.edit("Every finite graph", "Every graph")  # Lemma 2, which the main lemma uses
    q.edit("with no cycle is", "without cycles is")  # the stale suggestion's words
    q.edit("\\begin{lemma}\\label{other}\nEvery planar graph has a vertex of degree at most five.\n\\end{lemma}\n", "")
    q.edit(
        "n minus one edges.\n\\end{lemma}\n\\begin{proof}\nInduct on n.",
        "n - 1 edges.\n\\end{lemma}\n\\begin{proof}\nInduct.\\todo{base}",
    )
    q.compile()
    return q


def test_review_lists_what_waits_in_the_paper_s_order_and_items_on_nothing_now_last(q: Review) -> None:
    before = q.main.read_bytes()
    assert q.kinds() == [
        ("suggestion", "Lemma 1", "stale"),
        ("note", "Lemma 2", "placed"),
        ("suggestion", "Lemma 2", "placed"),
        ("check", "Lemma 3", "stale"),
        ("note", "the proof of Lemma 3", "placed"),
        ("gap", "Lemma 4", "blocked"),
        ("note", "", "removed"),
        ("check", "Lemma 5", "lost"),
    ]
    items = q.listed()
    note, edit, check, gap, gone = items[1], items[2], items[3], items[5], items[6]
    assert (note["by"], note["now"], note["file"], note["lines"]) == (
        "agent",
        "minimum degree three",
        "main.tex",
        [7, 9],
    )
    assert str(note["text"])[slice(*note["span"])] == "minimum degree three"  # type: ignore[misc]
    assert (edit["old"], edit["new"], edit["record"]) == ("has a cycle", "has an even cycle", edit["id"])
    assert check["changed"] == ["Lemma 2, which it uses, changed", "Lemma 1, which it uses, changed"] and check[
        "proofs"
    ] == ["\nIts minimum degree is three, so Lemma~\\ref{base} applies.\n"]
    assert gap["gaps"] == [{"file": "main.tex", "line": 20, "text": "base"}] and gap["id"] == "main.tex:16"
    assert gone["gone"] == {"env": "lemma", "label": "other"} and gone["quote"] == "at most five"
    # a stale check says what changed, each part as checked and as it stands; a lost one what it was
    assert [(p["part"], p["was"], p["now"]) for p in check["parts"]] == [  # type: ignore[attr-defined]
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
    lost = items[7]
    assert (lost["head"], lost["text"], lost["proofs"]) == (
        "Lemma 5",
        "\nA tree on n vertices has n minus one edges.\n",
        ["\nInduct on n.\n"],
    )
    assert items[0]["made"] is False and items[0]["place"] == 27  # where its old words stood
    assert q.main.read_bytes() == before


def test_a_stale_edit_whose_new_text_was_made_by_hand_is_said_so_and_left_to_no_agent(q: Review) -> None:
    edit = records.file_suggestion(q.root, "main.tex", q.now(), "2", "a cycle.", "an even cycle.", by="agent").id
    q.edit("A cubic graph has a cycle.", "A cubic graph has an even cycle.")
    q.compile()
    (item,) = [i for i in q.listed() if i["id"] == edit]
    assert (item["state"], item["made"]) == ("stale", True)
    with pytest.raises(Refused) as no:
        records.ask(q.root, "main.tex", q.out, edit, by="person")
    assert no.value.code == "made"
    (shown,) = [s for s in serve.shown(Session(Served(q)))["suggestions"] if s["id"] == edit]  # type: ignore[arg-type]
    assert shown["made"] is True


def test_each_act_is_an_event_appended_to_its_log_and_a_closed_record_is_listed_and_drawn_nowhere(q: Review) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]
    logs = {log: (q.root / log).read_text() for log in (records.NOTES, records.SUGGESTIONS)}
    records.act(q.root, ids["agent"], "resolved", by="person")
    records.act(q.root, ids["edit"], "discarded", by="person")
    for log, was in logs.items():
        now = (q.root / log).read_text()
        assert now.startswith(was) and [json.loads(line)["event"] for line in now[len(was) :].splitlines()] == [
            "resolved" if log == records.NOTES else "discarded"
        ]
    read = records.read(q.root)
    assert read.notes[ids["agent"]].resolved and read.suggestions[ids["edit"]].discarded and read.problems == []
    assert [i["id"] for i in q.listed() if i["head"] == "Lemma 2"] == []
    shown = serve.shown(Session(Served(q)))  # type: ignore[arg-type]
    assert ids["agent"] not in {n["id"] for n in shown["notes"]} and ids["edit"] not in {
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
        ("n-aaaaaaaa", "resolved"),
    ]:
        with pytest.raises(Refused) as no:
            records.act(q.root, rid, event, by="person")
        assert no.value.code == ("no-such-record" if rid == "n-aaaaaaaa" else "not-now")
    # what was decided lately is listed, newest first, the checks made with it, until taken back
    decided = [d for d in q.decided() if d[0] != "check"]
    assert set(decided) == {("suggestion", ids["edit"], "discarded"), ("note", ids["agent"], "resolved")}  # one second
    assert {d[2] for d in q.decided() if d[0] == "check"} == {"checked"}
    records.act(q.root, ids["agent"], "reopened", by="person")
    records.act(q.root, ids["edit"], "reopened", by="person")
    assert [i["kind"] for i in q.listed() if i["head"] == "Lemma 2"] == ["note", "suggestion"]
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
    assert q.kinds()[:2] == [("suggestion", "Lemma 1", "placed"), ("note", "Lemma 2", "placed")]
    assert q.listed()[0]["id"] == new.id and new.by == "agent" and q.listed()[0]["redoes"] == ids["stale"]
    for rid, event in ((again, "dropped"), (ids["stale"], "discarded")):  # acts on what the agent's redo closed
        with pytest.raises(Refused, match="^an agent already redid this edit$") as no:
            records.act(q.root, rid, event, by="person")
        assert no.value.code == "not-now"


def test_a_lost_check_alone_is_discarded_and_then_read_no_more(q: Review) -> None:
    now = texsource.read(q.main, q.now().report, q.out / ".sources")
    found, lost = checks.standings(q.root, "main.tex", now, q.now().report)
    with pytest.raises(Refused) as no:
        held = found[MAIN - 1].check  # the main lemma, now third
        checks.discard(q.root, "main.tex", now, q.now().report, held.id if held else "", by="person")
    assert no.value.code == "not-lost" and "stands on a result again" in str(no.value)
    checks.discard(q.root, "main.tex", now, q.now().report, lost[0].id, by="person")
    with pytest.raises(Refused, match="^this check is discarded already;"):  # pressed twice
        checks.discard(q.root, "main.tex", now, q.now().report, lost[0].id, by="person")
    assert checks.standings(q.root, "main.tex", now, q.now().report)[1] == [] and checks.read(q.root)[1] == []
    assert lost[0].id not in {c.id for c in checks.read(q.root)[0]} and q.kinds()[-1] == ("note", "", "removed")


def test_a_discarded_check_is_decided_and_reopened_and_a_decided_check_is_named_as_its_result_prints_now(
    q: Review,
) -> None:
    now = texsource.read(q.main, q.now().report, q.out / ".sources")
    lost = checks.standings(q.root, "main.tex", now, q.now().report)[1][0]
    checks.discard(q.root, "main.tex", now, q.now().report, lost.id, by="person")
    assert ("check", lost.id, "discarded") in q.decided()
    checks.reopen(q.root, lost.id, by="person")
    assert ("check", lost.id, "discarded") not in q.decided()
    assert [(i["id"], i["state"]) for i in q.listed() if i["kind"] == "check"][-1] == (lost.id, "lost")
    with pytest.raises(Refused) as no:
        checks.reopen(q.root, lost.id, by="person")
    assert no.value.code == "not-now" and lost.id not in str(no.value)
    stale = next(i for i in q.listed() if i["kind"] == "check" and i["state"] == "stale")
    decided = next(d for d in waiting.listed(q.root, "main.tex", q.out)[1] if d["id"] == stale["id"])
    assert (
        decided["head"] == stale["head"] != next(c for c in checks.read(q.root)[0] if c.id == stale["id"]).texts["head"]
    )


def test_a_check_made_by_mistake_is_withdrawn_and_the_one_before_it_stands_again(q: Review) -> None:
    stale = next(i for i in q.listed() if i["kind"] == "check")
    again = q.check(MAIN - 1)
    assert [i for i in q.listed() if i["kind"] == "check" and i["state"] == "stale"] == []
    assert again.texts["head"] == "Lemma 3" and "Its minimum degree" in again.texts["proof"]
    checks.withdraw(q.root, again.id, by="person")
    assert next(i for i in q.listed() if i["kind"] == "check")["id"] == stale["id"]
    assert json.loads((q.root / checks.CHECKS).read_text().splitlines()[-1])["event"] == "withdrawn"
    with pytest.raises(Refused) as no:
        checks.withdraw(q.root, again.id, by="person")
    assert no.value.code == "no-such-record"


def test_the_person_acts_through_the_server_from_its_own_page_and_the_records_version_rises(q: Review) -> None:
    ids, before = q.ids, q.main.read_bytes()  # type: ignore[attr-defined]
    session = Session(Served(q), poll=0.05, look=0.05)  # type: ignore[arg-type]
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def post(path: str, rid: str) -> tuple[int, dict[str, str]]:
        status, answer = _post(port, path, json.dumps({"id": rid}).encode(), own)
        return status, json.loads(answer)

    try:
        listed = json.loads(_get(port, "/api/waiting")[2])
        assert listed["pdf"] == 1 and [i["kind"] for i in listed["items"]] == [k for k, *_ in q.kinds()]
        lost = listed["items"][-1]["id"]
        version = session.state()["records"]
        assert post("/api/resolve", ids["agent"]) == (200, {})
        assert post("/api/discard", ids["edit"]) == (200, {})
        assert post("/api/discard", lost) == (200, {})
        status, made = post("/api/redo", ids["stale"])
        assert status == 201 and post("/api/drop", made["id"]) == (200, {})
        assert post("/api/reopen", ids["agent"]) == (200, {})
        assert post("/api/discard", ids["edit"])[1]["error"] == "not-now"
        assert post("/api/resolve", "n-aaaaaaaa")[0] == 404
        deadline = time.monotonic() + 5
        while session.state()["records"] == version and time.monotonic() < deadline:
            time.sleep(0.05)
        assert session.state()["records"] > version
        got = json.loads(_get(port, "/api/waiting")[2])["items"]
        assert [i["kind"] for i in got] == ["suggestion", "note", "check", "note", "gap", "note"]
        assert q.main.read_bytes() == before
    finally:
        server.shutdown()
        server.server_close()
        session.stop()
