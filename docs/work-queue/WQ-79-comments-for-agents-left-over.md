# WQ-79 · Three corners of comments for agents

**Repo:** loom, viewer

## Trigger

One of the three is met in use: `loom comments` or `loom comment` refuses or misses a document that has a second name inside the quilt; a comment's card closes on the person while they read it in one of two windows; or a reply they began is nowhere to be seen after they press Reopen in Review.

## Why deferred

None loses a record or a word the person wrote, and none was met in use: a review of the comments for agents found them by looking for trouble.

- **A document with an alias inside the quilt.** Two paths of one quilt can be one file, by a symbolic link. A comment is filed under the path its document was opened by, and the other path lists none of it.
- **A card closed without a word.** With the quilt open in two windows, resolving or deleting a comment in one closes its card in the other, which does not say why. Where an agent resolved it, the card stays and says so.
- **A draft out of sight.** Reopen in Review, pressed while a reply is being written to a comment an agent resolved, reopens it without sending. The comment moves to Waiting for you, and the draft is kept, but shows only once its row or its card there is opened.

## Rough design

Name a document by its resolved path wherever a record is filed or asked for, the path the file tree shows being the one kept. Hold a card whose comment the person settled in another window as one an agent resolved is held, saying that they settled it there. On a plain Reopen with a draft, open the comment's row where it now stands.

## Blast radius

`loom/src/loom/waiting.py` and `records.py` for the alias; `viewer/src/lib/Reader.svelte` and `Review.svelte` for the other two.
