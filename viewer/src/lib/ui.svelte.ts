// What the frame holds between its parts: the view on screen, the column folded or not, which of the file tree's folders are, the leader, Docs' tabs in one pane or in two side by side (each document and each other file of the quilt opened, the one each pane shows, and each one's Rendered or Verbatim, zoom and place; the pane in use, and where the two divide), whether ⌘K's box is open, the reader's zoom, whether it shows the marks and whether the review copy stands beside the paper, the commands Docs offers the leader, and the queue Review shows. The leader, the zoom a tab opens at, the marks and the review copy's place are the person's own settings (`mine.svelte.ts`); the tabs are kept for each quilt by `loom serve` (`/api/tabs`), so that they follow it whatever port serves it, and by each browser tab for itself, so that a reload brings back its own and a new one opens as the one last used stood; the column's fold is this browser's, as the tree's folds are for each quilt, and until the person folds or opens the column it starts folded where open it would leave the pages too narrow.

import { describe, readChord, type Chord, type Command } from './leader';
import { mine } from './mine.svelte';
import { clampZoom } from './zoom';
import { isPage, named, settled } from './documents';
import { send, type Landing, type Listed } from './api';
import { moved } from './tabstrip';
import type { View } from './words/frame';
import type { Queue } from './words/review';

const COLUMN = 'loom.column';
const RUN = 'loom.run';
const TABS = 'loom.tabs';
const TREE = 'loom.tree';

/** A tab of Docs: a file of the quilt by its quilt-relative path; whether it is a document, read as its PDF (`document`); whether it shows Verbatim, the `.tex` file a document's Verbatim shows (null for its own), its zoom (absent while it follows the person's setting), and where it was last read, a PDF's page and height (`at`) or the line at the view's place (`line`), and, for an HTML file, the `?…#…` of the link that last opened it (`state`); or a work of the library, read as its PDF alone, by its id and its name when it was opened (`work`), its `path` one no file of the quilt has. */
export type DocsTab = { path: string; work?: { id: string; name: string }; document: boolean; verbatim: boolean; source: string | null; zoom?: number | null; at?: { page: number; y: number } | null; line?: number | null; state?: string };
/** What the reader on screen does for the frame and the tabs: what it can switch between Rendered and Verbatim (the PDF and its source, a page and its source, or nothing), that switch at the same place, and each command it offers the leader now. */
export type Front = { forms: 'pdf' | 'page' | null; toggle: (verbatim?: boolean) => void; commands: Partial<Record<Command, () => void>> };
/** Whether the file `path` opens running, as a widget. */
export const isWidget = (path: string) => /\.html?$/i.test(path);
/** A pane's tabs and the one it shows. */
export type Pane = { tabs: DocsTab[]; shown: number };
/** The one pane, or the two side by side, left first; the one in use, by its place among them; and the part of the width the left one takes. */
export type Panes = { panes: Pane[]; at: number; split: number };
/** Where a document's tab is to go once its PDF is on screen: a result by its label or its id in the report, another label, or the place it sets the first line of a `.tex` file it reads; or the `page` a PDF of the quilt is to open at. */
export type Goal = { document: string; label?: string; result?: number; file?: string; page?: number };

/** The panes as they were kept, read back, one with no tab left out; null where none were, or nothing that reads as panes. */
export function panesFrom(got: unknown): Panes | null {
	const was = got as Panes | null;
	if (!Array.isArray(was?.panes) || !was.panes.every((p) => Array.isArray(p?.tabs) && p.tabs.every((t) => typeof t?.path === 'string'))) return null;
	const all = was.panes.slice(0, 2).map((p) => {
		const tabs = p.tabs.map((t) => ({ ...t, document: !!t.document, verbatim: !!t.verbatim, source: t.source ?? null }));
		return { tabs, shown: Math.min(Math.max(0, Number(p.shown) || 0), tabs.length - 1) };
	});
	const panes = all.filter((p) => p.tabs.length);
	return { panes: panes.length ? panes : [{ tabs: [], shown: -1 }], at: panes.length > 1 && was.at === 1 ? 1 : 0, split: was.split > 0 && was.split < 1 ? was.split : 0.5 };
}

/** The least width of a pane, in pixels: Docs narrower than two such shows the one in use alone. */
export const LEAST = 340;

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

/** The tabs this browser tab last had of `quilt`, as it kept them; null for none. */
function own(quilt: string): unknown {
	try {
		const was = JSON.parse(sessionStorage.getItem(TABS) ?? 'null');
		return was?.quilt === quilt ? was.tabs : null;
	} catch {
		return null;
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
	/** Set by the viewer server only on a Research frame. Its tabs and column stay with that frame. */
	readonly parent = globalThis.document?.documentElement.dataset.loomParent;
	view = $state<View>('docs');
	/** The column's fold as the person last set it; null before they have, when it follows the window (`narrow`). */
	#chosen = $state<string | null>(this.parent ? 'folded' : kept(COLUMN));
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
	/** Docs' panes, each with its tabs in the order the person gave them and the one it shows, by its place among them, -1 for none; the one in use, the last the person clicked in or opened something in; and the part of the width the left one takes. */
	panes = $state<Pane[]>([{ tabs: [], shown: -1 }]);
	at = $state(0);
	split = $state(0.5);
	/** Docs' width in pixels, which Docs says. */
	room = $state(Infinity);
	/** Whether Docs is wide enough for two panes, and whether two stand there. */
	get roomy(): boolean {
		return this.room >= 2 * LEAST;
	}
	get two(): boolean {
		return this.panes.length > 1 && this.roomy;
	}
	/** The tabs of the pane in use. */
	get tabs(): DocsTab[] {
		return this.panes[this.at].tabs;
	}
	/** Every tab, the left pane's first. */
	get all(): DocsTab[] {
		return this.panes.flatMap((p) => p.tabs);
	}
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
	/** Raised as the leader goes to the other pane, which takes the keyboard there. */
	hops = $state(0);
	/** The reader on screen in the pane in use; null with no tab open there. */
	front = $state.raw<Front | null>(null);
	/** Each reader's way to record on its tab where it is read. */
	readonly places = new Map<DocsTab, () => void>();
	remember(): void {
		for (const record of this.places.values()) record();
	}
	/** The tab pane `p` shows, by its place there. */
	shownIn(p: number): number {
		return this.#holding ? -1 : (this.panes[p]?.shown ?? -1);
	}
	get shown(): number {
		return this.shownIn(this.at);
	}
	/** The tab shown in the pane in use, null where none is open; and the one shown beside it, null where one pane stands alone. */
	get tab(): DocsTab | null {
		return this.tabs[this.shown] ?? null;
	}
	get other(): DocsTab | null {
		return this.two ? (this.panes[1 - this.at].tabs[this.shownIn(1 - this.at)] ?? null) : null;
	}
	/** The file the tab shown holds, by its quilt-relative path; null for no tab. */
	get opened(): string | null {
		return this.tab?.path ?? null;
	}
	/** The documents open in tabs, in the tabs' order, and the one on screen among them, the pane in use's before the other's; null for none. */
	get documents(): string[] {
		return [...new Set(this.all.filter((t) => t.document).map((t) => t.path))];
	}
	get document(): string | null {
		return [this.tab, this.other].find((t) => t?.document)?.path ?? null;
	}
	/** Each tab's name: its file's, with as much of its folders as tells it from another open. */
	titles = $derived(named([...new Set(this.all.map((t) => t.path))]));
	/** Whether the tab shown shows the source (Verbatim) rather than the rendered page or the PDF (Rendered). */
	get verbatim(): boolean {
		return this.tab?.verbatim ?? false;
	}
	/** Where a document's tab is to go, which its reader does once its PDF is on screen. */
	goal = $state.raw<Goal | null>(null);
	/** The anchor a link named in the file it opened, and its tab, which goes there once it is drawn; made anew by each link. */
	anchor = $state.raw<{ tab: DocsTab; to: string } | null>(null);
	jumping = $state(false);
	/** Whether the list of the library's works is open over Docs. */
	picking = $state(false);
	/** Whether Settings' panel is open, from its gear or the leader. */
	settings = $state(false);
	/** Whether a suggestion's comparison stands over the frame (`Compare`), which then takes nothing. */
	comparing = $state(false);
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
		const [tabs, shown, two] = [this.tabs, this.shown, this.panes.length > 1];
		const step = (by: 1 | -1) => this.show((shown + by + tabs.length) % tabs.length);
		return {
			...this.front?.commands,
			...(tabs.length > 1 ? { previousTab: () => step(-1), nextTab: () => step(1) } : {}),
			...(shown > 0 ? { moveLeft: () => this.move(shown, shown - 1) } : {}),
			...(shown < tabs.length - 1 ? { moveRight: () => this.move(shown, shown + 2) } : {}),
			...(two ? { otherPane: () => (this.use(1 - this.at), void this.hops++) } : {}),
			...(this.roomy && (two || tabs.length > 1) ? { across: () => this.send(shown) } : {}),
			...(this.roomy ? { both: () => this.send(shown, this.at, { copy: true }) } : {}),
			close: () => this.close(shown)
		};
	}
	/** The queue Review shows, chosen in its column, and how many items each holds, which Review counts. */
	queue = $state<Queue>('all');
	counts = $state<Partial<Record<Queue, number>>>({});
	/** The document Review is narrowed to, '' for every one; and each document with something in its list, with how many items wait on it. */
	narrowed = $state('');
	papers = $state.raw<{ path: string; n: number }[]>([]);

	/** Read the tabs kept for `quilt`, the one `loom serve` serves now, in place of those on screen: those this browser tab had there, as after a reload, else those of the one last used; another is served once it was started again on the same port. `run` is that server's, and `placed` says the page's address names a place, which wins over the file the quilt opens on. */
	async load(quilt: string, get: typeof fetch = fetch, run = '', placed = false): Promise<void> {
		if (this.parent) {
			if (quilt !== this.#quilt) {
				this.panes = [{ tabs: [], shown: -1 }];
				this.at = 0;
				this.goal = null;
				this.#quilt = quilt;
			}
			return;
		}
		if (quilt === this.#quilt) return void arrives(run);
		const res = await get('/api/tabs', { cache: 'no-store' });
		if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
		const got = await res.json();
		if (quilt === this.#quilt) return;
		const was = panesFrom(own(quilt)) ?? panesFrom(got);
		this.#afresh = arrives(run) && !placed;
		this.#holding = this.#afresh && !!got?.lands;
		Object.assign(this, was ?? { panes: [{ tabs: [], shown: -1 }], at: 0 });
		this.#first = !was;
		this.goal = null;
		this.tree = trees()[quilt] ?? {};
		this.#quilt = quilt;
	}

	/** Set the tabs against the quilt's `files`, as they are first listed after the tabs were read: those of files it lists no longer close, a work's aside, and each is a document's where its file begins one. Where the page came to the quilt afresh, the file it opens on (`landing`) then shows in front, in the tab it has or a new one, every other tab as it was. With none, a quilt seen for the first time opens its document, where it has one alone. */
	settle(files: Listed[], landing: Landing | null = null, address?: URLSearchParams): void {
		this.#holding = false;
		if (!this.#afresh) landing = null;
		const opens = new Map(files.map((f) => [f.path, f.opens]));
		for (const p of this.panes) {
			const shown = p.tabs[p.shown];
			p.tabs = p.tabs.filter((t) => t.work || opens.has(t.path));
			p.shown = Math.max(p.tabs.indexOf(shown), p.tabs.length ? 0 : -1);
			for (const t of p.tabs) t.document = opens.get(t.path) === 'document';
		}
		this.#drop();
		this.missing = null;
		const documents = files.filter((f) => f.opens === 'document');
		this.unopened = landing?.why ? landing : null;
		const front = landing && !landing.why && files.find((f) => f.path === landing.path);
		if (address?.has('document') || address?.has('label')) this.destination(files, address);
		else if (front) this.open(front.path, front.opens === 'document');
		else if (this.#first && !this.all.length && documents.length === 1) this.open(documents[0].path, true);
		else this.keepTabs();
		this.#first = false;
	}

	/** Resolve the initial address once against the listing. A link can read a document, never launch an application or run a widget. */
	missing = $state<string | null>(null);
	private destination(files: Listed[], address: URLSearchParams): void {
		const paths = address.getAll('document');
		const labels = address.getAll('label');
		const f = files.find((f) => f.path === paths[0]);
		if (!f || paths.length !== 1 || labels.length > 1 || !['document', 'markup', 'pdf'].includes(f.opens) || (labels.length && (f.opens !== 'document' || !labels[0]))) {
			this.missing = paths.join(', ');
			return;
		}
		this.view = 'docs';
		this.choose(f);
		this.tab!.verbatim = false;
		if (labels.length) this.goal = { document: f.path, label: labels[0] };
		this.keepTabs();
	}

	/** Hold each tab whose `.tex` file begins a document now as that document's, still at its source, which Rendered then turns into its PDF. */
	began(files: Listed[]): void {
		for (const f of files) {
			if (f.opens === 'document') for (const t of this.all) if (t.path === f.path && !t.document) Object.assign(t, { document: true, verbatim: true });
		}
	}

	/** The pane the file `path` shows in, which the rest of the viewer asks for, or a link followed in the tab `from`: the pane in use, or the link's own, unless only the other has it. With two on screen a link leaves what holds it where it is, so it always shows in the other pane, but for one from a page to a page (a note, an HTML file), which a browser would follow in place. */
	#where(path: string, from: DocsTab | null): number {
		const held = from ? this.panes.findIndex((p) => p.tabs.includes(from)) : -1;
		const own = held < 0 ? this.at : held;
		const has = (p: number) => !!this.panes[p]?.tabs.some((t) => t.path === path);
		const stays = !from || !this.two || path === from.path || (isPage(path) && isPage(from.path));
		return stays && (has(own) || !has(1 - own)) ? own : 1 - own;
	}

	/** Show the file `path` in its tab, where its pane (`#where`) has one, else in a new one, Rendered, last; as a document's PDF where `document`, else as the file itself, at `anchor` if one is given, an HTML file's being its `?…#…` and a PDF's its `page=N`, kept within the PDF; `from` the tab whose link asks for it. */
	open(path: string, document = false, anchor: string | null = null, from: DocsTab | null = null): void {
		this.remember();
		this.at = this.#where(path, from);
		const pane = this.panes[this.at];
		let i = pane.tabs.findIndex((t) => t.path === path);
		if (i < 0) i = pane.tabs.push({ path, document, verbatim: false, source: null }) - 1;
		else if (pane.tabs[i].document !== document) Object.assign(pane.tabs[i], { document, verbatim: false, source: null });
		const tab = pane.tabs[i];
		if (anchor && isWidget(path)) tab.state = anchor;
		const page = /\.pdf$/i.test(path) && Number(/^page=(\d+)$/.exec(anchor ?? '')?.[1]);
		if (page) this.goal = { document: path, page };
		pane.shown = i;
		this.anchor = anchor ? { tab, to: anchor } : null;
		this.keepTabs();
	}

	/** Show the PDF of the library's work `id`, named `name`, in its tab, where it has one, else in a new one, last. */
	openWork(id: string, name: string): void {
		const path = `/library/${id}.pdf`;
		this.open(path);
		this.tab!.work ??= { id, name };
		this.keepTabs();
	}

	/** Show the file `f` of the quilt as the file tree does: a document's PDF; a `.tex` file documents read in the one the person has open, or the only one, at its place, else as its source, which says so; any other that loom opens as itself; `from` the tab whose link asks for it. */
	choose(f: Listed, anchor: string | null = null, from: DocsTab | null = null): void {
		const document = f.opens === 'document' ? f.path : f.opens === 'part' ? settled(f.read_by ?? [], this.documents, this.document) : null;
		if (!document) return this.open(f.path, false, anchor, from);
		this.open(document, true, null, from);
		const source = f.path === document ? null : f.path;
		if (this.tab!.source === source) return;
		this.tab!.source = source;
		if (source) this.goal = { document, file: source };
		this.keepTabs();
	}

	/** Take pane `p` as the one in use. */
	use(p: number): void {
		if (p === this.at || !this.panes[p]) return;
		this.at = p;
		this.keepTabs();
	}

	/** Show the tab at `i` of pane `p`, which is then in use. */
	show(i: number, p = this.at): void {
		const pane = this.panes[p];
		if (!pane.tabs[i] || (p === this.at && i === pane.shown)) return;
		this.remember();
		[pane.shown, this.at, this.anchor] = [i, p, null];
		this.keepTabs();
	}

	/** Move the tab at `from` of pane `p` into gap `gap` among its tabs (`moved`); the one shown stays shown. */
	move(from: number, gap: number, p = this.at): void {
		const pane = this.panes[p];
		const shown = pane.tabs[pane.shown];
		if (!pane.tabs[from]) return;
		if (from === pane.shown) this.moves++;
		pane.tabs = moved(pane.tabs, from, gap);
		pane.shown = pane.tabs.indexOf(shown);
		this.keepTabs();
	}

	/** Move the tab at `from` of pane `p` to the other pane, into gap `gap`, or last, where it shows at its place, in use; with one pane, to a second opened on its left (`left`) or its right. The other pane's own tab of the file gives way to it. Given `copy`, or a pane's only tab with no pane beside it, the file is open in both instead, the other pane's tab of it, where it has one, shown as it was. */
	send(from: number, p = this.at, { gap = Infinity, left = false, copy = false }: { gap?: number; left?: boolean; copy?: boolean } = {}): void {
		const tab = this.panes[p].tabs[from];
		if (!tab) return;
		this.remember();
		const alone = this.panes.length < 2;
		copy ||= alone && this.panes[p].tabs.length < 2;
		if (alone) {
			this.panes = left ? [{ tabs: [], shown: -1 }, ...this.panes] : [...this.panes, { tabs: [], shown: -1 }];
			[p, this.split] = [left ? 1 : 0, 0.5];
		}
		const to = this.panes[1 - p];
		const twin = to.tabs.findIndex((t) => t.path === tab.path);
		if (copy && twin >= 0) return this.show(twin, 1 - p);
		if (!copy) this.#take(p, from);
		if (twin >= 0) this.#take(1 - p, twin);
		const at = Math.min(gap - Number(twin >= 0 && twin < gap), to.tabs.length);
		to.tabs.splice(at, 0, copy ? $state.snapshot(tab) : tab);
		[to.shown, this.at, this.anchor] = [at, 1 - p, null];
		this.#drop();
		this.keepTabs();
	}

	/** Take the tab at `i` out of pane `p`; where it was shown, the one after it shows, else the one before. */
	#take(p: number, i: number): void {
		const pane = this.panes[p];
		pane.tabs.splice(i, 1);
		if (pane.shown > i || pane.shown >= pane.tabs.length) pane.shown--;
	}

	/** Close the pane left with no tab, which leaves the other alone and in use. */
	#drop(): void {
		const empty = this.panes.length > 1 ? this.panes.findIndex((p) => !p.tabs.length) : -1;
		if (empty < 0) return;
		this.panes = [this.panes[1 - empty]];
		this.at = 0;
	}

	/** Close the tab at `i` of pane `p`, and with its last the pane. */
	close(i: number, p = this.at): void {
		const tab = this.panes[p].tabs[i];
		if (!tab) return;
		if (this.goal?.document === tab.path) this.goal = null;
		this.#take(p, i);
		this.#drop();
		this.anchor = null;
		this.keepTabs();
	}

	/** Have the tabs kept for this quilt, by this browser tab and by `loom serve`, where they changed since it was last told, one write after another and the last as they stand then; `leaving` as the page goes. */
	#writing = false;
	#owed = false;
	#told = '';
	keepTabs(leaving = false): void {
		if (this.parent || !this.#quilt) return;
		const body = { quilt: this.#quilt, tabs: $state.snapshot({ panes: this.panes, at: this.at, split: this.split }) };
		const said = JSON.stringify(body);
		try {
			sessionStorage.setItem(TABS, said);
		} catch {
			// a reload then brings back those of the browser tab last used
		}
		if (said === this.#told) return;
		if (this.#writing && !leaving) return void (this.#owed = true);
		this.#writing = true;
		this.#owed = false;
		this.#told = said;
		void send('/api/tabs', body, leaving ? (url, init) => fetch(url, { ...init, keepalive: true }) : undefined).then(() => {
			this.#writing = false;
			if (this.#owed) this.keepTabs();
		});
	}

	fold(folded: boolean): void {
		this.#chosen = folded ? 'folded' : 'open';
		if (!this.parent) keep(COLUMN, this.#chosen);
	}

	/** Zoom the tab shown to `z`, which new tabs open at too; a tab still following the setting keeps the zoom it had. */
	setZoom(z: number | null): void {
		const was = this.zoomOf(null);
		for (const t of this.all) if (t.zoom === undefined) t.zoom = was;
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
