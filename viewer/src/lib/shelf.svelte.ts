// What the Library holds between its parts: the works as loom serve last gave them, the tabs open (the list of works leftmost, then each work opened) and which shows, the list's filter, search and sort, each opened work's answer, the result the column asks a work's tab to show, whether the digest marks are on, and each act under way on a work with what the last one said. The marks start off and, once turned on, are this browser's to keep.

import { send } from './api';
import { short, shelfOf, workOf, type Opened, type Shelf, type Work } from './library';
import { mine } from './mine.svelte';
import { keep, kept } from './ui.svelte';
import { library as words } from './words/library';

/** Which works the list shows: those the person's bibliography names, those their document cites, those a digested work's bibliography named, or those loom holds no document of. */
export type Filter = 'yours' | 'cited' | 'theirs' | 'none';
export const FILTERS: Record<Filter, (w: Work, cited: Set<string>) => boolean> = {
	yours: (w) => !w.cited_by_work,
	cited: (w, cited) => cited.has(w.id),
	theirs: (w) => w.cited_by_work,
	none: (w) => !w.pdf && !w.tex
};
export type Column = 'title' | 'authors' | 'year' | 'digested';
/** What the person can ask of a work: a digest by scope, its source fetched, or a task for an agent. */
export type Act = 'used' | 'all' | 'fetch' | 'digest' | 'stubs';

const MARKS = 'loom.digest-marks';

class Library {
	shelf = $state.raw<Shelf | null>(null);
	tabs = $state<string[]>([]);
	/** The work whose tab shows; null for the list. */
	shown = $state<string | null>(null);
	filter = $state<Filter>('yours');
	query = $state('');
	sort = $state<{ by: Column; up: boolean }>({ by: 'title', up: true });
	opened = $state.raw<Record<string, Opened>>({});
	/** A result the column asks its work's tab to show, counted so the same one asked twice shows twice. */
	asked = $state<{ work: string; node: string; n: number } | null>(null);
	/** The result whose page is open in each work's tab, which the column marks. */
	held = $state<Record<string, string | null>>({});
	#marks = $state(kept(MARKS) === 'on');
	busy = $state<Record<string, string>>({});
	said = $state<Record<string, string>>({});

	get marks(): boolean {
		return this.#marks;
	}
	set marks(on: boolean) {
		this.#marks = on;
		keep(MARKS, on ? 'on' : 'off');
	}

	work(id: string): Work | undefined {
		return this.shelf?.works.find((w) => w.id === id);
	}

	/** Whether loom can read work `w`'s results itself: from its TeX source, or one it may fetch from arXiv as the person's settings stand. */
	readable(w: Work): boolean {
		return w.tex || (!!w.arxiv && mine.settings.library.fetch);
	}

	/** The open task of `kind` on work `id`, if one waits. */
	asking(id: string, kind: 'digest' | 'stubs'): boolean {
		return !!this.shelf?.tasks.some((t) => t.work === id && t.kind === kind && t.state === 'open');
	}

	/** The works the list shows: the filter's, matching every word searched in title, authors or key, in the order sorted. */
	listed(): Work[] {
		const cited = new Set(this.shelf?.cited ?? []);
		const words = this.query.toLowerCase().split(/\s+/).filter(Boolean);
		const keyOf: Record<Column, (w: Work) => string | number> = { title: (w) => w.title.replace(/[{}\\]/g, '').toLowerCase(), authors: (w) => short(w).toLowerCase(), year: (w) => w.year, digested: (w) => w.results - w.stubs };
		const by = keyOf[this.sort.by];
		return (this.shelf?.works ?? [])
			.filter((w) => FILTERS[this.filter](w, cited))
			.filter((w) => words.every((x) => `${w.title} ${w.authors} ${w.key} ${w.year}`.toLowerCase().includes(x)))
			.sort((a, b) => (by(a) < by(b) ? -1 : by(a) > by(b) ? 1 : 0) * (this.sort.up ? 1 : -1));
	}

	/** Read the works again, and each work open in a tab. */
	async load(): Promise<void> {
		const got = await shelfOf().catch(() => null);
		if (!got) return;
		this.shelf = got;
		this.tabs = this.tabs.filter((id) => got.works.some((w) => w.id === id));
		if (this.shown && !this.tabs.includes(this.shown)) this.shown = null;
		await Promise.all(this.tabs.map((id) => this.read(id)));
	}

	async read(id: string): Promise<void> {
		const got = await workOf(id).catch(() => null);
		if (got) this.opened = { ...this.opened, [id]: got };
	}

	/** Show work `id` in its tab, opening one where it has none, at result `node` where one is named. */
	open(id: string, node?: string): void {
		if (!this.tabs.includes(id)) this.tabs = [...this.tabs, id];
		this.shown = id;
		if (!this.opened[id]) void this.read(id);
		if (node) this.asked = { work: id, node, n: (this.asked?.n ?? 0) + 1 };
	}

	close(id: string): void {
		const at = this.tabs.indexOf(id);
		this.tabs = this.tabs.filter((t) => t !== id);
		if (this.shown === id) this.shown = this.tabs[Math.min(at, this.tabs.length - 1)] ?? null;
	}

	/** Do `what` to work `id` as loom serve's POST asks, saying in its row and its tab's head what is under way and then what was done or why not. */
	async act(id: string, what: Act): Promise<void> {
		const [path, body, doing]: [string, object, string] =
			what === 'used' || what === 'all' ? ['/api/library/digest', { work: id, scope: what }, 'digest'] : what === 'fetch' ? ['/api/library/fetch', { work: id }, 'fetch'] : ['/api/library/ask', { kind: what, work: id }, 'ask'];
		this.busy = { ...this.busy, [id]: words.acts.busy[doing] };
		this.said = { ...this.said, [id]: '' };
		// how many of its results are read, before and after, since a digest also writes proofs, references, macros and other works' stubs
		const read = () => ((w) => (w ? w.results - w.stubs : 0))(this.work(id));
		const before = read();
		const answer = await send(path, body);
		await this.load();
		const { [id]: _, ...rest } = this.busy;
		this.busy = rest;
		const waiting = Object.keys((answer.body.waiting as Record<string, string> | undefined) ?? {});
		const done = doing === 'digest' ? words.acts.digested(read() - before, waiting) : doing === 'fetch' ? words.acts.fetched : what === 'digest' ? words.acts.askedDigest : words.acts.askedStubs;
		this.said = { ...this.said, [id]: answer.ok ? done : words.refused(answer.body.error, answer.status) };
	}
}

export const shelf = new Library();
