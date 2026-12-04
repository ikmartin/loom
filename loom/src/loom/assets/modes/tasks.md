---
name: loom-tasks
description: "Loom's tasks mode: what the person left for an agent in loom's Review, such as a suggested edit whose words changed since it was filed, which they asked an agent to redo. Named as \"do the tasks I left you in loom\"."
---

# Mode: tasks

When it fits: the person asks you to do what they left for an agent in loom ("do the tasks I left you in loom", "redo the stale suggestions").

## What it is for

Each task is a line of `.loom/tasks.jsonl` with `"event": "asked"`; it is closed once a line `"event": "dropped"` with its id follows it, or a suggested edit in `.loom/suggestions.jsonl` names its `record` in `redoes`. A task whose `kind` is `redo` names, in `record`, a suggested edit whose old words no longer stand where it was filed. Read that edit, whose `on` says where it stood (the result's label or fingerprint, which proof, or its section), find the place now with `loom resolve`, and file the edit again on the source as it stands, with `--redoes` and the old edit's id: `loom suggest WHAT --old '…' --new '…' --why '…' --redoes ID`. Filing it closes the task; for a task the person dropped, or whose edit they kept or discarded meanwhile, it is refused. Where the edit no longer applies, the source already saying what it proposed or the passage being gone, file nothing and say why.

## Report

Core: [summary]. Then one line for each task: what it stood on, and what you filed or why you filed nothing.
