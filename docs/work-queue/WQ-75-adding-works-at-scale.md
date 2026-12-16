# WQ-75 · The add works panel with hundreds of rows

**Repo:** loom, viewer

## Trigger

The author adds a `.bib` of more than 300 entries through the panel, or says that one of the points below got in the way.

## Why deferred

The panel was built for a few works at a time and a `.bib` of about fifty; importing a whole library was left out of V059. Found by its critic and not mended:

- Very large imports are slow to read and to add.
- × on a row drops an entry the person corrected without asking.
- The message that a bibliography took a key cannot be dismissed.
- Copying an entry and removing a work are found under "digest…", and `add works…` is missing while the Library's column is folded.

## Rough design

Rows drawn as they come into view, and entries read and added in batches that report progress; the two acts moved to a menu of the work's own; the rest are small.

## Blast radius

`loom/src/loom/library/add.py`, the Library's column and its add panel in `viewer/src/lib/`.

## Related

[Plan 0.33](../plans/0.33-v0.2.md), "V059: works added to the library by hand".
