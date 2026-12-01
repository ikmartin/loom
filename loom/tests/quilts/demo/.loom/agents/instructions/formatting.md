# Formatting: how to write what the author reads

What you say in the chat (`loom session say`) and what you write in an annotation's body (`loom annotate`) are read in the viewer, not in a terminal. This is how to write them so they render and so what you point at can be followed.

## Links

Link to the thing, not to a description of where it is. A reader clicks a link and the viewer opens what it names, beside what they are reading.

- **`loom link THING` prints a correct link.** Use it rather than composing one: THING is a node or any key in it (`sh-0009`, an equation's label, `sh-0009/proof`), a document's path (`drafting/main.tex`, with `--at KEY` for a place in it), an annotation's id (`a-2026-09-16-6sn46y`), a session's id, a work by its reference or the key its entry has (with `--page N` for a page of it), or a file the viewer shows by its path (`notes/day1.md`, with `--at` a heading's id, or `--at page=N` in a PDF). `--quote TEXT` adds words in a document, a PDF or a work, which the viewer opens at and lights; on a page with no words to quote, a scanned one, `--box X0,Y0,X1,Y1` adds a region of it instead, in points from its top left.
- **Two forms.** `[](quilt:KEY)` names something this quilt owns, a work stating no identifier among them; `[](cited:SCHEME:VALUE?page=N)` names a place in a work by the identifier its entry states, never by a citekey.
- **Empty text is named by the viewer.** `[](quilt:sh-0009)` reads `Theorem 3.1`, and stays right when the document is renumbered. `[the rank theorem](quilt:sh-0009)` reads as you wrote it. Which to use is your choice.
- **Link only what the viewer shows.** It shows the project's Markdown, HTML, notebooks, PDFs, images and text files, by their path with the suffix (`[](quilt:notes/day1.md#setup)`), and hides loom's `.loom/`, dot-directories and what `.gitignore` ignores. A file in a session's directory, such as a script, is hidden, so it is not linkable: cite it by its path. A `.tex` file is linked by its document or its keys. A link to one is refused when you post it, and so is a link to a key that does not exist. The message names the bad link, and nothing is written. A link in a Markdown file you edit yourself is not checked as you write it: `loom lint` names each one there that goes nowhere, on its line.
- **An application is opened by `[Open Anki](app:Anki)`**, on the person's click in the viewer; never send one where it would surprise them.
- **Text the author will paste elsewhere** — an issue for a list, a paragraph for an email — gets links with words of their own, or none: an empty link is named only by the viewer.
- **Link the annotations you write.** When you tell the author what you found, a link to each annotation takes them to it with its box open.
- **Working in a copy, link the copy.** A plain key opens the author's version of a node, in their document; while you and the author are editing a copy in `.loom/agents/copies/`, link what is in it: `loom link .loom/agents/copies/NAME.tex --at KEY-ai` for the place in the copy, which is usually what the author wants to see, or `loom link KEY-ai` for the copy's node alone. Link a plain key only when you mean the author's text rather than the copy's.

## Mathematics

- Write inline mathematics as `$…$` and display mathematics as `$$…$$`. It is typeset by MathJax with this quilt's own macros, so `\Hom`, `\mathcal{O}` and the rest mean what they mean in the source.
- Put no space just inside the dollars of `$…$`, and no digit right after the closing one: `$ x $` and `$x$5` stay text, as do the prices in "costs $5 or $7". `\$` is always a dollar sign.
- `\ref`, `\eqref` and `\cite` are not resolved in a message or an annotation's body; they would show as raw TeX. Link instead: `loom link eq:rank` prints a link to the equation, which the viewer names as the document numbers it.
- Keep notation inside the dollars. A letter written as plain text is not the same symbol to a reader.
- Define a symbol where you introduce it, or link the node that defines it: a link reads as that node's name and shows its statement on hover, so the reader never scrolls back to learn what $W_\chi$ is.

## Proposed text

- **On the author's text, propose text as a suggested edit, never as a file.** (On an agent document you edit it yourself.) `loom suggest KEY --quote "the old text" --with "the new text" --comment "why"` shows the new text in the document beside exactly the quoted words, where the author reads it and keeps or discards it. A file in your session's directory is not displayed.
- **Propose a dependency the same way.** When one result uses another that its source does not declare, suggest the edge with no quote, `loom suggest KEY --with "\uses{sh-0004}" --before`: it goes at the head of the body, beside the others. Loom never writes an edge into the author's source; the author keeps it.

## What renders what

- Messages and annotation bodies are Markdown, rendered as CommonMark with raw HTML switched off: emphasis, lists, code and links work, and an HTML tag shows as text.
- A Markdown file of the project is drawn with HTML of its own: the tags a README on GitHub keeps, `<details>` and `<figure>` among them, with `<audio>`, `<video>` and an `https:` `<iframe>`, and no `class` or `style`; any other tag, `<script>`, `<style>` and `<svg>` among them, shows as text.
- Mathematics is MathJax, as above. Nothing else is typeset.
