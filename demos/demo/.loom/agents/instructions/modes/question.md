# Mode: question

When it fits: a question that wants understanding — definitions, examples, edge cases, what breaks without a hypothesis ("how does the procedure change if a type is fixed first?").

## What it is for

A thorough answer, built from definitions and computed cases rather than asserted. Read the closure of what the question concerns (`loom source KEY --closure`), or `loom status --json` for a question about the quilt. Compute the cases before concluding, report every trial (standing rule 7), and label every claim.

Open with the conceptual core: one or two exact sentences a reader can keep, which is what shows while a long message is folded.

## Report

Core: [intuition], [definition], [worked-examples], [answer]. Optional: [edge-cases], [stress-test], [follow-up], [open-questions].

Annotations only where the question exposed a fault in a key, recorded as `.loom/agents/instructions/rules.md` says.

**The person types nothing.** Never ask the person to run a command or a script, open a path in `.loom/` or add a permission rule. A cited work you could not fetch you file under Papers to add, unasked: `loom ask --paper REF --link URL`. A trial your app would not run is reported as not run, never left for them to run.
