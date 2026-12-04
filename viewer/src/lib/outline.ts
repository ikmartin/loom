// Each result's outline on the pages it covers, from where TeX placed its head and its end: a box across the text block from just above the head's baseline to just below the end, cut at each page break; and where its check's glyph stands, in the right margin by its head's line.

import type { Block, Result } from './api';

/** Points an outline keeps above a head's baseline, below a result's end, and beside the text block. */
export const ABOVE = 10;
export const BELOW = 3;
export const SIDE = 4;
/** Points from a head's baseline up to the middle of its line, where a check's glyph is centred. */
export const LINE = 3;

/** One page's piece of an outline, in PDF points from the page's lower left: `first` holds the head, `last` the end. */
export type Box = { page: number; left: number; bottom: number; right: number; top: number; first: boolean; last: boolean };

/** The pieces of `r`'s outline, page by page; an end that comes before the head on the page, as a mark in a float does, leaves the head's line alone. */
export function boxes(r: Result, block: Block): Box[] {
	const top = block.paper - block.top;
	const bottom = top - block.height;
	const left = block.left - SIDE;
	const right = block.left + block.width + SIDE;
	const { start, stop } = r;
	const end = stop && (stop.page > start.page || (stop.page === start.page && stop.y < start.y)) ? stop : null;
	const last = end?.page ?? start.page;
	const out: Box[] = [];
	for (let page = start.page; page <= last; page++) {
		const first = page === start.page;
		out.push({
			page,
			left,
			right,
			top: first ? start.y + ABOVE : top + BELOW,
			bottom: page === last ? (end ?? start).y - BELOW : bottom - BELOW,
			first,
			last: page === last
		});
	}
	return out;
}

/** Where `r`'s check glyph stands, in PDF points from its page's lower left: at the outline's right edge, level with the middle of the head's line. */
export function glyphAt(r: Result, block: Block): { page: number; x: number; y: number } {
	return { page: r.start.page, x: block.left + block.width + SIDE, y: r.start.y + LINE };
}
