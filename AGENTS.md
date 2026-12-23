# Agents working in this repository

**Read this first.** This is loom v0.2, still being built, on `main` since 2026-12-15. v0.1 is another program, whose last commit on `main` is e95e0ad95 (`git show e95e0ad95:<path>`). The author's installed loom runs from the main checkout, so `main` is what they use: land only what passes. Start from `docs/plans/0.33-v0.2.md`, the master plan, then `docs/plans/v0.2-spine.md`; a task is in `docs/plans/0.33-v0.2-tasks.md`. `docs/design/` and `docs/specs/` describe v0.1: read them for what v0.1 decided and why, never as v0.2's current design. Where this file's rules below conflict with the v0.2 plan, the plan wins.

## Learn from comparable systems

When a design choice matters, follow a real example in a comparable system through the interface, code, stored data and failure handling as relevant. Weigh the tradeoffs for Loom and test the useful idea here. This applies to the viewer, commands, agent workflows, storage and operations. Scale the investigation to the decision.

**Before designing a Loom interface, launch a comparable product and perform the same task whenever possible.** Start where the person would start, find the action, try it with sample data, inspect the result and return to the starting view. Check cancellation, recovery and which selections or filters survive where relevant. Keep the person's own data out of the experiment.

Repeat the task in Loom on a scratch quilt or a copy. In the relevant plan or a short report under `docs/reports/`, record what you tried, what you observed and what you adopted or changed. Use captures from the walkthrough when available. If hands-on use is impractical, say why and identify the code, documentation or screenshots you used instead.

## Repository guide

This is one repository holding loom and the documents that govern it: `loom` itself (Python, in `loom/`) and its viewer (Svelte, in `viewer/`), which ships inside loom. Each codebase keeps its own build and tests; a change that crosses them is one branch and one pull request. Read in this order:

1. **`docs/design/README.md`: start here.** What loom is for, the three people every decision is tested against (the Learner, the Explorer, the Author), how to judge a change, and what is decided but not built. Then `principles.md`, `model.md`, `agents.md` and `invariants.md` beside it as the work needs them. Judge a change against the principles and cite them by name.
2. `docs/work-queue/README.md`: deferred work, each item with the observable trigger that says when it becomes worth doing. It is not an ordered queue; read the triggers, not the order. If no trigger has fired and nobody has asked for something, there is no work waiting, and you should ask rather than invent some.
3. `docs/specs/`: the formats — the viewer interface, the source contract, the library's nodes, diagnostics. A spec wins over the design where a shape is concerned; the design wins on what a thing means.
4. `docs/contributing.md`: how v0.1 was built, tested and released; its commands (`scripts/verify`, `scripts/regen`) are gone.
5. History, which is never normative: `docs/design/decision-records-frozen.md` (the old design book's decision records), `docs/plans/` and `docs/reports/`. Read them for why something was done, not for what to do now.
6. `docs/ideas/`: explorations nobody has committed to building, also never normative. Its README says how an idea becomes work.

Rules that are not negotiable:

- **The design is being discovered.** `docs/design/` records current thinking, not a contract. When implementation teaches you that it is wrong, correct it in the same change and say why in the commit message. Put a question you cannot settle beside the design it affects, under a paragraph that begins **Open.**, and mark anything decided but not implemented **(not built yet)**. Nothing unbuilt may read as built.
- **Invariants change deliberately.** An entry in `docs/design/invariants.md` records a failure that happened. Change one only when the person you are working for agrees, and add a dated line to its entry saying what changed and why.
- **Principles live in `docs/design/principles.md` and nowhere else.** Change one by editing it, with the reason in the commit message; add one as a heading at the end of its set, then run `python3 scripts/checks/principles.py --write`. Names are permanent. Elsewhere, cite a principle by its name (V3) rather than restating it.
- Never add to `docs/design/decision-records-frozen.md`; it is frozen history. Decision records are no longer written: the why of a change goes in its commit message.
- Never edit anything under `~/notes/`. Paper sources are copies under `tests/fixtures/`; quilts built from them live under `demos/` and are gitignored.
- Every LaTeX compile in a test runs in an isolated environment (empty HOME, TEXMFHOME, TEXMFLOCAL, TEXMFVAR, TEXMFCONFIG; no TEXINPUTS) with the quilt root as cwd, so a test never passes because of a file elsewhere on the machine.
- Loom changes an author's file only when the author incorporates a change (P7); tests enforce it.
- Adding a queue item means a row in `docs/work-queue/README.md` and a `WQ-NN-<slug>.md` beside it, with an **observable** trigger — a measurement crossing a threshold, a capability existing, a dependency landing. "Someday" is not a trigger. An item's "why deferred" must be its trigger inverted; if the two do not invert cleanly the item is too vague to add. The cap is 45 active items, so a 46th means promoting, merging or dropping one.
- Closing a queue item means deleting its file and its row and appending one line to `docs/work-queue/closed.md`: a pointer to the plan or commit that carries it, or one sentence on why it was dropped. Ids are never reused, so references to a closed item still resolve. An item graduates to `docs/plans/` when the author commits to building it.
- Verification is the steps of `.github/workflows/ci.yml`, run by hand in a worktree as they are written there, and by CI on every push to `main`. `scripts/size --since main` gives a task's size for its hand-over.
- Prose in every file is never hard-wrapped (see `CLAUDE.md`).
- Publishing to PyPI or npm is done by the user, never by an agent.
