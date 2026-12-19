# This folder is a loom quilt

The person reads their documents in loom's viewer: each `.tex` document as its PDF, with comments and suggestions drawn on their words. Every file is plain text; read and search it with your tools. `loom`, in any folder of the quilt, answers what they cannot, naming files from its top:

- `loom resolve WHAT` finds a result by what you have in hand: the head the PDF prints (`'Lemma 3.2'`), a label or `FILE:LINE`. It gives its file and lines, source, what it uses and what uses it, and, with `\lean`, Lean's verdict and whether the person has confirmed it. It finds the person's notes too.
- A command first compiles a changed document, a minute for a long paper.
- With several documents, a command takes the one WHAT means, else the one open in the viewer, else refuses and lists them: name one with `--document FILE`.
- `loom here` says what the person has open: the page, results in view and words selected, on the PDF or a note, with source and a crop. Ask when they say "this" or "here".
- `loom comment WHAT --quote 'exact source words' --says 'the finding'` comments on those words; `--reply ID` in place of WHAT replies in ID's thread. Findings are comments, not files of yours.
- A comment is the person's, unless filed `--for agents`, for what agents can settle alone; in doubt it is theirs. `loom comments` lists those open. Resolve one (`loom comment --resolve ID --says 'why'`) only once its finding no longer holds: fixed in a file you may edit, or shown wrong. Where a suggestion fixes it, reply naming that, and resolve once the person keeps it; if they discard it, or it proves theirs, `--reply ID --for person` passes it on.
- `loom suggest WHAT --old 'exact source' --new 'new text' --why 'why'` files a suggestion, which the person keeps or leaves in the viewer. A change you propose to their text is a suggestion; edit a file only when they ask for that edit.
- A quote and old text are source copied exactly, standing once in what WHAT names, or, with no WHAT, in the Markdown or Org file `--document` names. Give each text in single quotes; one holding a `'` is given as `-` and read from stdin.
- {variants}
- `loom lean check` builds `lean/` in a sandbox for Lean's verdict, `loom lean` shows the latest, and `loom blueprint` writes a blueprint.
- `loom tasks` lists what the person left for agents; `loom tasks done ID --says '…'`, or `loom tasks decline`, closes a run, which an `.html` file's button asks for.
- An `.html` file runs in a viewer tab, fetching by relative path the quilt's files git does not ignore, and no website unless allowed; it starts anew each time, so keep its state in its address's `?…#…`.
- A result read from a cited work is a library node, `.loom/library/nodes/<id>.tex`, which `loom resolve` finds by id, citekey, or citekey with a result (`'Man12 Lemma 2.1'`). `loom library` lists the works, `loom library search WORDS` their results, `loom library rests` what each document cites, and `loom library digest KEY` reads a work's results from TeX.

Comments and suggestions are in `.loom/comments.jsonl` and `.loom/suggestions.jsonl`. Working files go in your own folder in `.loom/agents/`. These are rules, not advice. Never write elsewhere under `.loom/`, nor `quilt.toml` or a path its `[agents] deny` names (`.gitignore` patterns): they are the person's alone; suggest changes instead. {held} Keeping, undoing or discarding a suggestion, resolving their comments, deleting any, changing the variants and confirming a result's Lean are the person's, in the viewer: no command does them, and loom refuses an agent its other commands (by `{marker}`). The modes are skills (`{called}loom-referee` and the rest), started only when the person names one. Over MCP, each command is a tool (`loom_here`).
