// Where the person is reading, told to `loom serve` for an agent to ask (`loom here`), which keeps it in memory alone: the view on screen, the file of Docs' tab shown, in the pane last used where two stand side by side, a document or another, or the library's work it holds, by its name and id (null for none), and whether its source shows, on a document's PDF the edges of the view and the selected words, and on a file's page or source the selected words with the lines they stand on. Told once it has held a moment, and only when it changed; and that the page is gone, as it goes, after which what was open in it is not the person's, until a browser brings the page back.
import { send, VIEWER } from './api';
import type { Passage } from './lines';

/** A point on a PDF page: the page counted from 1, and its height in PDF points from the page's foot. */
export type Point = { page: number; y: number };
/** Selected words on a document's PDF: a point in them, their text, and their box (left, bottom, right, top) in PDF points. */
export type Selected = { page: number; x: number; y: number; text: string; box: [number, number, number, number] };
export type Place = { view: string; opened: string | null; verbatim: boolean; v: number | null; top: Point | null; bottom: Point | null; selection: Selected | null; passage: Passage | null };

/** Milliseconds a place must hold before it is told. */
export const SETTLE = 400;
let timer: ReturnType<typeof setTimeout> | undefined;
let last = '';
let told: Place | null = null;

/** Tell `loom serve` the place once it has held for `settle` ms, unless it is the place told last. */
export function tell(place: Place, post: typeof send = send, settle = SETTLE): void {
	clearTimeout(timer);
	timer = setTimeout(() => {
		const body = JSON.stringify(place);
		if (body === last) return;
		last = body;
		told = place;
		void post('/api/here', { ...place, viewer: VIEWER });
	}, settle);
}

/** Tell `loom serve` this page has gone. */
export function leave(post: typeof send = send): void {
	clearTimeout(timer);
	void post('/api/here', { viewer: VIEWER, gone: true }, undefined, true);
}

/** Tell it the place again, the page brought back as it was. */
export function back(post: typeof send = send): void {
	if (told) void post('/api/here', { ...told, viewer: VIEWER });
}
