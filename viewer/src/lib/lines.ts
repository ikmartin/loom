// Where a page of text is, as a line of its file: each block of a rendered page, and each line of a source, carries the line it begins on (`data-line`), so Rendered and Verbatim can be scrolled to one place.

/** A block on screen: the file's line it begins on, and its top in the scrolling element's coordinates. */
export type Mark = { line: number; top: number };

/** Pixels below the view's top edge where its place is read and set, so the line in view is the one placed. */
export const MARGIN = 24;

/** The line, with a fraction, at height `y` among `marks` (in the order they stand): the last block starting at or above it, and the way to the next block that starts lower on a later line. */
export function lineAt(marks: Mark[], y: number): number {
	let i = -1;
	for (let j = 0; j < marks.length && marks[j].top <= y; j++) i = j;
	if (i < 0) return 1;
	const a = marks[i];
	const b = marks.slice(i + 1).find((m) => m.top > a.top && m.line > a.line);
	return b ? a.line + ((y - a.top) / (b.top - a.top)) * (b.line - a.line) : a.line;
}

/** The height at which `line` stands among `marks`: the first block starting on the latest line at or before it, and the way to the next. */
export function heightOf(marks: Mark[], line: number): number {
	let a: Mark | null = null;
	for (const m of marks) if (m.line <= line && (!a || m.line > a.line)) a = m;
	if (!a) return 0;
	const from = a;
	const b = marks.find((m) => m.line > from.line && m.top > from.top);
	return b ? a.top + ((line - a.line) / (b.line - a.line)) * (b.top - a.top) : a.top;
}

/** The marks of `scroller`'s blocks, each `[data-line]` element at its height in the scroller. */
export function marksIn(scroller: HTMLElement): Mark[] {
	const origin = scroller.getBoundingClientRect().top - scroller.scrollTop;
	return [...scroller.querySelectorAll<HTMLElement>('[data-line]')].map((el) => ({
		line: Number(el.dataset.line),
		top: el.getBoundingClientRect().top - origin
	}));
}

/** The line at `scroller`'s place. */
export function lineOf(scroller: HTMLElement): number {
	return lineAt(marksIn(scroller), scroller.scrollTop + MARGIN);
}

/** Scroll `scroller` so that `line` stands at its place. */
export function scrollToLine(scroller: HTMLElement, line: number): void {
	scroller.scrollTop = Math.max(0, heightOf(marksIn(scroller), line) - MARGIN);
}
