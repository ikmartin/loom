"""What `loom serve` answers for the Library view under `/api/library`: the works, a work's results, a node with its neighbours and confirmations, a search, a work's kept PDF; and the person's acts on them, posted from the viewer's own page alone."""

from __future__ import annotations

import http.client
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from loom.library import api, store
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
    session = Session(None, quilt=quilt, poll=0.05, look=0.05)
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
    monkeypatch.setattr(api, "_rests", lambda session, lib: [("main.tex", 3, LEMMA), ("main.tex", 9, REF)])
    store.write(quilt, [Node("q-0005-ref", "reference", "@online{Rom22,\n  date = {2022-07-04},\n}\n")], how="gathered", by="loom")  # fmt: skip
    store.write(quilt, [Node("q-0006-ref", "reference", "@misc{bf,\n  note = {K. Behrend, The cone.},\n}\n")], how="extracted", by="loom")  # fmt: skip
    got = _ask(port, "GET", "/api/library")[1]
    # biblatex's date gives the year where no year is written; a work a digest made from a paper's bibliography says so, titled by its note
    assert got["cited"] == [REF.id] and [w["year"] for w in got["works"]] == ["2024", "2022", ""]
    assert [(w["title"], w["cited_by_work"]) for w in got["works"][1:]] == [("", False), ("K. Behrend, The cone.", True)]  # fmt: skip
