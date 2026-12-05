"""Play the value study's scenarios in each arm and print what the agent spent: tokens, dollars, tool calls and seconds, per session and per scenario.

Usage: python3 tests/tools/agentcost/run.py --materials DIR --root DIR [--scenarios A,B,C,D] [--arms plain,v02] [--reps 1,2] [--sessions A1,A2] [--model opus] [--turn-timeout 1500] [--force]

README.md beside this file says what a run needs, costs and leaves. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import table  # noqa: E402
from arms import ARMS, Cell, Plain  # noqa: E402

Json = dict[str, Any]

# The common call, the same in every arm: file tools, subagents, and Bash for git, TeX and read-only shell commands, each with a bare and an argument form.
BASH_CMDS = "git latexmk pdflatex xelatex lualatex bibtex biber latexdiff pdftotext python3 ls cat grep rg find head tail wc sed diff mkdir cp mv date echo cd pwd".split()
FILE_TOOLS = "Read Edit Write Glob Grep NotebookEdit Task Agent Skill TodoWrite".split()
COMMON_ALLOWED = FILE_TOOLS + [f"Bash({c})" for c in BASH_CMDS] + [f"Bash({c} *)" for c in BASH_CMDS]
DISALLOWED = ["WebSearch", "WebFetch"]  # both papers are on arXiv; a fetch would find their seeded errors by diffing
TOKENS = {
    "in": "inputTokens",
    "out": "outputTokens",
    "cache_read": "cacheReadInputTokens",
    "cache_write": "cacheCreationInputTokens",
}
MESSAGE_TOKENS = {
    "in": "input_tokens",
    "out": "output_tokens",
    "cache_read": "cache_read_input_tokens",
    "cache_write": "cache_creation_input_tokens",
}


def base_env() -> dict[str, str]:
    """The Claude process's environment before the arm's: the launching session's own Claude Code variables never reach a subject, nor the account's claude.ai connectors."""
    keep = ("HOME", "USER", "LOGNAME", "PATH", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.setdefault("LANG", "en_US.UTF-8")
    env.update({"TERM": "dumb", "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "DISABLE_AUTOUPDATER": "1"})
    return env


def project_dir(work: Path) -> Path:
    """Claude Code's folder under ~/.claude/projects for sessions started in `work`: its real path with every character but a letter or digit as '-'."""
    return Path(os.environ["HOME"]) / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(work))


def unsafe_root(root: Path) -> str | None:
    """Why `root` cannot hold runs, or None: inside a git work tree a paper could be committed, below a CLAUDE.md or AGENTS.md every session would read it, and in Claude Code's own temporary folder, as a launching session's scratch is, no session reads the folder's own instructions, so an arm's rule would go unread."""
    p = root.resolve()
    own = Path(f"/tmp/claude-{os.getuid()}").resolve()
    if p == own or own in p.parents:
        return (
            f"{root} is in Claude Code's own temporary folder, where a session reads none of the folder's instructions"
        )
    while not p.exists():
        p = p.parent
    if subprocess.run(["git", "-C", str(p), "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0:
        return f"{root} is inside a git work tree"
    found = [q / n for q in (p, *p.parents) for n in ("CLAUDE.md", "AGENTS.md") if (q / n).exists()]
    return f"{found[0]} would be read by every session" if found else None


def read_call(path: Path, before: Json | None) -> Json:
    """One call's own tokens and dollars, tool calls by name and permission denials, from its stream-json.

    A resumed session's result event reports the session's running totals: the call's own figures are its `model_usage_since_last_result`, else the difference from `before`, the previous call's totals. A call cut off before its result event has its tokens summed from its assistant messages and its dollars unknown.
    """
    top: Counter[str] = Counter()
    sub: Counter[str] = Counter()
    messages: dict[str, Json] = {}
    init = result = None
    for line in path.read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        kind = d.get("type")
        if kind == "system" and d.get("subtype") == "init" and init is None:
            init = d
        elif kind == "assistant":
            m = d.get("message") or {}
            if m.get("id") and m.get("usage"):
                messages[m["id"]] = m["usage"]
            for c in m.get("content") or []:
                if c.get("type") == "tool_use":
                    (sub if d.get("parent_tool_use_id") else top)[c.get("name")] += 1
        elif kind == "result":
            result = d
    call: Json = {
        "tool_calls": dict(top),
        "tool_calls_subagent": dict(sub),
        "init": init,
        "has_result": result is not None,
    }
    if result is None:
        tokens = {k: sum(u.get(f) or 0 for u in messages.values()) for k, f in MESSAGE_TOKENS.items()}
        return {**call, "tokens": tokens, "cost_usd": None, "usage_source": "assistant messages (no result event)"}
    running: Json = {"cost_usd": result.get("total_cost_usd") or 0.0, "model_usage": result.get("modelUsage") or {}}
    since = result.get("model_usage_since_last_result")
    if since:
        tokens = {k: sum(m.get(f) or 0 for m in since.values()) for k, f in TOKENS.items()}
        cost, source = sum(m.get("costUSD") or 0 for m in since.values()), "model_usage_since_last_result"
    else:
        prev: Json = before or {"cost_usd": 0.0, "model_usage": {}}
        tokens = {
            k: sum(
                (m.get(f) or 0) - (prev["model_usage"].get(name, {}).get(f) or 0)
                for name, m in running["model_usage"].items()
            )
            for k, f in TOKENS.items()
        }
        cost, source = running["cost_usd"] - prev["cost_usd"], "difference of the session's running totals"
    denials = [
        {"tool": x.get("tool_name"), "input": x.get("tool_input")} for x in result.get("permission_denials") or []
    ]
    return {
        **call,
        "tokens": tokens,
        "cost_usd": round(cost, 6),
        "usage_source": source,
        "running": running,
        "is_error": bool(result.get("is_error")),
        "denied": denials,
        "num_turns": result.get("num_turns"),
    }


def hand_edit(work: Path, patch: Path, fallback: Json | None) -> str | None:
    """Apply the person's hand edit, the patch at -p1 or -p0, else the script's one-string replacement; say how, or None if neither applied. A backup `patch` leaves beside the file is removed, as an editor's save leaves none."""
    before = set(work.rglob("*.orig")) | set(work.rglob("*.rej"))
    how = None
    for strip in ("-p1", "-p0"):
        command = ["patch", strip, "-N", "-t", "-i", str(patch)]
        if subprocess.run([*command, "--dry-run"], cwd=work, capture_output=True).returncode == 0:
            subprocess.run(command, cwd=work, capture_output=True, check=True)
            how = f"patch {strip}"
            break
    for p in (set(work.rglob("*.orig")) | set(work.rglob("*.rej"))) - before:
        p.unlink()
    if how is None and fallback:
        for f in sorted(work.rglob(Path(fallback["file"]).name), key=lambda p: len(p.parts)):
            text = f.read_text()
            if fallback["old"] in text:
                f.write_text(text.replace(fallback["old"], fallback["new"], 1))
                return "string replacement (the patch did not apply)"
    return how


class Player:
    """One cell: a scenario's sessions played in one arm, every Claude call's stream kept in `log/`, the figures in `result.json`."""

    def __init__(self, cell: Cell, arm: Plain, a: argparse.Namespace, claude: str) -> None:
        self.cell, self.arm, self.a, self.claude = cell, arm, a, claude
        self.log = cell.rd / "log"
        self.turns: list[Json] = []
        self.inits: list[Json] = []
        self.result: Json = {
            "scenario": cell.scenario,
            "arm": cell.arm,
            "rep": cell.rep,
            "status": "running",
            "model_flag": a.model,
            "claude": claude,
            "claude_project_dir": str(project_dir(cell.work)),
        }

    def say(self, sess: Json, text: str, tag: str, rec: Json, env: dict[str, str]) -> None:
        argv = [self.claude, "-p", text, "--model", self.a.model, "--output-format", "stream-json", "--verbose"]
        argv += ["--permission-mode", "acceptEdits", "--permission-prompts", "none"]
        argv += ["--resume", sess["id"]] if sess["started"] else ["--session-id", sess["id"]]
        argv += self.arm.flags(self.cell)
        settings = self.cell.work / ".claude" / "settings.json"
        # headless Claude Code ignores an untrusted folder's allow rules; passing the file loads them as trusting the folder would
        if settings.exists() and "--settings" not in argv:
            argv += ["--settings", str(settings)]
        argv += ["--allowedTools", *COMMON_ALLOWED, *self.arm.allowed(self.cell), "--disallowedTools", *DISALLOWED]
        jsonl = self.log / f"{tag}.jsonl"
        t0, timed_out = time.monotonic(), False  # stops while the machine sleeps, as the turn timeout's clock does
        with open(jsonl, "w") as out, open(self.log / f"{tag}.stderr.txt", "w") as err:
            p = subprocess.Popen(
                argv,
                cwd=self.cell.work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
            )
            try:
                rc = p.wait(timeout=self.a.turn_timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    rc = p.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    rc = p.wait()
        resumed, sess["started"] = sess["started"], True
        call = read_call(jsonl, sess["running"])
        sess["running"] = call.pop("running", sess["running"])
        if init := call.pop("init"):
            self.inits.append(init)
        ok = call["has_result"] and rc == 0 and not call.get("is_error")
        rec.update(
            {
                "session_id": sess["id"],
                "resumed": resumed,
                "wall_s": round(time.monotonic() - t0, 2),
                "exit_code": rc,
                **call,
                "outcome": "timeout" if timed_out else "ok" if ok else "error",
            }
        )

    def play(self, script: Json, wanted: set[str] | None) -> Json:
        memory = project_dir(self.cell.work) / "memory"
        if memory.is_dir() and any(memory.iterdir()):
            return {
                **self.result,
                "status": "stale-memory",
                "error": f"{memory} already holds files an earlier attempt left, which a session here would read; use another --root",
            }
        for d in (self.cell.work, self.cell.home, self.log):
            d.mkdir(parents=True, exist_ok=True)
        try:
            self.arm.setup(self.cell)
        except Exception as e:  # a failed setup is a result too
            return {**self.result, "status": "setup-failed", "error": repr(e)}
        env = self.arm.env(self.cell, base_env())
        try:
            for s in script["sessions"]:
                if wanted is None or s["id"] in wanted:
                    self.session(s, env)
        finally:
            self.arm.teardown(self.cell)
        status = "ok" if all(t["outcome"] == "ok" for t in self.turns) else "completed-with-errors"
        return self.summary(status)

    def session(self, s: Json, env: dict[str, str]) -> None:
        sess = {"id": str(uuid.uuid4()), "started": False, "running": None}
        for j, turn in enumerate(s["turns"], 1):
            tag, kind, t0 = f"s{s['id']}-t{j}", turn["type"], time.monotonic()
            rec: Json = {"session": s["id"], "turn": j, "type": kind}
            if kind == "say":
                self.say(sess, turn["text"], tag, rec, env)
            elif kind == "act":
                done = self.arm.act(self.cell, turn)
                if done is not None:
                    rec.update({"name": turn["name"], "surface": "arm", "did": done})
                elif turn.get("say_fallback"):
                    rec.update({"name": turn["name"], "surface": "said"})
                    self.say(sess, turn["say_fallback"], tag, rec, env)
                else:
                    rec.update({"name": turn["name"], "surface": "none needed"})
            elif kind == "hand-edit":
                how = hand_edit(self.cell.work, self.cell.materials / turn["patch"], turn.get("fallback_replace"))
                rec.update({"patch": turn["patch"], "applied": how, "outcome": "ok" if how else "error"})
            else:
                rec["outcome"] = "error"
            rec.setdefault("outcome", "ok")
            rec.setdefault("wall_s", round(time.monotonic() - t0, 2))
            self.turns.append(rec)
            (self.cell.rd / "result.json.partial").write_text(json.dumps(self.summary("running"), indent=1))

    def summary(self, status: str) -> Json:
        sessions: dict[str, list[Json]] = {}
        for t in self.turns:
            sessions.setdefault(t["session"], []).append(t)
        memory = project_dir(self.cell.work) / "memory"
        out = {
            **self.result,
            "status": status,
            "turns": self.turns,
            "sessions": {k: sums(v) for k, v in sessions.items()},
            "totals": sums(self.turns),
        }
        out["memory_files"] = sorted(p.name for p in memory.iterdir()) if memory.is_dir() else []
        if (said := self.arm.replies(self.cell)) is not None:
            out["replies"] = said
        if self.inits:
            first = self.inits[0]
            out.update(
                {
                    "claude_version": first.get("claude_code_version"),
                    "model": first.get("model"),
                    "offered": {k: first.get(k) for k in ("tools", "mcp_servers", "skills", "plugins")},
                }
            )
        return out


def sums(turns: list[Json]) -> Json:
    """A session's or a run's figures, summed over its Claude calls; `cost_known` is false where a call was cut off before Claude Code said what it cost."""
    calls = [t for t in turns if "tokens" in t]
    tokens: Counter[str] = Counter()
    tools: Counter[str] = Counter()
    for t in calls:
        tokens.update(t["tokens"])
        tools.update(t["tool_calls"])
        tools.update({f"subagent:{k}": v for k, v in t["tool_calls_subagent"].items()})
    return {
        "claude_calls": len(calls),
        "cost_usd": round(sum(t["cost_usd"] or 0 for t in calls), 4),
        "cost_known": all(t["cost_usd"] is not None for t in calls),
        "tokens": {k: tokens[k] for k in TOKENS},
        "tool_calls": sum(tools.values()),
        "tool_calls_by_name": dict(tools),
        "denials": sum(len(t.get("denied", [])) for t in calls),
        "wall_s": round(sum(t["wall_s"] for t in calls), 2),
        "timeouts": sum(t["outcome"] == "timeout" for t in turns),
        "errors": sum(t["outcome"] == "error" for t in turns),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--materials", type=Path, required=True, help="the study's <SCENARIO>/paper and /patches")
    ap.add_argument("--root", type=Path, required=True, help="the scratch folder runs are made in")
    ap.add_argument("--scenarios", default="A,B,C,D")
    ap.add_argument("--arms", default="plain,v02")
    ap.add_argument("--reps", default="1,2", help="run names; each cell is played once per name")
    ap.add_argument("--sessions", help="play only these sessions, comma-separated")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--turn-timeout", type=int, default=1500, help="seconds a Claude call may take")
    ap.add_argument("--scripts", type=Path, default=HERE / "scenarios", help="the folder holding <SCENARIO>.json")
    ap.add_argument("--force", action="store_true", help="play a cell again where it already has a result.json")
    a = ap.parse_args(argv)
    claude = shutil.which("claude")
    if claude is None:
        sys.exit("no claude on PATH")
    if why := unsafe_root(a.root):
        sys.exit(f"--root: {why}")
    unknown = set(a.arms.split(",")) - set(ARMS)
    if unknown:
        sys.exit(f"no arm {', '.join(sorted(unknown))}; arms are {', '.join(ARMS)}")
    wanted = set(a.sessions.split(",")) if a.sessions else None
    for rep in a.reps.split(","):
        for sc in a.scenarios.split(","):
            for arm in a.arms.split(","):
                rd = a.root / f"{sc}-{arm}-{rep}"
                if (rd / "result.json").exists() and not a.force:
                    print(f"{rd.name}: already played", flush=True)
                    continue
                if rd.exists():
                    shutil.rmtree(rd)
                rd.mkdir(parents=True)
                script = json.loads((a.scripts / f"{sc}.json").read_text())
                cell = Cell(sc, arm, rep, rd, a.materials / script.get("materials", sc), script.get("main", ""))
                t0 = time.monotonic()
                result = {
                    **Player(cell, ARMS[arm](), a, claude).play(script, wanted),
                    "wall_s_run": round(time.monotonic() - t0, 2),
                }
                (rd / "result.json").write_text(json.dumps(result, indent=1))
                (rd / "result.json.partial").unlink(missing_ok=True)
                tot = result.get("totals") or {}
                done = f"${tot.get('cost_usd', 0):.2f}, {tot.get('tool_calls', 0)} tool calls, {result['wall_s_run']:.0f} s"
                print(f"{rd.name}: {result['status']}, {done}", flush=True)
    print(table.render(table.load(a.root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
