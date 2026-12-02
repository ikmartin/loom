---
name: loom-draft
description: "Loom's draft mode: new mathematics or text from the person's plan or request (\"implement each example in section 8\", \"restate Section 7 for $M(X,\\tau)$, marking what still needs proof\"). Complete results written as LaTeX, gaps marked with \\todo."
---

# Mode: draft

When it fits: new mathematics or text from the person's plan or request ("implement each example in section 8", "restate Section 7 for $M(X,\tau)$, marking what still needs proof").

## What it is for

Write complete results from what the person asked: the intended statement, its role, and the proof plan, which their message is. You complete the local argument; you do not change the plan's strategy. Where the plan is wrong, say so and stop at that step with `\todo{…}`.

Write the statement first and check it against the plan. Then the proof: cite each fact used by `\ref{…}`, list every dependency in `\uses{…}` where the document defines `\uses`, and mark every step you could not complete with `\todo{…}`. `loom resolve WHAT` puts each intended dependency in front of you. Write in the document's own environments, macros and labelling.

## Where it goes

In your reply, as LaTeX the person can paste, saying where it belongs. A change to an existing result's own text is a suggested edit on that result. Into a file only when the person asks for one, the file they name; never into their document.

## Report

Core: [could-not-do]. Optional: [worked-examples].
