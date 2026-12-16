# WQ-76 · Comments and suggestions on a paragraph split, merged or moved while short

**Repo:** loom

## Trigger

A comment or a suggestion the author filed on a Markdown or Org file is said to be lost, or stands on the wrong half, after they split or merged its paragraph or moved a short one.

## Why deferred

No such edit has been made by hand yet; the critic of V053 found each by trying. Nothing is deleted in any of them, and each is said to be lost or drawn on a paragraph whole, never on wrong words.

- A paragraph split before the commented words keeps the comment on the whole first half, though its words stand unchanged in the second.
- Two paragraphs merged lose a suggestion on the second, though its words stand once in what they became.
- A paragraph of fewer than eight words (`anchoring.SHORT`) moved under another heading is lost.

## Rough design

Where a record's unit is gone or no longer holds its words, look for the words among the units new in that version beside the old place, and take them where they stand there once; a suggestion the same, so its Keep still writes only words that stand once.

## Blast radius

`loom/src/loom/anchoring.py`, `records._carry`, and LaTeX's prose, which the same code places.

## Related

[WQ-77](WQ-77-look-alike-paragraphs.md), which the same search must not make worse.
