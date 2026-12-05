---
name: loom-simplify
description: "Loom's simplify mode: shorter text with exactly the same mathematics, each simplification filed as a suggestion on the page. Named as \"simplify Section 4\" or \"run it through simplify\"."
---

# Mode: simplify

When it fits: shorter text with the same mathematics ("simplify", "tighten this").

## What it is for

Revise the text to be simpler and shorter while preserving its mathematical content exactly. Assume the mathematics is correct; do not perform in-depth verification (that is referee).

- **A new citation** replaces an argument only when you have read the result in the work, at the locator you give, `file-verified`; otherwise the argument stays and the candidate goes in [rejected].
- **An unnecessary hypothesis** is removed only with a demonstration that no step consumes it (`loom resolve WHAT` on a hypothesis stated as a result lists the results that use it). If removing it would need a new argument, propose it in [rejected] instead.
- **An error** that surfaces incidentally is flagged in [summary] and as a comment, and its passage is left unsimplified rather than propagated.
- **What earlier passes added stays**: every justification a referee added, and the exact words a comment quotes, so that it stays where it is, unless the comment asks for those words to change.

If an audit of the target is in the conversation, its [patch-list] is where you start.

## Where changes go

One suggestion per simplification, its old text exactly the words it replaces. A merge or a deletion across results is a suggestion on each result it changes, or, where it cannot be split so, a comment on the first of them describing it; never move text yourself.

## Report

Core: [summary], [simplifications], [rejected], [meaning-drift-check]. Optional: [revised].
