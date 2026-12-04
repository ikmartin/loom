// Each result's outline on the pages it covers, from where TeX placed its head and its end: a box across the text block from just above the head's baseline to just below the end, cut at each page break; and where its check's glyph stands, in a margin by its head's line, clear of the paper's ink.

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

/** Where `r`'s check glyph stands, in PDF points from its page's lower left: beside the outline's edges (`left`, `right`), level with the middle of the head's line. */
export function glyphAt(r: Result, block: Block): { page: number; left: number; right: number; y: number } {
	return { page: r.start.page, left: block.left - SIDE, right: block.left + block.width + SIDE, y: r.start.y + LINE };
}

/** Pixels of a glyph's cell, square; between it and the outline; and between it and the page's edge. */
export const CELL = 28;
export const NEAR = 2;
export const EDGE = 4;
/** Pixels between two cells a scan tries. */
const STEP = 4;

/** Which columns of an RGBA band of the page's drawing hold ink: an opaque pixel darker than `light` on any channel, so a filled box counts as well as a stroke. */
export function inkColumns(pixels: Uint8ClampedArray, width: number, light = 224): Uint8Array {
	const out = new Uint8Array(width);
	for (let i = 0; i < pixels.length; i += 4) if (pixels[i + 3] && Math.min(pixels[i], pixels[i + 1], pixels[i + 2]) < light) out[(i / 4) % width] = 1;
	return out;
}

/** Where a glyph's cell stands beside its head's line, in pixels from the page's left (`width` wide): the first cell clear of ink in the right margin, scanning outward from the outline's right edge; else in the left margin, scanning outward from its left edge; else the right margin's first, `backed` so the glyph reads over the ink. `inked(x)` says whether the cell from `x` holds ink. */
export function cellFor(inked: (x: number) => boolean, outline: { left: number; right: number }, width: number): { x: number; backed: boolean } {
	for (let x = outline.right + NEAR; x + CELL <= width - EDGE; x += STEP) if (!inked(x)) return { x, backed: false };
	for (let x = outline.left - NEAR - CELL; x >= EDGE; x -= STEP) if (!inked(x)) return { x, backed: false };
	return { x: outline.right + NEAR, backed: true };
}
