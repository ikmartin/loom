// Which characters of a Markdown or Org file stand where on screen, on its page (Rendered) or its source (Verbatim): loom marks what it knows the place of with `data-at`, a run of text by the character of the file it starts at, a formula, a link or another construct by the characters it is written as, and words another file holds `away`. Characters are counted as the file holds them, one for each code point; what carries no mark has no certain place, and is never guessed at.

import type { Rect } from './float';

/** An innermost marked piece on screen: the characters it is written as, whole where no part of it has a place of its own, as a formula; `away` where another file holds it. */
type Piece = { el: HTMLElement; from: number; to: number; whole: boolean; away: boolean };

const count = (text: string): number => [...text].length;
const INNERMOST = '[data-at]:not(:has([data-at]))';

/** The pieces on screen in `within`, in the order they stand. */
export function pieces(within: HTMLElement): Piece[] {
	return [...within.querySelectorAll<HTMLElement>(INNERMOST)].map((el) => {
		const [from, to] = (el.dataset.at ?? '').split('-').map(Number);
		return { el, from, to: to ?? from + count(el.textContent ?? ''), whole: to !== undefined, away: Number.isNaN(from) };
	});
}

/** The part of `range` that stands in `node`; null where none does. */
function part(range: Range, node: Node): Range | null {
	if (!range.intersectsNode(node)) return null;
	const out = document.createRange();
	out.selectNodeContents(node);
	if (range.compareBoundaryPoints(Range.START_TO_START, out) > 0) out.setStart(range.startContainer, range.startOffset);
	if (range.compareBoundaryPoints(Range.END_TO_END, out) < 0) out.setEnd(range.endContainer, range.endOffset);
	return out;
}

/** The characters of the file the words `range` selects in `within` are written as, a construct it takes part of taken whole; `away` where another file holds any of them, null where the first or the last has no certain place. */
export function written(within: HTMLElement, range: Range): [number, number] | 'away' | null {
	const texts = document.createTreeWalker(within, NodeFilter.SHOW_TEXT);
	const placed: boolean[] = [];
	while (texts.nextNode()) if (part(range, texts.currentNode)?.toString().trim()) placed.push(!!texts.currentNode.parentElement?.closest('[data-at]'));
	if (placed[0] === false || placed.at(-1) === false) return null;
	let [a, b] = [Infinity, -Infinity];
	for (const p of pieces(within)) {
		const taken = part(range, p.el);
		const words = taken?.toString() ?? '';
		// a typeset formula has no words of its own: it is taken where the selection holds any of it
		if (!taken || taken.collapsed || !(words.trim() || (p.whole && !p.el.textContent?.trim()))) continue;
		if (p.away) return 'away';
		if (p.whole) [a, b] = [Math.min(a, p.from), Math.max(b, p.to)];
		else {
			const before = document.createRange();
			before.selectNodeContents(p.el);
			before.setEnd(taken.startContainer, taken.startOffset);
			const start = p.from + count(before.toString());
			a = Math.min(a, start + count(words) - count(words.trimStart()));
			b = Math.max(b, start + count(words.trimEnd()));
		}
	}
	if (a >= b) return null;
	const whole = [...within.querySelectorAll<HTMLElement>('[data-at*="-"]')].map((el) => (el.dataset.at ?? '').split('-').map(Number));
	for (let grown = true; grown; ) {
		grown = false;
		for (const [s, e] of whole) {
			const cut = s < b && e > a && !(s <= a && b <= e) && !(a <= s && e <= b);
			if (cut) [a, b, grown] = [Math.min(a, s), Math.max(b, e), true];
		}
	}
	return [a, b];
}

/** Text offset `at`, counted in characters, in `el`, as a place a range can start or end. */
function point(el: HTMLElement, at: number): [Node, number] {
	const texts = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
	let last: [Node, number] = [el, 0];
	while (texts.nextNode()) {
		const held = [...(texts.currentNode.textContent ?? '')];
		if (at <= held.length) return [texts.currentNode, held.slice(0, at).join('').length];
		at -= held.length;
		last = [texts.currentNode, texts.currentNode.textContent?.length ?? 0];
	}
	return last;
}

/** Where characters `a` to `b` of the file show in piece `p`, line by line, on screen; none where they do not. */
function shows(p: Piece, [a, b]: [number, number]): DOMRect[] {
	if (p.away || p.to <= a || p.from >= b) return [];
	if (p.whole) return [...(p.el.querySelector('mjx-container') ?? p.el).getClientRects()];
	const range = document.createRange();
	range.setStart(...point(p.el, Math.max(a, p.from) - p.from));
	range.setEnd(...point(p.el, Math.min(b, p.to) - p.from));
	return [...range.getClientRects()];
}

/** The code block or display `el` stands in, which scrolls sideways where it is wider than the page. */
const holder = (el: HTMLElement) => el.closest<HTMLElement>('pre, .m-math');

/** Scroll the code block or display holding characters `at` of the file sideways, where it hides where they begin. */
export function reveal(within: HTMLElement, at: [number, number]): void {
	for (const p of pieces(within)) {
		const [first] = shows(p, at);
		const held = first && holder(p.el);
		if (!first) continue;
		const box = held?.getBoundingClientRect();
		if (held && box && (first.left < box.left || first.right > box.right)) held.scrollLeft += first.left - box.left - box.width / 4;
		return;
	}
}

/** Where characters `at` of the file show among the pieces `all`, a box for each line of them, in `scroller`'s pixels, cut to the code block or display they stand in, of no width where it is scrolled off them; none where they show nowhere. */
export function boxesOf(all: Piece[], at: [number, number], scroller: HTMLElement): Rect[] {
	const view = scroller.getBoundingClientRect();
	const [dx, dy] = [scroller.scrollLeft - view.left, scroller.scrollTop - view.top];
	const out: Rect[] = [];
	for (const p of all) {
		const rects = shows(p, at);
		const held = rects.length ? holder(p.el)?.getBoundingClientRect() : undefined;
		const cut = (x: number) => (held ? Math.min(Math.max(x, held.left), held.right) : x);
		for (const r of rects) {
			if (r.width < 1) continue;
			const box = { left: cut(r.left) + dx, top: r.top + dy, right: cut(r.right) + dx, bottom: r.bottom + dy };
			const last = out.at(-1);
			const middle = (box.top + box.bottom) / 2;
			if (last && ((middle > last.top && middle < last.bottom) || ((last.top + last.bottom) / 2 > box.top && (last.top + last.bottom) / 2 < box.bottom))) Object.assign(last, { left: Math.min(last.left, box.left), top: Math.min(last.top, box.top), right: Math.max(last.right, box.right), bottom: Math.max(last.bottom, box.bottom) });
			else out.push(box);
		}
	}
	return out;
}
