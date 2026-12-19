"""Works an agent proposes for the library: one proposal per work however it is named and wherever it is used, the library's key where it holds the work, a declined work refused without `--again`, nothing asked of a service, and the log replayed as it stands."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from click.testing import CliRunner

from loom import serve
from loom.cli import main
from loom.library import add, lookup, proposals, store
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
