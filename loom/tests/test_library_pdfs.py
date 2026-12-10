"""The person's folder of PDFs, scanned for the works that lack one: matches by arXiv number, DOI, and whole title with the first author's surname, and nothing nearer; links and files that are no PDF passed over; a second scan reading nothing unchanged; Copy keeping the PDF by hash, Not this holding, both from the viewer's page; and the scan and the copy refused to an agent. Every PDF is written by the test into a made-up folder."""

from __future__ import annotations

import http.client
import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from loom import person, records, waiting
from loom.cli import main
from loom.library import pdfs, store
from loom.library.node import Node
from loom.serve import Session, listen
from written_pdf import pdf

ARX = Node("q-0001-ref", "reference", "@article{Smi24,\n  author = {Smith, Jane},\n  title = {Widgets},\n  year = {2024},\n  eprint = {2401.01234},\n}\n")  # fmt: skip
DOI = Node("q-0002-ref", "reference", "@article{Oka22,\n  author = {Okafor, Ngozi},\n  title = {Gadget towers},\n  doi = {https://doi.org/10.1000/ABC.5},\n  year = {2022},\n}\n")  # fmt: skip
TITLE = Node("q-0003-ref", "reference", "@article{EG98,\n  author = {Edidin, Dan and Graham, William},\n  title = {Equivariant intersection theory},\n  year = {1998},\n}\n")  # fmt: skip
OTHER = Node("q-0004-ref", "reference", "@book{Kov12,\n  author = {Kova{\\v{c}}, Ana},\n  title = {Graded quivers},\n  year = {2012},\n}\n")  # fmt: skip


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    q = tmp_path / "q"
    q.mkdir()
    store.write(q, [ARX, DOI, TITLE, OTHER], how="gathered", by="loom")
    return q


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A made-up folder as Zotero keeps one, each PDF in a subfolder named by a random key, and the person's setting naming it."""
    f = tmp_path / "storage"
    for key, data in {
        "AB12": pdf(["arXiv:2401.01234v3 [math.AG] 2 Jan 2024", "On some widgets", "J. Smith"]),
        "CD34": pdf(["A paper", "N. Okafor"], Subject="doi:10.1000/abc.5"),
        "EF56": pdf(["Equivariant intersection", "theory", "Dan Edidin and William Graham"]),
    }.items():
        (f / key).mkdir(parents=True)
        (f / key / "paper.pdf").write_bytes(data)
    person.save({"library": {"folder": str(f)}})
    return f


def _found(quilt: Path) -> dict[str, tuple[str, str]]:
    return {p["work"]: (p["how"], p["what"]) for p in pdfs.proposals(quilt)}


def test_a_pdf_matches_by_arxiv_number_by_doi_and_by_title_with_author(quilt: Path, folder: Path) -> None:
    said = pdfs.scan(quilt, by=records.PERSON)
    assert (said["files"], said["read"], said["pdfs"], said["proposed"], said["missing"]) == (3, 3, 3, 3, 1)
    assert _found(quilt) == {
        ARX.id: ("arxiv", "2401.01234"),
        DOI.id: ("doi", "10.1000/abc.5"),
        TITLE.id: ("title", "Equivariant intersection theory"),
    }
    assert [e for e in store.events(quilt) if e["event"] == pdfs.SCANNED][-1]["proposed"] == 3


def test_a_near_title_a_title_without_its_author_and_a_file_s_name_are_no_match(quilt: Path, tmp_path: Path) -> None:
    f = tmp_path / "near"
    f.mkdir()
    (f / "a.pdf").write_bytes(pdf(["Localization in equivariant intersection theory", "Dan Edidin and William Graham"]))
    (f / "b.pdf").write_bytes(pdf(["Equivariant intersection theories", "Dan Edidin"]))
    (f / "c.pdf").write_bytes(pdf(["Equivariant intersection theory", "A. Nother"]))
    (f / "Edidin - Equivariant intersection theory.pdf").write_bytes(pdf(["Something else entirely", "B. Writer"]))
    (f / "d.pdf").write_bytes(pdf(["Equivariant intersection theory and its uses", "Dan Edidin"]))
    # a longer title broken where the shorter one ends, which its title field gives whole
    (f / "f.pdf").write_bytes(pdf(["Equivariant intersection theory", "for stacks", "Dan Edidin"], Title="Equivariant intersection theory for stacks"))  # fmt: skip
    person.save({"library": {"folder": str(f)}})
    assert pdfs.scan(quilt, by=records.PERSON)["proposed"] == 0
    # the title field whole, with the surname on the page, is enough
    (f / "e.pdf").write_bytes(pdf(["Some running head", "Dan Edidin"], Title="Equivariant Intersection Theory"))
    pdfs.scan(quilt, by=records.PERSON)
    assert _found(quilt) == {TITLE.id: ("title", "Equivariant intersection theory")}


def test_a_file_that_is_no_pdf_and_a_link_out_of_the_folder_are_passed_over(quilt: Path, tmp_path: Path) -> None:
    f, outside = tmp_path / "mine", tmp_path / "outside"
    f.mkdir()
    outside.mkdir()
    (f / "notes.pdf").write_text("arXiv:2401.01234 Widgets by Jane Smith\n")
    (outside / "w.pdf").write_bytes(pdf(["arXiv:2401.01234", "Widgets", "Jane Smith"]))
    (outside / "sub").mkdir()
    (outside / "sub" / "o.pdf").write_bytes(pdf(["Gadget towers", "Ngozi Okafor"]))
    os.symlink(outside / "w.pdf", f / "linked.pdf")
    os.symlink(outside / "sub", f / "folder")
    person.save({"library": {"folder": str(f)}})
    said = pdfs.scan(quilt, by=records.PERSON)
    assert (said["files"], said["pdfs"], said["proposed"]) == (1, 0, 0)


def test_a_second_scan_reads_nothing_unchanged_and_proposes_nothing_new(quilt: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    pdfs.scan(quilt, by=records.PERSON)
    first = pdfs.proposals(quilt)
    reading = pdfs._read
    read: list[Path] = []
    monkeypatch.setattr(pdfs, "_read", lambda p, size: read.append(p) or reading(p, size))
    said = pdfs.scan(quilt, by=records.PERSON)
    assert (said["read"], read, pdfs.proposals(quilt)) == (0, [], first)
    (folder / "CD34" / "paper.pdf").write_bytes(pdf(["Nothing here"]))
    said = pdfs.scan(quilt, by=records.PERSON)
    assert said["read"] == 1 and read == [folder.resolve() / "CD34" / "paper.pdf"] and DOI.id not in _found(quilt)


def test_one_pdf_matching_two_works_and_two_matching_one_are_each_proposed_and_said(quilt: Path, tmp_path: Path) -> None:  # fmt: skip
    f = tmp_path / "doubles"
    f.mkdir()
    (f / "both.pdf").write_bytes(pdf(["arXiv:2401.01234", "doi:10.1000/abc.5"]))
    (f / "again.pdf").write_bytes(pdf(["arXiv:2401.01234v1", "a second copy"]))
    person.save({"library": {"folder": str(f)}})
    pdfs.scan(quilt, by=records.PERSON)
    got = {(p["work"], Path(p["file"]).name): (p["also"], p["rivals"]) for p in pdfs.proposals(quilt)}
    assert got == {
        (ARX.id, "again.pdf"): ([], 1),
        (ARX.id, "both.pdf"): ([DOI.id], 1),
        (DOI.id, "both.pdf"): ([ARX.id], 0),
    }


def test_no_folder_and_a_missing_one_are_refused_in_words(quilt: Path, tmp_path: Path) -> None:
    with pytest.raises(records.Refused, match="Settings › Library") as no:
        pdfs.scan(quilt, by=records.PERSON)
    assert no.value.code == "no-folder"
    person.save({"library": {"folder": str(tmp_path / "gone")}})
    with pytest.raises(records.Refused) as no:
        pdfs.scan(quilt, by=records.PERSON)
    assert no.value.code == "no-such-folder"


@pytest.fixture
def served(quilt: Path, folder: Path, tmp_path: Path) -> Iterator[tuple[int, Path]]:
    session = Session(None, quilt=quilt, poll=0.05, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], quilt
    server.shutdown()
    server.server_close()
    session.stop()


def _ask(port: int, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin"}
    conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res.status, json.loads(data)


def test_the_scan_runs_in_the_background_and_copy_and_not_this_do_what_they_say(served: tuple[int, Path]) -> None:
    port, quilt = served
    assert _ask(port, "POST", "/api/library/scan", {})[0] == 202
    for _ in range(200):
        status, job = _ask(port, "GET", "/api/library/scan")
        if not job["running"] and job["said"]:
            break
        threading.Event().wait(0.02)
    assert job["said"]["proposed"] == 3 and job["seen"] == job["total"] == 3
    items = {i["work"]["id"]: i for i in waiting._asked(quilt)}
    assert items[DOI.id]["kind"] == "pdf" and items[DOI.id]["found"].endswith("CD34/paper.pdf")
    status, kept = _ask(port, "POST", "/api/library/copy", {"work": ARX.id, "pdf": items[ARX.id]["pdf"]})
    assert status == 200 and kept["hash"] == items[ARX.id]["pdf"]
    assert store.document(quilt, kept["hash"], ".pdf").read_bytes().startswith(b"%PDF-")
    (work,) = [w for w in _ask(port, "GET", "/api/library")[1]["works"] if w["id"] == ARX.id]
    assert work["pdf"] == kept["hash"]
    assert _ask(port, "POST", "/api/library/aside", {"work": DOI.id, "pdf": items[DOI.id]["pdf"]})[0] == 200
    assert set(_found(quilt)) == {TITLE.id}
    pdfs.scan(quilt, by=records.PERSON)
    assert set(_found(quilt)) == {TITLE.id}
    assert _ask(port, "POST", "/api/library/copy", {"work": DOI.id, "pdf": items[DOI.id]["pdf"]})[0] == 404


def test_copy_refuses_a_file_changed_since_the_scan(quilt: Path, folder: Path) -> None:
    pdfs.scan(quilt, by=records.PERSON)
    (p,) = [p for p in pdfs.proposals(quilt) if p["work"] == ARX.id]
    Path(p["file"]).write_bytes(Path(p["file"]).read_bytes() + b"\n%changed\n")
    with pytest.raises(records.Refused) as no:
        pdfs.copied(quilt, ARX.id, p["pdf"])
    assert no.value.code == "changed"


def test_an_agent_s_command_refuses_the_scan_and_the_copy(quilt: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    monkeypatch.setenv("CLAUDECODE", "1")
    for args in (["library", "scan"], ["library", "attach", "Smi24", str(folder / "AB12" / "paper.pdf")]):
        got = CliRunner().invoke(main, [*args, "--quilt", str(quilt)])
        assert got.exit_code == 2 and "is the person's to run" in got.output
    assert pdfs.proposals(quilt) == [] and not store.load(quilt).nodes[ARX.id].pdf
    monkeypatch.delenv("CLAUDECODE")
    got = CliRunner().invoke(main, ["library", "scan", "--quilt", str(quilt)])
    assert got.exit_code == 0 and "3 matches wait in Review" in got.output
