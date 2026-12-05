"""The person's confirmations of a library node, pinned by hash and stale once what they pin changes; and the tasks asking an agent to digest a work or read its stubs, done by what they produce."""

from __future__ import annotations

from pathlib import Path

import pytest

from loom import records
from loom.library import confirm, store, tasks
from loom.library.node import Node

REF = Node("q-0001-ref", "reference", "@article{Smi24,\n  title = {Widgets},\n}\n")
DEF = Node("q-0002", "definition", "A widget is compact.\n", number="1.1", source=REF.id)
LEMMA = Node("q-0003", "lemma", "Every widget (\\ref{q-0002}) is bounded.\n", number="1.2", source=REF.id, uses=("q-0002",))  # fmt: skip
STUB = Node("q-0004", "lemma", number="2.1", source=REF.id)


def _library(quilt: Path) -> None:
    store.write(quilt, [REF, DEF, STUB], how="extracted", by="loom")
    store.write(quilt, [LEMMA], how="transcribed", by="agent")


def test_a_transcribed_node_s_match_goes_stale_when_its_text_changes(tmp_path: Path) -> None:
    _library(tmp_path)
    lib = store.load(tmp_path)
    assert confirm.standing(tmp_path, lib, DEF.id)["matches"].state == "extracted"
    with pytest.raises(records.Refused, match="matches on its own"):
        confirm.confirm(tmp_path, DEF.id, "matches", by="person")
    with pytest.raises(records.Refused, match="stub"):
        confirm.confirm(tmp_path, STUB.id, "matches", by="person")
    assert confirm.standing(tmp_path, lib, LEMMA.id)["matches"].state == "unconfirmed"
    made = confirm.confirm(tmp_path, LEMMA.id, "matches", by="person")
    assert confirm.standing(tmp_path, lib, LEMMA.id)["matches"] == confirm.Standing("confirmed", made)
    store.write(tmp_path, [Node(**{**vars(LEMMA), "body": "Every widget (\\ref{q-0002}) is finite.\n"})], how="transcribed", by="agent")  # fmt: skip
    stale = confirm.standing(tmp_path, store.load(tmp_path), LEMMA.id)["matches"]
    assert (stale.state, stale.changed) == ("stale", ("q-0003 itself",))
    confirm.withdraw(tmp_path, made.id, by="person")
    assert confirm.standing(tmp_path, store.load(tmp_path), LEMMA.id)["matches"].state == "unconfirmed"


def test_a_lean_confirmation_pins_what_the_statement_uses_and_its_declarations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _library(tmp_path)
    rows = {"Widget.bounded": "sha256:a"}
    monkeypatch.setattr(confirm, "_rows", lambda quilt: dict(rows))
    with pytest.raises(records.Refused, match="has not read Widget.other"):
        confirm.confirm(tmp_path, LEMMA.id, "lean", by="person", decls=("Widget.other",))
    confirm.confirm(tmp_path, LEMMA.id, "lean", by="person", decls=("Widget.bounded",))
    assert confirm.standing(tmp_path, store.load(tmp_path), LEMMA.id)["lean"].state == "confirmed"
    store.write(tmp_path, [Node(**{**vars(DEF), "body": "A widget is closed.\n"})], how="extracted", by="loom")
    rows["Widget.bounded"] = "sha256:b"
    stale = confirm.standing(tmp_path, store.load(tmp_path), LEMMA.id)["lean"]
    assert stale.changed == ("q-0002, which it uses", "the Lean Widget.bounded")


def test_an_agent_is_asked_to_digest_a_work_or_read_its_stubs_and_the_task_closes_by_what_it_produced(
    tmp_path: Path,
) -> None:
    _library(tmp_path)
    digest = tasks.ask(tmp_path, "digest", REF.id, by="person")
    stubs = tasks.ask(tmp_path, "stubs", REF.id, by="person")
    with pytest.raises(records.Refused, match="asked this already"):
        tasks.ask(tmp_path, "digest", REF.id, by="person")
    assert [(t.id, s) for t, s in tasks.standing(tmp_path)] == [(digest, "open"), (stubs, "open")]
    store.log(tmp_path, "digested", "agent", work=REF.id, scope="used", written=[], waiting={})
    store.write(tmp_path, [Node(**{**vars(STUB), "body": "Read.\n"})], how="extracted", by="loom")
    assert [s for _, s in tasks.standing(tmp_path)] == ["done", "done"]
    again = tasks.ask(tmp_path, "digest", REF.id, by="person")
    records.act(tmp_path, again, "dropped", by="person")
    assert tasks.standing(tmp_path)[-1][1] == "dropped"
    with pytest.raises(records.Refused, match="no stub"):
        tasks.ask(tmp_path, "stubs", REF.id, by="person")
