"""A stand-in for `claude -p TEXT --output-format stream-json`, so the agent-cost harness is tested with no model call.

Each call appends its argv, cwd and environment to `$HOME/fake-claude/calls.jsonl` and writes a stream shaped like Claude Code's: an init message, an assistant message that uses Read, a text reply, then a result event whose cost and model usage are the session's running totals, as a resumed session's are. Every call costs 0.10 dollars and 10, 100, 1000 and 50 tokens in, out, cache read and cache write. Marks in the prompt steer it: `[subagent]` adds an Agent call with a subagent's Grep inside it, `[older]` leaves out `model_usage_since_last_result` as older versions do, `[denied]` reports a permission denial, and `[hang]` stops after the assistant message and sleeps past any turn timeout.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

COST = 0.10
USAGE = {"inputTokens": 10, "outputTokens": 100, "cacheReadInputTokens": 1000, "cacheCreationInputTokens": 50}


def emit(event: dict[str, object]) -> None:
    print(json.dumps(event), flush=True)


def main() -> None:
    argv = sys.argv[1:]
    prompt = argv[argv.index("-p") + 1]
    session = argv[argv.index("--resume" if "--resume" in argv else "--session-id") + 1]
    state_dir = Path(os.environ["HOME"]) / "fake-claude"
    state_dir.mkdir(exist_ok=True)
    with open(state_dir / "calls.jsonl", "a") as f:
        f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "env": dict(os.environ)}) + "\n")
    state = state_dir / f"{session}.json"
    totals = json.loads(state.read_text()) if state.exists() else {"cost": 0.0, **dict.fromkeys(USAGE, 0)}
    emit(
        {
            "type": "system",
            "subtype": "init",
            "session_id": session,
            "model": "fake-opus",
            "claude_code_version": "0.0.0-fake",
            "tools": ["Read", "Grep"],
            "mcp_servers": [],
            "skills": [],
            "plugins": [],
        }
    )
    usage = {
        "input_tokens": 10,
        "output_tokens": 100,
        "cache_read_input_tokens": 1000,
        "cache_creation_input_tokens": 50,
    }
    content: list[dict[str, object]] = [
        {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "paper.tex"}}
    ]
    if "[subagent]" in prompt:
        content.append({"type": "tool_use", "id": "t2", "name": "Agent", "input": {}})
    emit(
        {
            "type": "assistant",
            "parent_tool_use_id": None,
            "message": {"id": str(uuid.uuid4()), "content": content, "usage": usage},
        }
    )
    if "[hang]" in prompt:
        time.sleep(60)
    if "[subagent]" in prompt:
        emit(
            {
                "type": "assistant",
                "parent_tool_use_id": "t2",
                "message": {
                    "id": str(uuid.uuid4()),
                    "content": [{"type": "tool_use", "id": "t3", "name": "Grep", "input": {}}],
                },
            }
        )
    emit(
        {
            "type": "assistant",
            "parent_tool_use_id": None,
            "message": {"id": str(uuid.uuid4()), "content": [{"type": "text", "text": "Done."}]},
        }
    )
    totals = {"cost": totals["cost"] + COST, **{k: totals[k] + v for k, v in USAGE.items()}}
    state.write_text(json.dumps(totals))
    result: dict[str, object] = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "session_id": session,
        "num_turns": 2,
        "result": "Done.",
        "total_cost_usd": totals["cost"],
    }
    result["modelUsage"] = {"fake-opus": {**{k: totals[k] for k in USAGE}, "costUSD": totals["cost"]}}
    if "[older]" not in prompt:
        result["model_usage_since_last_result"] = {"fake-opus": {**USAGE, "costUSD": COST}}
    result["permission_denials"] = (
        [{"tool_name": "Bash", "tool_use_id": "t9", "tool_input": {"command": "perl -e 1"}}]
        if "[denied]" in prompt
        else []
    )
    emit(result)


if __name__ == "__main__":
    main()
