// The person's own settings, which `loom serve` keeps in their config file for every quilt (`/api/settings`): read when the page opens and again whenever that file changes, from another tab, port or editor; each changed here at once and sent to be written, one request at a time, what waits to be written laid over what the server says meanwhile. The theme, rendered text's face, size and width, and whether the PDF's pages turn dark are attributes on <html> the stylesheet keys off (`attributes`).

import { send } from './api';
import { settings as words } from './words/settings';

export type Theme = 'auto' | 'light' | 'dark';
export type Face = 'serif' | 'sans';
export type Size = 'small' | 'medium' | 'large';
export type Width = 'narrow' | 'medium' | 'wide';
/** Each table of the file, as `loom.person.DEFAULTS` holds it. */
export type Settings = {
	author: { name: string };
	appearance: { theme: Theme; typeface: Face; size: Size; width: Width; dark_pages: boolean };
	files: { hide_aux: boolean; hide_agent_config: boolean; editor: string };
	reader: { leader: string; marks: boolean; zoom: number | 'fit'; review_copy: 'in place' | 'beside' };
	library: { fetch: boolean; doi: boolean; folder: string; widget_internet: boolean };
	notes: { command: string };
};
type Table = keyof Settings;
/** A line of the file loom passed over: the table it concerns, '' for the file whole, and what it says. */
export type Problem = { table: Table | ''; said: string };
type Changes = { [T in Table]?: Partial<Settings[T]> };

export const DEFAULTS: Settings = {
	author: { name: '' },
	appearance: { theme: 'auto', typeface: 'serif', size: 'medium', width: 'medium', dark_pages: false },
	files: { hide_aux: true, hide_agent_config: false, editor: '' },
	reader: { leader: 'Ctrl-l', marks: true, zoom: 'fit', review_copy: 'in place' },
	library: { fetch: true, doi: true, folder: '', widget_internet: false },
	notes: { command: '' }
};

/** A card's widest over the page, in pixels, by rendered text's width. */
export const CARD: Record<Width, number> = { narrow: 320, medium: 380, wide: 460 };

/** `base` with each of `changes` laid over it, key by key. */
export function over<S extends Changes>(base: S, changes: Changes): S {
	const out: Record<string, object> = { ...base };
	for (const [table, keys] of Object.entries(changes)) out[table] = { ...out[table], ...keys };
	return out as S;
}

/** The attributes on <html> the stylesheet keys off; the theme's is left off for Auto, so the computer's setting holds, the pages turn dark only where the dark theme shows (`dark`, whether it does), and the marks on a Markdown or Org file's page always then. */
export function attributes(a: Settings['appearance'], dark: boolean): Record<string, string | null> {
	return { 'data-theme': a.theme === 'auto' ? null : a.theme, 'data-face': a.typeface, 'data-size': a.size, 'data-width': a.width, 'data-pages': a.dark_pages && dark ? 'dark' : null, 'data-dark': dark ? '' : null };
}

class Mine {
	settings = $state<Settings>(structuredClone(DEFAULTS));
	/** Where the file is, as the person reads it. */
	where = $state('');
	/** What of the file loom passed over, a line each, with the table it concerns ('' for the file whole). */
	problems = $state<Problem[]>([]);
	/** Whether the first answer has come, or the request for it failed: the frame waits for it, so nothing is drawn twice. */
	loaded = $state(false);
	/** Why the last change was not written; '' once one is. */
	refused = $state('');
	/** Whether this computer is set dark, which Auto follows. */
	#system = $state(typeof matchMedia !== 'undefined' && matchMedia('(prefers-color-scheme: dark)').matches);
	/** What is changed here and not yet written: waiting to be sent, and sent but not yet answered. */
	#waiting: Changes = {};
	#flying: Changes = {};
	/** The writing under way, which ends once nothing waits to be written. */
	#sending: Promise<void> | null = null;

	constructor() {
		if (typeof matchMedia !== 'undefined') matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => (this.#system = e.matches));
	}

	/** Whether the dark theme shows: chosen, or Auto on a computer set dark. */
	get dark(): boolean {
		return this.settings.appearance.theme === 'dark' || (this.settings.appearance.theme === 'auto' && this.#system);
	}

	/** Read the settings as the file holds them now. */
	async load(get: typeof fetch = fetch): Promise<void> {
		try {
			const res = await get('/api/settings', { cache: 'no-store' });
			if (res.ok) this.#take(await res.json());
		} catch {
			// no loom serve to ask: the defaults, until it answers
		} finally {
			this.loaded = true;
		}
	}

	/** Change `table.key` to `value` at once, and have it written; settled once every change made so far is answered. */
	set<T extends Table, K extends keyof Settings[T]>(table: T, key: K, value: Settings[T][K]): Promise<void> {
		const change = { [table]: { [key]: value } };
		this.settings = over(this.settings, change);
		this.#waiting = over(this.#waiting, change);
		return (this.#sending ??= this.#send().finally(() => (this.#sending = null)));
	}

	/** Settled once every change made so far is answered. */
	settled(): Promise<void> {
		return this.#sending ?? Promise.resolve();
	}

	/** Set the person's new-note command, which `loom serve` keeps only once they choose Set in its own dialog, outside the browser; '' once kept, else why not in their words. The answer waits on that dialog. */
	command(value: string): Promise<string> {
		return this.#dialog({ notes: { command: value } });
	}

	/** Set the person's editor, the command Open in runs for a text file, kept the same way as the new-note command. */
	editor(value: string): Promise<string> {
		return this.#dialog({ files: { editor: value } });
	}

	async #dialog(changes: Changes): Promise<string> {
		const answer = await send('/api/settings', changes);
		if (!answer.ok) return answer.body.message ?? words.unsaved;
		this.#take(answer.body as never);
		return '';
	}

	/** Set the attributes on <html>; the page's one effect calls it. */
	apply(): void {
		const el = globalThis.document?.documentElement;
		for (const [k, v] of Object.entries(attributes(this.settings.appearance, this.dark))) {
			if (v === null) el?.removeAttribute(k);
			else el?.setAttribute(k, v);
		}
	}

	async #send(): Promise<void> {
		if (Object.keys(this.#flying).length) return;
		while (Object.keys(this.#waiting).length) {
			[this.#flying, this.#waiting] = [this.#waiting, {}];
			const answer = await send('/api/settings', this.#flying);
			this.#flying = {};
			if (answer.ok) {
				this.refused = '';
				this.#take(answer.body as never);
			} else {
				this.refused = answer.body.message ? words.refused(answer.body.message) : words.unsaved;
				await this.load();
			}
		}
	}

	#take(said: { where: string; settings: Settings; problems: Problem[] }): void {
		this.settings = over(over(over(DEFAULTS, said.settings), this.#flying), this.#waiting);
		this.where = said.where;
		this.problems = said.problems;
	}
}

export const mine = new Mine();
