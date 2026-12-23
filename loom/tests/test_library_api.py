"""What `loom serve` answers for the Library view under `/api/library`: the works, a work's results, a node with its neighbours and confirmations, a search, a work's kept PDF; and the person's acts on them, posted from the viewer's own page alone."""

from __future__ import annotations

import http.client
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from loom import records
from loom.library import api, find, store, tasks
from loom.library.node import Node
from loom.serve import Session, listen

REF = Node("q-0001-ref", "reference", "@article{Smi24,\n  author = {Smith, Jane},\n  title = {Widgets},\n  year = {2024},\n  eprint = {2401.01234},\n}\n")  # fmt: skip
DEF = Node("q-0002", "definition", "A widget is compact.\n", number="1.1", source=REF.id, pages="1")
LEMMA = Node("q-0003", "lemma", "Every widget (\\ref{q-0002}) is bounded.\n", number="1.2", source=REF.id, uses=("q-0002",))  # fmt: skip
STUB = Node("q-0004", "lemma", number="1.10", source=REF.id)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[int, Path, Session]]:
    """A quilt of notes with a library, served on a free port."""
    quilt = tmp_path / "q"
    quilt.mkdir()
    (quilt / "paper.pdf").write_bytes(b"%PDF-1.5\nwidgets\n")
    store.write(quilt, [REF, DEF, STUB], how="extracted", by="loom")
    store.write(quilt, [LEMMA], how="transcribed", by="agent")
    session = Session(quilt, poll=0.05, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], quilt, session
    server.shutdown()
    server.server_close()
    session.stop()


def _ask(port: int, method: str, path: str, body: dict[str, Any] | None = None, site: str = "same-origin") -> tuple[int, Any]:  # fmt: skip
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": site}
    conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res.status, json.loads(data) if res.getheader("Content-Type") == "application/json" else data


def test_the_works_a_work_s_results_and_a_node_with_its_neighbours_are_served(served: tuple[int, Path, Session]) -> None:  # fmt: skip
    port, _, _ = served
    status, got = _ask(port, "GET", "/api/library")
    assert status == 200 and got["fetch"] is True and got["tasks"] == [] and got["cited"] == []
    (work,) = got["works"]
    assert not work["removable"] and work["removal_reason"] == "source"
    assert (work["key"], work["authors"], work["year"], work["arxiv"], work["results"], work["stubs"], work["pdf"]) == ("Smi24", "Smith, Jane", "2024", "2401.01234", 3, 1, None)  # fmt: skip
    status, got = _ask(port, "GET", "/api/library/work?id=q-0001-ref")
    assert [(n["number"], n["stub"], n.get("matches")) for n in got["nodes"]] == [("1.1", False, "extracted"), ("1.2", False, "unconfirmed"), ("1.10", True, None)]  # fmt: skip
    # a work with no PDF its digest's compile made has no places on one
    assert got["block"] is None and not any("start" in n for n in got["nodes"])
    status, got = _ask(port, "GET", "/api/library/node?id=q-0003")
    assert (got["head"], got["made"], got["file"]) == (
        "Lemma 1.2 of Smi24",
        "transcribed",
        ".loom/library/nodes/q-0003.tex",
    )
    assert got["neighbours"]["uses"] == [{"id": "q-0002", "head": "Definition 1.1 of Smi24", "stub": False, "work": REF.id, "number": "1.1"}]  # fmt: skip
    assert got["confirmations"]["matches"]["state"] == "unconfirmed" and got["hash"].startswith("sha256:")
    assert _ask(port, "GET", "/api/library/node?id=q-9999")[0] == 404
    status, got = _ask(port, "GET", "/api/library/search?q=bounded")
    assert [h["id"] for h in got["hits"]] == ["q-0003"]


def test_the_state_tells_a_change_to_the_library_from_a_comment(served: tuple[int, Path, Session]) -> None:
    port, quilt, session = served
    was, deadline = session.state(), time.monotonic() + 5
    while session.state()["records"] == was["records"] and time.monotonic() < deadline:
        with (quilt / records.COMMENTS).open("a", encoding="utf-8") as log:
            log.write("\n")
        time.sleep(0.1)
    assert session.state()["records"] > was["records"]
    assert session.state()["library"] == was["library"]
    assert _ask(port, "POST", "/api/library/attach", {"work": REF.id, "path": "paper.pdf"})[0] == 200
    while session.state()["library"] == was["library"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.state()["library"] > was["library"]


def test_the_person_confirms_a_node_attaches_a_pdf_and_asks_an_agent_from_the_viewer_s_page_alone(
    served: tuple[int, Path, Session],
) -> None:
    port, quilt, session = served
    assert (
        _ask(port, "POST", "/api/library/confirm", {"node": "q-0003", "kind": "matches"}, site="cross-site")[0] == 403
    )
    before = session.state()["records"]
    status, made = _ask(port, "POST", "/api/library/confirm", {"node": "q-0003", "kind": "matches"})
    assert status == 201
    status, said = _ask(port, "POST", "/api/library/confirm", {"node": "q-0002", "kind": "matches"})
    assert (status, said["error"]) == (409, "extracted")
    deadline = time.monotonic() + 5
    while session.state()["records"] == before and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.state()["records"] > before
    got = _ask(port, "GET", "/api/library/node?id=q-0003")[1]["confirmations"]["matches"]
    assert (got["state"], got["id"], got["lean"]) == ("confirmed", made["id"], [])
    assert _ask(port, "POST", "/api/library/attach", {"work": REF.id, "path": "paper.pdf"})[0] == 200
    assert _ask(port, "GET", "/api/library")[1]["works"][0]["pdf"] == store.load(quilt).nodes[REF.id].pdf
    status, pdf = _ask(port, "GET", "/api/library/pdf?id=q-0001-ref")
    assert status == 200 and pdf == b"%PDF-1.5\nwidgets\n"
    status, asked = _ask(port, "POST", "/api/library/ask", {"kind": "stubs", "work": REF.id})
    assert status == 201 and _ask(port, "GET", "/api/library")[1]["tasks"][0]["id"] == asked["id"]
    assert _ask(port, "POST", "/api/library/digest", {"scope": "used"})[0] == 400


def test_the_works_the_document_cites_are_named_by_their_reference(
    served: tuple[int, Path, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    port, quilt, _ = served
    cites = [
        ("a.tex", "a.tex", 3, LEMMA),
        ("a.tex", "a.tex", 9, REF),
        ("a.tex", "a.tex", 12, STUB),
        ("b.tex", "b.tex", 14, STUB),
    ]
    monkeypatch.setattr(api, "_rests", lambda quilt, lib: cites)
    store.write(quilt, [Node("q-0005-ref", "reference", "@online{Rom22,\n  date = {2022-07-04},\n}\n")], how="gathered", by="loom")  # fmt: skip
    store.write(quilt, [Node("q-0006-ref", "reference", "@misc{bf,\n  note = {K. Behrend, The cone.},\n}\n")], how="extracted", by="loom")  # fmt: skip
    got = _ask(port, "GET", "/api/library")[1]
    # biblatex's date gives the year where no year is written; a work a digest made from a paper's bibliography says so, titled by its note
    assert [w["removal_reason"] for w in got["works"]] == ["cited", "origin", "origin"]
    assert got["cited"] == [REF.id] and [w["year"] for w in got["works"]] == ["2024", "2022", ""]
    assert [(w["title"], w["cited_by_work"]) for w in got["works"][1:]] == [("", False), ("K. Behrend, The cone.", True)]  # fmt: skip
    # of the results the document cites, those not read, each once however often it is cited
    assert [w["cited_unread"] for w in got["works"]] == [1, 0, 0]


def test_a_link_or_a_new_task_prevents_deletion_even_after_the_list_was_read(served: tuple[int, Path, Session]) -> None:
    port, quilt, _ = served
    one = Node("q-0005-ref", "reference", "@misc{one, title={One}}")
    two = Node("q-0006-ref", "reference", "@misc{two, title={Two}}")
    store.write(quilt, [one, two], how="added", by="person")

    def reasons() -> list[str]:
        return [w["removal_reason"] for w in _ask(port, "GET", "/api/library")[1]["works"]]

    assert reasons() == ["source", "", ""]
    store.write(quilt, [Node("q-0007", "lemma", source=REF.id, number="7", mentions=(one.id,))], how="stub", by="loom")
    tasks.ask(quilt, "digest", two.id, by="person")
    for w in (one, two):
        assert _ask(port, "POST", "/api/library/remove", {"work": w.id})[0] == 409
    assert reasons() == ["source", "linked", "task"]


def test_each_citation_names_the_result_or_proof_of_the_document_it_stands_in(monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    proof = SimpleNamespace(file="main.tex", begin=20, end=30)
    head = SimpleNamespace(printed="Lemma 3.2", note="(Obstruction theory)")
    lemma = SimpleNamespace(file="main.tex", begin=10, end=14, proofs=[proof], report=head, env="lemma")
    monkeypatch.setattr(api.texsource, "read", lambda main, report, sources: [lemma])
    monkeypatch.setattr(api.texreport, "read", lambda path: None)
    lib = store.Library({n.id: n for n in (REF, DEF, LEMMA, STUB)}, {}, [])
    rests = [
        ("main.tex", "main.tex", 12, LEMMA),
        ("main.tex", "./main.tex", 25, STUB),
        ("main.tex", "main.tex", 40, DEF),
    ]
    got = api._within(Path("q"), rests, lib)
    # the head and its note apart, for the viewer to set the note as a title, its own parentheses kept once
    lemma32 = {"result": "Lemma 3.2", "note": "(Obstruction theory)"}
    assert {x["document"] for x in got} == {"main.tex"} and [x["within"] for x in got] == [
        {**lemma32, "proof": False},
        {**lemma32, "proof": True},
        None,
    ]


def test_a_pdf_dropped_on_a_work_is_kept_as_its_pdf_and_anything_else_is_refused(
    served: tuple[int, Path, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    port, quilt, _ = served

    def drop(data: bytes, work: str = REF.id, site: str = "same-origin") -> tuple[int, Any]:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        headers = {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": site, "Content-Type": "application/pdf"}  # fmt: skip
        conn.request("POST", f"/api/library/drop?work={work}", body=data, headers=headers)
        res = conn.getresponse()
        body = res.read()
        got = json.loads(body) if body else None
        conn.close()
        return res.status, got

    assert drop(b"%PDF-1.5\nwidgets\n", site="cross-site")[0] == 403
    status, made = drop(b"%PDF-1.5\nwidgets\n")
    assert status == 200 and store.load(quilt).nodes[REF.id].pdf == made["hash"]
    assert store.document(quilt, made["hash"], ".pdf").read_bytes() == b"%PDF-1.5\nwidgets\n"
    assert drop(b"<html>not a paper</html>") == (409, {"error": "not-pdf", "message": "this file is no PDF"})
    assert drop(b"%PDF-1.5\n", work="q-9999-ref")[1]["error"] == "no-such-work"
    with pytest.raises(records.Refused, match="no PDF"):  # a file of the quilt named .pdf is checked alike
        api._pdf(b"GIF89a")
    # a work whose marks stand on the PDF its digest compiled keeps it unless Replace is said, and Undo puts it back
    kept = store.load(quilt).nodes[REF.id].pdf
    monkeypatch.setattr(api.digest, "placed", lambda lib, ref: ((), {"q-0002": object()}))
    assert drop(b"%PDF-1.7\nother\n")[1]["error"] == "unplaces" and store.load(quilt).nodes[REF.id].pdf == kept
    status, made = drop(b"%PDF-1.7\nother\n", work=f"{REF.id}&replace=1")
    assert status == 200 and made["was"] == kept and store.load(quilt).nodes[REF.id].pdf == made["hash"]
    assert _ask(port, "POST", "/api/library/restore", {"work": REF.id, "pdf": kept})[1]["hash"] == kept
    assert store.load(quilt).nodes[REF.id].pdf == kept
    monkeypatch.setattr(api, "LARGEST", 8)
    assert drop(b"%PDF-1.5\nwidgets\n") == (413, {"error": "too-large"})


def test_digesting_what_the_document_cites_reads_the_results_it_cites_and_has_not_read(
    served: tuple[int, Path, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    port, _, _ = served
    monkeypatch.setattr(
        api,
        "_rests",
        lambda quilt, lib: [("a.tex", "a.tex", 3, STUB), ("b.tex", "b.tex", 4, STUB), ("a.tex", "a.tex", 4, LEMMA)],
    )
    seen: dict[str, Any] = {}
    monkeypatch.setattr(api.digest, "digest", lambda quilt, work, **kw: (seen.update(kw), api.digest.Digested(work))[1])
    assert _ask(port, "POST", "/api/library/digest", {"work": REF.id, "scope": "cited"})[0] == 200
    assert (seen["scope"], seen["chosen"]) == ("chosen", (STUB.id,))
    _ask(port, "POST", "/api/library/digest", {"work": REF.id, "scope": "chosen", "nodes": [STUB.id]})
    assert (seen["scope"], seen["chosen"]) == ("chosen", (STUB.id,))


def test_a_work_with_editors_names_them_and_says_once_it_was_digested_whole(served: tuple[int, Path, Session]) -> None:
    port, quilt, _ = served
    store.write(quilt, [Node("q-0007-ref", "reference", "@book{SGA,\n  editor = {Demazure, M. and Grothendieck, A.},\n}\n")], how="gathered", by="loom")  # fmt: skip
    store.log(quilt, "digested", "person", work=REF.id, scope="all", written=[], waiting={})
    got = {w["id"]: w for w in _ask(port, "GET", "/api/library")[1]["works"]}
    assert got["q-0007-ref"]["authors"] == "Demazure, M. and Grothendieck, A." and not got["q-0007-ref"]["whole"]
    assert got[REF.id]["whole"]


def test_an_id_in_a_record_s_words_is_named_by_its_work_and_result(tmp_path: Path) -> None:
    store.write(tmp_path, [REF, DEF, LEMMA, Node("q-0003-proof00", "proof", "Clear.\n", source=REF.id)], how="extracted", by="loom")  # fmt: skip
    said = "By q-0003 and q-0002 (q-0003-proof00), of q-0001-ref; not q-0009, x-0002 or q-00021."
    assert find.named_in(tmp_path, said) == {
        "q-0003": "Smi24 Lemma 1.2",
        "q-0002": "Smi24 Definition 1.1",
        "q-0003-proof00": "a proof of Lemma 1.2 of Smi24",
        "q-0001-ref": "Smi24",
    }
    assert find.named_in(tmp_path / "none", said) == {}
