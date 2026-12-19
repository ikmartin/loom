// Each document's macros, the quilt's `.sty` files' and its own preamble's (`/api/macros?document=`), fetched once for each version of its PDF, which its cards write out before MathJax sees them (`tex.prose`), so one document's macros never reach another's cards.
import { SvelteMap } from 'svelte/reactivity';
import { definitionsOf, type Macro } from './library';

const held = new SvelteMap<string, Map<string, Macro>>();
const asked = new Map<string, string>();

/** The macros of `document` as last fetched, none before the first answer; asked for again once `version` changes, the last kept until the answer comes. */
export function macrosOf(document: string, version: unknown): Map<string, Macro> | undefined {
	const at = String(version ?? '');
	if (asked.get(document) !== at) {
		asked.set(document, at);
		void fetch(`/api/macros?document=${encodeURIComponent(document)}`, { cache: 'no-store' })
			.then((res) => (res.ok ? res.json() : null))
			.then((table) => table && asked.get(document) === at && held.set(document, definitionsOf(table)))
			.catch(() => {});
	}
	return held.get(document);
}
