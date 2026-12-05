# Agent cost against plain Claude Code

Plays the value study's scenarios A to D, and loom's own scenario R, in two arms and prints what the agent spent in each: dollars, tokens, tool calls and seconds, per session and per scenario. It is the measure behind the bar's "Cheap for agents" gate and P16 (`docs/plans/v0.2-principles.md`): an agent in a v0.2 quilt spends no more than plain Claude Code beyond the spread between two runs of plain Claude Code itself. Ported from the value study's rig (the local branch `value-study`, `docs/reports/value-study/rig/`), keeping what measures cost and leaving out judging, scoring, snapshots and the chat arm.

Scenario R asks whether a reply reaches an agent: before its one session an agent's comment is filed on the proof of Lemma 9 of scenario A's paper (the act `agent-comment`, `loom comment` under an agent marker), the person replies to it as from its card (`reply`, a POST to the running `loom serve`), and then says "Do the tasks I left you in loom." Each run's `result.json` counts, in `replies`, the records the person replied to an agent in and those whose thread an agent's reply now ends; the table gives the rate over the runs. It plays in `v02` alone, since the plain arm has no comments or replies, and reads scenario A's materials, as its script's `materials` says.

## Arms

| arm | the session's folder |
|---|---|
| `plain` | the scenario's paper, nothing else |
| `v02` | the same, with what v0.2 offers an agent, set up as the person would have it: this tree's `loom` first on PATH, with its HOME and XDG folders in the run's scratch `home/`, allowed as a Bash command; loom's modes as skills in `.claude/skills/` and its orientation as `.claude/rules/loom.md`, as `loom add-modes` places them; where the paper's folder holds several documents, the one the scenario's script names as `main` chosen, as the person chooses one in the pane (scenario C's draft, beside its four cited works' sources); `loom serve` running on the folder, as it does while the person reads, so a printed number resolves (its output in `serve.log`); and `loom mcp` attached with `--mcp-config` (`mcp.json` beside `work/`), its tools allowed as `mcp__loom` |

Both arms make the same Claude call from the session's folder: `claude -p TEXT --model opus --output-format stream-json --verbose --permission-mode acceptEdits --permission-prompts none`, a new session id per scripted session and `--resume` within one, file tools, subagents and Bash for git, TeX and read-only shell commands allowed, WebSearch and WebFetch refused (both papers are on arXiv), and a minimal environment (`run.py`, `base_env`). A person's act (Keep, "I checked this") is said to the agent in the script's words where the arm has no surface for it; a hand edit is applied as a patch.

A change to v0.2's agent surface is a change to `V02Arm` in `arms.py`: what it places in the folder and starts in `setup`, the MCP server in `flags` and the tools or commands it allows in `allowed`; a person's act through loom goes in `act`, returning what it did. `v02`'s are scenario R's, an agent's comment filed and the person's reply sent through the running server; every other act the person says, its fallback, in both arms. A `.claude/settings.json` the arm writes in the folder is passed with `--settings`, since headless Claude Code ignores an untrusted folder's own.

## Running it

You need `claude` signed in on PATH, `uv sync` done in `loom/`, and the study's materials: the `materials/` folder of `runs-shots-materials-2026-11-30.tar.gz`, kept outside the repository in the main checkout's `.claude/value-study-local/`. Its papers are third parties' and its run folders hold their text and transcripts, so unpack it and make runs in a scratch folder; `run.py` refuses a root inside a git work tree, below a `CLAUDE.md` or `AGENTS.md`, or in Claude Code's own temporary folder (`/tmp/claude-UID/`, where a launching session's scratch is), since a session started there reads none of the folder's instructions, and `v02`'s orientation would go unread.

```
tar -xzf runs-shots-materials-2026-11-30.tar.gz -C SCRATCH materials
cd loom
uv run python tests/tools/agentcost/run.py --materials SCRATCH/materials --root SCRATCH/agentcost              # A to D, both arms, runs 1 and 2
uv run python tests/tools/agentcost/run.py --materials SCRATCH/materials --root SCRATCH/agentcost --scenarios A --reps 1
uv run python tests/tools/agentcost/run.py ... --sessions A1                                                     # one session, for a smoke test
uv run python tests/tools/agentcost/run.py --materials SCRATCH/materials --root SCRATCH/agentcost --scenarios R --arms v02   # a reply, answered or not
uv run python tests/tools/agentcost/table.py --root SCRATCH/agentcost                                            # the table again
```

Cells are played one at a time, run 1 of every scenario and arm before run 2, and a cell that already has a `result.json` is skipped unless `--force`. Other options: `--arms`, `--model` (default `opus`), `--turn-timeout` (seconds a Claude call may take, default 1500), `--scripts` (another folder of scenario scripts).

**What it costs.** In the value study plain Claude Code spent about $5 on A, $4 on B, $2.70 on C and $1.60 on D, and took about 16, 16, 6 and 6 minutes: about $13.50 and 45 minutes a run of all four, so about $55 and three hours for both arms twice. Scenario R took $0.51 and $0.50, about a minute and a half each, in its first two runs. On v0.2 on 2026-12-05 (Claude Code 2.1.336), a run cost $3.60 to $4 on B, $2.05 to $2.40 on C and $1.40 to $1.80 on D in either arm, and took about 13 to 16, 5 and 5 to 7 minutes: B to D twice in both arms cost $30.45 and about 100 minutes. Every dollar is the author's.

## What a run leaves

`<root>/<scenario>-<arm>-<run>/`: `work/` (the session's folder, as the agent left it), `home/` and `bin/` (the v02 arm's scratch HOME and its `loom`), `log/` (each Claude call's `stream-json` as `s<session>-t<turn>.jsonl`, with its stderr) and `result.json` (every turn, then sums per session and in all). Claude Code also makes a folder for each `work/` under `~/.claude/projects/`, holding its transcripts and any memory it keeps; `result.json` names it (`claude_project_dir`). Memory is left on, as it is out of the box, and a cell whose folder there already holds memory is not played, since its sessions would read it: choose another root.

## Reading the table

Dollars are Claude Code's own figures at list price. A resumed session's result event reports the session's running totals, so each call's own figures are its `model_usage_since_last_result`, or the difference from the previous call's totals on versions without it; the study's runner summed the running totals and overstated every session with more than one call. Tokens are input, output, cache reads and cache writes, every model summed, subagents included; tool calls count subagents' calls too; seconds are the Claude calls' time on a clock that stops while the machine sleeps, as the turn timeout's does. A call cut off before its result event has its tokens counted from its messages and its dollars shown as `?`.

The last section compares each arm with plain on each scenario, over the runs that ended `ok` and the sessions every one of them played: an arm is **within** when its mean dollars exceed plain's mean by no more than the spread between plain's runs, else **beyond**. With one plain run there is no spread to judge by, and the table says so.

## Known limits

- Claude runs under the real HOME, signed in, so every arm loads the person's `~/.claude/CLAUDE.md` and user settings (an effort level among them); they are the same in both arms.
- Seconds are noisy while the machine is loaded. A laptop must stay awake through a run: with its lid closed it sleeps between brief wakes, and a call that would take a minute then takes an hour, though its seconds count only the time awake.
- `v02`'s `loom serve` compiles the paper with the machine's TeX, as the person's would; without TeX or a built viewer (`npm run build` in `viewer/`) it does not start, `serve.log` says why, and the agent finds no compile.
