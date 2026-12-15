"""The agent-cost harness (`tests/tools/agentcost/`) plays a scenario in each arm and counts what each Claude call spent, with a fake `claude` on PATH so no test calls a model."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import ModuleType

import pytest

TOOLS = Path(__file__).resolve().parent / "tools" / "agentcost"
FAKE = Path(__file__).resolve().parent / "fake_claude.py"
PAPER = "\\documentclass{article}\n\\begin{document}\n\\begin{lemma}Assume $n\\ge 2k$.\\end{lemma}\n\\end{document}\n"
PATCH = "--- paper.tex\n+++ paper.tex\n@@ -1,4 +1,4 @@\n \\documentclass{article}\n \\begin{document}\n-\\begin{lemma}Assume $n\\ge 2k$.\\end{lemma}\n+\\begin{lemma}Assume $n\\ge 2k-1$.\\end{lemma}\n \\end{document}\n"
SCRIPT = {
    "scenario": "Z",
    "sessions": [
        {"id": "Z1", "turns": [
            {"type": "say", "text": "Proofread my paper."},
            {"type": "say", "text": "Show me what you found. [older]"},
            {"type": "act", "name": "keep-all", "intent": "keeps every change", "say_fallback": "Keep those changes. [denied]"},
            {"type": "act", "name": "nothing-to-say", "intent": "the agent already did it"},
        ]},
        {"id": "Z2", "turns": [
            {"type": "hand-edit", "patch": "patches/z.diff"},
            {"type": "say", "text": "What changed? [subagent]"},
        ]},
    ],
}  # fmt: skip


def load(name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """A harness module, loaded from the tools directory as it is run."""
    monkeypatch.syspath_prepend(str(TOOLS))
    spec = importlib.util.spec_from_file_location(f"agentcost_{name}", TOOLS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, f"agentcost_{name}", module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """run.py with only the fake `claude` on PATH, beside the system's own tools, and a launching session's variable in the environment."""
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text(f"#!{sys.executable}\n" + FAKE.read_text())
    (bin_dir / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setenv("CLAUDECODE", "1")
    return load("run", monkeypatch)


@pytest.fixture
def materials(tmp_path: Path) -> tuple[Path, Path]:
    """Scenario Z's materials (a paper and the person's hand edit) and its script, outside the root runs are made in."""
    m = tmp_path / "materials"
    (m / "Z" / "paper").mkdir(parents=True)
    (m / "Z" / "patches").mkdir()
    (m / "Z" / "paper" / "paper.tex").write_text(PAPER)
    (m / "Z" / "patches" / "z.diff").write_text(PATCH)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "Z.json").write_text(json.dumps(SCRIPT))
    return m, scripts


def calls(home: Path) -> list[dict[str, object]]:
    path = home / "fake-claude" / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_a_scenario_plays_in_both_arms_and_the_table_says_what_each_call_spent(
    run: ModuleType,
    materials: tuple[Path, Path],
    tmp_path: Path,
    isolated_home: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    m, scripts = materials
    root = tmp_path / "root"
    args = ["--materials", str(m), "--root", str(root), "--scenarios", "Z", "--reps", "1,2", "--scripts", str(scripts)]
    assert run.main(args) == 0
    out = capsys.readouterr().out
    plain = json.loads((root / "Z-plain-1" / "result.json").read_text())
    assert plain["status"] == "ok"
    say = [t for t in plain["turns"] if "tokens" in t]
    # the session's running totals become each call's own, with and without model_usage_since_last_result
    assert [t["cost_usd"] for t in say] == [0.1] * 4
    assert [t["usage_source"][:5] for t in say] == ["model", "diffe", "model", "model"]
    z1, z2 = plain["sessions"]["Z1"], plain["sessions"]["Z2"]
    assert (z1["claude_calls"], z1["cost_usd"], z1["tool_calls"], z1["denials"]) == (3, 0.3, 3, 1)
    assert z1["tokens"] == {"in": 30, "out": 300, "cache_read": 3000, "cache_write": 150}
    assert (z2["claude_calls"], z2["tool_calls_by_name"]) == (1, {"Read": 1, "Agent": 1, "subagent:Grep": 1})
    acts = [t for t in plain["turns"] if t["type"] == "act"]
    assert [t["surface"] for t in acts] == ["said", "none needed"]
    assert "2k-1" in (root / "Z-plain-1" / "work" / "paper.tex").read_text()

    seen = calls(isolated_home)
    assert len(seen) == 16  # four calls a run, two arms, two runs
    first, second, third = seen[0], seen[1], seen[3]
    sid = first["argv"][first["argv"].index("--session-id") + 1]
    assert second["argv"][second["argv"].index("--resume") + 1] == sid and "--session-id" in third["argv"]
    assert first["cwd"] == os.path.realpath(root / "Z-plain-1" / "work")
    assert "CLAUDECODE" not in first["env"] and first["env"]["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert first["argv"][-3:] == ["--disallowedTools", "WebSearch", "WebFetch"]
    v02 = next(c for c in seen if "Z-v02-1" in c["cwd"])
    assert "Bash(loom *)" in v02["argv"] and "Bash(loom *)" not in first["argv"]
    assert "--mcp-config" in v02["argv"] and "--mcp-config" not in first["argv"]
    assert v02["env"]["PATH"].startswith(str(root / "Z-v02-1" / "bin"))

    assert "| plain | 1 | Z1 | 0.30 | 30 | 300 | 3,000 | 150 | 3 | " in out
    assert "| Z | v02 | Z1, Z2 | 0.40, 0.40 | 0.40, 0.40 | +0.00 | 0.00 | within |" in out
    assert "Spent on these runs: $1.60." in out

    assert run.main(args) == 0  # a cell with a result is not played again
    assert len(calls(isolated_home)) == 16


def test_a_call_cut_off_counts_its_tokens_from_its_messages_and_leaves_its_dollars_unknown(
    run: ModuleType,
    materials: tuple[Path, Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    m, scripts = materials
    hang = {"scenario": "Z", "sessions": [{"id": "Z1", "turns": [{"type": "say", "text": "[hang]"}]}]}
    (scripts / "Z.json").write_text(json.dumps(hang))
    root = tmp_path / "root"
    # seconds are timed on the clock that stops while the machine sleeps, as the timeout's is, never the wall clock
    monkeypatch.setattr(run.time, "time", lambda: 0.0)
    args = ["--materials", str(m), "--root", str(root), "--scenarios", "Z", "--arms", "plain", "--reps", "1"]
    run.main([*args, "--scripts", str(scripts), "--turn-timeout", "1"])
    result = json.loads((root / "Z-plain-1" / "result.json").read_text())
    (turn,) = result["turns"]
    assert (result["status"], turn["outcome"], turn["cost_usd"]) == ("completed-with-errors", "timeout", None)
    assert turn["tokens"]["out"] == 100 and turn["wall_s"] >= 1
    assert result["totals"]["cost_known"] is False
    assert "| plain | 1 (completed-with-errors) | Z1 | 0.00? |" in capsys.readouterr().out


def test_a_cell_whose_folder_claude_code_already_remembers_is_not_played(
    run: ModuleType, materials: tuple[Path, Path], tmp_path: Path, isolated_home: Path
) -> None:
    m, scripts = materials
    root = tmp_path / "root"
    memory = run.project_dir(root / "Z-plain-1" / "work") / "memory"
    memory.mkdir(parents=True)
    (memory / "MEMORY.md").write_text("- an earlier attempt's findings\n")
    run.main(
        [
            "--materials",
            str(m),
            "--root",
            str(root),
            "--scenarios",
            "Z",
            "--arms",
            "plain",
            "--reps",
            "1",
            "--scripts",
            str(scripts),
        ]
    )
    assert json.loads((root / "Z-plain-1" / "result.json").read_text())["status"] == "stale-memory"
    assert calls(isolated_home) == []


def test_runs_are_never_made_inside_a_repository(
    run: ModuleType, materials: tuple[Path, Path], tmp_path: Path, isolated_home: Path
) -> None:
    m, scripts = materials
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)
    with pytest.raises(SystemExit, match="inside a git work tree"):
        run.main(
            [
                "--materials",
                str(m),
                "--root",
                str(tmp_path / "repo" / "runs"),
                "--scripts",
                str(scripts),
                "--scenarios",
                "Z",
            ]
        )
    assert calls(isolated_home) == []


def test_v02s_loom_is_this_trees_own_with_its_home_in_the_cells_scratch_its_modes_skills_its_orientation_a_rule_and_its_mcp_server_attached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arms = load("arms", monkeypatch)
    m = tmp_path / "m"
    (m / "paper").mkdir(parents=True)
    cell = arms.Cell("Z", "v02", "1", tmp_path / "rd", m)
    arm = arms.V02Arm(loom_bin=Path("/usr/bin/env"))
    arm.setup(cell)
    shown = subprocess.run([str(tmp_path / "rd" / "bin" / "loom")], capture_output=True, text=True, check=True).stdout
    assert f"HOME={cell.home}\n" in shown and f"XDG_CONFIG_HOME={cell.home / '.config'}\n" in shown
    assert (cell.work / ".claude" / "skills" / "loom-referee" / "SKILL.md").is_file()  # the modes, as skills
    assert (cell.work / ".claude" / "rules" / "loom.md").is_file()  # the orientation, a rule read in every session
    config = json.loads((cell.rd / "mcp.json").read_text())
    assert config == {"mcpServers": {"loom": {"command": str(cell.rd / "bin" / "loom"), "args": ["mcp"]}}}
    assert arm.flags(cell) == ["--mcp-config", str(cell.rd / "mcp.json")] and "mcp__loom" in arm.allowed(cell)
    assert arm.served is None  # env is no loom: nothing serves, and the arm goes on without
    if arms.LOOM_BIN.exists():
        arm = arms.V02Arm()
        arm.setup(cell)  # a folder with no document is served at once, its files alone
        try:
            assert arm.served is not None or "the viewer is not built" in (cell.rd / "serve.log").read_text()
            version = subprocess.run(
                [str(tmp_path / "rd" / "bin" / "loom"), "--version"], capture_output=True, text=True, check=True
            )
            assert version.stdout.startswith("loom 0.2")
        finally:
            arm.teardown(cell)
        assert arm.served is None


def test_where_the_paper_s_folder_holds_several_documents_v02_reads_the_one_the_script_names_as_the_person_chooses_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loom import tex

    arms = load("arms", monkeypatch)
    m = tmp_path / "m"
    (m / "paper" / "refs" / "1112.1548").mkdir(parents=True)
    (m / "paper" / "draft.tex").write_text(PAPER)
    (m / "paper" / "refs" / "1112.1548" / "main.tex").write_text(PAPER)  # a cited work's source, a document too
    cell = arms.Cell("C", "v02", "1", tmp_path / "rd", m, "draft.tex")
    arms.V02Arm(loom_bin=Path("/usr/bin/env")).setup(cell)
    assert tex.documents(cell.work) == ["draft.tex", "refs/1112.1548/main.tex"]
    assert json.loads((TOOLS / "scenarios" / "C.json").read_text())["main"] == "draft.tex"  # its refs/ hold four more


def test_v02_files_an_agent_s_comment_replies_to_it_as_the_person_through_the_server_and_counts_the_replies_answered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from conftest import serving
    from loom import records
    from loom.serve import listen
    from test_records import Quilt, Served

    arms = load("arms", monkeypatch)
    q = Quilt(tmp_path)
    cell = arms.Cell("R", "v02", "1", tmp_path / "rd", tmp_path / "m")
    cell.rd.mkdir()
    cell.work.symlink_to(q.root)
    (cell.materials / "paper").mkdir(parents=True)
    arm = arms.V02Arm(loom_bin=Path("/bin/echo"))  # the comment's command line, said back
    arm.setup(cell)
    comment = {"what": "Lemma 1", "quote": "an even cycle", "says": "Why even?"}
    assert arm.act(cell, {"name": "agent-comment", "comment": comment}) == "comment Lemma 1 --quote an even cycle --says Why even?"  # fmt: skip
    assert arm.act(cell, {"name": "reply", "body": "Is it?"}) is None  # no server to reply through
    filed = records.file_comment(q.root, "main.tex", q.now(), "0", "Why even?", quote="an even cycle", by="agent")
    assert arm.replies(cell) == {"asked": 0, "answered": 0} and arms.Plain().replies(cell) is None
    server = listen(serving(Served(q)), q.root, 0)  # type: ignore[arg-type]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    arm.port = server.server_address[1]
    try:
        said = arm.act(cell, {"name": "reply", "body": "Is it bipartite?"})
        assert said is not None and said.startswith(f"replied to {filed.id}: ") and '"task": "t-' in said
    finally:
        server.shutdown()
        server.server_close()
    assert [r.body for r in records.read(q.root).comments[filed.id].thread] == ["Is it bipartite?"]
    assert arm.replies(cell) == {"asked": 1, "answered": 0}
    records.reply(q.root, filed.id, "Yes: its cycles are even.", by="agent")
    assert arm.replies(cell) == {"asked": 1, "answered": 1}


def test_runs_are_never_made_in_claude_code_s_own_temporary_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    run = load("run", monkeypatch)
    said = run.unsafe_root(Path(f"/tmp/claude-{os.getuid()}/some-session/scratchpad/runs"))
    assert said is not None and "reads none of the folder's instructions" in said


def test_the_verdict_compares_like_with_like_and_wants_two_plain_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    table = load("table", monkeypatch)

    def result(arm: str, rep: str, dollars: dict[str, float]) -> dict[str, object]:
        s = {k: {"cost_usd": v} for k, v in dollars.items()}
        return {"scenario": "A", "arm": arm, "rep": rep, "status": "ok", "sessions": s}

    plain = [result("plain", "1", {"A1": 1.6, "A2": 3.4}), result("plain", "2", {"A1": 1.7, "A2": 3.8})]
    (c,) = table.compare([*plain, result("v02", "1", {"A1": 1.9})])
    assert (c["sessions"], c["verdict"], round(c["excess"], 2), round(c["spread"], 2)) == (["A1"], "beyond", 0.25, 0.1)
    (c,) = table.compare([*plain, result("v02", "1", {"A1": 1.7, "A2": 3.9})])
    assert c["verdict"] == "within"
    (c,) = table.compare([plain[0], result("v02", "1", {"A1": 1.6, "A2": 3.4})])
    assert c["verdict"] == "one plain run, no spread yet"


def test_the_table_gives_the_rate_of_replies_an_agent_answered_over_the_runs_that_counted_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = load("table", monkeypatch)
    run = {"scenario": "R", "arm": "v02", "status": "ok", "sessions": {}}
    shown = table.render(
        [
            {**run, "rep": "1", "replies": {"asked": 1, "answered": 1}},
            {**run, "rep": "2", "replies": {"asked": 1, "answered": 0}},
            {**run, "scenario": "A", "rep": "1"},
        ]
    )
    assert "| R | v02 | 2 | 1 | 0 |" in shown and "Rate: 1 of 2 answered in the thread." in shown
    assert "| A | v02 | 1 |" not in shown


def test_the_scenarios_name_only_turns_the_harness_plays() -> None:
    for path in sorted((TOOLS / "scenarios").glob("*.json")):
        script = json.loads(path.read_text())
        assert script["scenario"] == path.stem
        for session in script["sessions"]:
            for turn in session["turns"]:
                assert turn["type"] in ("say", "act", "hand-edit")
                assert turn.get("text") or turn.get("name") or turn.get("patch")
