// The quilt's own settings, which `loom serve` keeps in `quilt.toml` at its top, shared and committed with it (`/api/quilt`): read when the page opens and again whenever that file changes, from anywhere; each changed here at once and sent to be written, the ticked clients' permission files with it. A click on a file's mark in the tree keeps agents out of it or lets them back (`/api/deny`), and the answer's marks stand until the next list of files.

import { send, type Mark } from './api';
import type { Variant } from './looks';
import { settings as words } from './words/settings';

export type Engine = 'pdflatex' | 'xelatex' | 'lualatex';
/** Each table of `quilt.toml`, as `loom.quiltfile.DEFAULTS` holds it, and its variants, in their order there (`loom.quiltfile.VARIANTS` where it names none). */
export type QuiltSettings = { tex: { engine: Engine }; notes: { folder: string }; viewer: { open_on: string }; widgets: { sites: string[]; read: string[] }; agents: { deny: string[]; scope: string[]; orientation: Oriented; clients: Client[] }; files: { ignore: string[] }; variants: Variant[] };
/** Who starts with loom's orientation, as `loom.quiltfile.ORIENTED` names each choice. */
export type Oriented = 'every' | 'except' | 'request';
/** An agent's app loom writes files for, as `loom.quiltfile.CLIENTS` names each. */
export type Client = 'claude' | 'codex';
export const CLIENTS: Client[] = ['claude', 'codex'];
/** A role of the quilt, a file of `.claude/agents/` (`loom.roles.listed`): whether it starts with the orientation, the line of its file that says so, '' for none, what a click makes that line, one loom wrote for another choice that still stands (`stale`), and whether its tools leave out `Skill` (`mute`); or `why` loom leaves the file alone, with the line of loom's it holds and whether it may opt out (`out`). */
export type Role = { path: string; name: string; why: string; digest?: string; on?: boolean; line?: string; click?: string; stale?: string; mute?: boolean; out?: boolean };
type Table = Exclude<keyof QuiltSettings, 'variants'>;
/** A line of the file loom passed over: the table it concerns, '' for the file whole, and what it says. */
export type Problem = { table: Table | 'variants' | ''; said: string };

/** What `/api/quilt` answers, and `/api/deny` with the tree's marks. */
type Said = {
	where: string;
	settings: QuiltSettings;
	problems: Problem[];
	programs: Record<string, Engine>;
	always: string[];
	lags: string;
	placed: boolean;
	unreached: string[];
	roles: Role[];
	denied?: Record<string, Mark>;
};

export const DEFAULTS: QuiltSettings = { tex: { engine: 'pdflatex' }, notes: { folder: 'notes' }, viewer: { open_on: '' }, widgets: { sites: [], read: [] }, agents: { deny: [], scope: [], orientation: 'every', clients: ['claude', 'codex'] }, files: { ignore: [] }, variants: [] };

class Shared {
	settings = $state<QuiltSettings>(structuredClone(DEFAULTS));
	where = $state('quilt.toml');
	problems = $state<Problem[]>([]);
	/** Each document whose own `% !TEX program` line names an engine, which wins over the quilt's, with that engine. */
	programs = $state<Record<string, Engine>>({});
	/** What no agent writes, whatever the list says. */
	always = $state<string[]>(['quilt.toml', '.loom/']);
	/** Why a client's permission file lags the list; '' where none does. */
	lags = $state('');
	/** Whether the quilt holds loom's orientation, the files of loom's the person edited that the choice of who gets it does not reach, and the quilt's roles. */
	placed = $state(true);
	unreached = $state<string[]>([]);
	roles = $state<Role[]>([]);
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

	/** Write `list` as the quilt's list of patterns `table.key`, where agents may not write, where loom's rules bind or what loom leaves out; '' once written, else why not in the person's words, for the page to say where they typed rather than over it. */
	async patterns(table: 'agents' | 'files' | 'widgets', key: 'deny' | 'scope' | 'ignore' | 'read', list: string[]): Promise<string> {
		const answer = await send('/api/quilt', { [table]: { [key]: list } });
		if (!answer.ok) return answer.body.message ?? words.unsaved;
		this.refused = '';
		this.#take(answer.body as Said);
		return '';
	}

	/** Choose who starts with loom's orientation, shown once loom has placed it so, the roles with it. */
	async orient(choice: Oriented): Promise<void> {
		await this.#answer(await send('/api/quilt', { agents: { orientation: choice } }));
	}

	/** Have a role start with the orientation or not; '' once its file says so, else why not, the roles read again. */
	async role({ path, digest, on }: Role): Promise<string> {
		const answer = await send('/api/role', { path, digest, on: !on });
		if (answer.ok) this.#take(answer.body as Said);
		else await this.load();
		return answer.ok ? '' : (answer.body.message ?? words.unsaved);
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

	/** Write `list` as the sites the quilt's widgets may fetch from; '' once written, else why not in the person's words, for the page to say under the field, which keeps what was typed. */
	async sites(list: string[]): Promise<string> {
		const answer = await send('/api/quilt', { widgets: { sites: list } });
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
		this.settings = { tex: { ...DEFAULTS.tex, ...said.settings.tex }, notes: { ...DEFAULTS.notes, ...said.settings.notes }, viewer: { ...DEFAULTS.viewer, ...said.settings.viewer }, widgets: { ...DEFAULTS.widgets, ...said.settings.widgets }, agents: { ...DEFAULTS.agents, ...said.settings.agents }, files: { ...DEFAULTS.files, ...said.settings.files }, variants: said.settings.variants ?? [] };
		this.where = said.where;
		this.problems = said.problems;
		this.programs = said.programs ?? {};
		this.always = said.always;
		this.lags = said.lags;
		[this.placed, this.unreached, this.roles] = [said.placed, said.unreached, said.roles];
		if (said.denied) this.denied = said.denied;
	}
}

export const shared = new Shared();
