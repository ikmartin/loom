# loom

Loom is a place to do mathematics with an AI agent beside you: to read papers, learn a subject, write and proofread your own. Your files stay as they are, a LaTeX paper, Markdown notes, the PDFs you read. Loom shows them typeset, lets you and your agent comment on exact words, and holds every edit the agent proposes until you keep or discard it.

## Install

Loom has no release yet, so it is installed from this repository, on a Mac or Linux. It needs [uv](https://docs.astral.sh/uv/), Node 22, and a TeX distribution with `latexmk`; Org notes are drawn by Emacs, where you have it.

```sh
git clone https://github.com/ikmartin/loom && cd loom
(cd viewer && npm ci && npm run build)
uv tool install --editable ./loom
```

To update, pull, build the viewer again and run the last line with `--force`. Stop and restart any running `loom serve` processes, then reload their browser tabs.

## Quilts

A quilt is a folder for one piece of research: the papers you write or read, and your notes on them. Any folder will do. Run `loom serve --open` in it, and loom opens in your browser with four views:

- **Docs**: your files. A LaTeX document shows as its PDF, compiled again on each save; Markdown and Org notes show typeset. Settings can name one file, such as an HTML page of your own, for the quilt to open on.
- **Library**: the works you cite, and the results in them.
- **Web**: how your results rest on each other, not built yet.
- **Review**: what waits for your decision, such as edits proposed to your text.

## A copy without Loom

`loom deloom draft.tex --to submission.tex` writes a new file without Loom's `% !LOOM` tags, package loading, macro definitions or annotations (`\uses`, `\lean`, `\leanok` and the legacy `\incomplete`, including its hidden text). Ordinary labels and references stay, as do comments and verbatim examples. The source and any existing output file are never overwritten. It works outside a quilt and needs no TeX installation.

This cleans one source file; `\input` and `\include` stay as written, and the output needs the same supporting files as the source. Clean included sources separately where they contain Loom marks. Legacy `\nest` must be expanded first.

## Link to a paper

Add `?document=research/math/strategy-selection/selection.tex&label=thm%3Apaired` to the viewer’s root URL to open a paper at a LaTeX label. Use a path from the quilt’s top. Without a label you can also link to a PDF, Markdown or Org file. See [Research in another application](docs/research.md) to let a trusted site show the reader.

## Your agent

`loom add-modes` places loom's instructions and skills in the quilt for Claude Code. An agent comments on your words and proposes edits to them; each edit waits in Review until you keep or discard it, and a kept one can be undone. `[agents] deny` in `quilt.toml` names the places agents may not write.

## Alpha

Loom is alpha: a quilt may break between versions, so keep your work backed up. To report a problem, open an issue on this repository.

Working on loom itself: read `AGENTS.md`. Loom and its documents are under the GPL, version 3 or later (`LICENSE`); the viewer is under the AGPL, version 3 or later (`viewer/LICENSE`).
