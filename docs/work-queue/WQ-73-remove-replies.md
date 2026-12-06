# WQ-73 · Remove replies, unless the pilots used them

**Repo:** loom, viewer

## Trigger

The v0.2 pilot ends, with its quilts' `.loom/` logs gathered.

## Why deferred

Replies were added on 2026-12-04 flagged for removal (plan 0.33, decision 14): the author doubts that replying to an agent on an annotation is useful, and notices what he uses, not what he does not. Until the pilot ends there are no logs from people working with replies, so nothing says whether they are used.

## The measure

The replies to agents in the pilots' logs: the lines `"kind": "reply"` in each quilt's `.loom/tasks.jsonl`, one for each time a person replied in a thread an agent had spoken in and no answer was already awaited; beside them the person's `"event": "replied"` lines in `.loom/comments.jsonl` and `.loom/suggestions.jsonl`, and how many of those threads an agent's reply ends.

```
grep -c '"kind": "reply"' QUILT/.loom/tasks.jsonl
```

The author's rule, 2026-12-05 (decision 18): replies stay only if at least two pilots each replied to an agent more than once; otherwise they go. Either way this item closes saying so, with each pilot's count.

## Rough design

Removal is the subtraction of V035: the `replied` and `withdrawn` events, `records.reply` and `records.withdraw`, `Records.answering` and the `reply` task kind (`loom/src/loom/records.py`), the reply tasks in `loom/src/loom/waiting.py` (an agent's open comment waits for the person, as before), `/api/reply`, `/api/unreply` and the thread in `/api/records` (`serve.py`), `loom comment --reply` and its MCP argument (`cli.py`), the `reply` kind in `assets/modes/tasks.md` and its line in `assets/orientation.md`; in the viewer `Thread.svelte`, `replies.svelte.ts` and their uses in `RecordCard.svelte`, `ReviewItem.svelte` and `Docs.svelte` (with the card's height held to the window, which may stay), the replies in `Review.svelte`'s sentence, and their words; the harness's scenario R. A quilt's `replied` and `withdrawn` lines are then lines loom cannot read, reported as problems, which the removal's hand-over says.

## Related

Decision 14 and the V035 entry of `docs/plans/0.33-v0.2.md`; scenario R in `loom/tests/tools/agentcost/README.md`.
