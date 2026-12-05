// What the Library holds between its parts: the works as loom serve last gave them, the tabs open (the list of works leftmost, then each work opened) and which shows, the list's filter, search and sort, the order its rows stand in, each opened work's answer, the result the column asks a work's tab to show, whether the digest marks are on, the act under way on each work, and the one message the last act left. Rows keep their order while the works change under them, until the person sorts, filters or searches again. The marks start off and, once turned on, are this browser's to keep, as are which works are open in tabs.

import { send } from './api';
import { short, shelfOf, workOf, type Opened, type Shelf, type Work } from './library';
import { mine } from './mine.svelte';
import { keep, kept } from './ui.svelte';
import { library as words } from './words/library';

/** Which works the list shows: the person's own (those their bibliography names), those their document cites, those of them loom holds a PDF or source of, or those a digested work's bibliography named. */
export type Filter = 'yours' | 'cited' | 'held' | 'theirs';
export const FILTERS: Record<Filter, (w: Work, cited: Set<string>) => boolean> = {
	yours: (w) => !w.cited_by_work,
	cited: (w, cited) => !w.cited_by_work && cited.has(w.id),
	held: (w) => !w.cited_by_work && (!!w.pdf || w.tex),
	theirs: (w) => w.cited_by_work
};
export type Column = 'title' | 'authors' | 'year' | 'holds' | 'digested';
/** What the person can ask of a work: a digest by scope, its source fetched, or a task for an agent. */
export type Act = 'used' | 'all' | 'fetch' | 'digest' | 'stubs';

const MARKS = 'loom.digest-marks';
const nameOf = (w?: Work) => (w ? short(w) : '');
const TABS = 'loom.library-tabs';

/** Each column's sort key: the digested column by what it shows, results read and then those not read. */
const KEYS: Record<Column, (w: Work) => string | number> = {
	title: (w) => w.title.replace(/[{}\\]/g, '').toLowerCase(),
	authors: (w) => short(w).toLowerCase(),
	year: (w) => w.year,
	holds: (w) => (w.pdf ? 2 : 0) + (w.tex ? 1 : 0),
	digested: (w) => (w.results - w.stubs) * 1e4 + w.stubs
};

class Library {
	shelf = $state.raw<Shelf | null>(null);
	tabs = $state<string[]>([]);
	/** The work whose tab shows; null for the list. */
	shown = $state<string | null>(null);
	filter = $state<Filter>('yours');
	query = $state('');
	sort = $state<{ by: Column; up: boolean }>({ by: 'title', up: true });
	/** The rows' order, by work, as the last sort, filter or search left it; null before the first. */
	#order = $state<string[] | null>(null);
	opened = $state.raw<Record<string, Opened>>({});
	/** A result the column asks its work's tab to show, counted so the same one asked twice shows twice. */
	asked = $state<{ work: string; node: string; n: number } | null>(null);
	/** The result whose page is open in each work's tab, which the column marks. */
	held = $state<Record<string, string | null>>({});
	#marks = $state(kept(MARKS) === 'on');
	/** The works an act runs on now, whose digest… waits for it. */
	busy = $state<Record<string, boolean>>({});
	/** What the last act said, on which work, while it runs and once it is done, until the next act or its ×. */
	said = $state<{ work: string; text: string; running: boolean } | null>(null);
	/** The quilt's own PDFs, by path, to give a work its PDF from. */
	pdfs = $state<string[]>([]);
	#restored = false;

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

	/** Sort by column `c`, again to reverse; filter; search: each orders the rows anew. */
	sortBy(c: Column): void {
		this.sort = { by: c, up: this.sort.by === c ? !this.sort.up : true };
		this.#resort();
	}
	show(f: Filter): void {
		this.filter = f;
		this.#resort();
	}
	search(q: string): void {
		this.query = q;
		this.#resort();
	}

	#resort(): void {
		const cited = new Set(this.shelf?.cited ?? []);
		const words = this.query.toLowerCase().split(/\s+/).filter(Boolean);
		const by = KEYS[this.sort.by];
		this.#order = (this.shelf?.works ?? [])
			.filter((w) => FILTERS[this.filter](w, cited))
			.filter((w) => words.every((x) => `${w.title} ${w.authors} ${w.key} ${w.year}`.toLowerCase().includes(x)))
			.sort((a, b) => (by(a) < by(b) ? -1 : by(a) > by(b) ? 1 : 0) * (this.sort.up ? 1 : -1))
			.map((w) => w.id);
	}

	/** The works the list shows, in the order the last sort, filter or search left them; a work loom has since gained stands last. */
	listed(): Work[] {
		const works = new Map((this.shelf?.works ?? []).map((w) => [w.id, w]));
		const order = this.#order ?? [];
		const cited = new Set(this.shelf?.cited ?? []);
		const added = [...works.values()].filter((w) => !order.includes(w.id) && FILTERS[this.filter](w, cited) && !this.query);
		return [...order.flatMap((id) => works.get(id) ?? []), ...added];
	}

	/** Read the works again, and each work open in a tab; the first time, the tabs this browser kept open. */
	async load(): Promise<void> {
		const got = await shelfOf().catch(() => null);
		if (!got) return;
		const first = !this.shelf;
		this.shelf = got;
		if (first) this.#resort();
		if (!this.#restored) {
			this.#restored = true;
			try {
				const was = JSON.parse(kept(TABS) ?? 'null') as { tabs: string[]; shown: string | null } | null;
				if (was && !this.tabs.length) [this.tabs, this.shown] = [was.tabs, was.shown];
			} catch {
				// nothing kept, or nothing readable: no tabs to reopen
			}
		}
		this.tabs = this.tabs.filter((id) => got.works.some((w) => w.id === id));
		if (this.shown && !this.tabs.includes(this.shown)) this.shown = null;
		await Promise.all(this.tabs.map((id) => this.read(id)));
	}

	async read(id: string): Promise<void> {
		const got = await workOf(id).catch(() => null);
		if (got) this.opened = { ...this.opened, [id]: got };
	}

	#keepTabs(): void {
		keep(TABS, JSON.stringify({ tabs: this.tabs, shown: this.shown }));
	}

	/** Show work `id` in its tab, opening one where it has none, at result `node` where one is named; null shows the list. */
	open(id: string | null, node?: string): void {
		if (id && !this.tabs.includes(id)) this.tabs = [...this.tabs, id];
		this.shown = id;
		this.#keepTabs();
		if (id && !this.opened[id]) void this.read(id);
		if (id && node) this.asked = { work: id, node, n: (this.asked?.n ?? 0) + 1 };
	}

	close(id: string): void {
		const at = this.tabs.indexOf(id);
		this.tabs = this.tabs.filter((t) => t !== id);
		if (this.shown === id) this.shown = this.tabs[Math.min(at, this.tabs.length - 1)] ?? null;
		this.#keepTabs();
	}

	/** Run `post` for work `id`, saying while it runs `doing`, then what `done` makes of loom serve's answer, or why it was refused, in the one message; the works read again before it is said. */
	async #run(id: string, doing: string, post: () => Promise<{ ok: boolean; status: number; body: Record<string, unknown> }>, done: (body: Record<string, unknown>, before: Work | undefined) => string): Promise<void> {
		const before = this.work(id);
		this.busy = { ...this.busy, [id]: true };
		this.said = { work: id, text: words.acts.busy[doing](nameOf(before)), running: true };
		const answer = await post();
		await this.load();
		const { [id]: _, ...rest } = this.busy;
		this.busy = rest;
		this.said = { work: id, text: answer.ok ? done(answer.body, before) : words.refused(answer.body.error as string | undefined, answer.status), running: false };
	}

	/** Do `what` to work `id` as loom serve's POST asks. A digest says how many of the results the document cites it read, apart from the others it read with them: what those use, and results known and not read. */
	act(id: string, what: Act): Promise<void> {
		if (what === 'used' || what === 'all')
			return this.#run(id, 'digest', () => send('/api/library/digest', { work: id, scope: what }), (body, before) => {
				const after = this.work(id);
				const cited = (before?.cited_unread ?? 0) - (after?.cited_unread ?? 0);
				const read = (w?: Work) => (w ? w.results - w.stubs : 0);
				return words.acts.digested(nameOf(after), cited, read(after) - read(before) - cited, Object.keys((body.waiting as Record<string, string>) ?? {}));
			});
		if (what === 'fetch') return this.#run(id, 'fetch', () => send('/api/library/fetch', { work: id }), () => words.acts.fetched(nameOf(this.work(id))));
		return this.#run(id, 'ask', () => send('/api/library/ask', { kind: what, work: id }), () => (what === 'digest' ? words.acts.askedDigest : words.acts.askedStubs)(nameOf(this.work(id))));
	}

	/** Give work `id` its PDF: a file of the quilt by its path, or a file dropped from outside it, sent as its bytes. */
	give(id: string, file: string | File): Promise<void> {
		const label = typeof file === 'string' ? (file.split('/').pop() ?? file) : file.name;
		const post = async () => {
			if (typeof file === 'string') return send('/api/library/attach', { work: id, path: file });
			try {
				const res = await fetch(`/api/library/drop?work=${encodeURIComponent(id)}`, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file });
				return { ok: res.ok, status: res.status, body: (await res.json().catch(() => ({}))) as Record<string, unknown> };
			} catch {
				return { ok: false, status: 0, body: {} };
			}
		};
		return this.#run(id, 'give', post, () => words.acts.given(label, nameOf(this.work(id))));
	}
}

export const shelf = new Library();
