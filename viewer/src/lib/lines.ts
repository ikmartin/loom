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

/** The marks of `scroller`'s blocks, each `[data-line]` element at its height in the scroller, and the last one's end, so a place inside it is told, as in a file of one long line; that end is less than half a line on, so it still rounds to the last line. */
export function marksIn(scroller: HTMLElement): Mark[] {
	const origin = scroller.getBoundingClientRect().top - scroller.scrollTop;
	const blocks = [...scroller.querySelectorAll<HTMLElement>('[data-line]')];
	const marks = blocks.map((el) => ({ line: Number(el.dataset.line), top: el.getBoundingClientRect().top - origin }));
	const last = blocks.at(-1);
	return last ? [...marks, { line: marks[marks.length - 1].line + 0.4, top: last.getBoundingClientRect().bottom - origin }] : marks;
}

/** The line at `scroller`'s place. */
export function lineOf(scroller: HTMLElement): number {
	return lineAt(marksIn(scroller), scroller.scrollTop + MARGIN);
}

/** Scroll `scroller` so that `line` stands at its place. */
export function scrollToLine(scroller: HTMLElement, line: number): void {
	scroller.scrollTop = Math.max(0, heightOf(marksIn(scroller), line) - MARGIN);
}

/** Milliseconds a scroll rests before its place is read. */
const REST = 100;

/** Keep the line at `scroller`'s place there as its width changes, which breaks its lines anew, and where Safari's own anchoring goes to another; what stops it. */
export function holdsLine(scroller: HTMLElement): () => void {
	let [width, line, own] = [scroller.clientWidth, null as number | null, -1];
	let resting: ReturnType<typeof setTimeout> | undefined;
	const read = () => (line = scroller.scrollTop ? lineOf(scroller) : null);
	// a scroll of this one's own leaves the line as it was read, or many widths would carry it away
	const scrolled = () => (clearTimeout(resting), scroller.scrollTop !== own && (resting = setTimeout(read, REST)));
	const sized = new ResizeObserver(() => {
		if (scroller.clientWidth === width) return;
		width = scroller.clientWidth;
		if (line === null) return;
		scrollToLine(scroller, line);
		own = scroller.scrollTop;
	});
	sized.observe(scroller);
	scroller.addEventListener('scroll', scrolled, { passive: true });
	return () => {
		clearTimeout(resting);
		sized.disconnect();
		scroller.removeEventListener('scroll', scrolled);
	};
}

/** Words selected in `scroller`, a typeset formula among them as its TeX, with the lines of its file they stand on: from the line the block holding the first begins on to the line before the block after the last's, `null` where that block is the last. Null where nothing is selected among its blocks. */
export function selectedIn(scroller: HTMLElement): { text: string; lines: [number, number | null] } | null {
	const sel = getSelection();
	if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
	const range = sel.getRangeAt(0);
	if (!scroller.contains(range.commonAncestorContainer)) return null;
	const blocks = [...scroller.querySelectorAll<HTMLElement>('[data-line]')].filter((b) => range.intersectsNode(b));
	const block = (n: Node) => (n instanceof Element ? n : n.parentElement)?.closest<HTMLElement>('[data-line]') ?? null;
	const first = block(range.startContainer) ?? blocks[0];
	let last = block(range.endContainer) ?? blocks.at(-1);
	if (!first || !last) return null;
	// a selection ending where a block begins, as a triple click's does, stands on the block before
	const lead = document.createRange();
	lead.setStart(last, 0);
	lead.setEnd(range.endContainer, range.endOffset);
	if (last !== first && !lead.toString()) last = blocks.at(blocks.indexOf(last) - 1) ?? first;
	const from = Number(first.dataset.line);
	const to = Number(last.dataset.line);
	const next = [...scroller.querySelectorAll<HTMLElement>('[data-line]')].map((b) => Number(b.dataset.line)).find((n) => n > to);
	// a typeset formula has no words of its own: its TeX stands in
	const part = range.cloneContents();
	const formulas = part.querySelectorAll<HTMLElement>('mjx-container');
	for (const m of formulas) m.replaceWith(m.dataset.tex ?? '');
	const text = (formulas.length ? (part.textContent ?? '').replace(/\s+/g, ' ') : sel.toString()).trim();
	return text ? { text, lines: [from, next === undefined ? null : Math.max(from, next - 1)] } : null;
}

/** Words selected on a file's page or source, as `selectedIn` reads them, with the file. */
export type Passage = { file: string; text: string; lines: [number, number | null] };

/** Call `onselect` whenever the words selected in `scroller` change, and with null on the returned stop where some were. */
export function watchSelected(scroller: HTMLElement, file: () => string, onselect: (p: Passage | null) => void): () => void {
	let last = 'null';
	const changed = () => {
		const got = selectedIn(scroller);
		const key = JSON.stringify(got);
		if (key === last) return;
		last = key;
		onselect(got && { file: file(), ...got });
	};
	document.addEventListener('selectionchange', changed);
	return () => {
		document.removeEventListener('selectionchange', changed);
		if (last !== 'null') onselect(null);
	};
}
