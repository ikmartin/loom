// What the frame holds between its parts: the view on screen, the column folded or not, the leader, a file of the quilt open in Docs, whether Docs shows it Rendered or Verbatim, whether ⌘K's box is open, the reader's zoom, whether it shows the marks and whether the review copy stands beside the paper, the commands Docs offers the leader, and the queue Review shows. The column's fold, the leader, the zoom, the marks and the review copy's place are the person's, kept in this browser.

import { readChord, type Chord, type Command } from './leader';
import { clampZoom } from './zoom';
import type { Names } from './tex';
import type { View } from './words/frame';
import type { Queue } from './words/review';

const LEADER = 'loom.leader';
const COLUMN = 'loom.column';
const ZOOM = 'loom.zoom';
const MARKS = 'loom.marks';
const BESIDE = 'loom.beside';

/** A zoom read back from storage: null, fitting the width, where what is stored is not one. */
export function readZoom(stored: string | null): number | null {
	const z = Number(stored);
	return stored && Number.isFinite(z) && z > 0 ? clampZoom(z) : null;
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
	folded = $state(kept(COLUMN) === 'folded');
	leader = $state<Chord>(readChord(kept(LEADER)));
	/** A file of the quilt open in Docs in place of the document (a PDF, a Markdown or Org file, a `.tex` file the document does not read), by its quilt-relative path; null while the document is on screen. */
	opened = $state<string | null>(null);
	/** Whether Docs shows the source (Verbatim) rather than the rendered page or the PDF (Rendered). */
	verbatim = $state(false);
	/** The `.tex` file the document's Verbatim shows; null for the document's own. */
	source = $state<string | null>(null);
	/** An anchor of the file opened to scroll to once it is drawn. */
	anchor = $state<string | null>(null);
	/** What Docs can switch between Rendered and Verbatim: the PDF and its source, a page and its source, or nothing. */
	forms = $state<'pdf' | 'page' | null>(null);
	/** Docs' switch between Rendered and Verbatim at the same place, which the view menu and the leader run. */
	toggle: (verbatim?: boolean) => void = () => {};
	jumping = $state(false);
	/** The reader's zoom in pixels to a point; null fits the pages to the view's width. */
	zoom = $state<number | null>(readZoom(kept(ZOOM)));
	/** Whether notes and suggestions are marked on the pages. */
	marks = $state(kept(MARKS) !== 'hidden');
	/** Whether the review copy stands beside the paper, where the pane is wide enough, rather than in its place. */
	beside = $state(kept(BESIDE) === 'beside');
	/** What Docs runs for each command it offers the leader now, which the leader's list shows. */
	commands = $state.raw<Partial<Record<Command, () => void>>>({});
	/** The queue Review shows, chosen in its column, and how many items each holds, which Review counts. */
	queue = $state<Queue>('all');
	counts = $state<Partial<Record<Queue, number>>>({});
	/** What the last good PDF prints for each label and citation key, from its report, so a statement shown from source reads as it prints. */
	names = $state.raw<Names>({});

	/** Open the quilt's file `path` in Docs, Rendered, at `anchor` if one is given. */
	open(path: string | null, anchor: string | null = null): void {
		if (path !== this.opened) this.verbatim = false;
		this.opened = path;
		this.anchor = anchor;
	}

	fold(folded: boolean): void {
		this.folded = folded;
		keep(COLUMN, folded ? 'folded' : 'open');
	}

	setZoom(z: number | null): void {
		this.zoom = z === null ? null : clampZoom(z);
		keep(ZOOM, this.zoom === null ? 'fit' : String(this.zoom));
	}

	showMarks(on: boolean): void {
		this.marks = on;
		keep(MARKS, on ? 'shown' : 'hidden');
	}

	setBeside(on: boolean): void {
		this.beside = on;
		keep(BESIDE, on ? 'beside' : 'alone');
	}

	setLeader(c: Chord): void {
		this.leader = c;
		keep(LEADER, JSON.stringify(c));
	}
}

export const ui = new Ui();
