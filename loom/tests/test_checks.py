"""The person's checks (`loom.checks`): pinned by hash to a result, its proofs and what it uses, stale when the mathematics of any of them changes, blocked by a `\\todo`.

The compiles are written by hand, as `test_records.Quilt` writes them; the real paper is compiled once with latexmk as `loom serve` compiles it, where a copy is at hand, and its edits read by the light reader against that compile.
"""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

import pytest

from conftest import needs_tex
from loom import checks, person, records, texsource
from loom.records import Refused
from loom.serve import Session, listen
from loom.tex import Build
from test_records import Quilt, Served
from test_serve import _get, _post
from test_texreport import paper

SOURCE = (
    "\\documentclass{amsart}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n"  # 1-3
    "\\begin{lemma}\\label{girth}\nA graph with no cycle is a forest.\n\\end{lemma}\n"  # 4-6
    "\\begin{lemma}\\label{base}\nEvery finite graph of minimum degree three has a cycle, which is no forest by Lemma~\\ref{girth}.\n\\end{lemma}\n"  # 7-9
    "\\begin{lemma}\\label{other}\nEvery planar graph has a vertex of degree at most five.\n\\end{lemma}\n"  # 10-12
    "\\begin{lemma}\\label{main}\nA cubic graph has a cycle. % as Lemma 2 gives\n\\end{lemma}\n"  # 13-15
    "\\begin{proof}\nIts minimum degree is three, so Lemma~\\ref{base} applies.\n\\end{proof}\n"  # 16-18
    "\\begin{lemma}\nA tree on n vertices has n minus one edges.\n\\end{lemma}\n"  # 19-21
    "\\begin{proof}\nInduct on n.\n\\end{proof}\n"  # 22-24
    "\\end{document}\n"
)
MAIN, PLAIN = 3, 4


@pytest.fixture
def q(tmp_path: Path) -> Quilt:
    return Quilt(tmp_path, SOURCE)


def current(q: Quilt) -> list[texsource.Result]:
    """The results as the source stands now, read against the last compile."""
    return texsource.read(q.main, q.now().report, q.out / ".sources")


def check(q: Quilt, i: int = MAIN) -> checks.Check:
    return checks.check(q.root, "main.tex", q.now(), current(q), i, by="person")


def standing(q: Quilt, i: int = MAIN) -> checks.Standing:
    return checks.standings(q.root, "main.tex", current(q), q.now().report)[0].get(i, checks.Standing("none"))


def test_a_check_is_one_line_pinning_its_statement_its_proof_and_each_result_it_uses_even_through_another(
    q: Quilt,
) -> None:
    c = check(q)
    (line,) = (q.root / checks.CHECKS).read_text().splitlines()
    e = json.loads(line)
    assert tuple(e) == checks.FIELDS and e["id"] == c.id and c.id.startswith("c-") and e["by"] == "person"
    assert e["on"]["label"] == "main" and e["statement"] and e["proof"]
    assert {k: v["head"] for k, v in e["uses"].items()} == {"base": "Lemma 2", "girth": "Lemma 1"}
    s = standing(q)
    assert (s.state, s.check, s.changed) == ("current", c, ())
    assert s.said().endswith(": current, nothing it pins has changed") and "verif" not in s.said()
    assert standing(q, 2).state == "none" and q.main.read_text() == SOURCE


def test_a_check_the_person_makes_once_they_have_given_their_name_carries_it_and_reads_as_any_other(q: Quilt) -> None:
    person.save({"author": {"name": "Ada"}})
    c = check(q)
    assert checks.read(q.root) == ([c], [])
    checks.withdraw(q.root, c.id, by="person")
    events = [json.loads(line) for line in (q.root / checks.CHECKS).read_text().splitlines()]
    assert [(e["event"], e["by"], e[records.NAME]) for e in events] == [
        ("checked", "person", "Ada"),
        ("withdrawn", "person", "Ada"),
    ]
    assert checks.read(q.root) == ([], [])


@pytest.mark.parametrize(
    "old, new, changed",
    [
        (
            "Every finite graph of minimum degree three",
            "Every graph of minimum degree three",
            "Lemma 2, which it uses, changed",
        ),
        ("A graph with no cycle is a forest.", "A graph with no cycle is a tree.", "Lemma 1, which it uses, changed"),
        ("A cubic graph has a cycle.", "A cubic graph has two cycles.", "its statement changed"),
        ("so Lemma~\\ref{base} applies", "so Lemma~\\ref{base} applies at once", "its proof changed"),
    ],
)
def test_a_change_to_what_it_pins_stales_it_and_says_what_changed(q: Quilt, old: str, new: str, changed: str) -> None:
    check(q)
    q.edit(old, new)
    s = standing(q)
    assert s.state == "stale" and s.changed == (changed,) and s.said().endswith(f": stale, since {changed}")
    q.compile()
    assert standing(q).changed == (changed,)


@pytest.mark.parametrize(
    "old, new",
    [
        ("Every planar graph has a vertex of degree at most five.", "Every planar graph has one vertex."),
        ("A cubic graph has a cycle. % as Lemma 2 gives", "A cubic\n  graph has   a cycle.  % by Lemma 2, edited"),
        ("Its minimum degree is three, so", "Its minimum degree is three,\n% a comment\nso"),
        ("\\begin{lemma}\\label{main}", "\\begin{lemma}\\label{main}\\label{cubic}"),
        ("\\end{proof}\n\\begin{lemma}\n", "\\todo{tidy}\\end{proof}\n\\begin{lemma}\n"),  # the end of main's proof
    ],
)
def test_an_unrelated_edit_a_reflow_a_comment_or_a_label_leaves_it_current(q: Quilt, old: str, new: str) -> None:
    check(q)
    q.edit(old, new)
    s = standing(q)
    assert s.changed == () and s.state == ("blocked" if "todo" in new else "current")


def test_a_todo_blocks_it_a_new_check_is_refused_naming_its_line_and_once_it_is_gone_it_can_be_checked(
    q: Quilt,
) -> None:
    made = check(q)
    q.edit("so Lemma~\\ref{base} applies.", "so Lemma~\\ref{base} applies.\\todo{check the degree}")
    s = standing(q)
    assert s.state == "blocked" and s.check == made
    assert s.gaps == (checks.Gap("main.tex", 17, "check the degree"),)
    assert s.said().endswith(": blocked by a gap, \\todo at main.tex line 17")
    with pytest.raises(
        Refused, match="Lemma 4 cannot be checked while a \\\\todo stands in it: \\\\todo at main.tex line 17"
    ) as no:
        check(q)
    assert no.value.code == "blocked" and len(checks.read(q.root)[0]) == 1
    assert standing(q, PLAIN).state == "none"
    q.edit("\\todo{check the degree}", "")
    assert standing(q).state == "current"
    again = check(q)
    assert standing(q).check == again != made


def test_a_newer_check_supersedes_the_older_and_a_stale_one_is_checked_again(q: Quilt) -> None:
    first = check(q)
    q.edit("A cubic graph has a cycle.", "A cubic graph has a cycle of even length.")
    assert standing(q).state == "stale"
    second = check(q)
    assert standing(q) == checks.Standing("current", second) and [c.id for c in checks.read(q.root)[0]] == [
        first.id,
        second.id,
    ]


def test_an_unlabelled_result_is_found_by_its_statement_else_its_proof_and_never_by_a_twin(q: Quilt) -> None:
    check(q, PLAIN)
    q.edit("Induct on n.", "Induct on the number of vertices.")
    assert standing(q, PLAIN).changed == ("its proof changed",)
    q.edit("Induct on the number of vertices.", "Induct on n.")
    q.edit("has n minus one edges.", "has exactly n minus one edges.")
    assert standing(q, PLAIN).changed == ("its statement changed",)
    q.edit(
        "\\end{document}", "\\begin{lemma}\nA tree on n vertices has n minus one edges.\n\\end{lemma}\n\\end{document}"
    )
    q.edit("has exactly n minus one edges.", "has n minus one edges.")
    q.edit("\\begin{proof}\nInduct on n.\n\\end{proof}\n", "")  # two of its statement, and its proof gone
    found, lost = checks.standings(q.root, "main.tex", current(q), q.now().report)
    assert set(found) == set() and len(lost) == 1


def test_a_label_two_results_carry_pins_nothing(q: Quilt) -> None:
    check(q)
    q.edit("\\label{other}", "\\label{base}")
    # Lemma 1 is reached through base alone
    assert standing(q).changed == ("it no longer uses Lemma 1", "two results carry the label base, which it uses")
    with pytest.raises(Refused, match="two results carry the label base") as no:
        check(q)
    assert no.value.code == "conflicted"
    q.edit("\\label{base}\nEvery planar", "\\label{main}\nEvery planar")
    with pytest.raises(Refused, match="two results carry the label main"):
        check(q)
    found, lost = checks.standings(q.root, "main.tex", current(q), q.now().report)
    assert MAIN not in found and len(lost) == 1


def test_a_line_that_does_not_read_and_an_id_made_twice_are_reported_and_not_read(q: Quilt) -> None:
    check(q)
    log = q.root / checks.CHECKS
    line = log.read_text()
    e = json.loads(line)
    log.write_text(line + line + "not json\n" + json.dumps({**e, "id": "c-aaaaaaaa", "verified": True}) + "\n")
    got, problems = checks.read(q.root)
    assert got == [] and [p.split(":")[0] for p in problems] == [f".loom/checks.jsonl line {n}" for n in (2, 3, 4)]
    assert standing(q).state == "none"


# ---------------------------------------------------------------- through the viewer's server


def test_the_person_checks_from_the_viewer_s_page_and_sees_it_go_stale_after_an_edit(q: Quilt) -> None:
    session = Session(Served(q), poll=0.05, look=0.05)  # type: ignore[arg-type]
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def listed() -> dict[int, dict[str, object]]:
        return {c["result"]: c for c in json.loads(_get(port, "/api/records")[2])["checks"]}

    try:
        lemma = q.now().results[MAIN].report.id  # type: ignore[union-attr]
        assert listed() == {}
        status, made = _post(port, "/api/checks", json.dumps({"v": 1, "result": lemma}).encode(), own)
        assert status == 201
        assert listed()[lemma] | {"time": None} == {
            "result": lemma,
            "state": "current",
            "id": json.loads(made)["id"],
            "time": None,
            "changed": [],
            "gaps": [],
        }
        q.edit("Every finite graph of minimum degree three", "Every graph of minimum degree three")
        assert listed()[lemma]["changed"] == ["Lemma 2, which it uses, changed"]
        q.compile()
        assert listed()[lemma]["state"] == "stale"
        q.edit("Induct on n.", "Induct on n.\\todo{}")
        status, said = _post(port, "/api/checks", json.dumps({"v": 1, "result": lemma + 1}).encode(), own)
        assert status == 409 and json.loads(said)["message"].endswith("\\todo at main.tex line 23")
        assert listed()[lemma + 1] == {
            "result": lemma + 1,
            "state": "blocked",
            "id": None,
            "time": None,
            "changed": [],
            "gaps": [{"file": "main.tex", "line": 23, "text": ""}],
        }
        q.edit("A cubic graph has a cycle.", "A cubic graph has two cycles.")  # saved, not yet compiled
        status, said = _post(port, "/api/checks", json.dumps({"v": 1, "result": lemma}).encode(), own)
        assert status == 409 and json.loads(said)["error"] == "changed"
        assert _post(port, "/api/checks", json.dumps({"v": 2, "result": lemma}).encode(), own)[0] == 409
        assert _post(port, "/api/checks", json.dumps({"v": 1, "result": 99}).encode(), own)[0] == 404
        assert len(checks.read(q.root)[0]) == 1
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


# ---------------------------------------------------------------- a real paper


@needs_tex
def test_on_relloc_a_check_goes_stale_only_when_the_mathematics_it_pins_changes(tmp_path: Path) -> None:
    source = paper("relloc")
    if source is None:
        pytest.skip("no copy of relloc")
    quilt = tmp_path / "relloc"
    shutil.copytree(source, quilt)
    main = quilt / "draft3.tex"
    build = Build(quilt, "draft3.tex")
    assert build.compile().ok
    at = records.compiled(build.out, "draft3.tex")
    assert at is not None

    def now() -> list[texsource.Result]:
        return texsource.read(main, at.report, build.sources)

    def standing(i: int) -> checks.Standing:
        return checks.standings(quilt, "draft3.tex", now(), at.report)[0].get(i, checks.Standing("none"))

    results = now()
    labelled = {k: i for i, r in enumerate(results) for k in r.labels if r.file == "draft3.tex"}
    # a lemma whose proof refs another result, both labelled, and a result it does not use
    i, used = next(
        (i, labelled[k])
        for i, r in enumerate(results)
        if r.env == "lemma" and r.label in labelled
        for p in r.proofs
        for m in p.mentions
        if m.kind in ("ref", "xref")
        for k in m.keys
        if k in labelled and labelled[k] != i and results[labelled[k]].report
    )
    checks.check(quilt, "draft3.tex", at, results, i, by="person")
    pinned = {k for c in checks.read(quilt)[0] for k in c.uses}
    other = next(k for k, r in enumerate(results) if r.label in labelled and r.label not in pinned and k != i)
    text = main.read_text(encoding="utf-8")

    def edit(r: texsource.Result, new: str) -> None:
        main.write_text(text[: r.span[0]] + new + text[r.span[1] :], encoding="utf-8")

    edit(results[used], results[used].text.replace(" ", "  \n", 1) + " Moreover, nothing.")
    assert standing(i).changed == (f"{checks._head(results[used])}, which it uses, changed",)
    edit(results[other], results[other].text + " Moreover, nothing.")
    assert standing(i).state == "current"
    lines = results[i].text.split("\n")
    edit(results[i], "\n".join(x if "%" in x else x.replace(" ", "\n  ", 1) for x in lines) + "% a comment\n")
    assert standing(i).state == "current"
    proof = results[i].proofs[0]
    main.write_text(text[: proof.span[1]] + "\\todo{}" + text[proof.span[1] :], encoding="utf-8")
    line = text.count("\n", 0, proof.span[1]) + 1
    assert standing(i).gaps == (checks.Gap("draft3.tex", line, ""),)
    with pytest.raises(Refused, match=f"draft3.tex line {line}"):
        checks.check(quilt, "draft3.tex", at, now(), i, by="person")
    main.write_text(text, encoding="utf-8")
    assert standing(i).state == "current"
    checks.check(quilt, "draft3.tex", at, now(), i, by="person")
    assert len(checks.read(quilt)[0]) == 2
