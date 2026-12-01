// What a fragment's wiring reads of a manifest (mount.ts `wire`, the reading order of its annotations, its label marks, its margin), so that a new manifest wires a document again only where one of those changed. A part a new manifest did not change is the object already held (manifest/parts.ts), so most parts are told apart by identity.

import type { Manifest } from '$lib/manifest/types';

/** Parts no wiring reads that a save changes: the agents' copies, the files' sizes, when it was made, the macros (which only typesetting reads). */
const UNREAD = new Set(['contributions', 'files', 'generated', 'macros']);

/** The parts wiring reads by entry, and what it reads of each entry; their other fields move with every edit above them in their file (`src`) or with a block's own text (`hash`). */
const READ: Record<string, (e: Record<string, unknown>) => unknown[]> = {
	nodes: (n) => [n.reached_by, n.taxon, n.title, n.numbers],
	keys: (k) => [k.node, k.state],
	regions: (r) => [r.key, r.container]
};

/** Whether two versions of a part read by entry differ in what wiring reads. */
function entriesDiffer(x: Record<string, Record<string, unknown>>, y: Record<string, Record<string, unknown>>, read: (e: Record<string, unknown>) => unknown[]): boolean {
	const names = Object.keys(y);
	if (names.length !== Object.keys(x).length) return true;
	for (const k of names) {
		const a = x[k];
		const b = y[k];
		if (a === b) continue;
		if (!a || !b || JSON.stringify(read(a)) !== JSON.stringify(read(b))) return true;
	}
	return false;
}

/**
 * Whether a fragment wired from manifest `a` must be wired again for `b`.
 *
 * Parameters
 * ----------
 * a : Manifest
 *     The manifest it was wired from.
 * b : Manifest
 *     The manifest now held.
 *
 * Returns
 * -------
 * bool
 *     True where any part wiring reads differs: a part not known to be unread that is not the same object, or an entry of `nodes`, `keys` or `regions` that differs in what is read of it.
 */
export function wiringChanged(a: Manifest, b: Manifest): boolean {
	if (a === b) return false;
	const x = a as unknown as Record<string, unknown>;
	const y = b as unknown as Record<string, unknown>;
	for (const k of new Set([...Object.keys(x), ...Object.keys(y)])) {
		if (UNREAD.has(k) || x[k] === y[k]) continue;
		const read = READ[k];
		if (!read || !x[k] || !y[k]) return true;
		if (entriesDiffer(x[k] as Record<string, Record<string, unknown>>, y[k] as Record<string, Record<string, unknown>>, read)) return true;
	}
	return false;
}
