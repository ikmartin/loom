"""The library's node files and its folder: a file reads and writes back byte for byte, a write is checked as a whole and placed whole, and an id once written down is never given again."""

from __future__ import annotations

from pathlib import Path

import pytest

from loom import records
from loom.library import node, store
from loom.library.node import Node

#: The spec's lemma (`docs/specs/nodes.md` §12), as loom writes it.
LEMMA = """+++
schema = 1
id = "tq-00K3"
taxon = "lemma"
number = "3.2"
title = "Test lemma"
source = "tq-00A1-ref"
label = "lem:test"
pages = "12"
anchors = {tq-00K3-eq00 = "3.3"}
uses = ["tq-00A4"]
+++
Let $W$ be a widget (Definition~\\ref{tq-00A4}). Then
\\begin{equation}\\label{tq-00K3-eq00}
  |x| \\le \\diam W .
\\end{equation}
"""
WORK = Node("tq-00A1-ref", "reference", "@article{Smi24,\n  title = {Widgets},\n}\n")
DEFINITION = Node("tq-00A4", "definition", "A \\emph{widget} is compact.\n", number="2.1", source="tq-00A1-ref")


def test_a_node_file_reads_and_writes_back_byte_for_byte() -> None:
    n = node.parse(LEMMA.encode(), "tq-00K3.tex")
    assert (n.kind, n.number, n.anchors, n.uses) == ("statement", "3.2", {"tq-00K3-eq00": "3.3"}, ("tq-00A4",))
    assert node.dump(n) == LEMMA.encode()
    assert node.dump(Node("tq-00B7", "lemma", number="2.1", source="tq-00B1-ref")).endswith(b"+++\n")


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("tq-00K3.tex", LEMMA.replace('id = "tq-00K3"', 'id = "tq-00K4"')),
        ("tq-00K3.tex", LEMMA.replace('taxon = "lemma"', 'taxon = "proof"')),
        ("tq-00K3.tex", LEMMA.replace('pages = "12"', 'pdf = "sha256:00"')),
        ("tq-00K3.tex", LEMMA.replace("schema = 1", "schema = 2")),
        ("tq-00K3.tex", LEMMA.replace("+++\nLet", "Let")),
        ("tq-00K3.node", LEMMA),
        (
            "tq-00A1-ref.tex",
            '+++\nschema = 1\nid = "tq-00A1-ref"\ntaxon = "reference"\npdf = "../../../x"\n+++\n@misc{k,}\n',
        ),
    ],
    ids=["id", "taxon", "key", "schema", "fence", "suffix", "hash"],
)
def test_a_file_failing_a_reading_check_is_unreadable(name: str, text: str) -> None:
    with pytest.raises(node.Unreadable):
        node.parse(text.encode(), name)


def test_a_body_s_pointers_are_read_outside_its_comments() -> None:
    body = "By \\cref{a,b} and \\cite[Lemma 2]{k1, k2}, see \\crefrange{c}{d}. % \\ref{e}\n\\label{x}\\href{u}{v}\\myref{z}"
    got = [(p.kind, p.keys) for p in node.pointers(body)]
    assert got == [
        ("ref", ("a", "b")),
        ("cite", ("k1", "k2")),
        ("ref", ("c", "d")),
        ("label", ("x",)),
        ("unread", ("z",)),
    ]


def test_a_write_is_checked_whole_and_logged(tmp_path: Path) -> None:
    lemma = node.parse(LEMMA.encode(), "tq-00K3.tex")
    with pytest.raises(records.Refused, match="tq-00A4"):
        store.write(tmp_path, [WORK, lemma], how="extracted", by="agent")
    assert store.load(tmp_path).nodes == {}
    lib = store.write(tmp_path, [WORK, lemma, DEFINITION], how="extracted", by="agent")
    assert sorted(lib.nodes) == ["tq-00A1-ref", "tq-00A4", "tq-00K3"]
    assert (tmp_path / store.NODES / "tq-00K3.tex").read_text() == LEMMA
    assert store.written(tmp_path)["tq-00K3"] == (lib.hashes["tq-00K3"], "extracted")
    assert lib.reference("SMI24") == WORK
    bad = Node("tq-00K5", "lemma", "By \\ref{tq-00A4}.", source="tq-00A1-ref")
    with pytest.raises(records.Refused, match="uses and mentions do not list"):
        store.write(tmp_path, [bad], how="extracted", by="agent")


def test_an_id_written_down_anywhere_is_never_given_again(tmp_path: Path) -> None:
    lib = store.load(tmp_path)
    assert store.mint(tmp_path, lib, 2) == ["q-0001", "q-0002"]
    store.log(tmp_path, "fetched", "person", work="q-000Z-ref")
    assert store.mint(tmp_path, lib) == ["q-0010"]
    assert store.mint_proof(tmp_path, lib, "q-0003", taken="q-0003-proof00 q-0003-proof07") == "q-0003-proof08"
    (tmp_path / "quilt.toml").write_text('[library]\nprefix = "rl"\n')
    assert store.mint(tmp_path, lib) == ["rl-0001"]


def test_the_library_s_log_is_broken_at_line_feeds_alone(tmp_path: Path) -> None:
    (tmp_path / store.LOG).parent.mkdir(parents=True)
    store.log(tmp_path, "asked", "agent", words="one\u2028two\x85three")
    assert [e["words"] for e in store.events(tmp_path)] == ["one\u2028two\x85three"]
