# WQ-83 · The highlight of the words being written on, in a PDF

**Repo:** viewer

## Trigger

The author writes a comment on a PDF while its column or window changes width, and says the highlight is off its words.

## Why deferred

The highlight of the chosen words is placed once, as the composer opens; on a Markdown or Org file it follows the words. With the composer open on a PDF, folding the file column draws the page larger and leaves the highlight where it was. Nothing is filed wrongly: the composer holds the words themselves.

## Rough design

Lay the boxes from the chosen words again whenever the page is drawn at another size, as `Reader.svelte` does for notes, and at the new PDF's place after a compile.

## Blast radius

`viewer/src/lib/Reader.svelte`.

## Related

[Plan 0.33](../plans/0.33-v0.2.md), "V053: comments and suggestions on Markdown and Org files".
