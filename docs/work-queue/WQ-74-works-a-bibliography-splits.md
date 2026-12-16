# WQ-74 · Works that edits to a bibliography split in two

**Repo:** loom

## Trigger

The author finds one paper standing as two works in the Library after editing a `.bib`.

## Why deferred

No such edit has been made by hand yet; the critic of V059 found each by trying. Nothing is deleted in any of them: the PDF and the results read stay on one of the two works, and the citations go to the other.

- A key given to another paper and later given back leaves the first paper as two works.
- A key renamed, and the old one given to another paper, in one save. In two saves it is followed rightly.
- A preprint's entry rewritten as its published version, where the arXiv number goes and the title changes.
- A stub can be left behind under one order of the entries, and a key changed again after a takeover is not always followed.

## Rough design

Let the person say that two works are one: join them from a work's menu, keeping one id, both PDFs' records and all results, and write the choice in the library's log so a later compile follows it. Guessing better in `gather.py` covers fewer cases for more code.

## Blast radius

`loom/src/loom/library/gather.py`, `store.py`, the Library's menu, `docs/specs/nodes.md` §7.

## Related

[Plan 0.33](../plans/0.33-v0.2.md), "V059: works added to the library by hand".
