"""The documents an agent edits (plan 0.17.1, 0.22.6): its copies in `.loom/agents/copies/`, derived ids, and the border an agent's permission file draws."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from loom.scan.labels import derived_of, is_id_shaped, plain_key
from loom.scan.quilt import load_quilt
from loom.scan.scan import scan
from tests.helpers import json_of, ok, refused, run
from tests.unit._quilts import demo, denying

AS = ["--as", "Markas Hecht"]

# A hand-made agent document drafted from two of the demo's inline nodes, each defined id derived and the reference between them rewritten, as `loom draft --ai` writes one.
AIDOC = r"""\documentclass{amsart}
\usepackage{amsmath,amssymb,amsthm}
\usepackage{loom}
\theoremstyle{plain}
\newtheorem{proposition}{Proposition}
\theoremstyle{remark}
\newtheorem{remark}{Remark}
\begin{document}
\begin{remark}\label{dm-0004-ai}
Closedness is where the involution being an automorphism matters.
\end{remark}
\begin{proposition}[Functoriality]\label{dm-0005-ai}
A map of widgets restricts to their fixed loci; compare Remark~\ref{dm-0004-ai}.
\end{proposition}
\end{document}
"""


@pytest.fixture(autouse=True)
def local_reviewer() -> None:
    """Status reports the local reviewer's acceptance, so the reviewer is the author who accepts."""
    from loom.scan.quilt import save_author

    save_author("Markas Hecht")


def with_copy(tmp_path: Path, name: str = "aidoc.tex", text: str = AIDOC) -> Path:
    """The demo quilt with an agent's copy of `drafting/main.tex` in `.loom/agents/copies/`, made by `loom draft` and then rewritten to `text`, as an agent edits one."""
    q = demo(tmp_path)
    ok("draft", "drafting/main.tex", "--ai", name, cwd=q)
    (q / ".loom" / "agents" / "copies" / name).write_text(text, encoding="utf-8")
    return q


def codes(q: Path, code: int = 0) -> list[dict]:  # type: ignore[type-arg]
    """`loom lint --json`, which exits 1 when it finds an error."""
    diagnostics: list[dict] = json_of("lint", "--json", cwd=q, code=code)["diagnostics"]  # type: ignore[type-arg]
    return diagnostics


def test_a_derived_id_names_its_counterpart() -> None:
    assert is_id_shaped("zk-0001-ai") and derived_of("zk-0001-ai") == "zk-0001"
    assert plain_key("zk-0001-ai/proof/2") == "zk-0001/proof/2" and plain_key("zk-0001/proof") == "zk-0001/proof"
    assert derived_of("zk-0001") is None and not is_id_shaped("zk-001-ai")
    assert derived_of("zk-01-ai") is None


def test_an_agents_document_is_live_and_its_nodes_are_derived(tmp_path: Path) -> None:
    q = with_copy(tmp_path)
    result = scan(load_quilt(q))
    assert ".loom/agents/copies/aidoc.tex" in result.masters
    assert result.document_role(".loom/agents/copies/aidoc.tex") == "agent"
    assert result.document_role("drafting/main.tex") == "person"
    assert result.default_master == "drafting/main.tex"
    assert result.nodes["dm-0004-ai"].derived_of == "dm-0004"
    assert result.nodes["dm-0004"].derived_of is None
    assert any(e.src == "dm-0005-ai" and e.to == "dm-0004-ai" for e in result.edges.edges)
    assert not [d for d in codes(q) if d["code"] in ("loom:derived-id-in-person-document", "duplicate-id")]


def test_status_and_the_manifest_count_the_persons_nodes_once(tmp_path: Path) -> None:
    q = with_copy(tmp_path)
    keys = json_of("status", "--json", cwd=q)["keys"]
    assert "dm-0004" in keys and "dm-0004-ai" not in keys
    ok("build", cwd=q)
    m = json.loads((q / ".loom/cache/site" / "manifest.json").read_text())
    # an agent's document is the one the history made: `copy_of` says whose copy it is, and no master carries a directory
    assert {x["path"]: x.get("copy_of") for x in m["masters"]} == {
        "drafting/main.tex": None,
        "drafting/outline.tex": None,
        ".loom/agents/copies/aidoc.tex": "drafting/main.tex",
    }
    assert not [x for x in m["masters"] if "directory" in x]
    assert m["nodes"]["dm-0004-ai"]["derived_of"] == "dm-0004" and "derived_of" not in m["nodes"]["dm-0004"]
    assert not [s for s in m["search"] if s["key"].endswith("-ai")]


def test_two_definitions_of_a_derived_id_are_a_duplicate_id(tmp_path: Path) -> None:
    q = with_copy(tmp_path)
    (q / ".loom" / "agents" / "copies" / "second.tex").write_text(AIDOC, encoding="utf-8")
    dup = [d for d in codes(q) if d["code"] == "duplicate-id"]
    assert {k for d in dup for k in d.get("keys", [])} >= {"dm-0004-ai"} or any(
        "dm-0004-ai" in d["message"] for d in dup
    )
    # two documents each define it once, which LaTeX accepts: loom's model, the agent's to keep
    assert {(d["severity"], d["class"], d["owner"]) for d in dup} == {("warning", "model", "copy")}


def test_a_persons_document_neither_defines_nor_cites_a_derived_id(tmp_path: Path) -> None:
    q = with_copy(tmp_path)
    main = q / "drafting" / "main.tex"
    main.write_text(main.read_text().replace("matters; a merely", "matters (Remark~\\ref{dm-0004-ai}); a merely"))
    outline = q / "drafting" / "outline.tex"
    outline.write_text(
        outline.read_text().replace(
            "\\end{document}", "\\begin{remark}\\label{dm-0099-ai}Mine.\\end{remark}\n\\end{document}"
        )
    )
    found = [d["message"] for d in codes(q, 1) if d["code"] == "loom:derived-id-in-person-document"]
    assert any("cites dm-0004-ai" in x for x in found), found
    assert any(x.startswith("dm-0099-ai is an agent document's id") for x in found), found


def test_a_persons_reference_resolves_to_the_persons_label_once_a_copy_defines_it_too(tmp_path: Path) -> None:
    """T093: a label holding a space was left as it was in the copy, which then defined it as the person does; the copy's sorted first, so the person's own `\\ref` reached the copy's node and Problems said the person's document does not reach it. Each document's reference now reads its own label."""
    q = demo(tmp_path)
    main = q / "drafting" / "main.tex"
    text = main.read_text().replace(
        "\\begin{remark}\\label{dm-0004}", "\\begin{remark}\\label{dm-0004}\\label{Rem: closed}"
    )
    main.write_text(text.replace("restricts to a map", "restricts, as Remark~\\ref{Rem: closed} says, to a map"))
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", cwd=q)
    copy = AIDOC.replace("\\label{dm-0004-ai}", "\\label{dm-0004-ai}\\label{Rem: closed}").replace(
        "Remark~\\ref{dm-0004-ai}", "Remark~\\ref{Rem: closed}"
    )
    (q / ".loom" / "agents" / "copies" / "aidoc.tex").write_text(copy, encoding="utf-8")
    result = scan(load_quilt(q))
    spaced = {(e.src, e.to) for e in result.edges.edges if e.label == "Rem: closed"}
    assert spaced == {("dm-0005", "dm-0004"), ("dm-0005-ai", "dm-0004-ai")}, spaced
    assert result.assembly.scope("drafting/main.tex")["Rem: closed"] == "dm-0004"
    assert result.assembly.scope(".loom/agents/copies/aidoc.tex")["Rem: closed"] == "dm-0004-ai"
    wrong = [d for d in codes(q) if d["code"] in ("loom:reference-to-loose", "loom:duplicate-label", "dangling-link")]
    assert not wrong, wrong


def test_an_agent_copy_flattened_elsewhere_stays_an_agents(tmp_path: Path) -> None:
    """Whose a document is comes from the history, not its directory: a copy linearized out of the agent's directory is still the agent's, and still a copy of the same document."""
    q = with_copy(tmp_path)
    ok("linearize", ".loom/agents/copies/aidoc.tex", "--to", "flat.tex", "--no-check", cwd=q)
    result = scan(load_quilt(q))
    assert "flat.tex" in result.masters and ".loom/agents/copies/aidoc.tex" not in result.masters
    assert result.document_role("flat.tex") == "agent"
    assert result.default_master == "drafting/main.tex"


def test_nothing_in_an_agents_document_is_accepted(tmp_path: Path) -> None:
    q = with_copy(tmp_path)
    refused(
        "accept",
        "dm-0004-ai",
        "--force",
        *AS,
        cwd=q,
        code=2,
        match="never accepted; acceptance belongs to the node it becomes, dm-0004",
    )
    refused(
        "accept",
        "--master",
        ".loom/agents/copies/aidoc.tex",
        "--yes",
        "--force",
        *AS,
        cwd=q,
        code=2,
        match="nothing in an agent's document is accepted",
    )
    ok("accept", "dm-0001", "dm-0002", "--force", *AS, cwd=q)
    from loom.records.ledger import read_ledger

    assert not [
        row for row in read_ledger(q) if row.key.endswith("-ai") or row.master.startswith(".loom/agents/copies/")
    ]


def test_the_allocator_skips_a_number_a_derived_id_holds(tmp_path: Path) -> None:
    q = with_copy(tmp_path, text=AIDOC.replace("dm-0005-ai", "dm-00Z0-ai"))
    assert ok("id", "--next", cwd=q).stdout.strip() == "dm-00Z1"
    # and `loom id` gives a derived node no second label
    assert "dm-00Z" not in ok("id", ".loom/agents/copies/aidoc.tex", cwd=q).stdout.replace("dm-00Z0-ai", "")


def test_an_agent_works_in_a_copy_of_a_document_the_quilt_protects(tmp_path: Path) -> None:
    """With the person's directory protected, an agent is denied it in Claude Code's file and by loom's own commands, and still copies a document from it into `.loom/agents/copies/`, which is always its own."""
    q = demo(tmp_path)
    denying(q, "drafting/")
    shutil.rmtree(q / ".loom/agents/instructions")
    shutil.rmtree(q / ".claude", ignore_errors=True)
    ok("ai", "init", cwd=q)
    perms = json.loads((q / ".claude" / "settings.json").read_text())["permissions"]
    assert "Edit(.loom/agents/copies/**)" in perms["allow"] and "Edit(/**/drafting/**)" in perms["deny"]
    doctor = {i["name"]: i["status"] for i in json.loads(run("doctor", "--json", cwd=q).stdout)["items"]}
    assert doctor["permissions"] == "ok"
    agent = {"AI_AGENT": "1"}
    refused("new", "lemma", "Mine", "--as", "Copy Agent", cwd=q, env=agent, code=2, match="deny names drafting/")
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", "--as", "Copy Agent", cwd=q, env=agent)
    assert (q / ".loom" / "agents" / "copies" / "aidoc.tex").is_file()


def test_init_makes_no_copies_directory_and_protects_nothing_of_the_persons(tmp_path: Path) -> None:
    ok("init", str(tmp_path / "q"), cwd=tmp_path)
    q = tmp_path / "q"
    text = (q / "config.toml").read_text()
    assert not (q / ".loom" / "agents" / "copies").exists() and "drafting" not in text
    assert "[agents]\n" in text and "\ndeny = []\n" in text and load_quilt(q).config.agents_deny == []


# ---- the copy (phase 2) ---------------------------------------------------------------------------------------


def copy_of_main(tmp_path: Path) -> Path:
    """The demo quilt with `loom draft drafting/main.tex --ai aidoc.tex` run in it."""
    q = demo(tmp_path)
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", cwd=q)
    return q


def test_the_copy_is_flat_and_every_label_it_defines_is_derived(tmp_path: Path) -> None:
    import re

    q = copy_of_main(tmp_path)
    text = (q / ".loom" / "agents" / "copies" / "aidoc.tex").read_text()
    assert "\\input{nodes" not in text, "every inclusion expanded"
    labels = re.findall(r"\\label\{([^}]*)\}", text)
    assert labels and all(lab.endswith("-ai") for lab in labels)
    assert "\\label{dm-0001-ai}" in text and "\\label{eq:fix-ai}" in text
    assert "\\ref{lem:orbits-ai}" in text and "\\eqref{eq:fix-ai}" in text
    assert "\\cite[Proposition 3.2]{Calloway14}" in text  # a citation is no label
    lint = codes(q)
    assert not [d for d in lint if d["severity"] == "error"], lint


def test_a_label_holding_a_space_or_braces_is_derived_in_the_copy_and_plain_again_after() -> None:
    """T093: a label TeX accepts with a space or a group in it (`Def: contact order`, `Eqn: LL_{N/S}`) was left as it was in the copy, so the copy defined the person's label; it now takes the suffix, its references with it, and loses it again where the copy's text comes back."""
    from loom.reshape.copy import derive_labels
    from loom.scan.labels import rename_labels

    source = (
        "\\begin{remark}\\label{Def: contact\n  order}\\label{Eqn: LL_{N/S}}x\\end{remark}\n"
        "See \\ref{Def: contact order}, \\eqref{Eqn: LL_{N/S}} and \\cref{Def: contact order,Eqn: LL_{N/S}}.\n"
    )
    copy, labels = derive_labels(source)
    assert labels == {"Def: contact order": "Def: contact order-ai", "Eqn: LL_{N/S}": "Eqn: LL_{N/S}-ai"}
    assert "\\label{Def: contact order-ai}\\label{Eqn: LL_{N/S}-ai}" in copy
    assert "\\ref{Def: contact order-ai}, \\eqref{Eqn: LL_{N/S}-ai}" in copy
    assert "\\cref{Def: contact order-ai,Eqn: LL_{N/S}-ai}" in copy
    plain = rename_labels(copy, plain=True)
    assert "\\label{Def: contact order}\\label{Eqn: LL_{N/S}}" in plain
    assert "\\cref{Def: contact order,Eqn: LL_{N/S}}" in plain


def test_a_copy_of_a_document_with_a_spaced_label_defines_none_of_the_persons(tmp_path: Path) -> None:
    q = demo(tmp_path)
    main = q / "drafting" / "main.tex"
    text = main.read_text().replace(
        "\\begin{remark}\\label{dm-0004}", "\\begin{remark}\\label{dm-0004}\\label{Rem: closed}"
    )
    main.write_text(text.replace("restricts to a map", "restricts, as Remark~\\ref{Rem: closed} says, to a map"))
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", cwd=q)
    copy = (q / ".loom" / "agents" / "copies" / "aidoc.tex").read_text()
    assert "\\label{Rem: closed-ai}" in copy and "\\ref{Rem: closed-ai}" in copy
    lint = codes(q)
    assert not [d for d in lint if d["code"] in ("loom:duplicate-label", "loom:reference-to-loose")], lint


def test_a_bibitem_key_with_a_colon_and_a_space_is_a_key(tmp_path: Path) -> None:
    """T093: `\\bibitem[Pa1]{Parker: log}` is a key TeX takes and a `\\cite` names, which gathering refused as "the entry has no key"; with an agent's copy beside the document it is gathered once, and the citation reaches its work."""
    from loom.library.gather import gather

    q = demo(tmp_path)
    main = q / "drafting" / "main.tex"
    text = main.read_text().replace("restricts to a map", "restricts~\\cite[Lemma 2]{Parker: log} to a map")
    items = "\\begin{thebibliography}{9}\n\\bibitem[Pa1]{Parker:\n  log} R. Parker, \\emph{Logs}, 2001.\n\\end{thebibliography}\n"
    main.write_text(text.replace("\\end{document}", items + "\\end{document}"))
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", cwd=q)
    assert not [d for d in codes(q) if d["code"] == "loom:bib-entry-refused"]
    made = gather(scan(load_quilt(q)))
    assert not made.refused and len(made.made) == 1, made
    result = scan(load_quilt(q))
    assert "Parker: log" in result.refs
    cited = [c for c in result.edges.cites if c.citekey == "Parker: log"]
    assert {c.src for c in cited} == {"dm-0005", "dm-0005-ai"} and all(
        c.ref == result.refs["Parker: log"] for c in cited
    )


def test_the_copy_step_records_a_readable_base_for_every_node(tmp_path: Path) -> None:
    from loom.history.ledger import load_history
    from loom.history.versions import read_version

    q = copy_of_main(tmp_path)
    result = scan(load_quilt(q))
    history = load_history(result.quilt.history_dir)
    line = history.entries[-1]
    assert (
        line.action == "copy"
        and line.get("from") == "drafting/main.tex"
        and line.get("to") == ".loom/agents/copies/aidoc.tex"
    )
    bases = history.bases(".loom/agents/copies/aidoc.tex", result.masters)
    assert bases == line.get("bases")
    assert {"dm-0001-ai", "dm-0002-ai", "dm-0003-ai", "dm-0005-ai"} <= set(bases)
    for derived, base in bases.items():
        assert base["key"] == plain_key(derived)
        read_version(history, base["key"], str(base["step"]))  # the base is a version loom can read back
    assert history.copy_of(".loom/agents/copies/aidoc.tex", result.masters) == "drafting/main.tex"
    # the step keeps the source's flat text, which staleness compares the prose and preamble against
    assert (history.dir / (line.dir or "") / "main.tex").read_text().startswith("\\documentclass")
    assert re.search(r"^0002  copy  ", ok("history", cwd=q).stdout, re.M)
    ok("history", "verify", cwd=q)


def test_one_copy_per_document_never_over_a_file(tmp_path: Path) -> None:
    q = copy_of_main(tmp_path)
    refused(
        "draft",
        "drafting/main.tex",
        "--ai",
        "again.tex",
        cwd=q,
        code=2,
        match="overlaps .loom/agents/copies/aidoc.tex",
    )
    refused("draft", "drafting/outline.tex", "--ai", "aidoc.tex", cwd=q, code=2, match="exists; draft never overwrites")
    # a document is named by its path, so an agent's document may share a stem with one of the person's
    ok("draft", "drafting/outline.tex", "--ai", "main.tex", cwd=q)
    assert {"drafting/main.tex", ".loom/agents/copies/main.tex"} <= set(scan(load_quilt(q)).masters)
    refused("draft", ".loom/agents/copies/aidoc.tex", "--ai", "copy2.tex", cwd=q, code=2, match="is an agent document")
    refused("draft", "drafting/missing.tex", "--ai", "x.tex", cwd=q, code=2, match="is not a live document")


def test_a_copy_is_stale_when_the_persons_side_moves_mathematically(tmp_path: Path) -> None:
    q = copy_of_main(tmp_path)
    assert json_of("ai", "drafts", "--json", cwd=q)["copies"] == [
        {
            "copy": ".loom/agents/copies/aidoc.tex",
            "source": "drafting/main.tex",
            "scope": {"kind": "document"},
            "suffix": "-ai",
            "context": None,
            "context_changed": False,
            "stale": False,
            "changed": [],
            "gone": [],
            "prose": False,
            "preamble": False,
        }
    ]
    assert "aidoc.tex  drafted from drafting/main.tex  fresh" in ok("ai", "drafts", cwd=q).stdout
    # a display name is no mathematical change
    node = q / "drafting" / "nodes" / "dm-0001.tex"
    node.write_text("% !LOOM name: The widget\n" + node.read_text())
    assert json_of("ai", "drafts", "--json", cwd=q)["copies"][0]["stale"] is False
    (q / "drafting" / "nodes" / "dm-0002.tex").write_text(
        (q / "drafting" / "nodes" / "dm-0002.tex").read_text().replace("one or two points", "at most two points")
    )
    main = q / "drafting" / "main.tex"
    main.write_text(
        main.read_text()
        .replace("the simplest object", "the plainest object")
        .replace("\\newcommand{\\Fix}", "\\newcommand{\\Mine}{m}\n\\newcommand{\\Fix}")
    )
    state = json_of("ai", "drafts", "--json", cwd=q)["copies"][0]
    assert state["stale"] and state["changed"] == ["dm-0002"] and state["prose"] and state["preamble"]
    said = " ".join(ok("ai", "drafts", cwd=q).stdout.split())  # the line wraps
    assert "stale: dm-0002 changed; the prose between nodes; the preamble" in said


def test_an_agent_may_make_a_copy_and_never_adopt_one(tmp_path: Path) -> None:
    """A copy writes only into `.loom/agents/copies/` and records its bases; the person's documents are untouched, so an agent may make one. Taking it back is the author's."""
    from loom.ai.layout import AGENT_COMMANDS

    assert {"draft", "ai drafts", "ai refresh"} <= AGENT_COMMANDS and "adopt" not in AGENT_COMMANDS
    q = demo(tmp_path)
    before = {p: p.read_bytes() for p in (q / "drafting").rglob("*") if p.is_file()}
    ok("draft", "drafting/main.tex", "--ai", "aidoc.tex", "--as", "Copy Agent", cwd=q, env={"CLAUDECODE": "1"})
    assert (q / ".loom" / "agents" / "copies" / "aidoc.tex").is_file()
    assert {p: p.read_bytes() for p in (q / "drafting").rglob("*") if p.is_file()} == before
    assert "aidoc.tex" in ok("ai", "drafts", cwd=q, env={"CLAUDECODE": "1"}).stdout


def test_the_copies_directory_holds_documents_a_step_made_that_define_derived_ids(tmp_path: Path) -> None:
    """A document written straight into `.loom/agents/copies/` has no step, so nothing can be adopted or refreshed from it, and a plain id defined there writes into the person's id space; lint refuses both, and adoption says why."""
    q = demo(tmp_path)
    (q / ".loom" / "agents" / "copies").mkdir(parents=True, exist_ok=True)
    (q / ".loom" / "agents" / "copies" / "scratch.tex").write_text(
        AIDOC.replace("dm-0005-ai", "dm-0901").replace("dm-0004-ai", "dm-0900-ai"), encoding="utf-8"
    )
    found = {d["code"]: d for d in codes(q)}  # loom's model, warnings that police the boundary for agents
    assert (
        found["loom:agent-document-unrecorded"]["severity"]
        == found["loom:plain-id-in-agent-document"]["severity"]
        == "warning"
    )
    assert [f["command"] for f in found["loom:agent-document-unrecorded"]["fixes"]] == [
        "loom draft drafting/main.tex --ai NAME.tex"
    ]
    assert (
        "dm-0901 is defined in .loom/agents/copies/scratch.tex" in found["loom:plain-id-in-agent-document"]["message"]
    )
    refused("adopt", ".loom/agents/copies/scratch.tex", "--json", cwd=q, code=2, match="is not a copy")


# ---- the interface other plans build on (phase 3) -------------------------------------------------------------


def test_the_fixtures_agent_copy_carries_every_field_the_interface_names() -> None:
    fixture = json.loads((Path(__file__).parents[1] / "fixture" / "manifest.json").read_text())
    masters = {m["path"]: m for m in fixture["masters"]}
    assert masters[".loom/agents/copies/aidoc.tex"]["copy_of"] == "drafting/main.tex"  # which says it is an agent's
    assert masters[".loom/agents/copies/aidoc.tex"]["fragment"] == "fragments/masters/.loom/agents/copies/aidoc.html"
    assert not [m for m in fixture["masters"] if "directory" in m]
    assert [m["path"] for m in fixture["masters"]][
        -1
    ] == ".loom/agents/copies/aidoc.tex"  # the person's documents first
    nodes = fixture["nodes"]
    assert nodes["sy-0002-ai"]["derived_of"] == "sy-0002" and nodes["sy-0002-ai"]["base"]["key"] == "sy-0002"
    # one of each kind a copy differs from its source by
    assert [k for k, n in nodes.items() if k.endswith("-ai") and "base" not in n]  # written new by the agent
    assert "sy-0202" in nodes and "sy-0202-ai" not in nodes  # deleted from the copy
    assert "sy-000A-ai" in nodes  # moved, unchanged


def test_the_fixtures_copy_is_stale_where_the_author_changed_a_node_after_it() -> None:
    q = Path(__file__).parents[1] / "quilts" / "synthetic"
    state = json_of("ai", "drafts", "--json", cwd=q)["copies"][0]
    assert state["copy"] == ".loom/agents/copies/aidoc.tex" and state["changed"] == ["sy-0001"] and not state["gone"]


def test_bases_follow_adopt_and_refresh_lines_and_a_move_of_the_copy(tmp_path: Path) -> None:
    from loom.history.ledger import append_entry, load_history

    q = copy_of_main(tmp_path)
    history_dir = load_quilt(q).history_dir
    moved = {"key": "dm-0002", "step": 1, "hash": "sha256:adopted"}
    append_entry(
        history_dir,
        "adopt",
        {"copy": ".loom/agents/copies/aidoc.tex", "taken": ["dm-0002-ai"], "kept": [], "bases": {"dm-0002-ai": moved}},
        "Markas Hecht",
    )
    refreshed = {"key": "dm-0003", "step": 1, "hash": "sha256:refreshed"}
    append_entry(
        history_dir,
        "refresh",
        {"copy": ".loom/agents/copies/aidoc.tex", "bases": {"dm-0003-ai": refreshed}},
        "An Agent",
    )
    (q / ".loom" / "agents" / "copies" / "aidoc.tex").rename(q / ".loom" / "agents" / "copies" / "agentdoc.tex")
    append_entry(
        history_dir,
        "move",
        {"from": ".loom/agents/copies/aidoc.tex", "to": ".loom/agents/copies/agentdoc.tex", "moved": False},
        "Markas Hecht",
    )
    result = scan(load_quilt(q))
    history = load_history(history_dir)
    bases = history.bases(".loom/agents/copies/agentdoc.tex", result.masters)
    assert bases["dm-0002-ai"] == moved and bases["dm-0003-ai"] == refreshed
    assert bases["dm-0001-ai"]["key"] == "dm-0001"
    assert (
        history.bases(".loom/agents/copies/aidoc.tex", result.masters) == bases
    )  # the path a record wrote leads to the same copy
    assert history.copy_of(".loom/agents/copies/agentdoc.tex", result.masters) == "drafting/main.tex"


def test_an_agent_drafting_a_document_is_the_actor_the_history_records(tmp_path: Path) -> None:
    """The re-grade: with `AI_AGENT=1`, `draft` recorded the author as the step's actor. An agent names itself, as it does for everything it writes, and is refused unnamed before anything is written."""
    q = demo(tmp_path)
    agent = {"AI_AGENT": "1"}
    refused("draft", "drafting/main.tex", "--ai", "review", cwd=q, env=agent, code=2, match="has not said who it is")
    assert not (q / ".loom" / "agents" / "copies" / "review.tex").exists()
    ok("draft", "drafting/main.tex", "--ai", "review", "--as", "Referee Agent", cwd=q, env=agent)
    lines = (q / ".loom" / "records" / "history" / "ledger.jsonl").read_text().splitlines()
    copy = json.loads(lines[-1])
    assert copy["action"] == "copy" and copy["actor"] == "Referee Agent"
