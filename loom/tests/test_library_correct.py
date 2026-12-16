"""A work's entry corrected by the person: its fields and its BibTeX one thing, what is not changed kept as written, the key following what loom made it from, a gathered work's correction standing when its document compiles again, and Undo."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path
from typing import Any

import pytest

from loom import records
from loom.library import add, bib, correct, gather, store
from loom.serve import Session, listen
from test_library_gather import BIB, _compiled

GUESS = "@misc{Widgetry,\n  title = {of Widgetry},\n  journal = {J. {W}idgets},\n}\n"


def _added(quilt: Path, entry: str, origin: str = "pdf") -> str:
    return str(add.add(quilt, [{"entry": entry, "from": origin}], by="person")[0]["id"])


def _read(quilt: Path, work: str, entry: str = "", cited: tuple[str, ...] = (), **more: Any) -> dict[str, Any]:
    return correct.read(quilt, work, entry or store.load(quilt).nodes[work].body, cited=cited, **more)


def test_a_field_put_in_an_entry_leaves_every_other_as_written() -> None:
    entry = '@book(K, title = "On {K3}s",\n  author={Kova{\\v{c}}, Ana} ,\n  Year = 1998, month = jan)\n'
    put = bib.put(entry, {"year": "1999", "author": "", "doi": "10.1/x"})
    assert put == '@book(K, title = "On {K3}s",\n  Year = {1999}, month = jan,\n  doi = {10.1/x},\n)\n'
    assert bib.put("@misc{k, a = {1}, b = {2}}", {"a": "", "b": "3"}) == "@misc{k, b = {3}}\n"


def test_a_wrong_title_is_corrected_with_its_key_and_the_rest_of_the_work_kept(tmp_path: Path) -> None:
    work = _added(tmp_path, GUESS)
    was = store.load(tmp_path).nodes[work]
    assert was.body.startswith("@misc{Widgetry,")
    now = _read(tmp_path, work, was=was.body, said={"title": "Bounds & {K3} widgets", "people": "Okafor, Ngozi\nvan der Berg, Jane and\n\n{Widgets and Co}"})  # fmt: skip
    assert now["fields"] == {"title": "Bounds \\& {K3} widgets", "people": "Okafor, Ngozi\nvan der Berg, Jane\n{Widgets and Co}", "year": "", "arxiv": "", "doi": "", "key": "okaforBoundsK3Widgets"}  # fmt: skip
    assert "journal = {J. {W}idgets}" in now["entry"] and (now["held"], now["fixed"]) == (None, "")
    # a key the person typed stays, as one they wrote in the BibTeX does; one cleared is loom's again
    mine = _read(tmp_path, work, now["entry"], was=now["entry"], said={"key": "Mine"})
    assert _read(tmp_path, work, mine["entry"], was=mine["entry"], said={"year": "1985"})["fields"]["key"] == "Mine"
    own = _read(tmp_path, work, now["entry"].replace("okaforBoundsK3Widgets", "Own").replace("K3", "K4"), was=now["entry"])  # fmt: skip
    assert own["fields"]["key"] == "Own"
    assert _read(tmp_path, work, mine["entry"], said={"key": ""})["fields"]["key"] == "okaforBoundsK3Widgets"
    assert store.load(tmp_path).nodes[work] == was  # nothing yet written

    assert "problem" not in correct.correct(tmp_path, work, now["entry"], cited=(), by="person")
    (new,) = store.load(tmp_path).works()
    assert (new.id, new.body) == (work, now["entry"])
    assert store.written(tmp_path)[work][1] == "corrected" and work in add.removable(tmp_path, store.load(tmp_path), ())
    correct.undo(tmp_path, work, by="person")
    assert store.load(tmp_path).nodes[work] == was and store.written(tmp_path)[work][1] == "added"
    with pytest.raises(records.Refused, match="written again"):
        correct.undo(tmp_path, work, by="person")


@pytest.mark.parametrize(
    ("said", "problem"),
    [
        ({"title": ""}, "no-title"),
        ({"title": "A {brace"}, "title"),
        ({"people": "}{"}, "people"),
        ({"arxiv": "2401."}, "arxiv"),
        ({"doi": "2401.01234"}, "doi"),
        ({"key": "two words"}, "key"),
        ({"key": "smi24"}, "taken"),
        ({"arxiv": "https://arxiv.org/abs/2401.01234v2"}, None),
        ({"doi": "https://doi.org/10.48550/arXiv.2401.01234"}, None),
    ],
)
def test_what_cannot_be_saved_says_why_and_a_work_held_already_is_named(tmp_path: Path, said: dict[str, str], problem: str | None) -> None:  # fmt: skip
    other = _added(
        tmp_path, "@misc{Smi24, title = {Widgets}, eprint = {2401.01234}, archiveprefix = {arXiv}}", "bibtex"
    )
    work = _added(tmp_path, GUESS)
    now = _read(tmp_path, work, said=said)
    assert now.get("problem") == problem
    if problem is None:
        assert (now["held"]["id"], now["held"]["by"]) == (other, "arxiv")
        assert "problem" not in correct.correct(tmp_path, work, now["entry"], cited=(), by="person")
        assert len(store.load(tmp_path).works()) == 2
    elif problem in ("no-title", "taken"):
        assert correct.correct(tmp_path, work, now["entry"], cited=(), by="person")["problem"] == problem
    # what cannot be set is passed over, and the rest is set
    if problem in ("title", "people", "arxiv", "doi", "key"):
        assert (now["unset"], now["fields"]["title"]) == ([problem], "of Widgetry")
        assert _read(tmp_path, work, said={**said, "year": "1985"})["fields"]["year"] == "1985"
    for text in ("", "nothing", GUESS + GUESS, "@misc{x, title = {open}"):
        assert _read(tmp_path, work, text or "@")["problem"] == "entry"


def test_a_look_up_fills_what_it_says_and_keeps_what_it_does_not(tmp_path: Path) -> None:
    work = _added(tmp_path, GUESS.replace("\n}", "\n  keywords = {mine},\n}"))
    body = store.load(tmp_path).nodes[work].body
    over = "@article{untitled,\n  author = {Okafor, Ngozi},\n  title = {Gadgets},\n  year = {2022},\n  doi = {10.1007/x},\n}\n"
    now = _read(tmp_path, work, was=body, over=over)
    assert now["entry"].startswith("@article{okaforGadgets2022,") and "keywords = {mine}" in now["entry"]
    assert (now["fields"]["title"], now["fields"]["doi"]) == ("Gadgets", "10.1007/x")


def test_a_gathered_work_s_correction_stands_when_its_document_compiles_again_and_undo_gives_it_back(tmp_path: Path) -> None:  # fmt: skip
    quilt, out = _compiled(tmp_path, ["Ful98|Theorem 1"])
    documents, bibliography = {"paper/main.tex": out}, quilt / "paper" / "refs.bib"
    gather.gather(quilt, documents)
    ref = store.load(quilt).reference("Ful98")
    assert ref is not None
    now = _read(quilt, ref.id, ref.body.replace("Ful98", "Other"), (ref.id,), was=ref.body, said={"title": "Intersections, {C}orrected"})  # fmt: skip
    assert (now["fixed"], now["fields"]["key"], now["kept"]) == ("bib", "Ful98", True)
    assert not _read(quilt, ref.id)["kept"]
    assert now["entry"] == "@book(Ful98, title = {Intersections, {C}orrected}, year = {1998}, month = jan)\n"
    correct.correct(quilt, ref.id, now["entry"], cited=(ref.id,), by="person")
    for changed in (
        BIB,
        BIB.replace("year = {1998}", "year = {1999}"),
        BIB.replace("Intersection {T}heory", "Another work"),
    ):
        bibliography.write_text(changed)
        assert gather.gather(quilt, documents) == []
        kept = store.load(quilt).reference("Ful98")
        assert kept is not None and (kept.id, kept.body) == (ref.id, now["entry"])
    # its entry put back is loom's again, which a changed bibliography rewrites
    correct.undo(quilt, ref.id, by="person")
    assert store.load(quilt).nodes[ref.id] == ref
    bibliography.write_text(BIB.replace("year = {1998}", "year = {1999}"))
    assert gather.gather(quilt, documents) == [ref.id]


def test_a_correction_of_a_work_a_bibliography_took_over_stands_and_a_cited_one_keeps_its_key(tmp_path: Path) -> None:
    quilt, out = _compiled(tmp_path, [])
    work = _added(quilt, "@misc{Mine, title = {Virtual pullbacks}, eprint = {0805.2065}, archiveprefix = {arXiv}}", "bibtex")  # fmt: skip
    assert _read(quilt, work, cited=(work,), said={"key": "New"})["fields"]["key"] == "Mine"
    gather.gather(quilt, {"paper/main.tex": out})
    now = _read(quilt, work, said={"title": "Mine again", "key": "New"})
    assert (now["fixed"], now["fields"]["key"]) == ("bib", "Man12")
    correct.correct(quilt, work, now["entry"], cited=(), by="person")
    (quilt / "paper" / "refs.bib").write_text(BIB.replace("2012", "2013"))
    assert gather.gather(quilt, {"paper/main.tex": out}) == []
    assert store.load(quilt).nodes[work].body == now["entry"]


def test_the_viewer_s_page_alone_corrects(tmp_path: Path) -> None:
    quilt = tmp_path / "q"
    quilt.mkdir()
    work = _added(quilt, GUESS)
    server = listen(Session(quilt, poll=0.05, look=0.05), tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(path: str, body: dict[str, Any], site: str = "same-origin") -> tuple[int, Any]:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        headers = {"Origin": f"http://127.0.0.1:{server.server_port}", "Sec-Fetch-Site": site}
        conn.request("POST", f"/api/library/{path}", body=json.dumps(body).encode(), headers=headers)
        res = conn.getresponse()
        return res.status, json.loads(res.read() or b"null")

    try:
        assert post("correct", {"work": work, "entry": GUESS}, "cross-site")[0] == 403
        _, now = post("details", {"work": work, "entry": GUESS, "was": GUESS, "said": {"title": "Widgets"}})
        assert now["fields"]["key"] == "Widgets"
        assert post("correct", {"work": work, "entry": now["entry"]})[0] == 200
        assert store.load(quilt).nodes[work].body == now["entry"]
        assert (
            post("uncorrect", {"work": work})[0] == 200 and post("uncorrect", {"work": work})[1]["error"] == "changed"
        )
        assert post("details", {"work": "q-ZZZZ-ref", "entry": GUESS})[0] == 404
    finally:
        server.shutdown()
        server.server_close()
