// What an open item keeps while another tab stands in front of it, and what its controls act on (plan 0.13.3 F4). The renderer and the controls are drawn apart — the renderer in the pane's body, the controls by the pane, and only while it is focused — so the state they share lives here, keyed by the item, rather than in either.

import { getContext, setContext } from 'svelte';
import { Annotating } from '$lib/review/annotating.svelte';
import { PdfView } from '$lib/pdf/view.svelte';
import { clampText, prefs } from '$lib/prefs.svelte';
import type { MarkDesk } from '$lib/pdf/desk.svelte';
import { itemKey, type Item } from './item';
import { workspace } from './store.svelte';

/** Which request to go somewhere an item's fragment last answered (Fragment's `arrival`): kept with the item, so a fragment made again -- the reader back from Review, a tab brought forward -- does not answer it twice. */
export interface Arrival {
	at: string | null;
}

/** Keeps the size the reader gives an open item on the item itself, so its address carries it. */
const keep = (item: Item) => (size: number) => workspace.update(itemKey(item), { size });

export class DocumentState {
	/** Its annotating: the tool in hand, its annotations in reading order, the one open, the side list; the fragment registers the doing. */
	notes: Annotating;
	arrival: Arrival = { at: null };
	/** Its own text size in px: the one its item kept, else the start for an HTML draft when it opened (`prefs.textSize`); no other draft's size moves it, nor Settings'. */
	size = $state(prefs.textSize);
	#kept: (size: number) => void;

	constructor(item: Item) {
		this.notes = new Annotating(itemKey(item));
		if (item.size) this.size = clampText(item.size);
		this.#kept = keep(item);
	}

	/** Set this draft's text size, which becomes the start of the next HTML draft opened. */
	sizeTo(px: number): void {
		const s = clampText(px);
		this.size = s;
		prefs.textSize = s;
		this.#kept(s);
	}
}

export class WorkState {
	/** The reader's view of the paper: the tool, the fit, the page, its own zoom. */
	pdf: PdfView;
	/** Its annotating, as a document's: Annotate and Comment, its annotations in reading order, the one open, the side list. */
	notes: Annotating;
	/** The paper's marks and file acts, which its renderer makes and the toolbar's `PDF ▾` acts through; null until the paper is drawn. */
	desk = $state.raw<MarkDesk | null>(null);

	constructor(item: Item) {
		this.notes = new Annotating(itemKey(item));
		this.pdf = new PdfView(item.size, keep(item));
	}
}

export class FileState {
	/** The reader's view of a PDF among the project's files, or of a document's compiled PDF: the tool, the fit, the page, its own zoom. */
	pdf: PdfView;
	notes: Annotating;
	/** The request a Markdown file's page last answered (Fragment's `arrival`). */
	arrival: Arrival = { at: null };
	desk = $state.raw<MarkDesk | null>(null);

	constructor(item: Item) {
		this.notes = new Annotating(itemKey(item));
		this.pdf = new PdfView(item.size, keep(item));
	}
}

export class NodeState {
	notes: Annotating;
	arrival: Arrival = { at: null };
	/** Whether the node is read as its source rather than rendered. */
	verbatim = $state(false);
	/** The node's source, once fetched; null while unknown or when the corpus publishes none, and then there is no `source` control. */
	source = $state<string | null>(null);

	constructor(item: Item) {
		this.notes = new Annotating(itemKey(item));
	}
}

/** The state of an open item, made on first asking. */
export function documentState(item: Item): DocumentState {
	return workspace.stateOf(itemKey(item), () => new DocumentState(item));
}
export function workState(item: Item): WorkState {
	return workspace.stateOf(itemKey(item), () => new WorkState(item));
}
export function fileState(item: Item): FileState {
	return workspace.stateOf(itemKey(item), () => new FileState(item));
}
export function nodeState(item: Item): NodeState {
	return workspace.stateOf(itemKey(item), () => new NodeState(item));
}

/** What a renderer knows of the pane it stands in: which one, and the element that scrolls. */
export interface PaneContext {
	index: number;
	/** The pane's scrolling body, for a renderer that follows the reader's position through it. */
	scroller: () => HTMLElement | null;
	/** The pane itself, which does not scroll: a floating panel is placed against it. */
	frame: () => HTMLElement | null;
	/** Read where the reader is in the pane now (the block at its top, the results on screen) into `here`, for a control that acts on it as it is pressed. */
	look: () => void;
}

const PANE = Symbol('pane');

export function setPane(ctx: PaneContext): void {
	setContext(PANE, ctx);
}

export function getPane(): PaneContext {
	return getContext<PaneContext>(PANE) ?? { index: 0, scroller: () => null, frame: () => null, look: () => {} };
}

/** The pane a renderer stands in, or null outside every pane (a hover card, the Review page). */
export function paneOf(): PaneContext | null {
	return getContext<PaneContext>(PANE) ?? null;
}

const SHOWN = Symbol('shown');

/** Say, for everything an item's renderer draws, whether the item is on screen (`itemShown`). */
export function setShown(shown: () => boolean): void {
	setContext(SHOWN, shown);
}

/** Whether the item drawn here is on screen: false while its pane keeps it laid out behind the front tab (`ItemSlot.svelte`), true outside every pane. Read untracked where only a change of what is shown should start work. */
export function itemShown(): () => boolean {
	return getContext<() => boolean>(SHOWN) ?? (() => true);
}
