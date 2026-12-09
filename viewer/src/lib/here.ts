// Where the person is reading, told to `loom serve` for an agent to ask (`loom here`), which keeps it in memory alone: the view on screen, the file of Docs' tab shown (null for the main document) and whether its source shows, or that Docs has no tab open, on the document's PDF the edges of the view and the selected words, and on a file's page or source the selected words with the lines they stand on. Told once it has held a moment, and only when it changed.
import { send } from './api';
import type { Passage } from './lines';

/** A point on a PDF page: the page counted from 1, and its height in PDF points from the page's foot. */
export type Point = { page: number; y: number };
/** Selected words on the document's PDF: a point in them, their text, and their box (left, bottom, right, top) in PDF points. */
export type Selected = { page: number; x: number; y: number; text: string; box: [number, number, number, number] };
export type Place = { view: string; opened: string | null; verbatim: boolean; empty?: boolean; v: number | null; top: Point | null; bottom: Point | null; selection: Selected | null; passage: Passage | null };

/** Milliseconds a place must hold before it is told. */
export const SETTLE = 400;
let timer: ReturnType<typeof setTimeout> | undefined;
let last = '';

/** Tell `loom serve` the place once it has held for `settle` ms, unless it is the place told last. */
export function tell(place: Place, post: typeof send = send, settle = SETTLE): void {
	clearTimeout(timer);
	timer = setTimeout(() => {
		const body = JSON.stringify(place);
		if (body === last) return;
		last = body;
		void post('/api/here', place);
	}, settle);
}
