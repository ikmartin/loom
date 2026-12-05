// Each record's reply in progress, kept for the page's life by the record's id: its words, and whether its field is open. A draft so follows no other card, and outlives the card's closing, a change of view and a Review row's folding; one is dropped once loom has filed it.

export const replies = $state({ drafts: {} as Record<string, string>, open: {} as Record<string, boolean> });
