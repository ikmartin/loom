# Work queue

What is not being done now, and what would make each of it worth doing. **Start here**: this is the one place that says what remains.

**This is not an ordered queue.** Items come out when their trigger fires, not in sequence. Reading it top to bottom tells you what exists, not what to do next; reading the triggers tells you whether anything is ready.

## How it works

- Every item has an **observable trigger** — a condition you can check in thirty seconds. A measurement crossing a threshold, a capability existing, a dependency landing. "Someday" is not a trigger, and an item that cannot get one belongs in a plan or nowhere.
- An item's **"why deferred" is its trigger inverted**: deferred *because* X is missing, trigger *is* X existing. If they do not invert cleanly the item is vague.
- Ids are `WQ-NN` and are **never reused**, so a reference from a chapter or a decision record stays resolvable after the item closes.
- **The cap is 45 active items.** A forty-sixth means promoting, merging or dropping one. Free addition is what kills a list like this; the cap was raised from 20 on 2026-09-17, when the workbench design arrived with a queue's worth of deferred work behind it.
- An item **graduates** to `docs/plans/` when the author commits to building it — not at any size threshold.
- An item **closes** by deleting its file and its row and adding one line to [closed.md](closed.md): a pointer to the plan or record that carries it, or one sentence on why it was dropped.
- `python docs/work-queue/check.py` enforces the mechanical parts, and also that the frozen book and the specs carry no unfinished-business markers. A design question is not a queue item: it belongs in `docs/design/`, beside what it affects, under **Open.**

Several triggers below are numbers loom already prints. That is the property to aim for: you find out a port is ready to open by running `loom doctor`, not by remembering to read this file.

## Active

| id | item | repo | trigger |
|---|---|---|---|
| [WQ-08](WQ-08-nest-sectioning-classes.md) | `\nest` under `\part` and class-specific sectioning | loom | a fixture uses memoir, KOMA-Script or `\part` |
| [WQ-10](WQ-10-locator-normalization.md) | locator normalization beyond English | loom | a citation's locator in another language that the postnote matcher does not match |
| [WQ-13](WQ-13-graph-at-scale.md) | graph layout precomputed by the publisher | loom, viewer | a quilt's graph exceeds roughly 2000 nodes, or the force layout takes over a second |
| [WQ-16](WQ-16-overleaf.md) | the Overleaf procedure | — | cutting the first tagged release |
| [WQ-17](WQ-17-external-user.md) | acceptance criterion 10: an external user | — | someone outside the project has a paper to bring in |
| [WQ-19](WQ-19-publishing.md) | publishing to PyPI and npm | loom, viewer | the author decides to release |
| [WQ-22](WQ-22-extraction-node-model.md) | digest extraction shares the node model | loom | extraction and atomize disagree about what a node is |
| [WQ-28](WQ-28-annotated-export.md) | an annotated view exported as LaTeX and PDF | loom, viewer | a review has to reach someone who cannot run the viewer |
| [WQ-29](WQ-29-node-manager.md) | the node manager: fork from history, retire, merge, rename | loom, viewer | ten or more forks, or a fork or rename by hand goes wrong once |
| [WQ-30](WQ-30-history-gc.md) | `loom history gc` | loom | `.loom/records/history/texts/` exceeds a few thousand files or fifty megabytes |
| [WQ-36](WQ-36-annotation-bodies-beside-the-manifest.md) | annotation bodies and PDF geometry beside the manifest rather than inside it | loom, viewer | a manifest crosses a few megabytes because of annotation prose, or one megabyte because of the rectangles and strokes of annotations on PDF pages |
| [WQ-39](WQ-39-mechanical-version-check.md) | a mechanical version check for extracted digests | loom | the author cites, with a locator, a result in a flagged digest that the cited version numbers differently |
| [WQ-42](WQ-42-the-gradient-with-orientation-held.md) | measure the gradient with orientation held fixed | — | before the layer is claimed to make later questions cheaper outside the project |
| [WQ-51](WQ-51-macro-sets-leak.md) | a view's macros stay its own: no page-wide `\renewcommand` leaking between documents | viewer | a real quilt has two macro sets defining one name differently |
| [WQ-52](WQ-52-simultaneous-agent-copies.md) | agent documents of overlapping scopes | loom, viewer | a person wants two agent versions of one section side by side and `loom draft --ai` refuses the second as overlapping |
| [WQ-54](WQ-54-annotations-follow-adopted-text.md) | open annotations follow the text a person adopts | loom, viewer | an adoption leaves an open annotation on the copy, and the person files it again on the adopted node |
| [WQ-56](WQ-56-figures-cold-build.md) | a cold build's snippets: a preamble format, and the cited papers' statements TeX refuses | loom | `scripts/bench` shows a cold build over three minutes once cold builds are common, or a cited paper's statement shows as its source with TeX's complaint |
| [WQ-58](WQ-58-lazy-digests.md) | lazy digests: the extraction as an index, a result a node only when used | loom, viewer | after a persistent token cache and a linear `unmatched_cites`, lint or status still spends over about 1 s on digest nodes no document reaches |
| [WQ-60](WQ-60-annotation-anchors.md) | annotation anchors: a mark placed from the source span, re-anchoring, where a mark landed | loom, viewer | an annotation drawn at block level that its writer meant for a phrase, or one deleted and filed again only to move its quote |
| [WQ-64](WQ-64-html-file-reach.md) | what an HTML file in a quilt can reach: loom's records, lasting state, and a list of open boxes in loom itself | loom, viewer | an HTML file the author keeps opening has to export loom's records by hand or loses state they wanted kept, or a second quilt builds a list of open boxes |
| [WQ-66](WQ-66-documents-that-need-shell-escape.md) | a document that needs shell escape or its own build rules, approved per machine | loom | a document the author wants loom to compile needs `-shell-escape`, or a build rule only a `latexmkrc` can add |
| [WQ-67](WQ-67-corrections-to-a-digest.md) | corrections to a digest's results: annotations while a digest stays read-only, or edits the author keeps | loom, viewer | the author asks for an ingest correction to be made in a digest, or edits a digest's file by hand to make one |
| [WQ-68](WQ-68-toolbar-changes.md) | UI changes to the toolbar, workshopped through a demo the author revises | viewer | the author starts the toolbar workshop, or a control that must be visible at rest has no room on a pane's toolbar at the width two panes leave it |
| [WQ-70](WQ-70-note-renderer-hook.md) | a hook that renders notes in other formats, org among them | loom, viewer | a person asks to read a non-Markdown note rendered rather than as text |
| [WQ-71](WQ-71-wikilinks.md) | `[[wikilinks]]` between Markdown notes | loom, viewer | a quilt holds Markdown notes that link each other with `[[Note name]]` |
| [WQ-73](WQ-73-remove-replies.md) | remove replies, unless the pilots used them | loom, viewer | the v0.2 pilot ends, with its quilts' `.loom/` logs gathered |
| [WQ-74](WQ-74-works-a-bibliography-splits.md) | works that edits to a bibliography split in two | loom | one paper stands as two works in the Library after a `.bib` was edited |
| [WQ-75](WQ-75-adding-works-at-scale.md) | the add works panel with hundreds of rows | loom, viewer | a `.bib` of more than 300 entries is added through the panel |
| [WQ-76](WQ-76-split-and-merged-paragraphs.md) | comments and suggestions on a paragraph split, merged or moved while short | loom | one filed on a Markdown or Org file is lost, or on the wrong half, after its paragraph was split, merged or moved |
| [WQ-77](WQ-77-look-alike-paragraphs.md) | look-alike paragraphs edited twice in one save | loom | a comment or a suggestion is found on the neighbour of the exercise or list item it was filed on |
| [WQ-78](WQ-78-a-save-as-loom-writes.md) | a save made in the instant loom replaces a file | loom | a save is missing after a Keep, an Undo or a click on a checkbox, or a program that writes the quilt's files many times a second runs beside loom |
| [WQ-79](WQ-79-comments-for-agents-left-over.md) | three corners of comments for agents: a document with two names, a card closed by the person's other window, a draft out of sight after Reopen | loom, viewer | one of the three is met in use |
| [WQ-80](WQ-80-what-a-widget-still-does.md) | what an HTML file running in a tab still does: leaves by the history in Safari, connects early, is called unfinished, and piles up tabs | loom, viewer | an HTML file the author keeps opening shows one of the four, or the pilot's files come from people the author does not know |
| [WQ-81](WQ-81-a-renamed-sections-paragraphs.md) | a LaTeX paragraph whose section is renamed | loom | a comment or a suggestion on a paragraph of a LaTeX document is lost after its section, which has no label, was renamed |
| [WQ-82](WQ-82-reviews-window-while-an-org-file-renders.md) | Review's window is blank while an Org file renders | viewer | the person takes the empty window for one that failed, or an Org note takes more than a few seconds to show there |
| [WQ-83](WQ-83-the-words-being-written-on-in-a-pdf.md) | the highlight of the words being written on, in a PDF | viewer | the author sees the highlight off its words while writing a comment on a PDF |
| [WQ-84](WQ-84-role-files-loom-lost-track-of.md) | role files renamed, copied or linked, whose line of loom's it no longer knows | loom | the person says a role kept a line loom wrote, or lost one of their own, after they changed who starts with loom's orientation |
| [WQ-85](WQ-85-what-a-text-or-image-tab-leaves-out.md) | a greyed row that goes stale, UTF-16, and an image at its own size | loom, viewer | the person says that a file they can read elsewhere is greyed or unreadable in loom, or that they can't make out an image |
| [WQ-86](WQ-86-labels-named-wrongly.md) | a label called by the wrong name or number, and links that don't open | loom | the person sees a link named wrongly, or one that doesn't open |
| [WQ-87](WQ-87-small-faults-of-two-panes.md) | small faults of Docs' panes and tabs: which pane is in use with its tab scrolled away, words cut in half a pane, a file gone while open, a tab let go above the window | viewer | the person meets one of them |

Forty active, five slots of headroom.

Every item above has an observable trigger, which is the rule. The rule does not catch a second failure: **a trigger that is observable and will never be observed is a polite way of saying no.** Such an item looks like a plan and is actually a decline, which is worse than an empty queue because it suggests work is coming. So each review asks two questions, not one — is the trigger checkable, and will it ever fire? Five items failed the second on 2026-09-16 and were closed for it; their reasons are in [closed.md](closed.md), and their ids are retired rather than reused.
