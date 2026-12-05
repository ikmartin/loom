// The quilt's own settings, which `loom serve` keeps in `quilt.toml` at its top, shared and committed with it (`/api/quilt`): read when the page opens and again whenever that file changes, from anywhere; each changed here at once and sent to be written, Claude Code's permission file with it. A click on a file's mark in the tree keeps agents out of it or lets them back (`/api/deny`), and the answer's marks stand until the next list of files.

import { send, type Mark } from './api';
import type { Variant } from './looks';
import { settings as words } from './words/settings';

export type Engine = 'pdflatex' | 'xelatex' | 'lualatex';
/** Each table of `quilt.toml`, as `loom.quiltfile.DEFAULTS` holds it, and its variants, in their order there (`loom.quiltfile.VARIANTS` where it names none). */
export type QuiltSettings = { tex: { main: string; engine: Engine }; notes: { folder: string }; agents: { deny: string[] }; variants: Variant[] };
type Table = Exclude<keyof QuiltSettings, 'variants'>;
/** A line of the file loom passed over: the table it concerns, '' for the file whole, and what it says. */
export type Problem = { table: Table | 'variants' | ''; said: string };

/** What `/api/quilt` answers, and `/api/deny` with the tree's marks. */
type Said = {
	where: string;
	settings: QuiltSettings;
	problems: Problem[];
	documents: string[];
	document: string | null;
	pinned: boolean;
	program: Engine | null;
	always: string[];
	lags: string;
	denied?: Record<string, Mark>;
};

export const DEFAULTS: QuiltSettings = { tex: { main: '', engine: 'pdflatex' }, notes: { folder: 'notes' }, agents: { deny: [] }, variants: [] };

class Shared {
	settings = $state<QuiltSettings>(structuredClone(DEFAULTS));
	where = $state('quilt.toml');
	problems = $state<Problem[]>([]);
	/** The quilt's `.tex` files that begin a document, which the main one is chosen from. */
	documents = $state<string[]>([]);
	/** The document `loom serve` shows, and whether its command line named it, so `quilt.toml`'s waits for the next start. */
	document = $state<string | null>(null);
	pinned = $state(false);
	/** The engine the shown document's own `% !TEX program` line names, which wins over the quilt's. */
	program = $state<Engine | null>(null);
	/** What no agent writes, whatever the list says. */
	always = $state<string[]>(['quilt.toml', '.loom/']);
	/** Why Claude Code's permission file lags the list; '' where it does not. */
	lags = $state('');
	/** Why the last change was not written; '' once one is. */
	refused = $state('');
	/** The tree's marks as the last click's answer gave them, until the next list of files brings its own. */
	denied = $state<Record<string, Mark> | null>(null);

	/** Read the settings as `quilt.toml` holds them now. */
	async load(get: typeof fetch = fetch): Promise<void> {
		try {
			const res = await get('/api/quilt', { cache: 'no-store' });
			if (res.ok) this.#take(await res.json());
		} catch {
			// no loom serve to ask: the defaults, until it answers
		}
	}

	/** Change `table.key` to `value` at once, and have it written. */
	async set<T extends Table, K extends keyof QuiltSettings[T]>(table: T, key: K, value: QuiltSettings[T][K]): Promise<void> {
		this.settings = { ...this.settings, [table]: { ...this.settings[table], [key]: value } };
		await this.#answer(await send('/api/quilt', { [table]: { [key]: value } }));
	}

	/** Write `list` as where agents may not write; '' once written, else why not in the person's words, for the page to say where they typed rather than over it. */
	async deny(list: string[]): Promise<string> {
		const answer = await send('/api/quilt', { agents: { deny: list } });
		if (!answer.ok) return answer.body.message ?? words.unsaved;
		this.refused = '';
		this.#take(answer.body as Said);
		return '';
	}

	/** Write `folder` as where New note writes; '' once written, else why not in the person's words, for the page to say under the field, which keeps what was typed. A folder outside the quilt is refused here, as loom would refuse it. */
	async folder(folder: string): Promise<string> {
		const parts = folder.replace(/^\/+|\/+$/g, '').split('/');
		if (!folder || /^[/~]/.test(folder) || parts.some((p) => !p || p === '..' || p.startsWith('.'))) return words.folderOutside;
		const answer = await send('/api/quilt', { notes: { folder } });
		if (!answer.ok) return answer.body.message ?? words.unsaved;
		this.refused = '';
		this.#take(answer.body as Said);
		return '';
	}

	/** Write `list` as the quilt's variants, each change at once; '' once written, else why not in the person's words, for the page to say where it was made. */
	async variants(list: Variant[]): Promise<string> {
		this.settings = { ...this.settings, variants: list };
		const answer = await send('/api/quilt', { variants: list });
		if (answer.ok) this.#take(answer.body as Said);
		else await this.load();
		return answer.ok ? '' : (answer.body.message ?? words.unsaved);
	}

	/** Keep agents out of the listed `path` (a folder where `folder`), or let them back, as its mark in the tree says. */
	async toggle(path: string, folder: boolean): Promise<void> {
		await this.#answer(await send('/api/deny', { path, folder }));
	}

	async #answer(answer: { ok: boolean; body: { message?: string } }): Promise<void> {
		if (answer.ok) {
			this.refused = '';
			this.#take(answer.body as Said);
		} else {
			this.refused = answer.body.message ? words.refused(answer.body.message) : words.unsaved;
			await this.load();
		}
	}

	#take(said: Said): void {
		this.settings = { tex: { ...DEFAULTS.tex, ...said.settings.tex }, notes: { ...DEFAULTS.notes, ...said.settings.notes }, agents: { ...DEFAULTS.agents, ...said.settings.agents }, variants: said.settings.variants ?? [] };
		this.where = said.where;
		this.problems = said.problems;
		this.documents = said.documents;
		this.document = said.document;
		this.pinned = said.pinned;
		this.program = said.program;
		this.always = said.always;
		this.lags = said.lags;
		if (said.denied) this.denied = said.denied;
	}
}

export const shared = new Shared();
