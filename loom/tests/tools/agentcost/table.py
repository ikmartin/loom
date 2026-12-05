"""The cost table: what the agent spent in each arm, per session and per scenario, and whether an arm stays within plain Claude Code's own spread.

Usage: python3 tests/tools/agentcost/table.py --root DIR

Reads each `<root>/*/result.json` that run.py wrote; a run that counted the person's replies to agents (`replies`) is listed with how many an agent answered, and the rate over them all. An arm is within plain when its mean dollars on a scenario exceed plain's by no more than the spread between plain's runs (P16 in docs/plans/v0.2-principles.md). Only runs that ended ok are compared, over the sessions every one of them played.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any

Json = dict[str, Any]
COLUMNS = (
    "| arm | run | session | dollars | tokens in | out | cache read | cache write | tool calls | seconds |\n"
    + "|---" * 10
    + "|"
)


def load(root: Path) -> list[Json]:
    """Every run's result under `root`, in name order."""
    out = []
    for p in sorted(root.glob("*/result.json")):
        try:
            out.append(json.loads(p.read_text()))
        except (OSError, ValueError):
            continue
    return out


def arm_order(arm: str) -> tuple[bool, str]:
    return arm != "plain", arm


def row(r: Json, label: str, s: Json) -> str:
    t = s["tokens"]
    run = r["rep"] if r["status"] == "ok" else f"{r['rep']} ({r['status']})"
    cost = f"{s['cost_usd']:.2f}" + ("" if s["cost_known"] else "?")
    cells = [
        r["arm"],
        run,
        label,
        cost,
        *(f"{t[k]:,}" for k in ("in", "out", "cache_read", "cache_write")),
        str(s["tool_calls"]),
        f"{s['wall_s']:.0f}",
    ]
    return "| " + " | ".join(cells) + " |"


def compare(runs: list[Json]) -> list[Json]:
    """Each arm's dollars on one scenario against plain's, over the sessions every finished run played."""
    done = [r for r in runs if r["status"] == "ok"]
    plain = [r for r in done if r["arm"] == "plain"]
    out = []
    for arm in sorted({r["arm"] for r in done} - {"plain"}, key=arm_order):
        mine = [r for r in done if r["arm"] == arm]
        common = [s for s in (plain or mine)[0]["sessions"] if all(s in r["sessions"] for r in plain + mine)]
        if not plain or not common:
            why = "no finished plain run" if not plain else "no session played in every run"
            out.append({"arm": arm, "sessions": common, "plain": [], "mine": [], "verdict": why})
            continue
        p = [sum(r["sessions"][s]["cost_usd"] for s in common) for r in plain]
        m = [sum(r["sessions"][s]["cost_usd"] for s in common) for r in mine]
        excess, spread = statistics.fmean(m) - statistics.fmean(p), max(p) - min(p)
        verdict = "one plain run, no spread yet" if len(p) < 2 else "within" if excess <= spread else "beyond"
        out.append(dict(arm=arm, sessions=common, plain=p, mine=m, excess=excess, spread=spread, verdict=verdict))
    return out


def render(results: list[Json]) -> str:
    """The table as Markdown: one section per scenario, each run's sessions and its whole, then each arm against plain."""
    lines = [
        "# Agent cost",
        "",
        f"{len(results)} run(s). Dollars are Claude Code's own figures at list price ('?' where a call was cut off before it said); tokens sum every model, subagents included; tool calls count subagents'; seconds are the Claude calls' own.",
        "",
    ]
    summary = []
    for sc in sorted({r["scenario"] for r in results}):
        runs = sorted((r for r in results if r["scenario"] == sc), key=lambda r: (arm_order(r["arm"]), r["rep"]))
        lines += [f"## {sc}", "", COLUMNS]
        for r in runs:
            if "totals" not in r:
                lines.append(f"| {r['arm']} | {r['rep']} ({r['status']}) | | | | | | | | |")
                continue
            lines += [row(r, sid, s) for sid, s in r["sessions"].items()]
            lines.append(row(r, "all", r["totals"]))
        lines.append("")
        summary += [(sc, c) for c in compare(runs)]
    if summary:
        lines += [
            "## Against plain",
            "",
            "| scenario | arm | sessions | plain's runs | the arm's runs | excess | plain's spread | verdict |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for sc, c in summary:
            money = ", ".join(f"{x:.2f}" for x in c["plain"]), ", ".join(f"{x:.2f}" for x in c["mine"])
            excess = f"{c['excess']:+.2f}" if "excess" in c else ""
            spread = f"{c['spread']:.2f}" if "spread" in c else ""
            lines.append(
                f"| {sc} | {c['arm']} | {', '.join(c['sessions'])} | {money[0]} | {money[1]} | {excess} | {spread} | {c['verdict']} |"
            )
        lines.append("")
    answered = [r for r in results if "replies" in r]
    if answered:
        lines += [
            "## Replies answered",
            "",
            "| scenario | arm | run | records the person replied to an agent in | an agent's reply last |",
            "|---|---|---|---|---|",
            *(
                f"| {r['scenario']} | {r['arm']} | {r['rep']} | {r['replies']['asked']} | {r['replies']['answered']} |"
                for r in answered
            ),  # fmt: skip
            "",
            f"Rate: {sum(r['replies']['answered'] for r in answered)} of {sum(r['replies']['asked'] for r in answered)} answered in the thread.",  # fmt: skip
            "",
        ]
    spent = sum((r.get("totals") or {}).get("cost_usd", 0) for r in results)
    lines.append(f"Spent on these runs: ${spent:.2f}.")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, required=True, help="the folder run.py made its runs in")
    print(render(load(ap.parse_args().root)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
