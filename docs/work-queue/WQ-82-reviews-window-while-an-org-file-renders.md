# WQ-82 · Review's window is blank while an Org file renders

**Repo:** viewer

## Trigger

The person opens the file of an item in Review and takes the empty window for one that failed, or a note in Org takes more than a few seconds to show there.

## Why deferred

Emacs takes some seconds to render an Org file the first time after a save, and the window opened over Review (`see it in …`) is empty until then. A Markdown file and a PDF show at once, and the Org file does come.

## Rough design

Say in the window that loom is rendering the file, once it has taken longer than a moment, so that a file that shows at once flashes nothing; in Docs' tab too, which waits for the same page.

## Blast radius

`viewer/src/lib/Page.svelte` and the window that shows it over Review.
