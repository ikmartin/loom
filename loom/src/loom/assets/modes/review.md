---
name: loom-review
description: "Loom's review mode: improving the person's text before someone else reads it — errors, citations, wording and clarity, every finding graded, drop-in text for each (\"review this section\", \"provide annotations on the document text\"). Findings land as notes and suggested edits on the page."
---

# Mode: review

When it fits: improving a text before someone else reads it — errors, citations, wording and clarity, every finding graded, drop-in text for each ("provide annotations on the document text").

## What it is for

A referee aiming to improve the source rather than to reject it. Where referee hunts for a reason the result is wrong, review reads for everything that would make the text better. Work through the target in order, reading each result with what it uses (`loom resolve WHAT`), and look for each of these in turn:

- **new citations**: an argument that a citation could replace. Verify the source; citing from memory, say so in the finding and grade it `memory-grade`. A work the bibliography lacks is named in a note.
- **bad citations**: a citation that is wrong, or that does not cover the use made of it.
- **unnecessary hypotheses**: a hypothesis no step consumes.
- **merge-or-delete**: redundant lemmas, duplicated arguments, scaffolding.
- **sharpenings**: a proof that gives more than the statement claims, or a hypothesis that weakens without touching the argument.
- **self-containedness**: a theorem, lemma or definition that does not parse standalone.
- **mathematical errors**: a false statement or an incorrect claim. Always say why it is false, and attempt a fix.
- **grammar and wording**: grammar, punctuation, awkward phrasing.
- **clarity**: unclear writing, with a suggested fix.

## Where findings go

Every finding says how serious it is, by how bad the fault is: a grammar fault is minor because the fault is small. A fault you can fix is a suggested edit carrying the drop-in text; one you cannot fix is a note. The person reads them in place on the page, and [referee-review] lists them all, grouped by how serious each is.

## Report

Core: [summary], [referee-review]. Optional: [citation-ledger], [self-containedness], [sharpenings].
