# WQ-87 · Small faults of Docs' panes and tabs

**Repo:** viewer

## Trigger

The person meets one of them.

## Why deferred

V050's critic found these in long use of two panes, and lost no work to any:

- **A strip scrolled away from its tab.** The line that says which pane is in use stands over the tab it shows, so with the strip scrolled away from that tab nothing in the strip says it.
- **The bar's words in half a pane.** They are cut where the controls leave them no room: "Compiling the…", "Review cop…".
- **A note gone while it is open.** One deleted or renamed says nothing, and its tab returned to is a blank page.
- **A lesson renamed while it is open.** Its tab shows the server's raw line.
- **A tab let go above the window.** It drops into the strip under the pointer.

## Rough design

The line of the pane in use stands over the whole strip where its tab is out of view. The bar's words take the place of controls that then go under its ⋯, or are said in fewer words there. A note and an HTML file whose file is gone say so in their tab, as a document's does. A drag let go outside the window is dropped, as Escape drops it.

## Blast radius

`viewer/src/lib/Docs.svelte`, `tabstrip.ts`, `Reader.svelte`, `Page.svelte` and `Widget.svelte`; `loom/src/loom/widgets.py` for the line of a file that is gone.
