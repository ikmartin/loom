# WQ-85 · What a tab of a text file or an image leaves out

**Repo:** loom, viewer

## Trigger

The person says that a file they can read elsewhere is greyed or unreadable in loom, or that they can't make out an image.

## Why deferred

V056's critic found these by looking for trouble, and none loses or misplaces anything:

- **A greyed row goes stale.** A file that turns from binary to text, or back, while its folder is open keeps its look in the tree until the list of files changes or a folder is folded. Its tab is right.
- **UTF-16 text** is greyed as no text, and a file with bare carriage returns shows as one line.
- **An image has one size**, fitted to the tab and never enlarged, so one ten times as tall as it is wide is a thin strip; and one drawn in white on a clear ground is blank on loom's white.

## Rough design

The tree asks `/api/unshown` again when the window gets the keyboard back. A byte-order mark names UTF-16, which is then decoded as it says. A click on an image shows it at its own size, scrolled as a PDF is, and another fits it again.

## Blast radius

`loom/src/loom/files.py` (`is_text`, `beginning`), `viewer/src/lib/FileTree.svelte`, and the image in `Reader.svelte`.
