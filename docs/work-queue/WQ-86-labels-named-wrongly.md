# WQ-86 · Labels a link names wrongly, and links that don't open

**Repo:** loom

## Trigger

The person sees a link named wrongly, or one that doesn't open.

## Why deferred

V058's critic found these by looking for them. In a real quilt's notes all 323 links land rightly, and where one of these is named wrongly it still goes to its place:

- **The name of the last theorem.** Under hyperref without cleveref, a label in plain prose, or on an item whose own label is a word, takes the name of the last theorem, as `\autoref` does.
- **Footnotes and a hand-made number.** A hand-made `\@currentlabel`, French footnotes, and a minipage's and amsart's footnotes are misnamed.
- **An unnumbered heading's number.** A label under `\section*` with titlesec or KOMA-Script, or under `\chapter*`, is called by the number before it.
- **A tag that is a command.** `\tag{\dag}` loses its sign.
- **A label's own characters.** A link from Org or Markdown to a label with a space, an `&` or an accent in it finds nothing.
- **An item names no theorem.** `Item 2` doesn't say whose item it is.
- **Org's own page link.** `file:x.pdf::13` opens the PDF, but not at its page.

## Rough design

The hook tells a name left over from a theorem by the counter, as it tells a heading's leftover number. titlesec's, KOMA's and `\chapter`'s headings are noted as `\@startsection`'s are. A tag keeps its commands as a formula. Both renderers decode a link's label once, before it is looked up. An item in a statement says that statement's head after its own. Org's `::N` on a PDF is read as `#page=N`.

## Blast radius

`loom/src/loom/texreport.tex` and `texreport.py` (`_spot`), where a change to the hooks is compared again on every fixture under both engines; `notes.py`, `org.py` and `markup.py` for the links.
