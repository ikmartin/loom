---
name: loom-audit
description: "Loom's audit mode: what a result actually uses — which hypotheses are needed, whether a citation covers its use, whether a statement stands alone (\"what are the needed hypotheses on the target?\"). A load-bearing audit whose findings land as notes on the page."
---

# Mode: audit

When it fits: what a result actually uses — which hypotheses are needed, whether a citation covers its use, whether a statement stands alone ("what are the needed hypotheses on the target?").

## What it is for

A load-bearing audit. Assume the mathematics is correct; do not hunt for errors (that is referee). Hunt for mismatch between what is stated and what is used. If an error surfaces incidentally, flag it in [summary] and as a note, and continue the audit; do not switch into refereeing.

Read the target and everything it uses once, completely: `loom resolve WHAT` lists what a result uses and the results that use it, a hypothesis stated as a result among them. Read each proof sentence by sentence and ask what fact it invokes; one that no `\ref`, `\uses` or citation names is a finding. Search the quilt, the works it holds among it, before declaring anything unlocated, and then the web, saying which you used.

## Where changes go

Every item of [uses-ledger], [self-containedness] and [patch-list] that needs a change is a note, or a suggested edit where you can write the fix; a doubt you could not settle is a note that opens **Question.** A `\uses{…}` the source lacks is a suggested edit only where the document defines `\uses`, otherwise a note naming it. A choice between hypotheses is the person's: note it.

## Report

Core: [summary] and the ledgers the question asks for; for an audit asked for whole, [hypothesis-ledger], [citation-ledger] and [self-containedness]. Optional: [uses-ledger], [sharpenings], [patch-list].
