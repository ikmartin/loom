// Which items a pane draws: its front tab, and the document it showed last before it, kept laid out and hidden behind it (`ItemSlot.svelte`), so coming back to a long document lays nothing out again.

import { itemKey, type Item } from './item';

/**
 * The keys of the items a pane draws, in the order they were first drawn.
 *
 * The order of a key already drawn never changes, since moving a kept document in the page lays it out again.
 *
 * Parameters
 * ----------
 * items : Item[]
 *     The pane's tabs.
 * active : str
 *     The front tab's key; always drawn.
 * shownAt : (key: str) => number
 *     When each tab was last the front one, as an order; 0 for one never shown.
 * before : str[]
 *     The keys drawn until now, in their order.
 * keep : bool
 *     Whether a document behind the front tab is kept: off while the panes are compared, which reads the whole pane.
 *
 * Returns
 * -------
 * str[]
 *     The front tab's key, and the last document shown before it where `keep` holds.
 */
export function drawnKeys(items: Item[], active: string, shownAt: (key: string) => number, before: string[], keep: boolean): string[] {
	const want = new Set([active]);
	if (keep) {
		let last: string | null = null;
		let at = 0;
		for (const i of items) {
			const k = itemKey(i);
			if (k === active || i.kind !== 'document' || shownAt(k) <= at) continue;
			last = k;
			at = shownAt(k);
		}
		if (last) want.add(last);
	}
	const out = before.filter((k) => want.has(k));
	for (const k of want) if (!out.includes(k)) out.push(k);
	return out;
}
