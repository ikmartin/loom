"""Works an agent proposes for the library: one proposal per work however it is named and wherever it is used, the library's key where it holds the work, a declined work refused without `--again`, nothing asked of a service, and the log replayed as it stands; and the person's four acts on one from Review, against stand-ins for arXiv and doi.org."""

# ruff: noqa: F811 -- served and services, fixtures of test_library_add, are imported and then named by the tests that take them

from __future__ import annotations

import http.client
import json
import socket
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from loom import person, serve
from loom.cli import main
from loom.library import add, lookup, node, proposals, store
from test_library_add import Services, _post, served, services  # noqa: F401
from written_pdf import pdf

PAPER = "@article{x, title={Widgets}, author={Smith, Jane}, eprint={2401.01234}, archiveprefix={arXiv}}"


@pytest.fixture
def quilt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A quilt with two documents that compile nowhere, its commands run by Claude Code, and every request to the network failing the test."""
    for name in ("a.tex", "b.tex"):
        (tmp_path / name).write_text("\\documentclass{article}\n\\begin{document}\nx\n\\end{document}\n")
    monkeypatch.setenv("CLAUDECODE", "1")

    def no(*args: object, **kwargs: object) -> None:
        raise AssertionError("loom asked the network")

    monkeypatch.setattr(lookup, "_get", no)
    monkeypatch.setattr(socket, "getaddrinfo", no)
    monkeypatch.setattr(socket, "create_connection", no)
    return tmp_path


def _run(quilt: Path, *args: str, stdin: str | None = None) -> tuple[int, str]:
    got = CliRunner().invoke(main, ["library", *args, "--quilt", str(quilt)], input=stdin)
    return got.exit_code, got.output


def test_one_paper_used_from_two_documents_one_renamed_is_one_proposal_with_two_uses(quilt: Path) -> None:
    code, said = _run(quilt, "propose", "2401.01234v2", "--why", "Lemma 3 bounds the widgets", "--checked", "abstract", "--where", "p. 5", "--at", "a.tex:3")  # fmt: skip
    (pid,) = proposals.read(quilt)
    assert code == 0 and said == f"Proposed as {pid}; it waits for the person, who adds it or not.\n"
    (quilt / "a.tex").rename(quilt / "draft.tex")
    code, said = _run(quilt, "propose", "https://arxiv.org/abs/2401.01234", "--why", "the same bound", "--at", "draft.tex:3")  # fmt: skip
    assert code == 0 and f"waits for the person, {pid}; this use joins it, which has 2 uses now" in said
    assert _run(quilt, "propose", "-", "--why", "its title and author", stdin=PAPER)[0] == 0
    assert _run(quilt, "propose", "@misc{y, title={{W}idgets}, author={Jane Smith}}", "--why", "by title")[0] == 0
    (p,) = proposals.read(quilt).values()
    assert [(u.at, u.where, u.checked, u.client) for u in p.uses[:2]] == [("a.tex:3", "p. 5", "abstract", "Claude Code"), ("draft.tex:3", "", "", "Claude Code")]  # fmt: skip
    assert len(p.uses) == 4 and p.status == "waiting" and proposals.head(p) == "Widgets, arXiv:2401.01234"
    code, said = _run(quilt, "proposals")
    assert code == 0 and said.startswith(f"{pid} Widgets, arXiv:2401.01234: waiting\n")
    assert "Claude Code: Lemma 3 bounds the widgets; read its abstract; p. 5; for a.tex:3" in said


def test_a_pdf_of_the_quilt_joins_the_proposal_of_the_number_it_states_and_one_outside_is_refused(quilt: Path, tmp_path_factory: pytest.TempPathFactory) -> None:  # fmt: skip
    (quilt / "papers").mkdir()
    (quilt / "papers" / "w.pdf").write_bytes(pdf(["Widgets", "arXiv:2401.01234v2 [math.AG] 3 Jan 2024"]))
    (quilt / "plain.pdf").write_bytes(pdf(["Towers"], Title="Towers", Author="Ana Kovac"))
    assert _run(quilt, "propose", "2401.01234", "--why", "x")[0] == 0
    assert "this use joins it" in _run(quilt, "propose", "papers/w.pdf", "--why", "its PDF")[1]
    assert _run(quilt, "propose", "plain.pdf", "--why", "y")[1].startswith("Proposed as")
    assert "this use joins it" in _run(quilt, "propose", str(quilt / "plain.pdf"), "--why", "the same bytes")[1]
    elsewhere = tmp_path_factory.mktemp("out") / "o.pdf"
    elsewhere.write_bytes(pdf(["Other"]))
    for given in (str(elsewhere), "../o.pdf", "none.pdf"):
        code, said = _run(quilt, "propose", given, "--why", "z")
        assert code == 2 and "is no PDF of the quilt" in said
    files = [u.file for p in proposals.read(quilt).values() for u in p.uses]
    assert files == ["", "papers/w.pdf", "plain.pdf", "plain.pdf"]


def test_a_work_the_library_holds_answers_with_its_key_and_is_not_proposed(quilt: Path) -> None:
    rows = add.read(quilt, "@article{Smi24, title={Widgets}, author={Smith, Jane}, doi={10.1007/ABC}}")
    (made,) = add.add(quilt, [{"entry": rows[0]["entry"], "from": "bibtex"}], by="person")
    for given in ("https://doi.org/10.1007/abc", "@misc{Other, title={Widgets}, author={J. Smith}}"):
        code, said = _run(quilt, "propose", given, "--why", "cited for the bound")
        assert code == 0 and said.startswith(f"In the library already, as Smi24 ({made['id']}), by its ") and said.endswith("cite it as Smi24.\n")  # fmt: skip
    assert _run(quilt, "propose", "@misc{Smi24, title={Gadgets}, author={Okafor, N.}}", "--why", "a key is no identity")[1].startswith("Proposed")  # fmt: skip
    (p,) = proposals.read(quilt).values()
    proposals.decide(quilt, p.id, "added", by="person", work=made["id"])
    code, said = _run(quilt, "propose", "@misc{z, title={Gadgets}, author={Ngozi Okafor}}", "--why", "again")
    assert said.startswith(f"In the library already, as Smi24 ({made['id']}), by its earlier proposal")


def test_a_declined_work_is_refused_with_the_reason_unless_proposed_again(quilt: Path) -> None:
    _run(quilt, "propose", "doi:10.1000/XYZ", "--why", "x")
    (pid,) = proposals.read(quilt)
    proposals.decide(quilt, pid, "later", by="person")
    assert "this use joins it" in _run(quilt, "propose", "10.1000/xyz", "--why", "still waiting")[1]
    proposals.decide(quilt, pid, "declined", by="person", reason="retracted")
    code, said = _run(quilt, "propose", "https://doi.org/10.1000/xyz", "--why", "y")
    assert code == 2 and f"Refused: the person declined it ({pid})" in said and ": retracted." in said and "--again" in said  # fmt: skip
    code, said = _run(quilt, "propose", "10.1000/xyz", "--why", "the erratum restores it", "--again")
    again = proposals.read(quilt)
    (new,) = set(again) - {pid}
    assert code == 0 and again[new].again == pid and again[pid].status == "decided" and again[new].status == "waiting"
    assert "this use joins it" in _run(quilt, "propose", "10.1000/xyz", "--why", "z")[1]
    code, said = _run(quilt, "proposals", "--status", "decided")
    assert code == 0 and said.startswith(f"{pid} doi:10.1000/xyz: declined: retracted\n") and new not in said


def test_the_person_s_decision_names_its_outcome_and_the_log_replays_as_it_stands(quilt: Path) -> None:
    _run(quilt, "propose", "2401.01234", "--why", "x")
    (pid,) = proposals.read(quilt)
    (made,) = add.add(quilt, add.read(quilt, PAPER), by="person")
    for outcome, more, code in (("kept", {}, "bad-outcome"), ("same", {"work": "q-0099-ref"}, "no-such-work"), ("declined", {}, "no-reason"), ("reopened", {}, "not-decided")):  # fmt: skip
        with pytest.raises(proposals.records.Refused) as no:
            proposals.decide(quilt, pid, outcome, by="person", **more)
        assert no.value.code == code
    proposals.decide(quilt, pid, "same", by="person", work=made["id"])
    *_, decided = store.events(quilt, proposals.LOG)
    assert {k: decided[k] for k in ("id", "event", "by", "outcome", "work", "key")} == {"id": pid, "event": "decided", "by": "person", "outcome": "same", "work": made["id"], "key": "x"}  # fmt: skip
    with (quilt / proposals.LOG).open("a") as log:
        log.write('{"id": "p-torn", "event": "used"\nnot json\n')
    code, listed = _run(quilt, "proposals", "--json")
    (shown,) = json.loads(listed)
    assert code == 0 and shown["status"] == "decided" and shown["outcome"]["key"] == "x" and shown["uses"][0]["why"] == "x"  # fmt: skip
    proposals.decide(quilt, pid, "reopened", by="person")
    assert proposals.read(quilt)[pid].status == "waiting"
    assert "the library holds it now, as x" in _run(quilt, "proposals", "--status", "waiting")[1]
    assert proposals.LOG in serve.LOGS and proposals.LOG in serve.LIBRARY  # the viewer hears of a new one


def test_what_names_no_work_or_several_is_refused_and_nothing_is_written(quilt: Path) -> None:
    for given, said in (("nonsense", "is no arXiv number"), ("@misc{k, author={A}}", "is no arXiv number"), ("2401.01234 2401.09999", "names 2 works")):  # fmt: skip
        code, out = _run(quilt, "propose", given, "--why", "x")
        assert code == 2 and said in out
    assert _run(quilt, "propose", "2401.01234", "--why", " ")[0] == 2
    assert not (quilt / proposals.LOG).exists() and _run(quilt, "proposals")[1] == "No work is proposed.\n"


def _waiting(port: int) -> dict[str, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", "/api/waiting")
    got: dict[str, Any] = json.loads(conn.getresponse().read())
    conn.close()
    return got


def _propose(quilt: Path, what: str, why: str, **more: str) -> str:
    return str(proposals.propose(quilt, what, why, by="agent", **more)["id"])


def test_each_act_in_review_records_its_outcome_and_loom_library_proposals_reports_it(served: tuple[int, Path], services: Services, tmp_path_factory: pytest.TempPathFactory) -> None:  # fmt: skip
    port, quilt = served
    (oka,) = add.add(quilt, add.read(quilt, "@article{Oka21, title={Towers of gadgets}, author={Okafor, Ngozi}}"), by="person")  # fmt: skip
    paper = _propose(quilt, "2401.01234", "Lemma 3 bounds the widgets", checked="abstract", where="p. 5", at="main.tex:3")  # fmt: skip
    gadget = _propose(quilt, "doi:10.1007/s00222-022-01", "the gadget bound")
    same = _propose(quilt, "@misc{t, title={Gadget towers}, author={N. Okafor}}", "towers again")
    no = _propose(quilt, "@misc{r, title={Retracted results}, author={Doe, J.}}", "x")
    later = _propose(quilt, "@misc{s, title={Someday}, author={Roe, R.}}", "y")
    items = {i["id"]: i for i in _waiting(port)["items"] if i["kind"] == "work"}
    one = items[paper]
    assert (one["head"], one["lookup"], one["gets"], one["row"]["untitled"]) == ("arXiv:2401.01234", ["arxiv", "2401.01234"], "arxiv", True)  # fmt: skip
    assert one["usage"][0] | {"time": ""} == {"time": "", "by": "agent", "client": "", "why": "Lemma 3 bounds the widgets", "checked": "abstract", "where": "p. 5", "at": "main.tex:3", "file": ""}  # fmt: skip
    assert items[same]["likely"][0]["id"] == oka["id"] and items[same]["row"]["title"] == "Gadget towers"
    assert services.asked == []  # nothing is asked before the card is opened

    # Add, as the card does once it has looked the work up: the work V059's panel gives, and arXiv's PDF with it
    (found,) = _post(port, "/api/library/lookup", {"kind": "arxiv", "values": ["2401.01234"]})[1]["rows"]
    status, made = _post(
        port, "/api/library/proposal/add", {"id": paper, "entry": found["entry"], "from": found["from"]}
    )
    elsewhere = tmp_path_factory.mktemp("v059")
    (own,) = add.add(elsewhere, [{"entry": add.look_up(elsewhere, "arxiv", ["2401.01234"])[0]["entry"], "from": "arxiv"}], by="person")  # fmt: skip
    work = store.load(quilt).nodes[made["id"]]
    assert status == 200 and (made["key"], work.body) == (own["key"], store.load(elsewhere).nodes[own["id"]].body)
    assert made["pdf"] == work.pdf and store.document(quilt, work.pdf, ".pdf").read_bytes() == b"%PDF-1.5 arXiv's 2401.01234"  # fmt: skip
    # Add with no entry looks the work up itself; a DOI's gets no PDF
    status, doi = _post(port, "/api/library/proposal/add", {"id": gadget})
    assert status == 200 and doi["pdf"] is None and "unkept" not in doi and doi["key"] == "okaforGadgetTowers2022"
    assert _post(port, "/api/library/proposal/add", {"id": gadget})[1]["error"] == "decided"
    assert _post(port, "/api/library/proposal/decide", {"id": same, "outcome": "same", "work": oka["id"]})[0] == 200
    assert _post(port, "/api/library/proposal/decide", {"id": no, "outcome": "declined", "reason": " "})[1]["error"] == "no-reason"  # fmt: skip
    assert _post(port, "/api/library/proposal/decide", {"id": no, "outcome": "declined", "reason": "retracted"})[0] == 200  # fmt: skip
    assert _post(port, "/api/library/proposal/decide", {"id": later, "outcome": "later"})[0] == 200
    assert _post(port, "/api/library/proposal/decide", {"id": later, "outcome": "added", "work": oka["id"]})[1]["error"] == "bad-outcome"  # fmt: skip
    # a decision stands until it is taken back: a stale page cannot overwrite it
    assert _post(port, "/api/library/proposal/decide", {"id": gadget, "outcome": "declined", "reason": "x"})[1]["error"] == "decided"  # fmt: skip

    listed = _waiting(port)
    assert [(i["id"], i["state"]) for i in listed["items"]] == [(later, "later")]
    assert {i["id"]: (i["done"], i.get("work", {}).get("key"), i["reason"]) for i in listed["decided"]} == {paper: ("added", own["key"], ""), gadget: ("added", doi["key"], ""), same: ("same", "Oka21", ""), no: ("declined", None, "retracted")}  # fmt: skip
    code, said = _run(quilt, "proposals")
    assert code == 0 and f"{later} Someday: waiting, set below by the person\n" in said and f"{no} Retracted results: declined: retracted\n" in said  # fmt: skip
    assert f"{paper} arXiv:2401.01234: added as {own['key']} ({made['id']})" in said and f"{same} Gadget towers: the library's Oka21 ({oka['id']})" in said  # fmt: skip

    # taken back, an Add takes its work out with it while nothing rests on it, and waits again
    again = _propose(quilt, "@misc{w, title={Widgets}, author={Smith, A.}}", "z")
    assert _post(port, "/api/library/proposal/decide", {"id": again, "outcome": "same", "work": made["id"]})[0] == 200
    assert _post(port, "/api/library/proposal/decide", {"id": paper, "outcome": "reopened"})[1] == {
        "removed": False
    }  # another names it
    assert _post(port, "/api/library/proposal/decide", {"id": again, "outcome": "reopened"})[0] == 200
    assert _post(port, "/api/library/proposal/add", {"id": paper})[1]["error"] == "held"
    assert _post(port, "/api/library/proposal/decide", {"id": paper, "outcome": "same", "work": made["id"]})[0] == 200
    assert _post(port, "/api/library/proposal/decide", {"id": paper, "outcome": "reopened"})[1] == {
        "removed": False
    }  # Same as made no work
    proposals.decide(quilt, paper, "added", by="person", work=made["id"])
    assert _post(port, "/api/library/proposal/decide", {"id": paper, "outcome": "reopened"})[1] == {"removed": True}
    assert made["id"] not in store.load(quilt).nodes and proposals.read(quilt)[paper].status == "waiting"
    assert _post(port, "/api/library/proposal/decide", {"id": same, "outcome": "reopened"})[1] == {"removed": False}
    assert _post(port, "/api/library/proposal/decide", {"id": same, "outcome": "reopened"})[1]["error"] == "not-decided"
    assert oka["id"] in store.load(quilt).nodes


def test_with_the_switches_off_the_card_works_from_what_the_agent_gave(served: tuple[int, Path], services: Services) -> None:  # fmt: skip
    port, quilt = served
    person.save({"library": {"fetch": False, "doi": False}})
    given = _propose(quilt, "@article{Smi24, title={Widgets}, author={Smith, Jane}, eprint={2401.01234}, archiveprefix={arXiv}}", "x")  # fmt: skip
    bare = _propose(quilt, "2401.09999", "y")
    items = {i["id"]: i for i in _waiting(port)["items"]}
    # the key an agent gave is no one's choice, so loom makes one as for a number
    assert (items[given]["row"]["title"], items[given]["row"]["key"], items[given]["row"]["from"], items[given]["gets"]) == ("Widgets", "smithWidgets", "agent", "off")  # fmt: skip
    status, made = _post(port, "/api/library/proposal/add", {"id": given})
    assert status == 200 and made == {"id": made["id"], "key": "smithWidgets", "pdf": None}
    assert _post(port, "/api/library/proposal/add", {"id": bare})[1]["error"] == "no-title"
    filled = "@misc{untitled, title={Filled in}, author={Roe, R.}, eprint={2401.09999}, archiveprefix={arXiv}}"
    assert (
        _post(port, "/api/library/proposal/add", {"id": bare, "entry": filled, "from": "you"})[1]["key"] == "roeFilled"
    )
    assert services.asked == []


def test_a_failed_lookup_or_fetch_says_so_and_is_tried_again_without_losing_the_decision(served: tuple[int, Path], services: Services) -> None:  # fmt: skip
    port, quilt = served
    paper = _propose(quilt, "2401.01234", "x")
    services.down = {"/api/query"}
    assert _post(port, "/api/library/proposal/add", {"id": paper})[1]["error"] == "lookup-failed"
    assert proposals.read(quilt)[paper].status == "waiting"
    services.down = {"/pdf/"}
    _, made = _post(port, "/api/library/proposal/add", {"id": paper})
    assert made["pdf"] is None and made["unkept"]["error"] == "fetch-failed" and proposals.read(quilt)[paper].outcome["outcome"] == "added"  # fmt: skip
    assert [i["unkept"] for i in _waiting(port)["decided"]] == [
        True
    ]  # Decided offers it again, whenever Review is opened
    services.down = set()
    _, kept = _post(port, "/api/library/proposal/pdf", {"id": paper})
    assert kept["pdf"] == store.load(quilt).nodes[made["id"]].pdf != ""
    assert [i["unkept"] for i in _waiting(port)["decided"]] == [False]
    # a PDF of the quilt the agent named is kept, unless it changed since
    (quilt / "w.pdf").write_bytes(pdf(["Towers of gadgets"], Title="Towers of gadgets", Author="Ana Kovac"))
    named = _propose(quilt, "w.pdf", "its PDF")
    assert {i["id"]: (i["gets"], i["pdf_file"]) for i in _waiting(port)["items"]}[named] == ("file", "w.pdf")
    (quilt / "w.pdf").write_bytes(pdf(["Towers of gadgets, revised"], Title="Towers of gadgets", Author="Ana Kovac"))
    _, got = _post(port, "/api/library/proposal/add", {"id": named})
    assert got["unkept"]["error"] == "changed" and _post(port, "/api/library/proposal/pdf", {"id": named})[1]["error"] == "changed"  # fmt: skip
    (quilt / "v.pdf").write_bytes(pdf(["Widgets revisited"], Title="Widgets revisited", Author="Ana Kovac"))
    _, got = _post(port, "/api/library/proposal/add", {"id": _propose(quilt, "v.pdf", "its PDF")})
    assert got["pdf"] == store.load(quilt).nodes[got["id"]].pdf == node.digest((quilt / "v.pdf").read_bytes())
    assert _post(port, "/api/library/proposal/pdf", {"id": paper + "x"})[1]["error"] == "not-added"
