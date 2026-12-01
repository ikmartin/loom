// The manifest store: one loaded manifest, its hash, and a poll that re-fetches with If-None-Match, which the publisher's stream, where it offers one, makes only a fallback (stream.ts). Re-rendering follows the hash; nothing else ever triggers it (spec README, viewer obligation 3).
import { dataUrl } from '$lib/paths';
import { loadManifest, type Loaded } from './loader';
import { ManifestReader } from './parts';
import { untrack } from 'svelte';
import type { AdoptionReview, Annotation, Diagnostic, Macro, Manifest, PendingChange } from './types';

/** A manifest's contributions as JSON with each adoption's choices left out; the choices are taken off and put back rather than copied, since a copy of every contribution costs more than the writing. */
function contributionsOf(m: Manifest): string {
	const adopts = (m.contributions ?? []).filter((c) => c.kind === 'adopt');
	const choices = adopts.map((c) => c.choices);
	for (const c of adopts) (c as { choices?: unknown }).choices = undefined;
	try {
		return JSON.stringify(m.contributions ?? null);
	} finally {
		adopts.forEach((c, i) => (c.choices = choices[i]));
	}
}

/** Whether `b` differs from `a` in nothing but its adoptions' choices. A section the reader kept from `a` is the same object in `b`, so only the others are written out, and the first that differs ends the look. */
function onlyChoices(a: Manifest, b: Manifest): boolean {
	const x = a as unknown as Record<string, unknown>;
	const y = b as unknown as Record<string, unknown>;
	const names = Object.keys(y);
	if (names.length !== Object.keys(x).length) return false;
	for (const k of names) if (k !== 'contributions' && x[k] !== y[k] && (!(k in x) || JSON.stringify(x[k]) !== JSON.stringify(y[k]))) return false;
	return contributionsOf(a) === contributionsOf(b);
}

class ManifestStore {
	/** Replaced on every change, never written into, and each part a new manifest did not change kept as the object already here (`parts.ts`), so what is derived from it is not worked out again. Not deep state: a 10 MB manifest held so gave every object read through it a proxy and a signal, which a republish paid for again in garbage collection. */
	manifest = $state.raw<Manifest | null>(null);
	hash = $state<string>('');
	/** The corpus's macros as text: equal across manifests that did not change them, so what depends on it does not run again on every rebuild. */
	#macroKey = $derived(JSON.stringify(this.manifest?.macros.default ?? []));
	/** The corpus's macros, read so that an effect follows a change of them rather than every new manifest. */
	get macros(): Macro[] {
		void this.#macroKey;
		return untrack(() => this.manifest?.macros.default ?? []);
	}
	problem = $state<Diagnostic | null>(null);
	loading = $state(true);
	polls = $state(0);
	#etag: string | null = null;
	#timer: ReturnType<typeof setInterval> | null = null;
	/** The manifest to poll. Follows the configured data root unless a host sets it outright. */
	url = '';

	get manifestUrl(): string {
		return this.url || dataUrl('manifest.json');
	}

	/** Apply the server acknowledgement immediately, as a new manifest holding the new choices; late polls cannot regress its revision. */
	setAdoption(copy: string, fingerprint: string, choices: AdoptionReview['choices']): void {
		const m = this.manifest;
		if (!m?.contributions) return;
		let changed = false;
		const contributions = m.contributions.map((c) => {
			if (c.kind !== 'adopt' || c.copy !== copy || c.fingerprint !== fingerprint || (c.choices?.revision ?? 0) > (choices.revision ?? 0)) return c;
			changed = true;
			return { ...c, choices };
		});
		if (changed) this.manifest = { ...m, contributions };
	}

	/** Pending changes an act made pending again before a publication lists them (an undone Keep), put into every manifest shown that does not list them: with `until`, until it resolves, whatever the manifests before then list, since the one shown when the act is answered may predate the act it undoes and the next may be that act's publication; with none, until the next manifest loaded. */
	#held: { row: PendingChange; until: boolean }[] = [];

	/**
	 * Show `rows` in the manifest's pending changes at once, before the publication that lists them lands.
	 *
	 * Parameters
	 * ----------
	 * rows : PendingChange[]
	 *     The rows as the manifest last listed them; each is added only to a manifest that does not list it.
	 * until : Promise, optional
	 *     Resolves once the manifest held carries the act, when the rows go; without it, they go at the next manifest loaded.
	 */
	hold(rows: PendingChange[], until?: Promise<unknown>): void {
		if (!rows.length) return;
		const ids = new Set(rows.map((r) => r.id));
		this.#held = [...this.#held.filter((h) => !ids.has(h.row.id)), ...rows.map((row) => ({ row, until: !!until }))];
		if (this.manifest) this.manifest = this.#withHeld(this.manifest);
		const go = () => this.#release(ids);
		until?.then(go, go);
	}

	/** Annotations a write's answer shows before a publication carries them (a reply, a resolve), each put into every manifest shown in place of what it lists under its id: with `until`, until it resolves; with none, until the next manifest loaded. */
	#notes: { a: Annotation; until: boolean }[] = [];

	/**
	 * Show annotation `a` at once, as the write just answered made it, before the publication that carries it lands.
	 *
	 * Parameters
	 * ----------
	 * a : Annotation
	 *     The annotation whole; it stands in for the one the manifest lists under its id, or is added after the others where none is listed.
	 * until : Promise, optional
	 *     Resolves once the manifest held carries the write, when the manifest's own is shown again; without it, at the next manifest loaded.
	 */
	holdAnnotation(a: Annotation, until?: Promise<unknown>): void {
		this.#notes = [...this.#notes.filter((h) => h.a.id !== a.id), { a, until: !!until }];
		if (this.manifest) this.manifest = this.#withHeld(this.manifest);
		const go = () => this.#letGo(a);
		until?.then(go, go);
	}

	/** `m` with the held rows it does not list added at the end, and the held annotations in place of its own; a row it lists stays held, as a later manifest may not list it. */
	#withHeld(m: Manifest): Manifest {
		const listed = new Set((m.changes ?? []).map((c) => c?.id));
		const add = this.#held.filter((h) => !listed.has(h.row.id)).map((h) => h.row);
		const out = add.length ? { ...m, changes: [...(m.changes ?? []), ...add] } : m;
		const notes = this.#notes.filter((h) => out.annotations?.[h.a.id] !== h.a);
		return notes.length ? { ...out, annotations: { ...out.annotations, ...Object.fromEntries(notes.map((h) => [h.a.id, h.a])) } } : out;
	}

	/** Let held annotation `a` go: the manifest shown takes back the last loaded one's under its id, or none. */
	#letGo(a: Annotation): void {
		if (!this.#notes.some((h) => h.a === a)) return;
		this.#notes = this.#notes.filter((h) => h.a !== a);
		const m = this.manifest;
		if (m?.annotations?.[a.id] !== a) return;
		const own = this.#last?.annotations?.[a.id];
		const annotations = { ...m.annotations };
		if (own) annotations[a.id] = own;
		else delete annotations[a.id];
		this.manifest = { ...m, annotations };
	}

	/** Let the held rows `ids` go, taking out of the manifest held those it shows only because they were held. */
	#release(ids: Set<string>): void {
		const gone = new Set(this.#held.filter((h) => ids.has(h.row.id)).map((h) => h.row));
		if (!gone.size) return;
		this.#held = this.#held.filter((h) => !gone.has(h.row));
		const m = this.manifest;
		if (m?.changes?.some((c) => gone.has(c))) this.manifest = { ...m, changes: m.changes.filter((c) => !gone.has(c)) };
	}

	#running: Promise<void> | null = null;
	#again = false;
	/** Reads each manifest against the last, so every part that did not change is the object already held (`parts.ts`). */
	#reader = new ManifestReader();
	/** The last manifest as loaded, before held rows, held annotations and acknowledged choices were put in it: what the next is compared with. */
	#last: Manifest | null = null;

	/** Fetch the manifest if it changed. One fetch at a time: asked again while one is under way, it fetches once more after it, since what prompted the ask may be newer than the fetch in flight. */
	refresh(): Promise<void> {
		if (this.#running) {
			this.#again = true;
			return this.#running;
		}
		this.#running = (async () => {
			try {
				do {
					this.#again = false;
					await this.#load();
				} while (this.#again);
			} finally {
				this.#running = null;
			}
		})();
		return this.#running;
	}

	async #load(): Promise<void> {
		try {
			const r = await loadManifest(this.manifestUrl, this.#etag, this.#reader);
			this.polls += 1;
			if (r === 'unchanged') return;
			if (r.manifest === null) {
				this.problem = r.diagnostic;
				this.manifest = null;
				this.hash = '';
				return;
			}
			const loaded = r as Loaded;
			if (loaded.hash !== this.hash) {
				if (loaded.manifest.reviewer?.name === this.manifest?.reviewer?.name) {
					for (const old of this.manifest?.contributions ?? []) {
						if (old.kind !== 'adopt') continue;
						const next = loaded.manifest.contributions?.find(c => c.kind === 'adopt' && c.copy === old.copy);
						if (next?.kind === 'adopt' && next.fingerprint === old.fingerprint && (old.choices?.revision ?? 0) > (next.choices?.revision ?? 0)) next.choices = old.choices;
					}
				}
				// a manifest that differs only in adoption choices keeps the one held, with the new choices, so the comparison it shows is not mounted again
				if (this.manifest && this.#last && onlyChoices(this.#last, loaded.manifest)) {
					for (const c of loaded.manifest.contributions ?? []) if (c.kind === 'adopt') this.setAdoption(c.copy, c.fingerprint, c.choices);
				} else {
					// a row held with nothing to wait on goes with the first manifest loaded after it
					this.#held = this.#held.filter((h) => h.until);
					this.#notes = this.#notes.filter((h) => h.until);
					this.manifest = this.#withHeld(loaded.manifest);
				}
				this.#last = loaded.manifest;
				this.hash = loaded.hash;
				this.problem = null;
			}
			this.#etag = loaded.etag;
		} catch (err) {
			this.problem = {
				severity: 'error',
				code: 'viewer:manifest-missing',
				message: `could not fetch the manifest: ${(err as Error).message}`,
				locations: [],
				keys: []
			};
		} finally {
			this.loading = false;
		}
	}

	start(intervalMs = 1000): void {
		void this.refresh();
		if (this.#timer === null && intervalMs > 0) {
			this.#poll(intervalMs);
			globalThis.document?.addEventListener('visibilitychange', this.#onVisible);
		}
	}

	/** Poll every `intervalMs` from now on: slowly while the publisher's stream says when to fetch, and as often as before when it cannot. */
	pace(intervalMs: number): void {
		if (this.#timer === null) return;
		clearInterval(this.#timer);
		this.#poll(intervalMs);
	}

	#poll(intervalMs: number): void {
		// a tab nobody is looking at has nothing to re-render, so it stops asking, and asks at once when it is looked at again
		this.#timer = setInterval(() => {
			if (globalThis.document?.visibilityState !== 'hidden') void this.refresh();
		}, intervalMs);
	}

	#onVisible = () => {
		if (document.visibilityState === 'visible') void this.refresh();
	};

	stop(): void {
		if (this.#timer !== null) {
			clearInterval(this.#timer);
			this.#timer = null;
			globalThis.document?.removeEventListener('visibilitychange', this.#onVisible);
		}
	}
}

export const store = new ManifestStore();
