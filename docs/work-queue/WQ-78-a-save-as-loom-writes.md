# WQ-78 · A save made in the instant loom replaces a file

**Repo:** loom

## Trigger

The author finds a save of theirs missing after a Keep, an Undo or a click on a checkbox, or a program that writes the quilt's files many times a second comes to run beside loom.

## Why deferred

`door._write` reads the file once more and then replaces it (`os.replace`); a save that lands between the two is overwritten. With another program replacing the file about every 11 ms for a minute, 2 of 5,347 saves were lost; at a person's pace, none was seen.

## Rough design

Swap the two files in one step and look at what came out: `renamex_np` with `RENAME_SWAP` on macOS, `renameat2` with `RENAME_EXCHANGE` on Linux. Where the file swapped out is not what loom read, swap it back and refuse as `Changed` does now. Where the file system has no swap, write as now.

## Blast radius

`loom/src/loom/door.py`, the one place that writes the person's files.
