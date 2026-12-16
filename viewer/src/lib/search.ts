// ⌘K's matches: a result found by what its head prints ("Lemma 3.2"), its number, a label, or words of its note; and a section, an equation, an item or a float by its label and what a reference to it prints ("Section 3.1"), or words of its title.

import type { Result, Labelled } from './api';

/** `s` as a query compares it: lower case, straight quotes, a hyphen for any dash, single spaces, no closing period. */
const plain = (s: string): string => s.toLowerCase().replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[-–—]+/g, '-').replace(/\s+/g, ' ').trim().replace(/\.$/, '');

/** How well `r` answers `q`, 0 best; null when it does not. */
function rank(q: string, r: Labelled): number | null {
	const names = [plain(r.printed), ...r.labels.map(plain)];
	if (names.includes(q)) return 0;
	const number = plain(r.number);
	const at = q.lastIndexOf(' ');
	if (number && (q === number || (q.slice(at + 1) === number && plain(r.printed).startsWith(q.slice(0, at))))) return 1;
	if (names.some((n) => n.startsWith(q))) return 2;
	if ([...names, plain(r.note)].some((n) => n.includes(q))) return 3;
	return null;
}

/** The results and other labels `query` names, best first: what a head prints or a label, exactly; the number alone, or after the start of its name ("lem 3.2"); then those that begin so; then those that hold it, notes included. Ties keep the document's order. Of two that answer alike a result comes first, and a label that answers only in part comes after every result. Those that answer exactly take at most half the list while results would fill it, and the others the rows left, or two where results would fill it. */
export function find(query: string, results: Result[], labels: Labelled[] = [], limit = 8): (Result | Labelled)[] {
	const q = plain(query);
	if (!q) return [];
	const answers = <T extends Labelled>(list: T[]) => list.map((r) => ({ r, k: rank(q, r)! })).filter((m) => m.k !== null).sort((a, b) => a.k - b.k);
	const of = answers(results);
	const named = answers(labels);
	const exact = named.filter((m) => m.k < 2).slice(0, Math.max(limit / 2, limit - of.length));
	const left = of.length < limit ? limit - of.length - exact.length : Math.min(2, limit / 2 - exact.length);
	const others = [...exact, ...named.filter((m) => m.k >= 2).slice(0, Math.max(0, left)).map((m) => ({ ...m, k: m.k + 2 }))];
	const first: { r: Result | Labelled; k: number }[] = of.slice(0, limit - others.length);
	return [...first, ...others].sort((a, b) => a.k - b.k).map((m) => m.r);
}
