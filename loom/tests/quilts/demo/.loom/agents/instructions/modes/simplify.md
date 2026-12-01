# Mode: simplify

When it fits: shorter text with the same mathematics ("simplify", "tighten this").

## What it is for

Revise the text to be simpler and shorter while preserving its mathematical content exactly. Assume the mathematics is correct; do not perform in-depth verification (that is referee).

- **A new citation** replaces an argument only when you have read the result in the work, at the locator you give, `file-verified`; otherwise the argument stays and the candidate goes in [rejected].
- **An unnecessary hypothesis** is removed only with a demonstration that no step consumes it (`loom downstream ID --proofs` where it is a node). If removing it would need a new argument, propose it in [rejected] instead.
- **An error** that surfaces incidentally is flagged in [summary] and as a {type:revision}, and its passage is left unsimplified rather than propagated.
- **What earlier passes added stays**: every justification a referee added, and the exact words an open annotation quotes, so it stays anchored — unless the annotation asks for those words to change, when the change answers it and you resolve it.

If an audit of the target is in the transcript, its [patch-list] is where you start.

## Report

Core: [simplifications], [rejected], [meaning-drift-check]. Optional: [revised].

## Where changes go

On the author's text, one suggested edit per simplification, its quote exactly the old text and `--with` the new. A merge-or-delete across results is an agent document of the passage (`.loom/agents/instructions/rules.md`, Proposed text or agent document).

**The person types nothing.** Never ask the person to run a command or a script, open a path in `.loom/` or add a permission rule. A cited work you could not fetch you file under Papers to add, unasked: `loom ask --paper KEY --link URL`. The citation it would have given goes in [rejected]. An agent document waits in Review under Proposed edits, where the author takes or leaves each change: say so, never its path or a command.
