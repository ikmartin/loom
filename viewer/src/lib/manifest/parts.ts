// A manifest read against the one before it: only the parts whose text changed are parsed, and every other part is the object already held, so what is derived from a part that did not change can tell so by identity (`===`) and is not worked out again.
//
// It reads the text as loom writes it, `json.dumps(…, indent=1)`: each section of the manifest begins a line with one space and a quote, and each entry of a section that is an object begins one with two. A raw line break never stands inside a JSON string, so those are the only such lines. Text laid out otherwise (a static host's own, a test's) is parsed whole, as before.

import type { Manifest } from './types';

/** A part cut out of the text: its name as written (quoted, escapes kept) and its text, from the name to the end of its value. */
type Cut = Map<string, string>;

/**
 * The entries of an object written at `depth` (one space for the manifest, two for a section), each as `"name": value` without the comma after it.
 *
 * Null when `text` is not an object laid out so, or holds nothing: it is then read whole.
 */
export function entries(text: string, depth: number): Cut | null {
	const pad = ' '.repeat(depth);
	const open = '{\n' + pad + '"';
	const close = '\n' + ' '.repeat(depth - 1) + '}';
	if (!text.startsWith(open) || !text.endsWith(close)) return null;
	const mark = '\n' + pad + '"';
	const out: Cut = new Map();
	let at = 1;
	const end = text.length - close.length;
	while (at < end) {
		const next = text.indexOf(mark, at + 1);
		const stop = next < 0 || next > end ? end : next;
		let part = text.slice(at + 1 + depth, stop);
		if (stop !== end) {
			if (!part.endsWith(',')) return null;
			part = part.slice(0, -1);
		}
		const name = part.slice(0, quoteEnd(part) + 1);
		if (!name || part.slice(name.length, name.length + 2) !== ': ' || out.has(name)) return null;
		out.set(name, part);
		at = stop;
	}
	return out;
}

/** Where the JSON string `text` begins with ends: the index of its closing quote, else -1. */
function quoteEnd(text: string): number {
	for (let i = 1; i < text.length; i++) {
		if (text[i] === '\\') i++;
		else if (text[i] === '"') return i;
	}
	return -1;
}

/** A part's name as a key: its quoted text read. */
const nameOf = (quoted: string): string => (quoted.includes('\\') ? (JSON.parse(quoted) as string) : quoted.slice(1, -1));

/** What one reading kept for the next: the manifest it gave, and the text of each section and of each entry of the sections read by entry. */
interface Held {
	manifest: Record<string, unknown>;
	sections: Cut;
	entries: Map<string, Cut>;
}

/**
 * Reads each new manifest against the last one it read.
 *
 * One per stream of manifests (the store's). What it gives is never written into by it again, so a part kept from one reading to the next is the same object in both.
 */
export class ManifestReader {
	#held: Held | null = null;

	/**
	 * Read a manifest's text.
	 *
	 * Parameters
	 * ----------
	 * text : str
	 *     The manifest as served.
	 *
	 * Returns
	 * -------
	 * Manifest
	 *     The manifest, each section and each entry of `nodes`, `keys`, `annotations` and the other object sections whose text is unchanged being the object the last reading gave.
	 *
	 * Raises
	 * ------
	 * SyntaxError
	 *     Where the text is not JSON.
	 */
	read(text: string): Manifest {
		const sections = entries(text, 1);
		if (!sections) {
			this.#held = null;
			return JSON.parse(text) as Manifest;
		}
		try {
			return this.#reading(sections);
		} catch {
			// not laid out as it looked: the whole text is read, and says what is wrong with it
			this.#held = null;
			return JSON.parse(text) as Manifest;
		}
	}

	#reading(sections: Cut): Manifest {
		const was = this.#held;
		const out: Record<string, unknown> = {};
		const kept = new Map<string, Cut>();
		for (const [quoted, part] of sections) {
			const name = nameOf(quoted);
			const value = part.slice(quoted.length + 2);
			if (was && was.sections.get(quoted) === part) {
				out[name] = was.manifest[name];
				const before = was.entries.get(quoted);
				if (before) kept.set(quoted, before);
				continue;
			}
			const cut = entries(value, 2);
			const before = was?.entries.get(quoted);
			const old = was?.manifest[name] as Record<string, unknown> | undefined;
			if (!cut || !before || !old || typeof old !== 'object' || Array.isArray(old)) {
				out[name] = JSON.parse(value);
				if (cut) kept.set(quoted, cut);
				continue;
			}
			const obj: Record<string, unknown> = {};
			const fresh: string[] = [];
			for (const [q, entry] of cut) {
				const key = nameOf(q);
				if (before.get(q) === entry && key in old) obj[key] = old[key];
				else {
					obj[key] = null;
					fresh.push(entry);
				}
			}
			if (fresh.length) Object.assign(obj, JSON.parse('{' + fresh.join(',') + '}'));
			out[name] = obj;
			kept.set(quoted, cut);
		}
		this.#held = { manifest: out, sections, entries: kept };
		return out as unknown as Manifest;
	}
}
