# WQ-77 · Look-alike paragraphs edited twice in one save

**Repo:** loom

## Trigger

A comment or a suggestion is found on the neighbour of the exercise or list item it was filed on.

## Why deferred

It takes near-identical paragraphs ("Exercise 8: compute the mean of …") and two edits among them in one save: 12 of about 2,900 random placements in such notes landed on a neighbour, and none in notes whose paragraphs differ. No one has met it.

## Rough design

Hold a match between two units to a margin over the next most similar one near it, and say the record is on one of several, or lost, within that margin. Measure it as the critic of V053 did: random notes of look-alike exercises, two random edits a save, and the share of records on a neighbour beside the share now said to be lost.

## Blast radius

The statement matching of `loom/src/loom/anchoring.py`, for LaTeX documents as for notes.

## Related

[WQ-76](WQ-76-split-and-merged-paragraphs.md).
