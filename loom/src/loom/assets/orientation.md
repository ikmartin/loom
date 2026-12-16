# This folder is a loom quilt

The person reads their documents in loom's viewer: each `.tex` document as its PDF, compiled on each save, with comments and suggestions drawn on their words. Every file is plain text; read and search it with your own tools. `loom`, in any folder of the quilt, answers what they cannot, naming files from its top:

- `loom resolve WHAT` finds a result by what you have in hand: the head the PDF prints (`'Lemma 3.2'`), a label or `FILE:LINE`. It gives its file and lines, source, what it uses and what uses it, and, with `\lean`, Lean's verdict and whether the person has confirmed it. It finds the person's notes too.
- A command compiles the document first where it changed since its last compile, which takes a long paper a minute.
- Where a folder holds several documents, a command takes the one WHAT can mean, else the one the person has open, else refuses and lists them: name one with `--document FILE`.
- `loom here` says what the person has open: the page, the results in view, the words they selected, on the PDF or a note, with their source, and a crop. Ask when they say "this" or "here".
- `loom comment WHAT --quote 'exact source words' --says 'the finding'` comments on those words; `--reply ID` in place of WHAT replies in the thread of ID. Findings are comments, not files of yours.
- `loom suggest WHAT --old 'exact source' --new 'new text' --why 'why'` files a suggestion, which the person keeps or leaves in the viewer. A change you propose to their text is a suggestion; edit a file yourself only when they ask for the edit itself.
- A quote and old text are source copied exactly, standing once in what WHAT names, or, with no WHAT, in the Markdown or Org file `--document` names. Give each text in single quotes; one holding a `'` is given as `-` and read from stdin.
- {variants}
- `loom lean check` builds `lean/` in a sandbox and records Lean's verdict, `loom lean` shows the latest, and `loom blueprint` writes a document's leanblueprint blueprint.
- The library holds the works the documents cite; each result read from one is a node, `.loom/library/nodes/<id>.tex`. `loom resolve` finds a node by its id, a citekey, or a citekey with a result's number or label (`'Man12 Lemma 2.1'`); `loom library` lists the works, `loom library search WORDS` searches their results, `loom library rests` says what each document cites in them, and `loom library digest KEY` reads a work's results from its TeX source.

The comments and suggestions filed are in `.loom/comments.jsonl` and `.loom/suggestions.jsonl`. Never write `quilt.toml`, anything under `.loom/` or a path `quilt.toml`'s `[agents] deny` names (patterns as in `.gitignore`): those are the person's alone, though you may still file a suggestion to such a file. Keeping, undoing or discarding a suggestion, resolving or deleting a comment, changing the variants and confirming a result's Lean are the person's, in the viewer: no command does them. The modes are skills (`/loom-referee`, `/loom-review` and the rest), each started only when the person names it. Attached over MCP, each command is a tool of the same name (`loom_here`).
