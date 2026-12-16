// Each record's reply in progress, kept for the page's life by the record's id: its words, whether its field is open, and the reply's own id, made on its first Send and sent with each Send after, so that a reply whose answer was lost is filed once. A draft so follows no other card, and outlives the card's closing, a change of view and a Review row's folding; one is dropped once loom has filed it.

export const replies = $state({ drafts: {} as Record<string, string>, open: {} as Record<string, boolean>, keys: {} as Record<string, string> });

/** A reply's own id, as `loom` draws one: `r-` and eight characters at random. */
export const replyId = (): string => `r-${[...crypto.getRandomValues(new Uint8Array(8))].map((b) => 'abcdefghijklmnopqrstuvwxyz234567'[b % 32]).join('')}`;
