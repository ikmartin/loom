// Where a card floats over the pages: below the words it is about, or above them where only that fits the view, never on them and never beside the page in a column of its own.

import type { Geometry } from './pdf';

/** A box in the pages' pixels: the scrolling column's, so a card placed by it scrolls with the pages. */
export type Rect = { left: number; top: number; right: number; bottom: number };

/** A box on a page in PDF points from its lower left, as a mark or an outline's piece is. */
type OnPage = { page: number; left: number; bottom: number; right: number; top: number };

/** The box round `boxes` on the first page that holds any, in the pages' pixels; null where none stands on a page `geometry` lays out. */
export function rectOf(boxes: OnPage[], geometry: Geometry | null): Rect | null {
	if (!geometry || !boxes.length) return null;
	const page = Math.min(...boxes.map((b) => b.page));
	const p = geometry.pages[page - 1];
	if (!p) return null;
	const on = boxes.filter((b) => b.page === page);
	const x = (pt: number) => p.left + pt * geometry.scale;
	const y = (pt: number) => p.top + (p.points[1] - pt) * geometry.scale;
	return {
		left: x(Math.min(...on.map((b) => b.left))),
		right: x(Math.max(...on.map((b) => b.right))),
		top: y(Math.max(...on.map((b) => b.top))),
		bottom: y(Math.min(...on.map((b) => b.bottom)))
	};
}

/** Where a card of `size` stands by `at`, within `view` (the part of the pages on screen): `gap` below it, else above it where only that keeps it in view, else on the side with more room; its left at `at`'s, moved in to keep it in view; and `room`, how tall it may be there without coming within 8 pixels of the view's foot or, above, reaching the words. */
export function float(at: Rect, size: { width: number; height: number }, view: Rect, gap = 6): { left: number; top: number; room: number } {
	const below = at.bottom + gap;
	const [under, over] = [view.bottom - below, at.top - gap - view.top];
	const top = size.height <= under || under >= over ? below : Math.max(view.top, at.top - gap - size.height);
	return { left: Math.max(view.left + 8, Math.min(at.left, view.right - size.width - 8)), top, room: top === below ? under - 8 : at.top - gap - top };
}
