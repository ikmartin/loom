"""A paper's `\\lean` and the blueprint (`loom.formal`): how the Lean a result names stands, the definitions loom offers a paper that uses `\\lean` or `\\uses` undefined, and the leanblueprint blueprint with `\\leanok` from loom's records alone.

The status and the marks are tested against records written by hand; the offer and the blueprint on small papers compiled as `loom serve` compiles them, in an isolated TeX tree, and the blueprint's print version as leanblueprint pdf compiles it, where xelatex is here; and, where macOS and a Lean toolchain are here, the whole: `loom lean check`, then `loom resolve` saying each result's Lean status, current and then not after an edit to the Lean.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import drawn, needs_tex, serving
from loom import confirmations, formal, lean, records, resolve, serve, texreport, texsource
from loom.cli import main
from loom.tex import Build
from test_lean import ELAN, _project, needs_lean
from test_records import Quilt, Served

PAPER = (
    "\\documentclass{article}\n\\usepackage{amsmath,amsthm,amssymb}\n\\newtheorem{theorem}{Theorem}\n\\newtheorem{lemma}[theorem]{Lemma}\n"  # 1-4
    "\\newcommand{\\N}{\\mathbb{N}}\n\\DeclareMathOperator{\\Hom}{Hom}\n\\title{Small facts}\n%s\\begin{document}\n\\maketitle\n"  # 5-9
    "\\section{Arithmetic}\\label{sec:a}\n"
    "\\begin{lemma}\\label{lem:two}\n  $1 + 1 = 2$ in $\\N$.\n  \\lean{Small.two}\n\\end{lemma}\n\\begin{proof}\n  By computation.\n\\end{proof}\n\n"
    "\\begin{theorem}\n  $2 + 2 = 4$ by Lemma~\\ref{lem:two}, \\begin{equation}\\label{eq:four} 4 = 4 \\end{equation}\n  \\lean{Small.four, Small.gone}\n\\end{theorem}\n"
    "\\begin{proof}\n  Twice Lemma~\\ref{lem:two}. \\uses{lem:two}\n\\end{proof}\n\n"
    "\\begin{lemma}\n  By \\eqref{eq:four}, $\\Hom = \\Hom$.\n\\end{lemma}\n"
    "\\end{document}\n"
)
SMALL = "theorem Small.two : 1 + 1 = 2 := rfl\ntheorem Small.four : 2 + 2 = 4 := rfl\n"
HAND = (
    "\\documentclass{article}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n"
    "\\begin{lemma}\\label{a}\nOne. \\lean{A.one, A.two}\n\\end{lemma}\n\\begin{proof}\nBy hand.\n\\end{proof}\n"
    "\\begin{lemma}\\label{b}\nTwo.\n\\end{lemma}\n\\end{document}\n"
)


def ran(quilt: Path, rows: list[dict[str, object]]) -> None:
    """Append a run of the Lean check to the quilt's log, as `lean.check` appends one, read against lean/ as it stands."""
    folder = quilt / lean.LEAN
    base = {"module": "Small", "kind": "theorem", "statement": "sha256:x", "axioms": [], "beyond": []}
    entry = {"id": f"l-{'abcdefgh'[len(lean.read(quilt)[0])] * 8}", "event": "ran", "time": "2026-12-02T10:00:00+00:00", "by": "loom", "speed": "incremental"}  # fmt: skip
    entry |= {"toolchain": "leanprover/lean4:v4.36.0", "dependencies": lean.dependencies(folder), "sources": lean._sources(folder)}  # fmt: skip
    # a declaration Lean did not build, or could not find, has its name and verdict alone, as `lean._verdicts` writes it
    built = [{**base, **r} if r.get("verdict") not in ("missing", "failed") else r for r in rows]
    entry |= {"build": 0, "replay": None, "errors": [], "declarations": built}
    (quilt / lean.LOG).parent.mkdir(exist_ok=True)
    with open(quilt / lean.LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({k: entry[k] for k in lean.FIELDS}) + "\n")


def test_a_result_s_lean_status_is_lean_s_latest_verdict_on_each_name_and_whether_lean_has_changed(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, HAND)
    results = q.now().results
    assert [formal.declarations(r) for r in results] == [["A.one", "A.two"], []]
    assert formal.status(q.root, results) == {0: ["the quilt has no Lean project in lean/ to hold A.one", "the quilt has no Lean project in lean/ to hold A.two"]}  # fmt: skip
    _project(q.root / "lean", "a", "A", "theorem A.one : 1 = 1 := rfl\n")
    ran(q.root, [{"name": "A.one", "verdict": "accepted"}])
    assert formal.status(q.root, results)[0] == [
        "Lean accepted A.one, resting on no axiom (incremental check of 2026-12-02, current)",
        "lean/ holds no A.two for a Lean check to read",
    ]
    ran(q.root, [{"name": "A.two", "verdict": "missing"}])
    (q.root / "lean" / "A.lean").write_text("theorem A.one : 1 = 1 := rfl\ntheorem A.two : 2 = 2 := rfl\n")
    said = formal.status(q.root, results)[0]
    assert said == [
        "Lean accepted A.one, resting on no axiom (incremental check of 2026-12-02, not current: lean/ changed since)",
        "Lean's build of lean/ holds no declaration A.two (incremental check of 2026-12-02, not current: lean/ changed since)",
    ]
    assert not [w for w in said if "verif" in w.lower()]
    shown = drawn(serving(Served(q)))  # type: ignore[arg-type]
    (confirming,) = shown["confirmations"]
    assert confirming["result"] == results[0].report.id and [d["said"] for d in confirming["lean"]] == said  # type: ignore[union-attr]
    assert [d["text"] for d in confirming["lean"]] == ["theorem A.one : 1 = 1", "theorem A.two : 2 = 2"]


def test_leanok_waits_on_the_person_s_confirmation_and_a_proof_s_on_lean_accepting_every_name_now(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, HAND)
    results, report = q.now().results, q.now().report
    _project(q.root / "lean", "a", "A", "theorem A.one : 1 = 1 := rfl\n")
    ran(q.root, [{"name": "A.one", "verdict": "accepted"}, {"name": "A.two", "verdict": "accepted"}])
    assert formal.marks(q.root, "main.tex", results, report) == [(False, False), (False, False)]  # none confirmed
    confirmations.confirm(q.root, "main.tex", q.now(), results, 0, by="person")
    assert formal.confirmed(q.root, "main.tex", results, report, 0)
    assert formal.marks(q.root, "main.tex", results, report) == [
        (True, True),
        (False, False),
    ]  # a result naming no Lean has none
    ran(q.root, [{"name": "A.two", "verdict": "sorry", "axioms": ["sorryAx"], "beyond": ["sorryAx"]}])
    assert formal.marks(q.root, "main.tex", results, report)[0] == (True, False)
    ran(q.root, [{"name": "A.two", "verdict": "accepted"}])
    (q.root / "lean" / "A.lean").write_text("theorem A.one : 1 = 1 := rfl -- edited\n")
    assert formal.marks(q.root, "main.tex", results, report)[0] == (True, False)


def pdflatex(folder: Path, stem: str) -> bool:
    """Whether the paper compiles anywhere: pdflatex alone, without loom's hooks, in an isolated TeX tree, stopping at an error."""
    exe = shutil.which("pdflatex")
    assert exe is not None
    env = {"PATH": os.pathsep.join((str(Path(exe).parent), "/usr/bin", "/bin")), "HOME": os.environ["HOME"]}
    env |= {k: os.environ[k] for k in ("TEXMFHOME", "TEXMFVAR", "TEXMFCONFIG", "TEXMFLOCAL")}
    cmd = [exe, "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(folder.parent / "plain"), f"{stem}.tex"]  # fmt: skip
    (folder.parent / "plain").mkdir(exist_ok=True)
    return subprocess.run(cmd, cwd=folder, env=env, capture_output=True, timeout=300).returncode == 0


@pytest.fixture
def paper(tmp_path: Path) -> tuple[Path, Build]:
    """A quilt holding PAPER, which uses \\lean and \\uses and defines neither, compiled as `loom serve` compiles it."""
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    (quilt / "paper.tex").write_text(PAPER % "", encoding="utf-8")
    build = Build(quilt, "paper.tex", carry=records.carry(quilt, "paper.tex"))
    assert build.compile().ok
    return quilt, build


@needs_tex
def test_a_paper_using_lean_undefined_compiles_in_loom_and_is_offered_their_definitions_once(
    paper: tuple[Path, Build],
) -> None:
    quilt, build = paper
    rep = texreport.read(build.report)
    assert rep.provided == ["lean", "uses"] == serve.outlines(build.report)["provided"]  # Docs says loom supplies them
    assert [(r.kind, r.keys) for r in rep.references if r.kind in ("lean", "uses")] == [
        ("lean", ("Small.two",)),
        ("lean", ("Small.four", "Small.gone")),
        ("uses", ("lem:two",)),
    ]
    assert not pdflatex(quilt, "paper")
    made = formal.offer(quilt, "paper.tex", build.out)
    assert made is not None and made.by == formal.LOOM and made.old == "\\begin{document}"
    assert made.new == formal.DEFINITIONS["lean"] + "\n" + formal.DEFINITIONS["uses"] + "\n\\begin{document}"
    assert formal.offer(quilt, "paper.tex", build.out) is None  # once
    unit = records.compiled(build.out, "paper.tex").unit(f"p{made.on.statement}")  # type: ignore[union-attr]
    assert unit is not None and resolve.named(unit) == "the preamble"
    before = (quilt / "paper.tex").read_bytes()
    records.keep(quilt, "paper.tex", build.out, made.id, by="person")
    assert (quilt / "paper.tex").read_text() == before.decode().replace("\\begin{document}", made.new)
    assert pdflatex(quilt, "paper")
    assert build.compile().ok and texreport.read(build.report).provided == []
    assert formal.offer(quilt, "paper.tex", build.out) is None


@needs_tex
def test_loom_serve_files_the_offer_after_the_compile_that_supplied_them(tmp_path: Path) -> None:
    quilt = tmp_path / "quilt"
    quilt.mkdir()
    (quilt / "paper.tex").write_text(PAPER % "", encoding="utf-8")
    session = serving(Build(quilt, "paper.tex", carry=records.carry(quilt, "paper.tex")))
    session.start()
    try:
        state = session.state(-1)
        while (done := state["docs"]["paper.tex"])["compiling"] or done["last"] is None:
            state = session.state(state["version"])
    finally:
        session.stop()
    assert done["last"]["ok"]
    assert [(s.by, s.old) for s in records.read(quilt).suggestions.values()] == [(formal.LOOM, "\\begin{document}")]


@needs_tex
def test_a_paper_that_defines_them_or_uses_neither_is_offered_nothing(tmp_path: Path) -> None:
    for name, text in [("defines", PAPER % "\\providecommand{\\lean}[1]{}\\providecommand{\\uses}[1]{}\n"), ("neither", "\\documentclass{article}\n\\begin{document}\nWords.\n\\end{document}\n")]:  # fmt: skip
        quilt = tmp_path / name
        quilt.mkdir()
        (quilt / "main.tex").write_text(text, encoding="utf-8")
        build = Build(quilt, "main.tex")
        assert build.compile().ok
        assert texreport.read(build.report).provided == ([] if name == "defines" else ["lean", "uses"])
        assert serve.outlines(build.report)["provided"] == []  # Docs says nothing of what the paper does not use
        assert formal.offer(quilt, "main.tex", build.out) is None


@needs_tex
def test_the_blueprint_holds_each_result_with_its_label_uses_and_lean_and_no_leanok_until_confirmed(
    paper: tuple[Path, Build], tmp_path: Path
) -> None:
    quilt, build = paper
    paper_bytes = (quilt / "paper.tex").read_bytes()
    done = formal.blueprint(quilt, "paper.tex", tmp_path / "project")
    src = tmp_path / "project" / "blueprint" / "src"
    assert done.src == src and done.kept == [] and done.unlisted == []
    expected = {"content.tex", "web.tex", "print.tex", "plastex.cfg", "latexmkrc", "blueprint.sty", "extra_styles.css", "macros/common.tex", "macros/web.tex", "macros/print.tex"}  # fmt: skip
    assert {f.relative_to(src).as_posix() for f in src.rglob("*") if f.is_file()} == expected
    content = (src / "content.tex").read_text()
    assert "\\leanok" not in content and done.marks == [(False, False)] * 3 and done.linked == 2
    third = next(r for r in records.compiled(build.out, "paper.tex").results if "Hom" in r.text)  # type: ignore[union-attr]
    theorem = next(r for r in records.compiled(build.out, "paper.tex").results if r.env == "theorem")  # type: ignore[union-attr]
    assert "\\section{Arithmetic}\\label{sec:a}\n\n\\begin{lemma}\\label{lem:two}\n  $1 + 1 = 2$ in $\\N$.\n  \\lean{Small.two}" in content  # fmt: skip
    assert f"\\begin{{theorem}}\\label{{loom:{theorem.fingerprint}}}\\uses{{lem:two}}\n" in content
    assert (
        "\\begin{proof}\n  Twice Lemma~\\ref{lem:two}. \\uses{lem:two}\n\\end{proof}" in content
    )  # its own \uses, not twice
    assert f"\\begin{{lemma}}\\label{{loom:{third.fingerprint}}}\\uses{{loom:{theorem.fingerprint}}}\n" in content
    web, common = (src / "web.tex").read_text(), (src / "macros/common.tex").read_text()
    assert "\\usepackage[showmore, dep_graph, thms=lemma+theorem]{blueprint}" in web and "\\title {Small facts}" in web
    assert "\\newtheorem{lemma}{Lemma}\n\\newtheorem{theorem}[lemma]{Theorem}\n" in common
    assert "\\providecommand{\\N}{}\\renewcommand{\\N}{\\mathbb{N}}" in common
    assert "\\providecommand{\\Hom}{}\\renewcommand{\\Hom}{\\operatorname{Hom}}" in common
    assert (quilt / "paper.tex").read_bytes() == paper_bytes

    # both confirmed, Lean accepting every name but one the theorem gives: \leanok on statements; on proofs where Lean accepted all
    _project(quilt / "lean", "small", "Small", SMALL)
    ran(quilt, [{"name": "Small.two", "verdict": "accepted"}, {"name": "Small.four", "verdict": "accepted"}, {"name": "Small.gone", "verdict": "sorry"}])  # fmt: skip
    at = records.compiled(build.out, "paper.tex")
    assert at is not None
    now = texsource.read(quilt / "paper.tex", at.report, build.sources)
    for i in (0, 1):
        confirmations.confirm(quilt, "paper.tex", at, now, i, by="person")
    (src / "web.tex").write_text(web.replace("\\title", "\\home{https://example.org}\n\\title"))
    done = formal.blueprint(quilt, "paper.tex", tmp_path / "project")
    assert done.marks == [(True, True), (True, False), (False, False)] and "web.tex" in done.kept
    content = (src / "content.tex").read_text()
    assert content.count("\\leanok") == 3 and "\\begin{lemma}\\leanok\\label{lem:two}" in content
    assert "\\begin{proof}\\leanok\n  By computation." in content and "\\begin{proof}\n  Twice" in content
    assert f"\\begin{{theorem}}\\label{{loom:{theorem.fingerprint}}}\\uses{{lem:two}}\\leanok\n" in content
    assert "\\home{https://example.org}" in (src / "web.tex").read_text()


@needs_tex
@pytest.mark.skipif(
    shutil.which("xelatex") is None
    or shutil.which("kpsewhich") is None
    or not subprocess.run(
        ["kpsewhich", "unicode-math.sty"], capture_output=True, text=True
    ).stdout.strip(),  # fmt: skip
    reason="xelatex, or the unicode-math leanblueprint's print version loads, is not installed",
)
def test_the_blueprint_s_print_version_compiles_as_leanblueprint_pdf_compiles_it(
    paper: tuple[Path, Build], tmp_path: Path
) -> None:
    quilt, _ = paper
    src = formal.blueprint(quilt, "paper.tex", tmp_path / "project").src
    (src.parent / "print").mkdir()
    env = {k: os.environ[k] for k in ("HOME", "TEXMFHOME", "TEXMFVAR", "TEXMFCONFIG", "TEXMFLOCAL")}
    env["PATH"] = os.pathsep.join((str(Path(shutil.which("xelatex") or "").parent), "/usr/bin", "/bin"))
    got = subprocess.run(["latexmk", "-output-directory=../print"], cwd=src, env=env, capture_output=True, text=True, timeout=600)  # fmt: skip
    assert got.returncode == 0 and (src.parent / "print" / "print.pdf").is_file(), got.stdout[-2000:]


@needs_tex
def test_the_blueprint_is_written_outside_the_paper_by_default_and_never_over_a_file_it_reads(
    paper: tuple[Path, Build],
) -> None:
    quilt, build = paper
    said = CliRunner().invoke(main, ["blueprint", "--quilt", str(quilt)])
    assert (
        said.exit_code == 0 and "3 results, 2 naming their Lean, \\leanok on 0 statements and 0 proofs" in said.stdout
    )
    assert (build.folder / "export" / "blueprint" / "src" / "content.tex").is_file()
    (quilt / "blueprint" / "src").mkdir(parents=True)
    (quilt / "blueprint" / "src" / "content.tex").write_text("Words.\n")
    (quilt / "paper.tex").write_text((quilt / "paper.tex").read_text().replace("\\maketitle", "\\maketitle\\input{blueprint/src/content}"))  # fmt: skip
    assert build.compile().ok
    refused = CliRunner().invoke(main, ["blueprint", str(quilt), "--quilt", str(quilt)])
    assert refused.exit_code == 2 and "content.tex is read by the compile of paper.tex" in refused.stderr
    assert (quilt / "blueprint" / "src" / "content.tex").read_text() == "Words.\n"
    # an agent writes no blueprint where quilt.toml keeps agents out, and anywhere else as the person does
    (quilt / "quilt.toml").write_text('[agents]\ndeny = ["/lean/"]\n')
    agent = CliRunner(env={"CLAUDECODE": "1"})
    kept = agent.invoke(main, ["blueprint", str(quilt / "lean"), "--quilt", str(quilt)])
    assert kept.exit_code == 2 and "is kept from agents by /lean/" in kept.stderr
    assert not (quilt / "lean" / "blueprint").exists()
    assert agent.invoke(main, ["blueprint", str(quilt / "elsewhere"), "--quilt", str(quilt)]).exit_code == 0


@needs_tex
@needs_lean
def test_resolve_says_each_result_s_lean_status_after_a_check_and_not_current_after_an_edit(
    paper: tuple[Path, Build], monkeypatch: pytest.MonkeyPatch
) -> None:
    quilt, _ = paper
    monkeypatch.setenv("ELAN_HOME", str(ELAN))
    _project(quilt / "lean", "small", "Small", SMALL)

    def resolved(what: str) -> list[str]:
        said = CliRunner().invoke(main, ["resolve", what, "--quilt", str(quilt)])
        assert said.exit_code == 0, said.output
        return [line.strip() for line in said.stdout.split("\n\n")[0].splitlines() if "Lean" in line or "check" in line]

    assert resolved("Lemma 1")[-1] == "no Lean check has read Small.two; loom lean check Small.two reads it"
    assert CliRunner().invoke(main, ["lean", "check", "--quilt", str(quilt)]).exit_code == 0
    said = resolved("Theorem 2")
    assert said[:2] == ["the person's confirmation: none, so nothing says that its Lean states what it states", "Lean, for the 2 declarations its \\lean names:"]  # fmt: skip
    assert said[2].startswith("Lean accepted Small.four, resting on no axiom (incremental check of ") and said[2].endswith(", current)")  # fmt: skip
    assert said[3] == "lean/ holds no Small.gone for a Lean check to read"
    with open(quilt / "lean" / "Small.lean", "a", encoding="utf-8") as f:
        f.write("theorem Small.six : 3 + 3 = 6 := rfl\n")
    assert resolved("Lemma 1")[-1].endswith(", not current: lean/ changed since)")
    assert CliRunner().invoke(main, ["lean", "check", "Small.gone", "--quilt", str(quilt)]).exit_code == 1
    assert resolved("Theorem 2")[3].startswith("Lean's build of lean/ holds no declaration Small.gone (")
