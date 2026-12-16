---
name: loom-tasks
description: "Loom's tasks mode: what the person left for an agent in loom, such as a suggestion whose words changed since it was filed, which they asked an agent to redo, their reply to an agent's comment or suggestion, or a work of the library to digest or whose stubs to read. Named as \"do the tasks I left you in loom\"."
---

# Mode: tasks

When it fits: the person asks you to do what they left for an agent in loom ("do the tasks I left you in loom", "redo the stale suggestions", "answer my replies", "digest the papers I marked").

## What it is for

Each task is a line of `.loom/tasks.jsonl` with `"event": "asked"`, whatever its `kind`; it is closed once a line `"event": "dropped"` with its id follows it, or by what it asks for, as below. Do every kind you find; one whose kind this mode does not name, leave and say so.

- **`redo`** names, in `record`, a suggestion whose old words no longer stand where it was filed. Read that edit, whose `on` says where it stood (the result's label or fingerprint, which proof, or its section) in its `document`, find the place now with `loom resolve --document` and that document, and file the edit again on the source as it stands, with `--redoes` and the old edit's id: `loom suggest WHAT --old '…' --new '…' --why '…' --redoes ID`. Filing it closes the task; for a task the person dropped, or whose edit they kept or discarded meanwhile, it is refused. Where the edit no longer applies, the source already saying what it proposed or the passage being gone, file nothing and say why. Such a task is closed once a suggestion in `.loom/suggestions.jsonl` names its `record` in `redoes`.
- **`reply`** names, in `record`, a comment (`m-…`) or a suggestion (`s-…`) in whose thread the person replied to an agent. Its thread is its line `"event": "filed"` and each line `"event": "replied"` on its id after it, in `.loom/comments.jsonl` or `.loom/suggestions.jsonl`, oldest first; a line `"event": "withdrawn"` takes back the reply whose id its `reply` names (in an older line a number, which counts that record's `replied` lines from 0). Read the thread and what it stands on (`loom resolve --document`, with its `document`, finds the place its `on` names), do what the person asks there, and answer in the thread: `loom comment --reply ID --says '…'`, with the comment's or suggestion's id. Anything they ask for beyond an answer is filed as usual, a change to their text as a suggestion. The comment is theirs to resolve, whomever it was filed for. It is closed once a reply of an agent's follows the person's last, or once the person resolves or deletes the comment, or keeps or discards the suggestion.
- **`digest`** names, in `record`, a work of the library (its reference's id). Run `loom library digest ID --all`: it reads every result of the work from its TeX source, fetched from arXiv where the person allows it, and says what waits and why. It is closed once the work is digested. Where it is refused, as for a work held only as a PDF, say why; never write a node yourself.
- **`stubs`** names a work whose stubs the person wants read, results the paper cites whose text is not read yet. Run `loom library digest ID`, which reads the stubs from the work's TeX source and what their statements point at; `loom resolve ID` lists the work's results and which are stubs. It is closed once the work holds no stub. A stub that cannot be read so, its work held only as a PDF, is left: say which.

## Report

Core: [summary]. Then one line for each task: what it stood on, and what you filed, answered or digested, or why you did nothing.
