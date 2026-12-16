// What the frame holds between its parts: the view on screen, the column folded or not, which of the file tree's folders are, the leader, Docs' tabs (each document and each other file of the quilt opened, the one shown, and each one's Rendered or Verbatim, zoom and place), whether ⌘K's box is open, the reader's zoom, whether it shows the marks and whether the review copy stands beside the paper, the commands Docs offers the leader, and the queue Review shows. The leader, the zoom a tab opens at, the marks and the review copy's place are the person's own settings (`mine.svelte.ts`); the tabs are kept for each quilt by `loom serve` (`/api/tabs`), so that they follow it whatever port serves it; the column's fold is this browser's, as the tree's folds are for each quilt, and until the person folds or opens the column it starts folded where open it would leave the pages too narrow.

import { describe, readChord, type Chord, type Command } from './leader';
import { mine } from './mine.svelte';
import { clampZoom } from './zoom';
import { named, settled } from './documents';
import { send, type Landing, type Listed } from './api';
import { moved } from './tabstrip';
import type { View } from './words/frame';
import type { Queue } from './words/review';

const COLUMN = 'loom.column';
const RUN = 'loom.run';
const TREE = 'loom.tree';

/** A tab of Docs: a file of the quilt by its quilt-relative path; whether it is a document, read as its PDF (`document`); whether it shows Verbatim, the `.tex` file a document's Verbatim shows (null for its own), its zoom (absent while it follows the person's setting), and where it was last read, a PDF's page and height (`at`) or the line at the view's place (`line`), and, for an HTML file, the `?…#…` of the link that last opened it (`state`); or a work of the library, read as its PDF alone, by its id and its name when it was opened (`work`), its `path` one no file of the quilt has. */
export type DocsTab = { path: string; work?: { id: string; name: string }; document: boolean; verbatim: boolean; source: string | null; zoom?: number | null; at?: { page: number; y: number } | null; line?: number | null; state?: string };
/** What the reader on screen does for the frame and the tabs: what it can switch between Rendered and Verbatim (the PDF and its source, a page and its source, or nothing), that switch at the same place, recording on its tab where it is read, and each command it offers the leader now. */
export type Front = { forms: 'pdf' | 'page' | null; toggle: (verbatim?: boolean) => void; remember: () => void; commands: Partial<Record<Command, () => void>> };
/** Whether the file `path` opens running, as a widget. */
export const isWidget = (path: string) => /\.html?$/i.test(path);
/** The tabs and the one shown. */
export type DocsTabs = { tabs: DocsTab[]; shown: number };
/** Where a document's tab is to go once its PDF is on screen: a result by its label or its id in the report, another label, or the place it sets the first line of a `.tex` file it reads; or the `page` a PDF of the quilt is to open at. */
export type Goal = { document: string; label?: string; result?: number; file?: string; page?: number };

/** The tabs as they were kept, read back; null where none were, or nothing that reads as tabs. */
export function tabsFrom(got: unknown): DocsTabs | null {
	const was = got as DocsTabs | null;
	if (!Array.isArray(was?.tabs) || !was.tabs.every((t) => typeof t?.path === 'string')) return null;
	const tabs = was.tabs.map((t) => ({ ...t, document: !!t.document, verbatim: !!t.verbatim, source: t.source ?? null }));
	return { tabs, shown: tabs.length ? Math.min(Math.max(0, Number(was.shown) || 0), tabs.length - 1) : -1 };
}

/** The column's width open, and the narrowest the pages may be before it starts folded. */
const RAIL = 252;
const PAGES = 480;

/** Whether a window `width` pixels wide leaves the pages under `PAGES` with the column open, its margins counted. */
export function narrowAt(width: number): boolean {
	return width - RAIL - 32 < PAGES;
}

/** What this browser keeps under `key`; null where it keeps nothing, or stores nothing at all. */
export function kept(key: string): string | null {
	try {
		return globalThis.localStorage?.getItem(key) ?? null;
	} catch {
		return null;
	}
}

/** Keep `value` under `key` in this browser, where it keeps anything. */
export function keep(key: string, value: string): void {
	try {
		globalThis.localStorage?.setItem(key, value);
	} catch {
		// a browser that stores nothing still works for this visit
	}
}

/** Let go what this browser keeps under `key`. */
export function forget(key: string): void {
	try {
		globalThis.localStorage?.removeItem(key);
	} catch {
		// nothing was kept
	}
}

/** Whether this browser tab comes to the quilt afresh, rather than by a reload: it has not been open on this `run` of `loom serve`, which it now has. Session storage is one browser tab's own, and a reload keeps it. */
export function arrives(run: string): boolean {
	try {
		const was = sessionStorage.getItem(RUN);
		sessionStorage.setItem(RUN, run);
		return was !== run;
	} catch {
		return true;
	}
}

/** What this browser keeps of every quilt's file tree, by the quilt's key: each folder opened (true) or folded (false). */
function trees(): Record<string, Record<string, boolean>> {
	try {
		return (JSON.parse(kept(TREE) ?? '{}') as Record<string, Record<string, boolean>> | null) ?? {};
	} catch {
		return {};
	}
}

class Ui {
	view = $state<View>('docs');
	/** The column's fold as the person last set it; null before they have, when it follows the window (`narrow`). */
	#chosen = $state<string | null>(kept(COLUMN));
	/** Whether the window is too narrow for the column open, which would leave the pages under `PAGES` pixels. */
	narrow = $state(typeof window !== 'undefined' && narrowAt(window.innerWidth));
	get folded(): boolean {
		return this.#chosen ? this.#chosen === 'folded' : this.narrow;
	}
	/** The folders of the file tree the person opened or folded, by path, the tree whole being the folder at ''; kept for the quilt by this browser. */
	tree = $state.raw<Record<string, boolean>>({});
	/** Whether the tree whole is open, as it is until the person folds it. */
	get files(): boolean {
		return this.tree[''] ?? true;
	}
	turn(path: string, open: boolean): void {
		this.tree = { ...this.tree, [path]: open };
		keep(TREE, JSON.stringify({ ...trees(), [this.#quilt]: this.tree }));
	}
	get leader(): Chord {
		return readChord(mine.settings.reader.leader);
	}
	/** Docs' tabs, in the order the person gave them, and the one shown, by its place among them; -1 for none. */
	tabs = $state<DocsTab[]>([]);
	#shown = $state(-1);
	/** The quilt whose tabs these are, by its key in `/api/state`; '' before they are read, when none are kept. */
	#quilt = $state('');
	get ready(): boolean {
		return this.#quilt !== '' && !this.#holding;
	}
	get quilt(): string {
		return this.#quilt;
	}
	/** Whether none were kept for this quilt, so that the person sees it for the first time. */
	#first = false;
	/** Whether this browser tab came to the quilt afresh (`arrives`), and whether no tab is shown until the quilt's files are listed, since the one it opens on is put in front then. */
	#afresh = false;
	#holding = $state(false);
	/** The file the quilt was to open on as this page came to it, where no tab shows it, until the person dismisses what Docs says of it. */
	unopened = $state<Landing | null>(null);
	/** How often the tab shown has been moved, which brings it into view (`strip`). */
	moves = $state(0);
	/** The reader on screen; null with no tab open. */
	front = $state.raw<Front | null>(null);
	get shown(): number {
		return this.#holding ? -1 : this.#shown;
	}
	/** The tab shown; null where none is open. */
	get tab(): DocsTab | null {
		return this.tabs[this.shown] ?? null;
	}
	/** The file the tab shown holds, by its quilt-relative path; null for no tab. */
	get opened(): string | null {
		return this.tab?.path ?? null;
	}
	/** The documents open in tabs, in the tabs' order, and the one on screen among them, null for none. */
	get documents(): string[] {
		return this.tabs.filter((t) => t.document).map((t) => t.path);
	}
	get document(): string | null {
		return this.tab?.document ? this.tab.path : null;
	}
	/** Each tab's name: its file's, with as much of its folders as tells it from another open. */
	titles = $derived(named(this.tabs.map((t) => t.path)));
	/** Whether the tab shown shows the source (Verbatim) rather than the rendered page or the PDF (Rendered). */
	get verbatim(): boolean {
		return this.tab?.verbatim ?? false;
	}
	/** Where a document's tab is to go, which its reader does once its PDF is on screen. */
	goal = $state.raw<Goal | null>(null);
	/** An anchor of the file opened to scroll to once it is drawn. */
	anchor = $state<string | null>(null);
	jumping = $state(false);
	/** Whether the list of the library's works is open over Docs. */
	picking = $state(false);
	/** Whether Settings' panel is open, from its gear or the leader. */
	settings = $state(false);
	/** The tab shown's zoom in pixels to a point; null fits the pages to the view's width. */
	get zoom(): number | null {
		return this.zoomOf(this.tab);
	}
	/** Tab `t`'s zoom: its own once it has one, else the person's setting. */
	zoomOf(t: DocsTab | null | undefined): number | null {
		const z = t?.zoom !== undefined ? t.zoom : mine.settings.reader.zoom;
		return z === null || z === 'fit' ? null : clampZoom(z);
	}
	/** Whether comments and suggestions are marked on the pages. */
	get marks(): boolean {
		return mine.settings.reader.marks;
	}
	/** Whether the review copy stands beside the paper, where the pane is wide enough, rather than in its place. */
	get beside(): boolean {
		return mine.settings.reader.review_copy === 'beside';
	}
	/** What Docs runs for each command it offers the leader now, the tabs' own with the reader's, which the leader's list shows. */
	get commands(): Partial<Record<Command, () => void>> {
		if (!this.tab) return {};
		return {
			...this.front?.commands,
			...(this.#shown > 0 ? { moveLeft: () => this.move(this.#shown, this.#shown - 1) } : {}),
			...(this.#shown < this.tabs.length - 1 ? { moveRight: () => this.move(this.#shown, this.#shown + 2) } : {}),
			close: () => this.close(this.#shown)
		};
	}
	/** The queue Review shows, chosen in its column, and how many items each holds, which Review counts. */
	queue = $state<Queue>('all');
	counts = $state<Partial<Record<Queue, number>>>({});
	/** The document Review is narrowed to, '' for every one; and each document with something in its list, with how many items wait on it. */
	narrowed = $state('');
	papers = $state.raw<{ path: string; n: number }[]>([]);

	/** Read the tabs kept for `quilt`, the one `loom serve` serves now, in place of those on screen; another is served once it was started again on the same port. `run` is that server's, and `placed` says the page's address names a place, which wins over the file the quilt opens on. */
	async load(quilt: string, get: typeof fetch = fetch, run = '', placed = false): Promise<void> {
		if (quilt === this.#quilt) return void arrives(run);
		const res = await get('/api/tabs', { cache: 'no-store' });
		if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
		const got = await res.json();
		if (quilt === this.#quilt) return;
		const was = tabsFrom(got);
		this.#afresh = arrives(run) && !placed;
		this.#holding = this.#afresh && !!got?.lands;
		this.tabs = was?.tabs ?? [];
		this.#shown = was?.shown ?? -1;
		this.#first = !was;
		this.goal = null;
		this.tree = trees()[quilt] ?? {};
		this.#quilt = quilt;
	}

	/** Set the tabs against the quilt's `files`, as they are first listed after the tabs were read: those of files it lists no longer close, a work's aside, and each is a document's where its file begins one. Where the page came to the quilt afresh, the file it opens on (`landing`) then shows in front, in the tab it has or a new one, every other tab as it was. With none, a quilt seen for the first time opens its document, where it has one alone. */
	settle(files: Listed[], landing: Landing | null = null): void {
		this.#holding = false;
		if (!this.#afresh) landing = null;
		const opens = new Map(files.map((f) => [f.path, f.opens]));
		const shown = this.tab;
		this.tabs = this.tabs.filter((t) => t.work || opens.has(t.path));
		for (const t of this.tabs) t.document = opens.get(t.path) === 'document';
		this.#shown = shown ? this.tabs.indexOf(shown) : -1;
		if (this.#shown < 0 && this.tabs.length) this.#shown = 0;
		const documents = files.filter((f) => f.opens === 'document');
		this.unopened = landing?.why ? landing : null;
		const front = landing && !landing.why && files.find((f) => f.path === landing.path);
		if (front) this.open(front.path, front.opens === 'document');
		else if (this.#first && !this.tabs.length && documents.length === 1) this.open(documents[0].path, true);
		else this.keepTabs();
		this.#first = false;
	}

	/** Hold each tab whose `.tex` file begins a document now as that document's, still at its source, which Rendered then turns into its PDF. */
	began(files: Listed[]): void {
		for (const f of files) {
			const t = f.opens === 'document' && this.tabs.find((x) => x.path === f.path && !x.document);
			if (t) Object.assign(t, { document: true, verbatim: true });
		}
	}

	/** Show the file `path` in its tab, where it has one, else in a new one, Rendered, last; as a document's PDF where `document`, else as the file itself, at `anchor` if one is given, an HTML file's being its `?…#…` and a PDF's its `page=N`, kept within the PDF. */
	open(path: string, document = false, anchor: string | null = null): void {
		let i = this.tabs.findIndex((t) => t.path === path);
		if (i !== this.#shown) this.front?.remember();
		if (i < 0) i = this.tabs.push({ path, document, verbatim: false, source: null }) - 1;
		else if (this.tabs[i].document !== document) Object.assign(this.tabs[i], { document, verbatim: false, source: null });
		if (anchor && isWidget(path)) this.tabs[i].state = anchor;
		const page = /\.pdf$/i.test(path) && Number(/^page=(\d+)$/.exec(anchor ?? '')?.[1]);
		if (page) this.goal = { document: path, page };
		this.#shown = i;
		this.anchor = anchor;
		this.keepTabs();
	}

	/** Show the PDF of the library's work `id`, named `name`, in its tab, where it has one, else in a new one, last. */
	openWork(id: string, name: string): void {
		const path = `/library/${id}.pdf`;
		if (!this.tabs.some((t) => t.path === path)) this.tabs.push({ path, work: { id, name }, document: false, verbatim: false, source: null });
		this.open(path);
	}

	/** Show the file `f` of the quilt as the file tree does: a document's PDF; a `.tex` file documents read in the one the person has open, or the only one, at its place, else as its source, which says so; any other that loom opens as itself. */
	choose(f: Listed, anchor: string | null = null): void {
		const document = f.opens === 'document' ? f.path : f.opens === 'part' ? settled(f.read_by ?? [], this.documents, this.document) : null;
		if (!document) return this.open(f.path, false, anchor);
		this.open(document, true);
		const source = f.path === document ? null : f.path;
		if (this.tab!.source === source) return;
		this.tab!.source = source;
		if (source) this.goal = { document, file: source };
		this.keepTabs();
	}

	/** Show the tab at `i`. */
	show(i: number): void {
		if (i === this.#shown || !this.tabs[i]) return;
		this.front?.remember();
		this.#shown = i;
		this.anchor = null;
		this.keepTabs();
	}

	/** Move the tab at `from` into gap `gap` among the tabs (`moved`); the one shown stays shown. */
	move(from: number, gap: number): void {
		const shown = this.tab;
		if (!this.tabs[from]) return;
		if (from === this.#shown) this.moves++;
		this.tabs = moved(this.tabs, from, gap);
		this.#shown = shown ? this.tabs.indexOf(shown) : -1;
		this.keepTabs();
	}

	/** Close the tab at `i`; where it was shown, the one after it shows, else the one before. */
	close(i: number): void {
		if (!this.tabs[i]) return;
		if (this.goal?.document === this.tabs[i].path) this.goal = null;
		this.tabs = this.tabs.filter((_, j) => j !== i);
		if (this.#shown > i || this.#shown >= this.tabs.length) this.#shown--;
		this.anchor = null;
		this.keepTabs();
	}

	/** Have the tabs kept for this quilt, one write after another and the last as they stand then; `leaving` as the page goes. */
	#writing = false;
	#owed = false;
	keepTabs(leaving = false): void {
		if (!this.#quilt) return;
		if (this.#writing && !leaving) return void (this.#owed = true);
		this.#writing = true;
		this.#owed = false;
		const body = { quilt: this.#quilt, tabs: { tabs: $state.snapshot(this.tabs), shown: this.#shown } };
		void send('/api/tabs', body, leaving ? (url, init) => fetch(url, { ...init, keepalive: true }) : undefined).then(() => {
			this.#writing = false;
			if (this.#owed) this.keepTabs();
		});
	}

	fold(folded: boolean): void {
		this.#chosen = folded ? 'folded' : 'open';
		keep(COLUMN, this.#chosen);
	}

	/** Zoom the tab shown to `z`, which new tabs open at too; a tab still following the setting keeps the zoom it had. */
	setZoom(z: number | null): void {
		const was = this.zoomOf(null);
		for (const t of this.tabs) if (t.zoom === undefined) t.zoom = was;
		if (this.tab) this.tab.zoom = z === null ? null : clampZoom(z);
		this.keepTabs();
		mine.set('reader', 'zoom', z === null ? 'fit' : clampZoom(z));
	}

	showMarks(on: boolean): void {
		mine.set('reader', 'marks', on);
	}

	setBeside(on: boolean): void {
		mine.set('reader', 'review_copy', on ? 'beside' : 'in place');
	}

	setLeader(c: Chord): void {
		mine.set('reader', 'leader', describe(c));
	}
}

export const ui = new Ui();
