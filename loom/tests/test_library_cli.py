"""An agent's commands on the library: `loom resolve` finds a node by its id, a citekey, or a citekey with a number or label, and shows it with its neighbours; `loom library` lists the works, searches their results and says what the draft rests on; the person's own commands refuse an agent."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import stands
from loom.cli import main
from loom.library import find, store
from loom.library.node import Node
from loom.mcp import tools
from loom.tex import Build

REF = Node("q-0001-ref", "reference", "@article{Smi24,\n  author = {Sm{\\o}rgrav, Jane},\n  title = {Widgets},\n}\n")
DEF = Node("q-0002", "definition", "A \\emph{widget} is a compact set in $\\Hom(A, B)$.\n", number="1.1", title="Widget", source=REF.id, label="def:widget", pages="1")  # fmt: skip
LEMMA = Node("q-0003", "lemma", "Every widget (\\ref{q-0002}) is bounded.\n", number="1.2", source=REF.id, uses=("q-0002",), pages="2")  # fmt: skip
STUB = Node("q-0004", "proposition", number="2.10", source=REF.id)


@pytest.fixture
def quilt(tmp_path: Path) -> Path:
    """A quilt with a draft citing Smi24's Proposition 2.10, as the report of its last compile has it, and a library of Smi24's results."""
    (tmp_path / "main.tex").write_text("\\documentclass{article}\n\\begin{document}\nx\n\\end{document}\n")
    store.write(tmp_path, [REF, DEF, LEMMA, STUB], how="extracted", by="loom")
    build = Build(tmp_path, "main.tex")
    build.sources.mkdir(parents=True)
    (build.sources / "main.tex").write_bytes((tmp_path / "main.tex").read_bytes())
    (build.out / "main.loom").write_text(
        "loom|1\ncite|0|./main.tex|3|Smi24|Prop.~2.10\ncite|0|./main.tex|4|Smi24|\ncite|0|./main.tex|4|Smi24|p.~3\n"
    )
    stands(tmp_path, "main.tex", build.out)
    return tmp_path


def _run(quilt: Path, *args: str) -> tuple[int, str]:
    got = CliRunner().invoke(main, [*args, "--quilt", str(quilt)])
    return got.exit_code, got.output


@pytest.mark.parametrize(
    "what", ["q-0003", "Smi24 Lemma 1.2", "smi24 1.2", "Smi24 Lem. 1.2", "\\cite[Lemma~1.2]{Smi24}"]
)
def test_a_node_is_resolved_by_what_an_agent_has_in_hand(quilt: Path, what: str) -> None:
    code, said = _run(quilt, "resolve", what)
    assert code == 0 and said.startswith("Lemma 1.2 of Smi24 (q-0003), page 2; its file .loom/library/nodes/q-0003.tex, loom's, extracted.")  # fmt: skip
    assert "Every widget (\\ref{q-0002}) is bounded." in said and "Uses: Definition 1.1 of Smi24 (q-0002)" in said
    assert "Its match with the paper: extracted from TeX source, so it matches." in said


def test_a_work_and_a_label_and_a_stub_are_resolved(quilt: Path) -> None:
    code, said = _run(quilt, "resolve", "Smi24")
    assert (
        code == 0 and "3 results read from it, 1 of them stubs" in said and "Proposition 2.10 (q-0004), a stub" in said
    )
    code, said = _run(quilt, "resolve", "Smi24 def:widget")
    assert code == 0 and "Used by: Lemma 1.2 of Smi24 (q-0003)" in said
    code, said = _run(quilt, "resolve", "q-0004")
    assert "A stub: its text has not been read. loom library digest Smi24 reads it" in said
    assert _run(quilt, "resolve", "Smi24 9.9")[0] == 2


def test_the_library_lists_its_works_searches_them_and_says_what_the_draft_rests_on(quilt: Path) -> None:
    assert (
        _run(quilt, "library")[1]
        == "The library holds 1 works:\n  Smi24 (q-0001-ref): 3 results, 1 stubs; no document\n"
    )
    code, said = _run(quilt, "library", "search", "hom", "compact")
    assert (
        code == 0
        and said
        == "Definition 1.1 of Smi24 (q-0002), in its text: … A \\emph{widget} is a compact set in $\\Hom(A, B)$. …\n"
    )
    assert "Lemma 1.2" in _run(quilt, "library", "search", "smorgrav", "bound")[1]
    assert _run(quilt, "library", "search", "widget", "--taxon", "lemma")[1].count("\n") == 1
    code, said = _run(quilt, "library", "rests")
    assert (
        said
        == "Proposition 2.10 of Smi24 (q-0004), a stub: cited at main.tex:3\nSmi24 (q-0001-ref): cited at main.tex:4\n"
    )


def test_a_search_reads_a_command_and_its_argument_as_two_words(quilt: Path) -> None:
    assert find.plain("A \\emph{compact} set in \\mathbb{R}") == "a emph compact set in mathbb r"
    store.write(quilt, [Node("q-0005", "lemma", "Every widget is \\emph{Lipschitz} on $\\mathbb{R}$.\n", number="1.3", source=REF.id)], how="extracted", by="loom")  # fmt: skip
    assert _run(quilt, "library", "search", "lipschitz", "r")[1].startswith("Lemma 1.3 of Smi24 (q-0005), in its text:")


def test_the_library_s_reads_are_an_agent_s_and_over_mcp_and_attaching_is_the_person_s(
    quilt: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert {"loom_library", "loom_library_search", "loom_library_rests", "loom_library_digest"} <= set(tools())
    monkeypatch.setenv("CLAUDECODE", "1")
    assert _run(quilt, "library", "search", "widget")[0] == 0
    (quilt / "w.pdf").write_bytes(b"%PDF-1.5\n")
    code, said = _run(quilt, "library", "attach", "Smi24", str(quilt / "w.pdf"))
    assert code == 2 and "loom library attach is the person's to run" in said
