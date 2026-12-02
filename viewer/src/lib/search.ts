// ⌘K's matches: a result found by what its head prints ("Lemma 3.2"), its number, a label, or words of its note.

import type { Result } from './api';

/** `s` as a query compares it: lower case, single spaces, no closing period. */
const plain = (s: string): string => s.toLowerCase().replace(/\s+/g, ' ').trim().replace(/\.$/, '');

/** How well `r` answers `q`, 0 best; null when it does not. */
function rank(q: string, r: Result): number | null {
	const names = [plain(r.printed), ...r.labels.map(plain)];
	if (names.includes(q)) return 0;
	const number = plain(r.number);
	const at = q.lastIndexOf(' ');
	if (number && (q === number || (q.slice(at + 1) === number && plain(r.printed).startsWith(q.slice(0, at))))) return 1;
	if (names.some((n) => n.startsWith(q))) return 2;
	if ([...names, plain(r.note)].some((n) => n.includes(q))) return 3;
	return null;
}

/** The results `query` names, best first: what a head prints or a label, exactly; the number alone, or after the start of its name ("lem 3.2"); then those that begin so; then those that hold it, notes included. Ties keep the document's order. */
export function find(query: string, results: Result[], limit = 8): Result[] {
	const q = plain(query);
	if (!q) return [];
	return results
		.map((r, i) => ({ r, i, k: rank(q, r) }))
		.filter((m): m is { r: Result; i: number; k: number } => m.k !== null)
		.sort((a, b) => a.k - b.k || a.i - b.i)
		.slice(0, limit)
		.map((m) => m.r);
}
