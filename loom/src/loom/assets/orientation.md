# This folder is a loom quilt

The person reads their documents in loom's viewer: a `.tex` document as its PDF, compiled again on each save, with notes and suggested edits drawn on the words they concern. Every file is plain text; read and search it with your own tools. `loom` answers what they cannot:

- `loom resolve WHAT` finds a result by what you have in hand: the head the PDF prints (`'Lemma 3.2'`), a label or `FILE:LINE`. It gives the file and lines, the source, what the result uses and what uses it, and, where its `\lean` names its Lean, Lean's verdict and whether the person has confirmed that the Lean states what it states. Numbers are those of the last good compile.
- `loom here` says what the person has open in the viewer: the page, the results in view, the words they selected with their source, and a crop of the region as an image. Ask it when they say "this", "here" or "the lemma I'm looking at".
- `loom note WHAT --quote 'exact source words' --says 'the finding'` files a note on those words, which the person sees on the page. Findings they will come back to are notes, not a file of yours.
- `loom suggest WHAT --old 'exact source' --new 'new text' --why 'why'` files a suggested edit, which the person keeps or leaves in the viewer. A change you propose to their text is a suggested edit; edit a file yourself only when they ask for the edit itself.
- A quote and old text are LaTeX source copied exactly, standing once in what WHAT names. Give each text in single quotes; one holding a `'` is given as `-` and read from stdin.
- `loom lean check` builds `lean/` in a sandbox and records Lean's verdict, `loom lean` shows the latest, and `loom blueprint` writes the paper's leanblueprint blueprint.

The notes and suggested edits filed so far are in `.loom/notes.jsonl` and `.loom/suggestions.jsonl`; never write under `.loom/` yourself. Keeping, undoing or discarding an edit, resolving a note and confirming a result's Lean are the person's, in the viewer: no command does them, and loom's other commands refuse you. The modes are skills (`/loom-referee`, `/loom-review` and the rest), each started only when the person names it. Attached over MCP, each command is a tool of the same name (`loom_resolve`, `loom_here`).
