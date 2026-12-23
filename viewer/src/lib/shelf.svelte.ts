// What the Library holds between its parts: the works as loom serve last gave them, the tabs open (the list of works leftmost, then each work opened) and which shows, the list's filter, search and sort, the order its rows stand in, each opened work's answer, the result the column asks a work's tab to show, whether the digest marks are on, the act under way on each work, and the one message the last act left. Rows keep their order while the works change under them, until the person sorts, filters or searches again. The marks start off and, once turned on, are this browser's to keep, as are which works are open in tabs.

import { send, sendFile, type Answer } from './api';
import { decode, listed, short, shelfOf, workOf, type Opened, type Shelf, type Work } from './library';
import { mine } from './mine.svelte';
import { keep, kept, ui } from './ui.svelte';
import { library as words } from './words/library';

/** Which of the works it holds (`listed`) the list shows: all of them, those the document cites, or those loom holds a PDF or source of. */
export type Filter = 'yours' | 'cited' | 'held';
export const FILTERS: Record<Filter, (w: Work, cited: Set<string>) => boolean> = {
	yours: (w) => listed(w),
	cited: (w, cited) => listed(w) && cited.has(w.id),
	held: (w) => listed(w) && (!!w.pdf || w.tex)
};
export type Column = 'title' | 'authors' | 'year' | 'holds' | 'digested';
/** What the person can ask of a work: a digest by scope, its source fetched, or a task for an agent. */
export type Act = 'used' | 'all' | 'one' | 'fetch' | 'digest' | 'stubs';
/** The one message: what the last act on a work said, whether it still runs, and what the person can do from it: put back the PDF a work was given or the details it had, or replace one its marks stand on. */
export type Said = { work: string; text: string; running: boolean; undo?: () => void; replace?: () => void };

const MARKS = 'loom.digest-marks';
const nameOf = (w?: Work) => (w ? short(w) : '');
const TABS = 'loom.library-tabs';
const SORT = 'loom.library-sort';
const PLACES = 'loom.library-places';
const HOLDS = 'loom.library-holds';

/** What this browser kept under `key`, read as JSON; `fallback` where it kept nothing readable. */
function keptJson<T>(key: string, fallback: T): T {
	try {
		return (JSON.parse(kept(key) ?? 'null') as T | null) ?? fallback;
	} catch {
		return fallback;
	}
}

/** Each column's sort key: the digested column by what it shows, results read and then those not read. */
const KEYS: Record<Column, (w: Work) => string | number> = {
	title: (w) => decode(w.title).toLowerCase(),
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
	sort = $state<{ by: Column; up: boolean }>(keptJson(SORT, { by: 'title', up: true }));
	/** Where each work's tab was last read, its page and height, kept by this browser so a reload opens it there. */
	places: Record<string, { page: number; y: number }> = keptJson(PLACES, {});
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
	said = $state<Said | null>(null);
	/** The work whose deletion the person is considering, by id so a refresh updates its attachments and restrictions. */
	deleting = $state<string | null>(null);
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

	/** Whether the library holds a work to list: as last read, and until it is read as this browser last knew it for the quilt, so what stands below Docs' Library does not move as the works come. */
	get holds(): boolean {
		return this.shelf ? this.shelf.works.some(listed) : kept(`${HOLDS} ${ui.quilt}`) === 'yes';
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
		keep(SORT, JSON.stringify(this.sort));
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
			.filter((w) => words.every((x) => `${decode(w.title)} ${decode(w.authors)} ${w.key} ${w.year}`.toLowerCase().includes(x)))
			.sort((a, b) => (by(a) < by(b) ? -1 : by(a) > by(b) ? 1 : 0) * (this.sort.up ? 1 : -1))
			.map((w) => w.id);
	}

	/** The works the list shows, in the order the last sort, filter or search left them; a work loom has since gained stands last. */
	rows(): Work[] {
		const works = new Map((this.shelf?.works ?? []).map((w) => [w.id, w]));
		const order = this.#order ?? [];
		const cited = new Set(this.shelf?.cited ?? []);
		const added = [...works.values()].filter((w) => !order.includes(w.id) && FILTERS[this.filter](w, cited) && !this.query);
		return [...order.flatMap((id) => works.get(id) ?? []), ...added];
	}

	/** Show all the person's works, with no search, where the list would leave out one of `ids`. */
	reveal(ids: string[]): void {
		const shown = new Set(this.rows().map((w) => w.id));
		if (ids.every((id) => shown.has(id))) return;
		[this.filter, this.query] = ['yours', ''];
		this.#resort();
	}

	/** Read the works alone, as Docs needs them; null where they did not come. Until the Library first shows (`load`), its rows are in order each time. */
	async list(): Promise<Shelf | null> {
		const got = await shelfOf().catch(() => null);
		if (!got) return null;
		this.shelf = got;
		if (ui.quilt) keep(`${HOLDS} ${ui.quilt}`, this.holds ? 'yes' : 'no');
		if (!this.#restored) this.#resort();
		return got;
	}

	/** Read the works again, and each work open in a tab; the first time, the tabs this browser kept open. */
	async load(): Promise<void> {
		const got = await this.list();
		if (!got) return;
		if (!this.#restored) {
			this.#restored = true;
			const was = keptJson<{ tabs: string[]; shown: string | null } | null>(TABS, null);
			if (was && !this.tabs.length) [this.tabs, this.shown] = [was.tabs, was.shown];
		}
		this.tabs = this.tabs.filter((id) => got.works.some((w) => w.id === id));
		if (this.shown && !this.tabs.includes(this.shown)) this.shown = null;
		await Promise.all(this.tabs.map((id) => this.read(id)));
	}

	async read(id: string): Promise<void> {
		const got = await workOf(id).catch(() => null);
		if (got) this.opened = { ...this.opened, [id]: got };
	}

	/** Keep where work `id`'s tab is read, for a reload. */
	keepPlace(id: string, at: { page: number; y: number }): void {
		this.places[id] = at;
		keep(PLACES, JSON.stringify(this.places));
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

	/** Run `post` for work `id`, saying in the one message that it runs; the works read again once it is done. */
	async #run(id: string, doing: string, post: () => Promise<Answer>): Promise<Answer> {
		this.busy = { ...this.busy, [id]: true };
		this.said = { work: id, text: words.acts.busy[doing](nameOf(this.work(id))), running: true };
		const answer = await post();
		await this.load();
		const { [id]: _, ...rest } = this.busy;
		this.busy = rest;
		return answer;
	}

	/** Say `text` of work `id` in the one message, or why loom refused, by its code. */
	#say(id: string, answer: Answer, text: () => string, more: Partial<Said> = {}): void {
		this.said = { work: id, text: answer.ok ? text() : words.refused(answer.body.error as string | undefined, answer.status), running: false, ...(answer.ok ? more : {}) };
	}

	/** Do `what` to work `id` as loom serve's POST asks: a digest of the results the document cites (`used`), of the whole work, or of one result (`node`); its source fetched; or a task for an agent. A digest says what it read by name or by count, telling the cited results apart from what their statements use. */
	async act(id: string, what: Act, node?: string): Promise<void> {
		if (what === 'fetch' || what === 'digest' || what === 'stubs') {
			const answer = await this.#run(id, what === 'fetch' ? 'fetch' : 'ask', () => (what === 'fetch' ? send('/api/library/fetch', { work: id }) : send('/api/library/ask', { kind: what, work: id })));
			return this.#say(id, answer, () => (what === 'fetch' ? words.acts.fetched : what === 'digest' ? words.acts.askedDigest : words.acts.askedStubs)(nameOf(this.work(id))));
		}
		const read = (o: Opened | null | undefined) => new Map((o?.nodes ?? []).filter((n) => !n.stub).map((n) => [n.id, n.head.replace(/ of .*$/, '')]));
		const before = { unread: this.work(id)?.cited_unread ?? 0, read: read(this.opened[id] ?? (await workOf(id).catch(() => null))) };
		const scope = what === 'used' ? 'cited' : what === 'all' ? 'all' : 'chosen';
		const answer = await this.#run(id, 'digest', () => send('/api/library/digest', { work: id, scope, nodes: node ? [node] : [] }));
		const after = this.opened[id] ?? (await workOf(id).catch(() => null));
		const newly = [...read(after)].filter(([n]) => !before.read.has(n));
		const chosen = node ? (after?.nodes.find((n) => n.id === node)?.head.replace(/ of .*$/, '') ?? '') : '';
		const cited = what === 'used' ? before.unread - (this.work(id)?.cited_unread ?? 0) : 0;
		const waiting = Object.keys((answer.body.waiting as Record<string, string>) ?? {});
		this.#say(id, answer, () => words.acts.digested(nameOf(this.work(id)), newly.map(([, name]) => name), what, cited, chosen, waiting));
	}

	/** Give work `id` its PDF: a file of the quilt by its path, or a file dropped from outside it, sent as its bytes. Where it would hide the work's digest marks, loom keeps the PDF it has and the message asks first; once given, the message offers to undo it. */
	async give(id: string, file: string | File, replace = false): Promise<void> {
		const label = typeof file === 'string' ? (file.split('/').pop() ?? file) : file.name;
		const answer = await this.#run(id, 'give', () => (typeof file === 'string' ? send('/api/library/attach', { work: id, path: file, replace }) : sendFile(`/api/library/drop?work=${encodeURIComponent(id)}${replace ? '&replace=1' : ''}`, file)));
		const name = nameOf(this.work(id));
		if (answer.body.error === 'unplaces') return void (this.said = { work: id, text: words.acts.unplaces(label, name), running: false, replace: () => void this.give(id, file, true) });
		const was = answer.body.was as string | null | undefined;
		this.#say(id, answer, () => words.acts.given(label, name), { undo: () => void this.#restore(id, was ?? '') });
	}

	/** Copy work `id`'s BibTeX entry, for the person's own bibliography. */
	async copy(id: string): Promise<void> {
		const w = this.work(id);
		const ok = await navigator.clipboard.writeText(w?.entry ?? '').then(() => true, () => false);
		this.said = { work: id, text: ok ? words.acts.copied(nameOf(w)) : words.acts.notCopied, running: false };
	}

	/** Write work `id`'s entry as the person corrected it, and offer to undo it; the answer, whose `problem` says why nothing was written. */
	async correct(id: string, entry: string): Promise<Answer> {
		const answer = await send('/api/library/correct', { work: id, entry });
		if (!answer.ok || answer.body.problem) return answer;
		await this.load();
		const undo = () => void this.#run(id, 'uncorrect', () => send('/api/library/uncorrect', { work: id })).then((answer) => this.#say(id, answer, () => words.acts.uncorrected(nameOf(this.work(id)))));
		this.#say(id, answer, () => words.acts.corrected(nameOf(this.work(id))), { undo });
		return answer;
	}

	/** Delete a work after confirmation. The server checks again under the library lock. */
	async remove(id: string): Promise<void> {
		const name = nameOf(this.work(id));
		const answer = await this.#run(id, 'remove', () => send('/api/library/remove', { work: id }));
		this.#say(id, answer, () => words.acts.removed(name));
	}

	/** Put back the PDF of hash `pdf` as work `id`'s, or leave it none where that is ''. */
	async #restore(id: string, pdf: string): Promise<void> {
		const answer = await this.#run(id, 'give', () => send('/api/library/restore', { work: id, pdf }));
		this.#say(id, answer, () => (pdf ? words.acts.restored : words.acts.tookOff)(nameOf(this.work(id))));
	}
}

export const shelf = new Library();
