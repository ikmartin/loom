// What the frame holds between its parts: the view on screen, the column folded or not, the leader, Docs' tabs (the main document and each file of the quilt opened, the one shown, and each one's Rendered or Verbatim, zoom and place), whether ⌘K's box is open, the reader's zoom, whether it shows the marks and whether the review copy stands beside the paper, the commands Docs offers the leader, and the queue Review shows. The leader, the zoom a tab opens at, the marks and the review copy's place are the person's own settings (`mine.svelte.ts`); the column's fold and Docs' tabs are this browser's window state, and until the person folds or opens the column it starts folded where open it would leave the pages too narrow.

import { describe, readChord, type Chord, type Command } from './leader';
import { mine } from './mine.svelte';
import { clampZoom } from './zoom';
import { moved } from './tabstrip';
import type { Names } from './tex';
import type { View } from './words/frame';
import type { Queue } from './words/review';

const COLUMN = 'loom.column';
const TABS = 'loom.docs-tabs';

/** A tab of Docs: the main document (`path` null) or a file of the quilt opened from the file tree, by its quilt-relative path; whether it shows Verbatim, the `.tex` file the document's Verbatim shows (null for its own), its zoom (absent while it follows the person's setting), and where it was last read, a PDF's page and height (`at`) or the line at the view's place (`line`). */
export type DocsTab = { path: string | null; verbatim: boolean; source: string | null; zoom?: number | null; at?: { page: number; y: number } | null; line?: number | null };
/** The tabs, the one shown, and whether the quilt last served had no document (`lacking`), so that its tab opens once one is named. */
export type DocsTabs = { tabs: DocsTab[]; shown: number; lacking: boolean };

/** Docs' tabs as this browser kept them, read back; the main document's tab alone, shown, where it kept none it can read. */
export function tabsFrom(raw: string | null): DocsTabs {
	try {
		const got = JSON.parse(raw ?? 'null') as DocsTabs | null;
		const tabs = (Array.isArray(got?.tabs) ? got.tabs : []).filter((t) => t && (t.path === null || typeof t.path === 'string'));
		if (got && tabs.length === got.tabs.length) return { tabs: tabs.map((t) => ({ ...t, verbatim: !!t.verbatim, source: t.source ?? null })), shown: tabs.length ? Math.min(Math.max(0, Number(got.shown) || 0), tabs.length - 1) : -1, lacking: !!got.lacking };
	} catch {
		// read as none kept
	}
	return { tabs: [{ path: null, verbatim: false, source: null }], shown: 0, lacking: false };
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

class Ui {
	view = $state<View>('docs');
	/** The column's fold as the person last set it; null before they have, when it follows the window (`narrow`). */
	#chosen = $state<string | null>(kept(COLUMN));
	/** Whether the window is too narrow for the column open, which would leave the pages under `PAGES` pixels. */
	narrow = $state(typeof window !== 'undefined' && narrowAt(window.innerWidth));
	get folded(): boolean {
		return this.#chosen ? this.#chosen === 'folded' : this.narrow;
	}
	get leader(): Chord {
		return readChord(mine.settings.reader.leader);
	}
	/** Docs' tabs, in the order the person gave them, and the one shown, by its place among them; -1 for none. */
	tabs = $state<DocsTab[]>([]);
	#shown = $state(-1);
	/** Whether the quilt has no document to show, so no tab for one. */
	#lacking = false;
	/** How often the tab shown has been moved, which brings it into view (`strip`). */
	moves = $state(0);
	/** Record on the tab shown where it is read, which Docs sets; run before another tab shows and as the page goes. */
	remember: () => void = () => {};
	get shown(): number {
		return this.#shown;
	}
	/** The tab shown; null where none is open. */
	get tab(): DocsTab | null {
		return this.tabs[this.#shown] ?? null;
	}
	/** The file of the quilt the tab shown holds (a PDF, a Markdown or Org file, a `.tex` file the document does not read), by its quilt-relative path; null for the main document's tab, or none. */
	get opened(): string | null {
		return this.tab?.path ?? null;
	}
	/** Whether the tab shown shows the source (Verbatim) rather than the rendered page or the PDF (Rendered). */
	get verbatim(): boolean {
		return this.tab?.verbatim ?? false;
	}
	set verbatim(on: boolean) {
		if (this.tab) this.tab.verbatim = on;
		this.keepTabs();
	}
	/** The `.tex` file the document's Verbatim shows; null for the document's own. */
	get source(): string | null {
		return this.tab?.source ?? null;
	}
	set source(path: string | null) {
		if (this.tab) this.tab.source = path;
		this.keepTabs();
	}
	/** An anchor of the file opened to scroll to once it is drawn. */
	anchor = $state<string | null>(null);
	/** What Docs can switch between Rendered and Verbatim: the PDF and its source, a page and its source, or nothing. */
	forms = $state<'pdf' | 'page' | null>(null);
	/** Docs' switch between Rendered and Verbatim at the same place, which the view menu and the leader run. */
	toggle: (verbatim?: boolean) => void = () => {};
	jumping = $state(false);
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
	/** What Docs runs for each command it offers the leader now, which the leader's list shows. */
	commands = $state.raw<Partial<Record<Command, () => void>>>({});
	/** The queue Review shows, chosen in its column, and how many items each holds, which Review counts. */
	queue = $state<Queue>('all');
	counts = $state<Partial<Record<Queue, number>>>({});
	/** What the last good PDF prints for each label and citation key, from its report, so a statement shown from source reads as it prints. */
	names = $state.raw<Names>({});

	constructor() {
		const was = tabsFrom(kept(TABS));
		this.tabs = was.tabs;
		this.#shown = was.shown;
		this.#lacking = was.lacking;
	}

	/** Follow the quilt's document as `loom serve` names it: with none (null) its tab goes, and once one is named, now or at a later visit, its tab opens. */
	follow(document: string | null): void {
		if (this.#lacking === !document) return;
		this.#lacking = !document;
		if (document) return this.open(null);
		this.close(this.tabs.findIndex((t) => t.path === null));
		this.keepTabs();
	}

	/** Show the quilt's file `path` in Docs, at `anchor` if one is given: its tab, where it has one, else a new one, Rendered, last; null is the main document, whose new tab is first, and which a quilt without one does not open. */
	open(path: string | null, anchor: string | null = null): void {
		if (path === null && this.#lacking) return;
		let i = this.tabs.findIndex((t) => t.path === path);
		if (i !== this.#shown) this.remember();
		if (i < 0) {
			const t = { path, verbatim: false, source: null };
			this.tabs = path === null ? [t, ...this.tabs] : [...this.tabs, t];
			i = path === null ? 0 : this.tabs.length - 1;
		}
		this.#shown = i;
		this.anchor = anchor;
		this.keepTabs();
	}

	/** Show the tab at `i`. */
	show(i: number): void {
		if (i === this.#shown || !this.tabs[i]) return;
		this.remember();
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
		this.tabs = this.tabs.filter((_, j) => j !== i);
		if (this.#shown > i || this.#shown >= this.tabs.length) this.#shown--;
		this.anchor = null;
		this.keepTabs();
	}

	/** Close the tabs of files no longer among `paths`, the quilt's files as the server lists them. */
	prune(paths: Set<string>): void {
		const shown = this.tab;
		this.tabs = this.tabs.filter((t) => t.path === null || paths.has(t.path));
		this.#shown = shown ? this.tabs.indexOf(shown) : -1;
		if (this.#shown < 0 && this.tabs.length) this.#shown = 0;
		this.keepTabs();
	}

	keepTabs(): void {
		keep(TABS, JSON.stringify({ tabs: $state.snapshot(this.tabs), shown: this.#shown, lacking: this.#lacking }));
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
