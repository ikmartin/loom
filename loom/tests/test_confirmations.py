"""The person's confirmation of a result's Lean (`loom.confirmations`): pinned by hash to its statement, what that statement uses and each Lean statement its `\\lean` names, stale when the mathematics of any of them changes and never for a proof, blocked by a `\\todo` in the statement, and read with Lean's verdict as unconfirmed, confirmed or formalized.

The compiles are written by hand, as `test_records.Quilt` writes them, and Lean's records as `test_formal.ran` writes them; where macOS and a Lean toolchain are here, a real Lean check stales a confirmation once a definition its Lean statement names changes, and nothing else does.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import serving
from loom import confirmations, formal, lean, person, records, texsource, waiting
from loom.cli import main
from loom.records import Refused
from loom.serve import listen
from loom.tex import Build
from test_formal import ran
from test_lean import _project, elan, needs_lean  # noqa: F401  (elan, a fixture)
from test_records import Quilt, Served
from test_serve import _get, _post

SOURCE = (
    "\\documentclass{amsart}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n"  # 1-3
    "\\begin{lemma}\\label{girth}\nA graph with no cycle is a forest.\n\\end{lemma}\n"  # 4-6
    "\\begin{lemma}\\label{base}\nEvery finite graph of minimum degree three has a cycle, which is no forest by Lemma~\\ref{girth}.\n\\end{lemma}\n"  # 7-9
    "\\begin{lemma}\\label{other}\nEvery planar graph has a vertex of degree at most five.\n\\end{lemma}\n"  # 10-12
    "\\begin{lemma}\\label{main}\nA cubic graph has a cycle, by Lemma~\\ref{base}. % as Lemma 2 gives\n\\lean{G.cubic}\n\\end{lemma}\n"  # 13-16
    "\\begin{proof}\nIts minimum degree is three, and Lemma~\\ref{other} is not needed.\n\\end{proof}\n"  # 17-19
    "\\begin{lemma}\nA tree on n vertices has n minus one edges. \\lean{G.tree}\n\\end{lemma}\n"  # 20-22
    "\\begin{proof}\nInduct on n.\n\\end{proof}\n"  # 23-25
    "\\begin{lemma}\\label{cubic}\nA graph is cubic when every vertex has degree three. \\lean{G.Cubic}\n\\end{lemma}\n"  # 26-28
    "\\end{document}\n"
)
#: The main lemma, which Lemma 6 defines what it is about for Lean alone; an unlabelled lemma; and Lemma 6, whose Lean no check has read on its own.
MAIN, PLAIN, DEFINED = 3, 4, 5
LEAN = "namespace G\n\ndef Cubic (n : Nat) : Prop := n = 3\n\ntheorem cubic : Cubic 3 := rfl\n\nend G\n\ntheorem G.tree : True := trivial\n"


@pytest.fixture
def q(tmp_path: Path) -> Quilt:
    """SOURCE, with a Lean project whose latest check accepted both declarations its results name, each with its statement's hash."""
    q = Quilt(tmp_path, SOURCE)
    _project(q.root / "lean", "g", "G", LEAN)
    lean_ran(q, cubic="h1")
    return q


def lean_ran(q: Quilt, cubic: str = "h1", defined: str = "c1", alone: bool = False) -> None:
    """A Lean check as lean/ stands, accepting G.cubic, whose own statement hashes as `cubic` and names G.Cubic, whose own hashes as `defined`, and G.tree; and G.Cubic itself where `alone`."""
    means = {"G.Cubic": {"module": "G", "statement": defined}}
    rows = [{"name": "G.cubic", "module": "G", "statement": cubic + defined, "own": cubic, "means": means, "verdict": "accepted"}]  # fmt: skip
    rows += [{"name": "G.tree", "module": "G", "statement": "t1", "own": "t1", "means": {}, "verdict": "accepted"}]
    rows += [{"name": "G.Cubic", "module": "G", "kind": "def", "statement": defined, "own": defined, "means": {}, "verdict": "accepted"}] if alone else []  # fmt: skip
    ran(q.root, rows)


def current(q: Quilt) -> list[texsource.Result]:
    """The results as the source stands now, read against the last compile."""
    return texsource.read(q.main, q.now().report, q.out / ".sources")


def confirm(q: Quilt, i: int = MAIN) -> confirmations.Confirmation:
    return confirmations.confirm(q.root, "main.tex", q.now(), current(q), i, by="person")


def status(q: Quilt, i: int = MAIN) -> confirmations.Status:
    return confirmations.statuses(q.root, "main.tex", current(q), q.now().report)[i]


def test_a_confirmation_pins_its_statement_what_the_statement_uses_and_each_lean_statement(q: Quilt) -> None:
    assert status(q).state == "unconfirmed" and set(confirmations.statuses(q.root, "main.tex", current(q), q.now().report)) == {MAIN, PLAIN, DEFINED}  # fmt: skip
    c = confirm(q)
    (line,) = (q.root / confirmations.CONFIRMATIONS).read_text().splitlines()
    e = json.loads(line)
    assert tuple(e) == confirmations.FIELDS and e["id"] == c.id and c.id.startswith("c-") and e["by"] == "person"
    assert e["on"]["label"] == "main" and e["statement"] and e["lean"] == {"G.cubic": "h1"} and e["meant"] == {"G.Cubic": "c1"}  # fmt: skip
    # what its statement uses, through another and through its Lean alone, and not what its proof uses
    assert {k: v["head"] for k, v in e["uses"].items()} == {"base": "Lemma 2", "cubic": "Lemma 6", "girth": "Lemma 1"}
    assert e["texts"]["lean"] == {"G.cubic": "theorem cubic : Cubic 3"}
    assert e["texts"]["meant"] == {"G.Cubic": "def Cubic (n : Nat) : Prop := n = 3"}
    s = status(q)
    assert (s.state, s.confirmation, s.changed) == ("formalized", c, ())
    assert s.said().endswith(": current, and Lean accepted every declaration on its standard axioms in a check of lean/ as it stands")  # fmt: skip
    assert "verif" not in s.said() and q.main.read_text() == SOURCE


def test_a_confirmation_the_person_makes_once_they_have_given_their_name_carries_it_and_reads_as_any_other(
    q: Quilt,
) -> None:
    person.save({"author": {"name": "Ada"}})
    c = confirm(q)
    assert confirmations.read(q.root) == ([c], []) and c.name == "Ada"
    confirmations.withdraw(q.root, c.id, by="person")
    events = [json.loads(line) for line in (q.root / confirmations.CONFIRMATIONS).read_text().splitlines()]
    assert [(e["event"], e["by"], e[records.NAME]) for e in events] == [
        ("confirmed", "person", "Ada"),
        ("withdrawn", "person", "Ada"),
    ]
    assert confirmations.read(q.root) == ([], [])


@pytest.mark.parametrize(
    "old, new, changed",
    [
        (
            "Every finite graph of minimum degree three",
            "Every graph of minimum degree three",
            "Lemma 2, which it uses, changed",
        ),  # fmt: skip
        (
            "A graph with no cycle is a forest.",
            "A graph with no cycle is a tree.",
            "Lemma 1, which Lemma 2 uses, changed",
        ),
        ("every vertex has degree three", "every vertex has degree at most three", "Lemma 6, which it uses, changed"),
        ("A cubic graph has a cycle,", "A cubic graph has two cycles,", "its statement changed"),
        ("\\lean{G.cubic}", "\\lean{G.cubic, G.tree}", "its \\lean now names G.tree"),
    ],
)
def test_a_change_to_the_paper_s_side_stales_it_and_says_what_changed(
    q: Quilt, old: str, new: str, changed: str
) -> None:
    confirm(q)
    q.edit(old, new)
    s = status(q)
    assert s.state == "stale" and changed in s.changed and s.said().startswith("the person's confirmation of ")
    q.compile()
    assert changed in status(q).changed


def test_a_changed_lean_statement_stales_it_and_review_shows_it_then_and_now(q: Quilt) -> None:
    confirm(q)
    (q.root / "lean/G.lean").write_text(LEAN.replace("Cubic 3 := rfl", "Cubic (2 + 1) := rfl"))
    assert status(q).state == "confirmed"  # Lean has not read it again yet: nothing is formalized, nothing stale
    lean_ran(q, cubic="h2")
    s = status(q)
    assert s.state == "stale" and s.changed == ("Lean's G.cubic changed",)
    (part,) = confirmations.changes(q.root, "main.tex", current(q), q.now().report, MAIN, s.confirmation)  # type: ignore[arg-type]
    assert part == {"kind": "lean", "name": "G.cubic", "via": "", "was": "theorem cubic : Cubic 3", "now": "theorem cubic : Cubic (2 + 1)"}  # fmt: skip
    ran(q.root, [{"name": "G.cubic", "verdict": "missing"}])
    assert status(q).changed == ("Lean's G.cubic is gone",)


def test_a_changed_definition_its_lean_statement_names_stales_it_naming_that_definition_and_showing_its_change(
    q: Quilt,
) -> None:
    confirm(q)
    (q.root / "lean/G.lean").write_text(LEAN.replace("n = 3", "n = 1 + 2"))
    lean_ran(q, defined="c2")
    s = status(q)
    assert s.state == "stale" and s.changed == (
        "Lean's G.Cubic, which it uses, changed",
    )  # not G.cubic, whose own statement is as it was
    (part,) = confirmations.changes(q.root, "main.tex", current(q), q.now().report, MAIN, s.confirmation)  # type: ignore[arg-type]
    assert part == {"kind": "meant", "name": "G.Cubic", "via": "", "was": "def Cubic (n : Nat) : Prop := n = 3", "now": "def Cubic (n : Nat) : Prop := n = 1 + 2"}  # fmt: skip


def test_a_lean_lean_does_not_hold_waits_on_an_agent_saying_so_and_only_the_card_says_it(q: Quilt) -> None:
    assert (status(q, DEFINED).waits, status(q, DEFINED).unready) == ("unread", "Lean has not read G.Cubic as lean/ stands now; ask an agent to run loom lean check, then confirm")  # fmt: skip
    q.edit("\\lean{G.Cubic}", "\\lean{G.even_sq}")
    said = "lean/ holds no G.even_sq; an agent writes it"
    assert (status(q, DEFINED).waits, status(q, DEFINED).unready) == ("missing", said)
    ran(q.root, [{"name": "G.even_sq", "verdict": "missing"}])  # and once a check has looked for it by name
    assert status(q, DEFINED).unready == said
    with pytest.raises(Refused, match=said) as no:
        confirm(q, DEFINED)
    assert no.value.code == "missing"
    # Review lists neither: only an agent's act moves them
    assert [i["head"] for i in waiting.listed(q.root, {"main.tex": q.out})[0] if i["kind"] == "confirmation"] == ["Lemma 4", "Lemma 5"]  # fmt: skip


def test_a_definition_s_lean_states_no_proof_and_the_blueprint_uses_what_only_lean_names(tmp_path: Path) -> None:
    q = Quilt(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    _project(q.root / "lean", "g", "G", LEAN)
    lean_ran(q, alone=True)
    said = confirmations.shown(q.root, "main.tex", current(q), q.now().report)
    assert (said[DEFINED]["proof"], said[MAIN]["proof"]) == (False, True)
    assert [u["head"] for u in said[MAIN]["uses"]] == ["Lemma 2", "Lemma 6", "Lemma 1"]
    content = (formal.blueprint(q.root, "main.tex", tmp_path / "bp").src / "content.tex").read_text()
    assert "\\begin{lemma}\\uses{base, cubic}\\label{main}" in content


@pytest.mark.parametrize(
    "old, new",
    [
        (
            "Every planar graph has a vertex of degree at most five.",
            "Every planar graph has one vertex.",
        ),  # used by its proof alone
        ("Its minimum degree is three,", "Its minimum degree is three, as cubic says,"),
        (
            "A cubic graph has a cycle, by Lemma~\\ref{base}. % as Lemma 2 gives",
            "A cubic\n  graph has   a cycle, by Lemma~\\ref{base}.  % edited",
        ),  # fmt: skip
        ("\\begin{lemma}\\label{main}", "\\begin{lemma}\\label{main}\\label{cubic3}"),
        ("is not needed.\n", "is not needed.\\todo{tidy}\n"),
    ],
)
def test_a_proof_an_unrelated_edit_a_reflow_a_comment_or_a_label_leaves_it_current(
    q: Quilt, old: str, new: str
) -> None:
    confirm(q)
    q.edit(old, new)
    assert status(q).state == "formalized" and status(q).changed == ()


def test_lean_s_verdict_on_the_proof_decides_between_confirmed_and_formalized(q: Quilt) -> None:
    confirm(q)
    means = {"G.Cubic": {"module": "G", "statement": "c1"}}
    ran(q.root, [{"name": "G.cubic", "statement": "h1c1", "own": "h1", "means": means, "verdict": "sorry", "axioms": ["sorryAx"], "beyond": ["sorryAx"]}])  # fmt: skip
    s = status(q)
    assert s.state == "confirmed" and s.said().endswith("Lean has not accepted every declaration on its standard axioms in a check of lean/ as it stands")  # fmt: skip
    assert formal.marks(q.root, "main.tex", current(q), q.now().report)[MAIN] == (True, False)
    lean_ran(q)
    assert formal.marks(q.root, "main.tex", current(q), q.now().report)[MAIN] == (True, True)
    assert formal.marks(q.root, "main.tex", current(q), q.now().report)[PLAIN] == (False, False)  # not confirmed


def test_it_is_refused_with_no_lean_a_todo_in_the_statement_or_lean_not_read_as_lean_stands(q: Quilt) -> None:
    with pytest.raises(Refused, match="names no Lean declaration") as no:
        confirm(q, 0)
    assert no.value.code == "no-lean"
    q.edit("A cubic graph has a cycle,", "A cubic graph has a cycle\\todo{which?},")
    assert status(q).state == "blocked" and status(q).todos == (confirmations.Todo("main.tex", 14, "which?"),)
    with pytest.raises(Refused, match="while a \\\\todo stands in its statement: \\\\todo at main.tex line 14") as no:
        confirm(q)
    assert no.value.code == "blocked"
    q.edit("\\todo{which?}", "")
    (q.root / "lean/G.lean").write_text(LEAN + "-- edited\n")
    assert status(q).unready.startswith("Lean has not read G.cubic as lean/ stands now; ask an agent")
    with pytest.raises(Refused, match="ask an agent to run loom lean check") as no:
        confirm(q)
    assert no.value.code == "unread" and not (q.root / confirmations.CONFIRMATIONS).exists()
    lean_ran(q)
    assert confirm(q) and status(q).state == "formalized"


def test_a_newer_one_supersedes_the_older_and_a_withdrawn_one_lets_the_older_stand(q: Quilt) -> None:
    first = confirm(q)
    q.edit("A cubic graph has a cycle,", "A cubic graph has an even cycle,")
    assert status(q).state == "stale"
    second = confirm(q)
    assert status(q) == confirmations.Status("formalized", second)
    confirmations.withdraw(q.root, second.id, by="person")
    assert status(q).confirmation == first and status(q).state == "stale"
    with pytest.raises(Refused, match="no such confirmation"):
        confirmations.withdraw(q.root, second.id, by="person")


def test_an_unlabelled_result_is_found_by_the_lean_it_names_else_by_its_statement(q: Quilt) -> None:
    confirm(q, PLAIN)
    q.edit("has n minus one edges.", "has exactly n minus one edges.")
    assert status(q, PLAIN).changed == ("its statement changed",)
    q.edit("\\lean{G.tree}", "\\lean{G.leaf}")
    assert status(q, PLAIN).state == "unconfirmed"  # its statement and its Lean both changed: no longer found


def test_a_line_that_does_not_read_and_an_id_made_twice_are_reported_and_not_read(q: Quilt) -> None:
    confirm(q)
    log = q.root / confirmations.CONFIRMATIONS
    line = log.read_text()
    e = json.loads(line)
    log.write_text(line + line + "not json\n" + json.dumps({**e, "id": "c-aaaaaaaa", "verified": True}) + "\n")
    got, problems = confirmations.read(q.root)
    assert got == [] and [p.split(":")[0] for p in problems] == [f".loom/confirmations.jsonl line {n}" for n in (2, 3, 4)]  # fmt: skip
    assert status(q).state == "unconfirmed"


def test_loom_resolve_says_the_confirmation_and_lean_s_verdict(tmp_path: Path) -> None:
    q = Quilt(tmp_path, SOURCE, out=Build(tmp_path / "quilt", "main.tex").out)
    _project(q.root / "lean", "g", "G", LEAN)
    lean_ran(q)

    def said() -> list[str]:
        got = CliRunner().invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "Lemma 4"])
        assert got.exit_code == 0, got.output
        return [x.strip() for x in got.stdout.split("\n\n")[0].splitlines() if "confirmation" in x or "Lean" in x]

    assert said()[0] == "the person's confirmation: none, so nothing says that its Lean states what it states"
    confirm(q)
    assert said()[0].endswith(": current, and Lean accepted every declaration on its standard axioms in a check of lean/ as it stands")  # fmt: skip
    assert said()[1:] == ["Lean, for the 1 declaration its \\lean names:", "Lean accepted G.cubic, resting on no axiom (incremental check of 2026-12-02, current)"]  # fmt: skip
    lemma = CliRunner().invoke(main, ["resolve", "--quilt", str(q.root), "--document", "main.tex", "Lemma 1"]).stdout
    assert "confirmation" not in lemma and "Lean" not in lemma


def test_the_lean_statement_is_read_as_lean_writes_it_inside_its_namespaces(tmp_path: Path) -> None:
    text = "namespace A\nnamespace B\n\n/-- doc -/\n@[simp] theorem t (n : Nat)\n    (h : n = (1 : Nat)) :\n    n + 0 = 1 := by\n  simp [h]\n\nend B\n\nprotected def A.d : Nat :=\n  3\n\nend A\n\ntheorem _root_.r : True := trivial\n"  # fmt: skip
    (tmp_path / "lean/X").mkdir(parents=True)
    (tmp_path / "lean/X/Y.lean").write_text(text)
    assert formal.written(tmp_path, "A.B.t", "X.Y") == "theorem t (n : Nat)\n    (h : n = (1 : Nat)) :\n    n + 0 = 1"
    assert formal.written(tmp_path, "A.A.d", "X.Y") == "def A.d : Nat :=\n  3"
    assert formal.written(tmp_path, "r", "X.Y") == "theorem _root_.r : True"
    assert (
        formal.written(tmp_path, "A.B.t", "Nowhere").startswith("theorem t") and formal.written(tmp_path, "A.t") == ""
    )  # found in another file; never by a part of its name


# ---------------------------------------------------------------- through the viewer's server


def test_a_lean_check_raises_the_records_version_so_the_page_shows_its_verdict_at_once(q: Quilt) -> None:
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    try:
        time.sleep(0.3)  # the watcher has taken its first look at the logs
        version = session.state()["records"]
        lean_ran(q, cubic="h2")
        deadline = time.monotonic() + 5
        while session.state()["records"] == version and time.monotonic() < deadline:
            time.sleep(0.05)
        assert session.state()["records"] > version
    finally:
        session.stop()


def test_the_person_confirms_from_the_viewer_s_page_and_sees_it_go_stale_after_an_edit(q: Quilt) -> None:
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def listed() -> dict[int, dict[str, object]]:
        return {c["result"]: c for c in json.loads(_get(port, "/api/records?document=main.tex")[2])["confirmations"]}

    try:
        lemma = q.now().results[MAIN].report.id  # type: ignore[union-attr]
        got = listed()[lemma]
        assert set(listed()) == {lemma, lemma + 1, lemma + 2} and got["state"] == "unconfirmed" and got["unready"] == ""
        assert got["statement"] == current(q)[MAIN].text
        assert got["lean"] == [{"name": "G.cubic", "said": "Lean accepted G.cubic, resting on no axiom (incremental check of 2026-12-02, current)", "text": "theorem cubic : Cubic 3", "uses": [{"name": "G.Cubic", "text": "def Cubic (n : Nat) : Prop := n = 3"}]}]  # fmt: skip
        assert [u["head"] for u in got["uses"]] == ["Lemma 2", "Lemma 6", "Lemma 1"] and got["parts"] == []  # type: ignore[index]
        status, made = _post(
            port, "/api/confirm", json.dumps({"document": "main.tex", "v": 1, "result": lemma}).encode(), own
        )
        assert status == 201 and listed()[lemma]["id"] == json.loads(made)["id"]
        assert listed()[lemma]["state"] == "formalized"
        q.edit("Every finite graph of minimum degree three", "Every graph of minimum degree three")
        assert listed()[lemma]["changed"] == ["Lemma 2, which it uses, changed"]
        assert [p["name"] for p in listed()[lemma]["parts"]] == ["Lemma 2"]  # type: ignore[index]
        q.edit("Induct on n.", "Induct on n.\\todo{}")  # in a proof: no confirmation waits on it
        assert listed()[lemma + 1]["state"] == "unconfirmed"
        q.edit("has n minus one edges.", "has n minus one edges.\\todo{}")
        q.compile()
        (q.out / "main.pdf").write_bytes(b"%PDF again")
        v = session.named("main.tex").version()  # the PDF that compile put in the last one's place
        assert v != 1
        status, said = _post(
            port, "/api/confirm", json.dumps({"document": "main.tex", "v": v, "result": lemma + 1}).encode(), own
        )
        assert status == 409 and json.loads(said)["message"].endswith("\\todo at main.tex line 21")
        assert listed()[lemma + 1]["todos"] == [{"file": "main.tex", "line": 21, "text": ""}]
        q.edit("A cubic graph has a cycle,", "A cubic graph has two cycles,")  # saved, not yet compiled
        status, said = _post(
            port, "/api/confirm", json.dumps({"document": "main.tex", "v": v, "result": lemma}).encode(), own
        )
        assert status == 409 and json.loads(said)["error"] == "changed"
        assert (
            _post(port, "/api/confirm", json.dumps({"document": "main.tex", "v": 1, "result": lemma}).encode(), own)[0]
            == 409
        )
        assert (
            _post(port, "/api/confirm", json.dumps({"document": "main.tex", "v": v, "result": 99}).encode(), own)[0]
            == 404
        )
        withdrawn = _post(port, "/api/withdraw", json.dumps({"id": json.loads(made)["id"]}).encode(), own)
        assert withdrawn[0] == 200 and confirmations.read(q.root)[0] == []
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


# ---------------------------------------------------------------- with Lean


@pytest.mark.usefixtures("elan")
@needs_lean
def test_a_real_check_stales_it_once_a_definition_its_lean_statement_names_changes_and_not_for_a_proof(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, SOURCE)
    _project(q.root / "lean", "g", "G", LEAN)
    lean.check(q.root)
    assert status(q).state == "unconfirmed" and status(q).unready == ""
    confirm(q)
    assert status(q).state == "formalized" and formal.marks(q.root, "main.tex", current(q), q.now().report)[MAIN] == (True, True)  # fmt: skip
    (q.root / "lean/G.lean").write_text(LEAN.replace("Cubic 3 := rfl", "Cubic 3 := by exact rfl"))  # the proof alone
    lean.check(q.root)
    assert status(q).state == "formalized"
    (q.root / "lean/G.lean").write_text(LEAN.replace("n = 3", "n = 1 + 2"))  # a definition its statement names
    lean.check(q.root)
    s = status(q)
    assert s.state == "stale" and s.changed == ("Lean's G.Cubic, which it uses, changed",)
    assert formal.marks(q.root, "main.tex", current(q), q.now().report)[MAIN] == (False, False)
