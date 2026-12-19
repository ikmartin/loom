// Where a card floats over the pages: below the words it is about, or above them where only that fits the view, else over them below their first line, and never beside the page in a column of its own.

import type { Geometry } from './pdf';

/** A box in the pages' pixels: the scrolling column's, so a card placed by it scrolls with the pages. */
export type Rect = { left: number; top: number; right: number; bottom: number };

/** A box on a page in PDF points from its lower left, as a mark or an outline's piece is. */
type OnPage = { page: number; left: number; bottom: number; right: number; top: number };

/** A card's words: the box round them, and where their first line ends (`line`). */
export type Spot = Rect & { line: number };

/** Points of a first line's box counted as that line: a statement's single box stands for its head's line. */
const LINE = 24;

/** The box round `boxes` on the first page that holds any, in the pages' pixels, with the foot of its topmost box (no more than LINE points under that box's top); null where none stands on a page `geometry` lays out. */
export function rectOf(boxes: OnPage[], geometry: Geometry | null): Spot | null {
	if (!geometry || !boxes.length) return null;
	const page = Math.min(...boxes.map((b) => b.page));
	const p = geometry.pages[page - 1];
	if (!p) return null;
	const on = boxes.filter((b) => b.page === page);
	const x = (pt: number) => p.left + pt * geometry.scale;
	const y = (pt: number) => p.top + (p.points[1] - pt) * geometry.scale;
	const first = on.reduce((a, b) => (b.top > a.top ? b : a));
	return {
		left: x(Math.min(...on.map((b) => b.left))),
		right: x(Math.max(...on.map((b) => b.right))),
		top: y(Math.max(...on.map((b) => b.top))),
		bottom: y(Math.min(...on.map((b) => b.bottom))),
		line: y(Math.max(first.bottom, first.top - LINE))
	};
}

/** Where a card of `size` stands by `at`, within `view` (the part of the pages on screen) and 8 pixels in from its top and foot: `gap` below its words where it fits there, else above them where it fits there, else over them, `gap` below their first line and moved up only as far as the view's foot makes it; its left at `at`'s, moved in to keep it in view. */
export function float(at: Spot, size: { width: number; height: number }, view: Rect, gap = 6): { left: number; top: number } {
	const [high, low] = [view.top + 8, view.bottom - 8 - size.height];
	const below = Math.max(at.bottom + gap, high);
	const above = Math.min(at.top - gap - size.height, low);
	const top = below <= low ? below : above >= high ? above : Math.max(high, Math.min(at.line + gap, low));
	return { left: Math.max(view.left + 8, Math.min(at.left, view.right - size.width - 8)), top };
}
