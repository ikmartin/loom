// What the frame holds between its parts: the view on screen, the column folded or not, the leader, a PDF of the quilt open in Docs, and whether ⌘K's box is open. The column's fold and the leader are the person's, kept in this browser.

import { readChord, type Chord } from './leader';
import type { View } from './words/frame';

const LEADER = 'loom.leader';
const COLUMN = 'loom.column';

/** What this browser keeps under `key`; null where it keeps nothing, or stores nothing at all. */
export function kept(key: string): string | null {
	try {
		return globalThis.localStorage?.getItem(key) ?? null;
	} catch {
		return null;
	}
}

/** Keep `value` under `key` in this browser, where it keeps anything. */
export function keep(key: string, value: string): void {
	try {
		globalThis.localStorage?.setItem(key, value);
	} catch {
		// a browser that stores nothing still works for this visit
	}
}

class Ui {
	view = $state<View>('docs');
	folded = $state(kept(COLUMN) === 'folded');
	leader = $state<Chord>(readChord(kept(LEADER)));
	/** A PDF of the quilt open in Docs in place of the document, by its quilt-relative path; null while the document is on screen. */
	opened = $state<string | null>(null);
	jumping = $state(false);

	fold(folded: boolean): void {
		this.folded = folded;
		keep(COLUMN, folded ? 'folded' : 'open');
	}

	setLeader(c: Chord): void {
		this.leader = c;
		keep(LEADER, JSON.stringify(c));
	}
}

export const ui = new Ui();
