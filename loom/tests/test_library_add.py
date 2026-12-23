"""Works added to the library by hand: what is pasted or chosen read into rows, its identifiers asked of stand-ins for arXiv and doi.org on this machine, and nothing written before Add; an entry of a bibliography taking over the work it names; a work taken out; and the person's `loom library add`."""

from __future__ import annotations

import http.client
import json
import os
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from click.testing import CliRunner

from loom import person, records
from loom.cli import main
from loom.library import add, api, bib, fetch, gather, lookup, pdfs, store
from loom.library.node import Node
from loom.serve import Session, listen
from written_pdf import pdf

FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">{}</feed>"""  # fmt: skip
PAPER = """<entry><id>http://arxiv.org/abs/{}v3</id><published>2024-01-02T00:00:00Z</published><title>Widgets &amp; their
  $\\mathbb{{P}}^1$ bounds</title><author><name>Jane van der Berg</name></author><author><name>Ana Kovač</name></author><arxiv:primary_category term="math.AG"/></entry>"""  # fmt: skip
CSL = {"type": "journal-article", "title": ["On <i>gadget</i> towers {"], "author": [{"family": "Okafor", "given": "Ngozi"}, {"literal": "Widgets and Co"}], "issued": {"date-parts": [[2022, 5]]}, "container-title": "J. Gadgets", "volume": "7", "page": "1-20", "publisher": "X"}  # fmt: skip


class Services:
    """What the stand-ins for arXiv's API, its PDFs and doi.org know, each request they got, its path and its headers, and the paths they answer with an error while they begin with one of `down`."""

    def __init__(self) -> None:
        self.papers, self.dois = {"2401.01234", "math/0601001"}, {"10.1007/s00222-022-01": CSL}
        self.asked: list[tuple[str, dict[str, str]]] = []
        self.raw: dict[str, str] = {}  # a DOI's answer, as it stands
        self.to: dict[str, str] = {}  # a DOI sent on to another address
        self.down: set[str] = set()


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> Iterator[Services]:
    known = Services()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            known.asked.append((self.path, dict(self.headers)))
            url, data = urlsplit(self.path), None
            if any(self.path.startswith(d) for d in known.down):
                self.send_response(503)
                return self.end_headers()
            if url.path.startswith("/pdf/") and url.path[5:].split("v")[0] in known.papers:
                data = f"%PDF-1.5 arXiv's {url.path[5:]}"
            elif url.path == "/api/query":
                ids = parse_qs(url.query)["id_list"][0].split(",")
                data = FEED.format("".join(PAPER.format(n) for i in ids if (n := i.split("v")[0]) in known.papers))
            elif (doi := unquote(url.path.removeprefix("/registry")[1:])) in known.to and "/registry" not in url.path:
                self.send_response(302)
                self.send_header("Location", known.to[doi])
                return self.end_headers()
            elif doi in known.dois:
                data = known.raw.get(doi) or json.dumps(known.dois[doi])
            self.send_response(200 if data is not None else 404)
            self.end_headers()
            self.wfile.write((data or "").encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in (fetch.STAND_IN, lookup.DOI_STAND_IN):
        monkeypatch.setenv(name, f"http://127.0.0.1:{server.server_port}")
    yield known
    server.shutdown()
    server.server_close()


def _works(quilt: Path) -> list[tuple[str, str]]:
    return [(w.id, store.entry_key(w.body)) for w in store.load(quilt).works()]


def _add(quilt: Path, row: dict[str, Any], **more: Any) -> dict[str, Any]:
    return add.add(quilt, [{"entry": row["entry"], "from": row["from"], **more}], by="person")[0]


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("2401.01234v2", ("arxiv", "2401.01234v2")),
        ("arXiv:2401.01234 [math.AG]", ("arxiv", "2401.01234")),
        ("https://arxiv.org/pdf/2401.01234v1.pdf", ("arxiv", "2401.01234v1")),
        ("http://arxiv.org/abs/math.AG/0601001?x=1", ("arxiv", "math/0601001")),
        ("10.48550/arXiv.2401.01234", ("arxiv", "2401.01234")),
        ("https://doi.org/10.1007%2Fs00222-1", ("doi", "10.1007/s00222-1")),
        ("doi:10.1016/S0022-4049(98)00021-9.", ("doi", "10.1016/S0022-4049(98)00021-9")),
        ("(10.1007/x)", ("doi", "10.1007/x")),
        ("2413.01234", None),
        ("https://example.org/10.1007/x", None),
        ("Widgets", None),
    ],
)
def test_an_identifier_is_recognised_as_people_paste_it(text: str, named: tuple[str, str] | None) -> None:
    assert lookup.recognise(text) == named


def test_a_pasted_text_makes_a_row_for_each_thing_in_it_and_writes_nothing(tmp_path: Path) -> None:
    text = "2401.01234, 10.1007/a,b; doi: 10.1007/c\r\n@article{Smi24, title = {Widgets}, author = {Smith, Jane}}\r\n@misc{, title={Gadget towers}, author={Okafor, N.}, year=2022}\r\nSmith, Widgets, arXiv:2401.01235\r\nhello there\r\n@article{broken, title = {x"  # fmt: skip
    rows = add.read(tmp_path, text)
    assert [r.get("lookup") or r.get("problem") or r["key"] for r in rows] == [["arxiv", "2401.01234"], ["doi", "10.1007/a,b"], ["doi", "10.1007/c"], "Smi24", "okaforGadgetTowers2022", ["arxiv", "2401.01235"], "unknown", "entry"]  # fmt: skip
    assert rows[0]["untitled"] and rows[0]["from"] == "hand" and "eprint = {2401.01234}" in rows[0]["entry"]
    assert not (tmp_path / ".loom").exists()
    assert add.read(tmp_path, "a comment\n@comment{x}", file=True) == [{"problem": "empty", "text": ""}]


def test_arxiv_and_doi_org_are_asked_for_the_details_and_told_nothing_else(tmp_path: Path, services: Services) -> None:
    paper, none = add.look_up(tmp_path, "arxiv", ["2401.01234v2", "2401.09999"])
    assert (paper["state"], paper["key"], paper["year"], none) == ("found", "vanderbergWidgetsTheirP2024", "2024", {"state": "missing"})  # fmt: skip
    e = bib.read(paper["entry"])[0]
    assert e.fields["title"] == "Widgets \\& their $\\mathbb{P}^1$ bounds" and e.fields["author"] == "van der Berg, Jane and Kovač, Ana"  # fmt: skip
    assert bib.arxiv(e) == "2401.01234v2"
    (gadget,) = add.look_up(tmp_path, "doi", ["10.1007/s00222-022-01"])
    f = bib.read(gadget["entry"])[0]
    assert f.type == "article" and f.fields == {"author": "Okafor, Ngozi and {Widgets and Co}", "title": "On gadget towers", "journal": "J. Gadgets", "volume": "7", "pages": "1--20", "year": "2022", "doi": "10.1007/s00222-022-01"}  # fmt: skip
    assert len(services.asked) == 2  # both numbers in one request
    for _, headers in services.asked:
        assert headers["User-Agent"].startswith("loom/") and set(headers) == {"Accept-Encoding", "Host", "User-Agent", "Accept", "Connection"}  # fmt: skip


def test_with_a_switch_off_no_request_leaves(tmp_path: Path, services: Services) -> None:
    person.save({"library": {"fetch": False}})
    assert add.look_up(tmp_path, "arxiv", ["2401.01234"]) == [{"state": "off"}]
    assert add.look_up(tmp_path, "doi", ["10.1007/s00222-022-01"])[0]["state"] == "found"
    person.save({"library": {"doi": False}})
    services.asked.clear()
    assert add.look_up(tmp_path, "doi", ["10.1007/s00222-022-01"]) == [{"state": "off"}]
    with pytest.raises(records.Refused):
        add.look_up(tmp_path, "doi", ["my secret"])
    assert services.asked == []


def test_a_doi_is_followed_to_its_registry_but_never_into_this_machine_or_a_private_network(
    tmp_path: Path, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    doi = "10.1007/s00222-022-01"
    here = f"{lookup.stand_in(lookup.DOI_STAND_IN)}/registry/{doi}"
    services.to[doi] = here
    assert add.look_up(tmp_path, "doi", [doi])[0]["state"] == "found"
    for elsewhere in (here.replace("127.0.0.1", "localhost"), "http://example.org/x", "file:///etc/passwd", "https://127.0.0.1:1/x"):  # fmt: skip
        services.to[doi] = elsewhere
        assert add.look_up(tmp_path, "doi", [doi]) == [{"state": "unanswered"}]
    reached = []
    monkeypatch.setattr(lookup.socket, "create_connection", lambda at, *_: reached.append(at))
    for private in ("10.0.0.5", "192.168.1.1", "127.0.0.1", "169.254.169.254", "::1", "fd00::1"):
        monkeypatch.setattr(lookup.socket, "getaddrinfo", lambda *_, at=private, **__: [(0, 0, 0, "", (at, 443))])
        with pytest.raises(OSError, match="no public address"):
            lookup._reach(("registry.example", 443))
    monkeypatch.setattr(lookup.socket, "getaddrinfo", lambda *_, **__: [(0, 0, 0, "", ("93.184.216.34", 443))])
    lookup._reach(("registry.example", 443))
    assert reached == [("93.184.216.34", 443)]


def test_an_answer_too_long_or_not_the_service_s_is_no_answer(tmp_path: Path, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    doi = "10.1007/s00222-022-01"
    for wrong in ([], {"title": {"a": 1}, "author": "x"}, {"issued": 3}):
        services.dois[doi] = wrong
        assert add.look_up(tmp_path, "doi", [doi])[0]["state"] in ("unanswered", "missing")
    services.dois[doi] = CSL
    monkeypatch.setattr(lookup, "MOST", 10)
    assert add.look_up(tmp_path, "doi", [doi]) == [{"state": "unanswered"}]


def test_a_broken_entry_costs_no_other_and_what_does_not_read_is_kept_whole(tmp_path: Path) -> None:
    broken = "@article{b,\n  title = {Lost {brace},\n  year = 2001,\n}"
    text = f"@misc{{a, title={{A}}}}\n{broken}\n  @misc{{c, title={{C}}}}\n@comment{{never closed\n@misc{{d, title={{D}}}}\n@misc{{e e, title={{E}}}}"  # fmt: skip
    assert [e.key for e in bib.read(text)] == ["a", "c", "d"]
    rows = add.read(tmp_path, text, file=True)
    assert [r.get("key", r.get("problem")) for r in rows] == ["a", "entry", "c", "d", "entry"]
    assert rows[1]["text"] == broken and rows[4]["text"] == "@misc{e e, title={E}}"
    long = "a note of no use " * 20
    assert add.read(tmp_path, long) == [{"problem": "unknown", "text": long.strip()}]


def test_what_is_written_as_an_identifier_and_is_none_is_named_beside_good_ones(tmp_path: Path) -> None:
    found, other = lookup.identifiers("2401.01234, 2413.01234 10.1007/x arXiv:2401.012 https://doi.org/10.1\n[1] J. Smith, Widgets, vol. 10.2, arXiv:2209.04321, 2024.")  # fmt: skip
    assert found == [("arxiv", "2401.01234"), ("doi", "10.1007/x"), ("arxiv", "2209.04321")]
    assert other == ["2413.01234", "arXiv:2401.012", "https://doi.org/10.1"]


def test_an_answer_of_any_shape_is_bounded(tmp_path: Path, services: Services) -> None:
    def asked(**said: Any) -> dict[str, Any]:
        services.dois["10.1007/x"] = {**CSL, **said}
        return add.look_up(tmp_path, "doi", ["10.1007/x"])[0]

    for parts in ([], [[]], [[None]], None):
        got = asked(issued={"date-parts": parts})
        assert (got["state"], got["year"], got["title"]) == ("found", "", "On gadget towers")
    assert len(asked(title="{}" * 40000)["title"]) == lookup.TITLE
    # as a large collaboration's record is, its authors' affiliations and its references with it
    many = [{"given": f"Georges{n}", "family": f"Aaboud{n}", "sequence": "additional", "affiliation": [{"name": "Department of Physics, University of Widgets, Widgetville"}]} for n in range(3000)]  # fmt: skip
    refs = [{"key": f"r{n}", "doi-asserted-by": "publisher", "DOI": f"10.1/{n}", "unstructured": "x" * 300} for n in range(1500)]  # fmt: skip
    large = asked(author=many, reference=refs)
    assert large["state"] == "found" and large["entry"].count(" and ") == 2999 and "id" in _add(tmp_path, large)
    assert asked(abstract="x" * lookup.MOST) == {"state": "unanswered"}
    services.raw["10.1007/x"] = "[" * 100000 + "]" * 100000
    assert add.look_up(tmp_path, "doi", ["10.1007/x"]) == [{"state": "unanswered"}]
    began = time.perf_counter()
    assert lookup.plain("{}" * 100000) == "{}" * 100000 and time.perf_counter() - began < 5


def test_a_pdf_is_known_by_the_identifier_it_states_else_by_its_title_and_authors(tmp_path: Path) -> None:
    stamped = add.read_pdf(tmp_path, pdf(["Widgets", "arXiv:2401.01234v2 [math.AG] 3 Jan 2024"]))
    assert stamped["lookup"] == ["arxiv", "2401.01234v2"]
    stated = add.read_pdf(tmp_path, pdf(["doi:10.1007/s00222-1", "Widgets and bounds", "by Jane Smith"]))
    assert stated["lookup"] == ["doi", "10.1007/s00222-1"] and stated["title"] == "Widgets and bounds"
    plain = add.read_pdf(tmp_path, pdf(["On the widgets of", "Equivariant towers and bounds", "Jane Smith* and Dirk van der Berg", "University of Widgets", "Abstract. As in arXiv:2401.09999"], Title="main.dvi"))  # fmt: skip
    assert (plain["title"], plain["authors"], plain["from"]) == ("On the widgets of Equivariant towers and bounds", "Jane Smith and Dirk van der Berg", "pdf")  # fmt: skip
    assert "lookup" not in plain and plain["key"] == "smithWidgetsEquivariantTowers"
    named = add.read_pdf(tmp_path, pdf(["x"], Title="Graded quivers", Author="Ana Kovac"))
    assert (named["title"], named["authors"]) == ("Graded quivers", "Ana Kovac")
    assert add.read_pdf(tmp_path, b"%PDF-1.4 nothing")["untitled"]


def test_the_same_things_again_add_nothing_twice_and_a_row_says_by_what_the_work_is_held(tmp_path: Path) -> None:
    fifty = "\n".join(f"@article{{K{n}, title = {{Widgets of order {n}}}, author = {{Smith, Jane}}, doi = {{10.1007/k{n}}}}}" for n in range(50))  # fmt: skip
    rows = add.read(tmp_path, fifty, file=True)
    made = add.add(tmp_path, [{"entry": r["entry"], "from": "bibtex"} for r in rows], by="person")
    assert len(made) == len({m["id"] for m in made}) == len(_works(tmp_path)) == 50
    assert store.written(tmp_path)[made[0]["id"]][1] == "added"
    assert all(r["held"]["by"] == "doi" for r in add.read(tmp_path, fifty, file=True))
    again = add.add(tmp_path, [{"entry": r["entry"], "from": "bibtex"} for r in rows], by="person")
    assert {m["error"] for m in again} == {"held"} and len(_works(tmp_path)) == 50
    by_title, by_key, other = add.read(tmp_path, "@misc{x, title={{W}idgets of Order 3}, author={Jane Smith}}\n@misc{k4, title={Towers}}\n@misc{y, title={Widgets of order 3}, author={Okafor, N.}}")  # fmt: skip
    assert (by_title["held"]["key"], by_title["held"]["by"], by_key["held"]["by"], other["held"]) == ("K3", "title", "key", None)  # fmt: skip
    assert _add(tmp_path, by_key, another=True)["key"] == "k4a" and len(_works(tmp_path)) == 51
    twice = add.read(tmp_path, "@misc{n1, title={New}, doi={10.1007/n}}@misc{n2, title={New}, doi={10.1007/N}}")
    assert ["id" in x for x in add.add(tmp_path, twice, by="person")] == [True, False]


def test_a_row_is_told_from_the_rows_before_it_and_the_library_by_the_same_rules(tmp_path: Path) -> None:
    def said(*items: dict[str, Any]) -> list[Any]:
        return [r["held"]["by"] if r["held"] else r["like"] and (r["like"]["row"], r["like"]["by"]) for r in add.compare(tmp_path, list(items))]  # fmt: skip

    def entry(text: str, origin: str = "bibtex") -> dict[str, Any]:
        return {"entry": text, "from": origin}

    paper, other = (add.read_pdf(tmp_path, pdf([x])) for x in ("Widgets and bounds", "Gadget towers"))
    blank = add.read(tmp_path, "2401.01234")[0]
    assert said(paper, other, paper, blank, {**blank, "pdf": other["pdf"]}) == [None, None, (0, "pdf"), None, (1, "pdf")]  # fmt: skip
    assert said(blank, entry("@misc{a, title={A}, eprint={2401.01234v2}, archiveprefix={arXiv}}")) == [None, (0, "arxiv")]  # fmt: skip
    one, two = entry("@misc{a, title={A}, author={Smith, J.}}"), entry("@misc{b, title={{A}}, author={Jane Smith}, doi={10.1007/x}}")  # fmt: skip
    assert said(one, two, entry("@misc{A, title={C}}")) == [None, (0, "title"), (0, "key")]
    assert said(one, entry("@misc{a, title={C}}", "doi"), entry("no entry")) == [None, None, None]  # a key loom made
    assert said(entry("@misc{c, title={A}, author={Smith, J.}, doi={10.1007/y}}"), two) == [None, None]
    assert not (tmp_path / ".loom").exists()

    made = _add(tmp_path, paper)["id"]
    assert said(paper, one) == [None, None]  # no author, so nothing but its bytes tells
    fetch.attach(tmp_path, made, pdf(["Widgets and bounds"]), ".pdf", by="person")
    (now,) = add.compare(tmp_path, [paper])
    assert (now["held"]["id"], now["held"]["by"], now["held"]["pdf"]) == (made, "pdf", True)


def test_an_entry_filled_in_by_hand_is_keyed_by_what_it_says_and_one_naming_no_work_is_refused(tmp_path: Path) -> None:
    (row,) = add.read(tmp_path, "10.1007/x")
    assert _add(tmp_path, row) == {"error": "no-title"}
    (filled,) = add.read(tmp_path, row["entry"].replace("title = {}", "title = {Gadget towers}").replace("author = {}", "author = {Okafor, N.}"), origin="you")  # fmt: skip
    assert filled["key"] == "okaforGadgetTowers"
    made = _add(tmp_path, filled)
    assert store.load(tmp_path).nodes[made["id"]].body == "@misc{okaforGadgetTowers,\n  author = {Okafor, N.},\n  title = {Gadget towers},\n  doi = {10.1007/x},\n}\n"  # fmt: skip
    for bad in ("", "no entry", "@misc{a, title={x}} @misc{b, title={y}}", "@misc{a, title={x}} trailing"):
        assert add.add(tmp_path, [{"entry": bad}], by="person") == [{"error": "entry"}]


def test_a_work_a_digest_took_from_another_s_bibliography_is_the_person_s_once_they_add_it(tmp_path: Path) -> None:
    copy = Node("q-0001-ref", "reference", "@misc{BF,\n  title = {The cone},\n  doi = {10.1007/bf},\n}\n")
    store.write(tmp_path, [copy], how="extracted", by="loom")
    (row,) = add.read(tmp_path, "@article{BF97, title={The intrinsic normal cone}, doi={10.1007/BF}}")
    assert row["held"] is None and _add(tmp_path, row) == {"id": copy.id, "key": "BF97"}
    assert _works(tmp_path) == [(copy.id, "BF97")] and store.written(tmp_path)[copy.id][1] == "added"


#: TeX's report of one citation, `\\cite[Lemma~2.1]{b}`.
CITING = "loom|1\ncite|0|./main.tex|1|b|Lemma~2.1\n"


def _document(tmp_path: Path, entries: str) -> tuple[Path, Path]:
    """A quilt whose one document reads `refs.bib`, holding `entries`, and the folder of its compile."""
    quilt, out = tmp_path / "q", tmp_path / "out"
    quilt.mkdir(parents=True, exist_ok=True)
    out.mkdir(exist_ok=True)
    (quilt / "main.tex").write_text("\\documentclass{article}\n")
    (quilt / "refs.bib").write_text(entries)
    (out / "main.aux").write_text("\\bibdata{refs}\n")
    return quilt, out


def test_a_bibliography_naming_a_work_added_by_hand_takes_over_its_entry_and_leaves_one_work(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@article{Smi24,\n  title = {Widgets},\n  eprint = {2401.01234},\n}\n@misc{Oka, title = {Towers}}\n")  # fmt: skip
    made = _add(quilt, add.read(quilt, "@misc{mine, title={Widgets}, eprint={2401.01234v2}}")[0])["id"]
    kept = fetch.attach(quilt, made, b"%PDF-1.5 w", ".pdf", by="person")
    corrected = store.load(quilt).nodes[made]
    store.write(quilt, [Node(made, "reference", corrected.body.replace("Widgets", "Widgets!"), pdf=kept), Node("q-000A", "lemma", "x\n", source=made)], how="transcribed", by="agent")  # fmt: skip
    gather.gather(quilt, {"main.tex": out})
    work = store.load(quilt).nodes[made]
    assert sorted(k for _, k in _works(quilt)) == ["Oka", "Smi24"] and work.pdf == kept and work.body.startswith("@article{Smi24")  # fmt: skip
    assert store.added(quilt) == set() and gather.gather(quilt, {"main.tex": out}) == []
    assert add.read(quilt, "2401.01234")[0]["held"] == {"id": made, "key": "Smi24", "by": "arxiv", "pdf": True, "title": "Widgets"}  # fmt: skip


def test_two_named_versions_of_a_paper_stay_two_works(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@misc{a, title={W}, eprint={2401.01234v1}}\n@misc{B, title={Other}}\n")
    _add(quilt, add.read(quilt, "@misc{mine, title={W}, eprint={2401.01234v2}}")[0])
    gather.gather(quilt, {"main.tex": out})
    assert sorted(k for _, k in _works(quilt)) == ["B", "a", "mine"]


def test_a_key_a_bibliography_gives_another_work_is_that_work_s_with_what_cites_it(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@misc{ba, title={Third}}\n")
    made = _add(quilt, add.read(quilt, "@misc{b, title={Mine}, author={A, B}}")[0])["id"]
    kept = fetch.attach(quilt, made, b"%PDF-1.5 w", ".pdf", by="person")
    (out / "main.loom").write_text(CITING)
    gather.gather(
        quilt, {"main.tex": out}
    )  # cited before its bibliography names it, so the stub is the hand-added work's
    (stub,) = store.load(quilt).of(made)
    (quilt / "refs.bib").write_text("@misc{ba, title={Third}}\n@misc{B, title={Other}, author={C, D}}\n")
    gather.gather(quilt, {"main.tex": out})
    lib = store.load(quilt)
    theirs = lib.reference("b")
    assert theirs is not None and theirs.id != made and "Other" in theirs.body and theirs.pdf == ""
    assert lib.nodes[made].body.startswith("@misc{bb,") and lib.nodes[made].pdf == kept and made in store.added(quilt)
    assert [n.id for n in lib.of(theirs.id)] == [stub.id] and lib.of(made) == []
    assert store.rekeyed(quilt, lib) == [{"id": made, "was": "b", "key": "bb"}]
    assert gather.gather(quilt, {"main.tex": out}) == []


@pytest.mark.parametrize("later", [False, True])
def test_a_work_taken_over_comes_back_when_its_key_is_another_paper_s(tmp_path: Path, later: bool) -> None:
    mine = "@misc{mine, title={Towers}, author={Okafor, N.}, eprint={2401.07777}, archiveprefix={arXiv}, doi={10.1/x}, note={my remark}}"  # fmt: skip
    quilt, out = _document(tmp_path, "@article{Kov, title={Towers}, author={Okafor, N.}, doi={10.1/x}}\n")
    made = _add(quilt, add.read(quilt, mine)[0])["id"]
    (out / "main.loom").write_text(CITING.replace("|b|", "|Kov|"))
    gather.gather(quilt, {"main.tex": out})
    kept = fetch.attach(quilt, made, b"%PDF-1.5 w", ".pdf", by="person")
    (stub,) = store.load(quilt).of(made)
    store.write(quilt, [Node("q-000A", "lemma", "x\n", number="3", source=made)], how="extracted", by="loom")
    documents, other = {"main.tex": out}, "@article{Kov, title={Quivers}, author={Ravel, B.}, doi={10.1/y}}\n"
    if later:  # a second document's bibliography, saved last, has the key
        (quilt / "two.tex").write_text("\\documentclass{article}\n")
        (quilt / "refs2.bib").write_text(other)
        os.utime(quilt / "refs.bib", (1, 1))
        documents["two.tex"] = tmp_path / "out2"
        documents["two.tex"].mkdir()
        (documents["two.tex"] / "two.aux").write_text("\\bibdata{refs2}\n")
    else:
        (quilt / "refs.bib").write_text(other)
    gather.gather(quilt, documents)
    lib = store.load(quilt)
    theirs = lib.reference("Kov")
    assert theirs is not None and theirs.id != made and theirs.body == other and theirs.pdf == ""
    assert (lib.nodes[made].body, lib.nodes[made].pdf) == (mine + "\n", kept) and made in store.added(quilt)
    assert [n.id for n in lib.of(made)] == ["q-000A"] and [n.id for n in lib.of(theirs.id)] == [stub.id]
    assert store.kept(quilt) == {} and gather.gather(quilt, documents) == []


def test_an_entry_still_of_the_paper_by_its_title_keeps_what_the_work_said(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@article{Kov, title={Towers}, author={Okafor, N.}, doi={10.1/x}}\n")
    _add(quilt, add.read(quilt, "@article{g, title={Towers}, author={Okafor, Ngozi}, journal={arXiv preprint arXiv:2401.07777}, doi={10.1/x}}")[0])  # fmt: skip
    for doi in ("doi={10.1/x}", "", "doi={10.1/new}"):
        (quilt / "refs.bib").write_text(f"@article{{Kov, title={{{{T}}owers}}, author={{Okafor, N.}}, {doi}}}\n")
        gather.gather(quilt, {"main.tex": out})
        (work,) = store.load(quilt).works()
        assert bib.arxiv(bib.read(work.body)[0]) == "2401.07777" and "eprint = {2401.07777}" in work.body
    assert add.read(quilt, "2401.07777")[0]["held"]["by"] == "arxiv"
    # its number corrected is its own still, and another entry beside it with another DOI another work's
    corrected = "@article{Kov, title={Towers}, author={Okafor, N.}, eprint={2401.08888}, doi={10.1/new}}\n"
    (quilt / "refs.bib").write_text(corrected + "@article{Kov2, title={Towers}, author={Okafor, N.}, doi={10.1/x}}\n")
    gather.gather(quilt, {"main.tex": out})
    lib = store.load(quilt)
    assert lib.reference("Kov") == Node(work.id, "reference", corrected) and len(lib.works()) == 2
    assert gather.gather(quilt, {"main.tex": out}) == []


@pytest.mark.parametrize("taken", [True, False])
def test_a_stub_a_proof_rests_on_stays_with_its_paper_when_the_key_goes_to_another(tmp_path: Path, taken: bool) -> None:
    quilt, out = _document(tmp_path, "@article{K, title={Paper X}, author={Ex, A}, doi={10.1/x}}\n" if taken else "")
    key = "Kmine" if taken else "K"
    x = _add(quilt, add.read(quilt, f"@misc{{{key}, title={{Paper X}}, author={{Ex, A}}, doi={{10.1/x}}}}")[0])["id"]
    (out / "main.loom").write_text("loom|1\n" + "".join(f"cite|0|./main.tex|1|K|Lemma~{n}\n" for n in (1, 2, 3, 4)))
    gather.gather(quilt, {"main.tex": out})
    one, two, three, four = (n.id for n in sorted(store.load(quilt).of(x), key=lambda n: n.number))
    other = _add(quilt, add.read(quilt, "@misc{Z, title={Paper Z}, author={Zed, C}}")[0])["id"]
    proofs = [Node("q-000A", "theorem", "Widgets are bounded.\n", number="5", source=x), Node("q-000A-proof00", "proof", "By Lemma 1.\n", source=x, uses=(one,))]  # fmt: skip
    proofs += [Node("q-000B", "theorem", "So are gadgets.\n", number="1", source=other), Node("q-000B-proof00", "proof", "By Lemma 2 of X, and see Lemma 3.\n", source=other, uses=(two,), mentions=(three,))]  # fmt: skip
    store.write(quilt, proofs, how="extracted", by="loom")
    (quilt / "refs.bib").write_text("@article{K, title={Paper Y}, author={Why, B}, doi={10.1/y}}\n")
    gather.gather(quilt, {"main.tex": out})
    lib = store.load(quilt)
    y = lib.reference("K")
    assert y is not None and "Paper Y" in y.body
    assert {n.id for n in lib.of(x)} == {one, two, three, "q-000A", "q-000A-proof00"} and lib.nodes[
        "q-000A-proof00"
    ].uses == (one,)
    theirs = {n.number: n.id for n in lib.of(y.id)}
    assert sorted(theirs) == ["1", "2", "3", "4"] and theirs["4"] == four and not {one, two, three} & {*theirs.values()}
    assert gather.gather(quilt, {"main.tex": out}) == []


@pytest.mark.parametrize(
    ("a", "b", "one"),
    [
        (r"On $\alpha$-widgets", r"On $\beta$-widgets", False),
        ("Widgets of rank $<2$", "Widgets of rank $>2$", False),
        ("Widgets of rank >2", "Widgets of rank $<2$", False),
        ("On $n+1$ widgets", "On $n-1$ widgets", False),
        (r"The $\Gamma$ widgets", r"The $\gamma$ widgets", False),
        ("On $f_*$", "On $f^*$", False),
        (r"The $\mathbb{P}^1$ case", r"The {$\mathbb P^{1}$} case", True),
        (r"The $\mathbb{P}^1$ case", "The ℙ¹ Case", True),
        (r"On $\varphi$-modules of rank $\le 2$", "On φ-modules of rank ≤2", True),
        ("$C^*$-algebras", "C*-Algebras", True),
        (r"{\'E}tale \emph{maps} \& {\bf K}-theory", "Étale maps and $K$-theory", True),
    ],
)
def test_mathematics_counts_in_a_title_and_how_it_is_set_does_not(tmp_path: Path, a: str, b: str, one: bool) -> None:
    _add(tmp_path, add.read(tmp_path, f"@misc{{a, title={{{a}}}, author={{Smith, John}}}}")[0])
    (row,) = add.read(tmp_path, f"@misc{{b, title={{{b}}}, author={{Smith, John}}}}")
    assert (row["held"] or {}).get("by") == ("title" if one else None)


@pytest.mark.parametrize(
    ("a", "b", "one"),
    [
        ("author={Smith, John}", "author={Smith, Jane}", False),
        ("author={Smith, John A.}", "author={Smith, John B.}", False),
        ("author={Smith, John A. and Zed, C}", "author={J. Smith}", True),
        ("author={van der Berg, Jane}", "author={Jane Q. van der Berg}", True),
        ("author={Garc{\\'i}a M{\\'a}rquez, G. J.}", "author={Gabriel García Márquez}", True),
        ("author={Smith, John}, doi={10.1/a}", "author={Smith, John}, doi={10.1/b}", False),
        ("author={Smith, John}, eprint={2401.00001}", "author={Smith, John}, eprint={2401.00002}", False),
        ("author={Smith, John}, doi={10.48550/arXiv.2401.00001}", "author={Smith, John}, doi={10.1/b}", True),
    ],
)
def test_two_authors_dois_or_numbers_that_conflict_are_two_works_in_the_panel_and_in_a_compile(tmp_path: Path, a: str, b: str, one: bool) -> None:  # fmt: skip
    quilt, out = _document(tmp_path, f"@misc{{K, title={{Widgets}}, {b}}}\n")
    _add(quilt, add.read(quilt, f"@misc{{K, title={{Widgets}}, {a}}}")[0])
    (row,) = add.read(quilt, f"@misc{{other, title={{Widgets}}, {b}}}")
    assert bool(row["held"]) == one
    gather.gather(quilt, {"main.tex": out})
    assert len(_works(quilt)) == 2 - one


def test_a_long_bibliography_with_nothing_due_is_read_once_an_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    asked, calls = list[int](), list[str]()
    for n in (40, 80):
        quilt, out = _document(tmp_path / str(n), "\n".join(f"@misc{{K{i}, title={{Widgets {i}}}, doi={{10.1/{i}}}}}" for i in range(n)))  # fmt: skip
        _add(quilt, add.read(quilt, "@misc{mine, title={Widgets}, eprint={2401.07777}, doi={10.1/7}}")[0])
        gather.gather(quilt, {"main.tex": out})
        calls.clear()
        with monkeypatch.context() as m:
            m.setattr(bib, "_fields", lambda rest, real=bib._fields: calls.append("entry") or real(rest))
            m.setattr(bib, "ids", lambda e, real=bib.ids: calls.append("ids") or real(e))
            m.setattr(store, "entry_key", lambda body, real=store.entry_key: calls.append("key") or real(body))
            assert gather.gather(quilt, {"main.tex": out}) == []
        asked.append(len(calls))
    assert asked[1] < 2.2 * asked[0]


def test_a_key_shared_by_one_work_s_two_entries_leaves_one_work(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@article{Oka, title={Gadget towers}, author={Okafor, Ngozi}}\n")
    made = _add(
        quilt, add.read(quilt, "@misc{oka, title={{G}adget towers}, author={Ngozi Okafor}, doi={10.1007/s1}}")[0]
    )
    gather.gather(quilt, {"main.tex": out})
    assert _works(quilt) == [(made["id"], "oka")]
    for n, (held, said) in enumerate([("Widgets and gadgets", "{W}idgets \\& Gadgets."), ("The Kov\\'a\\v{c} map", "The {Kováč} Map"), ("Gromov--Witten theory: I", "Gromov-Witten theory, {I}")]):  # fmt: skip
        _add(quilt, add.read(quilt, f"@misc{{T{n}, title={{{held}}}, author={{Okafor, Ngozi}}}}")[0])
        (quilt / "refs.bib").write_text(f"@misc{{T{n}, title={{{said}}}, author={{N. Okafor}}}}\n")
        assert gather.gather(quilt, {"main.tex": out}) == []


def test_what_a_bibliography_leaves_out_of_a_work_it_takes_over_is_kept_and_what_it_states_wins(tmp_path: Path) -> None:
    quilt, out = _document(tmp_path, "@article{Oka22, title={Gadget towers}, doi={10.1007/s1}}\n")
    _add(quilt, add.read(quilt, "@misc{mine, title={Towers}, eprint={2209.04321v2}, archiveprefix={arXiv}, doi={10.1007/S1}, note={my remark}}")[0])  # fmt: skip

    def after(entries: str) -> dict[str, str]:
        (quilt / "refs.bib").write_text(entries)
        gather.gather(quilt, {"main.tex": out})
        assert gather.gather(quilt, {"main.tex": out}) == []
        return bib.read(store.load(quilt).reference("Oka22").body)[0].fields  # type: ignore[union-attr]

    kept = {"eprint": "2209.04321v2", "archiveprefix": "arXiv", "note": "my remark"}
    assert after("@article{Oka22, title={Gadget towers}, doi={10.1007/s1}}") == {"title": "Gadget towers", "doi": "10.1007/s1", **kept}  # fmt: skip
    assert after("@article{Oka22, title={New}, doi={10.1007/s1}}") == {"title": "New", "doi": "10.1007/s1", **kept}
    assert after("@article{Oka22, title={New}, doi={10.1007/s2}, eprint={2209.04321v3}, note={theirs}}") == {"title": "New", "doi": "10.1007/s2", "eprint": "2209.04321v3", "note": "theirs"}  # fmt: skip
    assert after("@article(Oka22, title={New}, doi={10.1007/s1}, note={ }, eprint={})") == {"title": "New", "doi": "10.1007/s1", **kept}  # fmt: skip
    assert store.load(quilt).works()[0].body.count("note") == 1
    # a number another entry states is that entry's work's
    assert after("@article{Oka22, title={New}, doi={10.1007/s1}}\n@misc{Ax, title={Gadget towers}, eprint={2209.04321}}") == {"title": "New", "doi": "10.1007/s1", "note": "my remark"}  # fmt: skip
    assert len(_works(quilt)) == 2


def test_a_work_added_by_hand_is_taken_out_with_its_pdf_unless_something_rests_on_it(tmp_path: Path) -> None:
    one, two, three = (_add(tmp_path, r)["id"] for r in add.read(tmp_path, "@misc{a, title={A}} @misc{b, title={B}} @misc{c, title={C}}"))  # fmt: skip
    kept = [fetch.attach(tmp_path, i, d, ".pdf", by="person") for i, d in ((one, b"%PDF-1"), (two, b"%PDF-1"), (three, b"%PDF-3"))]  # fmt: skip
    store.write(tmp_path, [Node("q-000A", "lemma", number="1", source=two)], how="stub", by="loom")
    assert add.removal_reasons(tmp_path, store.load(tmp_path), [one]) == {one: "cited", two: "source", three: ""}
    for held, cited in ((two, []), (one, [one])):
        with pytest.raises(records.Refused):
            add.remove(tmp_path, held, cited, by="person")
    add.remove(tmp_path, one, [], by="person")
    add.remove(tmp_path, three, [], by="person")
    assert [i for i, _ in _works(tmp_path)] == [two]
    assert store.document(tmp_path, kept[0], ".pdf").exists() and not store.document(tmp_path, kept[2], ".pdf").exists()
    assert _add(tmp_path, add.read(tmp_path, "@misc{d, title={D}}")[0])["id"] not in (one, two, three)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[int, Path]]:
    quilt = tmp_path / "served"
    quilt.mkdir()
    session = Session(quilt, poll=0.05, look=0.05)
    server = listen(session, tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], quilt
    server.shutdown()
    server.server_close()


def _post(port: int, path: str, body: bytes | dict[str, Any], *, site: str = "same-origin", length: int | None = None) -> tuple[int, Any]:  # fmt: skip
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    headers = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": site, "Content-Length": str(length or len(data))}
    conn.request("POST", path, body=data, headers=headers)
    res = conn.getresponse()
    said = res.read()
    conn.close()
    return res.status, json.loads(said) if said else None


def test_the_viewer_reads_looks_up_adds_and_removes_from_its_own_page_alone(served: tuple[int, Path], services: Services) -> None:  # fmt: skip
    port, quilt = served
    assert _post(port, "/api/library/read", {"text": "x"}, site="cross-site")[0] == 403
    assert _post(port, "/api/library/read", {"text": "x"}, length=api.TEXT + 1)[0] == 413
    assert _post(port, api.READ_PDF, b"%PDF-", length=pdfs.LARGEST + 1)[0] == 413
    assert _post(port, api.READ_PDF, b"GIF89a")[1]["error"] == "not-pdf"
    status, got = _post(port, api.READ_PDF, pdf(["Widgets", "arXiv:2401.01234v2 [math.AG] 3 Jan 2024"]))
    assert status == 200 and got["rows"][0]["lookup"] == ["arxiv", "2401.01234v2"]
    _, got = _post(port, "/api/library/lookup", {"kind": "arxiv", "values": ["2401.01234v2"]})
    _, got = _post(port, "/api/library/add", {"items": [{"entry": got["rows"][0]["entry"], "from": "arxiv"}]})
    made = got["rows"][0]["id"]
    _, got = _post(port, "/api/library/compare", {"items": [{"entry": "@misc{x, title={X}, eprint={2401.01234}, archiveprefix={arXiv}}", "from": "you"}]})  # fmt: skip
    assert (got["rows"][0]["held"]["id"], got["rows"][0]["held"]["by"], got["rows"][0]["like"]) == (made, "arxiv", None)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", "/api/library")
    (work,) = json.loads(conn.getresponse().read())["works"]
    assert (work["id"], work["removable"], work["cited_by_work"], work["arxiv"]) == (made, True, False, "2401.01234v2")
    assert work["removal_reason"] == ""
    assert work["entry"].startswith("@misc{vanderberg")
    assert _post(port, "/api/library/remove", {"work": made})[0] == 200 and _works(quilt) == []
    assert _post(port, "/api/library/remove", {"work": made})[1]["error"] == "not-removable"
    assert _post(port, "/api/library/add", {"items": ["x"]})[0] in (400, 409)


def test_a_pdf_given_to_a_work_that_had_none_is_taken_off_again(served: tuple[int, Path]) -> None:
    port, quilt = served
    made = _add(quilt, add.read(quilt, "@misc{a, title={A}}")[0])["id"]
    assert _post(port, f"{api.DROP}?work={made}", b"%PDF-1.5 w")[1]["was"] is None
    assert _post(port, "/api/library/restore", {"work": made, "pdf": ""})[0] == 200
    assert store.load(quilt).nodes[made].pdf == "" and made in store.added(quilt)


def _run(quilt: Path, *what: str, said: str = "") -> tuple[int, str]:
    got = CliRunner().invoke(main, ["library", "add", *what, "--quilt", str(quilt)], input=said)
    return got.exit_code, got.output


def test_the_terminal_names_the_file_it_speaks_of_and_gives_a_pdf_to_the_number_given_with_it(
    tmp_path: Path, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "refs.bib").write_text("@misc{a, title={A}\n@misc{b, title={B}}")
    (tmp_path / "none.bib").write_text("x")
    (tmp_path / "w.pdf").write_bytes(pdf(["Widgets", "arXiv:2401.01234v2 [math.AG] 3 Jan 2024"]))
    code, said = _run(tmp_path, *(str(tmp_path / f) for f in ("refs.bib", "none.bib")), "2413.01234", said="no\n")
    assert "refs.bib: @misc{a, title={A} is no BibTeX entry" in said and "none.bib: it holds no BibTeX entry." in said
    assert "Passed over: 2413.01234 is no arXiv number" in said and "@misc{b," in said
    code, said = _run(tmp_path, str(tmp_path / "w.pdf"), "arxiv.org/pdf/2401.01234.pdf", said="yes\n")
    (work,) = store.load(tmp_path).works()
    assert "Add this work?" in said and "with w.pdf" in said and work.pdf
    edits = iter([lambda t: t.replace("{A}", "{A"), lambda t: t.replace("{A", "{A two}")])
    opened: list[str] = []
    monkeypatch.setattr("click.edit", lambda text, **_: opened.append(text) or next(edits)(text))
    code, said = _run(tmp_path, "@misc{a, title={A}}", said="edit\ny\nyes\n")
    assert "does not hold 1 BibTeX entry loom reads. Edit it again?" in said and opened[1] == opened[0].replace("{A}", "{A")  # fmt: skip
    assert "A two" in store.load(tmp_path).reference("a").body  # type: ignore[union-attr]


def test_the_person_adds_from_the_terminal_once_they_say_so_and_an_agent_never(
    tmp_path: Path, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "refs.bib").write_bytes("@misc{Kov, title = {Quivers}, author = {Müller, Ana}}".encode("cp1252"))
    (tmp_path / "w.pdf").write_bytes(pdf(["Widgets", "arXiv:2401.01234v2 [math.AG] 3 Jan 2024"]))
    what = ("10.1007/s00222-022-01", str(tmp_path / "refs.bib"))
    code, said = _run(tmp_path, *what, said="no\n")
    assert code == 0 and "@misc{Kov," in said and "Nothing was added." in said and _works(tmp_path) == []
    code, said = _run(tmp_path, *what, "2401.01234", "2401.01234", said="yes\n")
    assert "Add these 4 works?" in said and "Added okaforGadgetTowers2022 (q-0001-ref)." in said and "holds already" in said  # fmt: skip
    assert len(_works(tmp_path)) == 3
    code, said = _run(tmp_path, str(tmp_path / "w.pdf"), said="y\n")
    assert "In the library already" in said and "Kept." in said and len(_works(tmp_path)) == 3
    assert any(w.pdf for w in store.load(tmp_path).works())
    assert "as vanderberg" in _run(tmp_path, str(tmp_path / "w.pdf"))[1]
    assert _run(tmp_path, "gone.pdf")[0] == 2
    monkeypatch.setattr("click.edit", lambda text, **_: text.replace("title = {}", "title = {Towers}"))
    code, said = _run(tmp_path, "10.1007/none", said="yes\nedit\nyes\n")
    assert "doi.org knows no such DOI" in said and "has no title" in said and "Added Towers (" in said
    monkeypatch.setenv("CLAUDECODE", "1")
    code, said = _run(tmp_path, "2401.01234")
    assert code == 2 and "loom library add is the person's to run" in said
