# WQ-80 · What an HTML file running in a tab still does

**Repo:** loom, viewer

## Trigger

An HTML file the author keeps opening shows one of the four below, or the pilot's files come from people the author does not know.

## Why deferred

None reads an unlisted file or calls loom's API, and none can be closed by a line of policy. Found by V055's critic and not mended:

- **The history in Safari.** A widget's `history.go(-1)` sends the whole browser tab back, away from loom. Chromium refuses it.
- **Early connections.** With the internet off, a page written to can still connect out: `preconnect` in Safari opens a connection that carries nothing but the site's name, which the page chooses, and WebRTC, in every browser, can carry what the page read.
- **A false "never finished loading".** The note that a page is starting is kept for the whole browser, so a second tab of loom opened within about a second of the first finds the first one's and opens the same widget stopped. Load again runs it.
- **A tab for each page.** A link from one HTML file to another opens a tab, so going through a built site, such as a blueprint's pages, piles them up.

## Rough design

The history: a state of the viewer's own pushed before a widget opens, so that a step back stays in loom. WebRTC: a line before the page's own script that removes it, which a page could get round by a frame of its own, or a policy for it once browsers hold one. The note: the tab that made it named in it, and whether that tab still answers asked by a `BroadcastChannel`. The tabs: a link to a page in the same folder, or below it, loads in place, and one elsewhere opens a tab.

## Blast radius

`viewer/src/lib/Widget.svelte` and `loom/src/loom/widgets.py`.

## Related

[WQ-64](WQ-64-html-file-reach.md), what an HTML file in a quilt can reach.
