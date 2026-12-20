// The new text of each suggestion the person is editing, by the suggestion's id, kept for the page's life: it outlives the card's closing and follows the suggestion into the window comparing it (`Compare`) and into the review copy. None while they are not editing, so Keep writes the agent's text.

export const edits = $state({} as Record<string, string>);
