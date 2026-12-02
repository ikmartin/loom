// What records draw on the page at rest, and where their cards stand beside it: each note's words, or a tab beside its result's head where it stands on the result whole; each pending suggestion's old words; a stale suggestion, or one kept, never in the text.

import type { Box, Report, Records } from './api';

/** One mark, in PDF points from its page's lower left. */
export type Mark = {
	id: string;
	kind: 'note' | 'suggestion' | 'whole';
	page: number;
	left: number;
	bottom: number;
	right: number;
	top: number;
};

/** Points a mark reaches past its words' boxes. */
export const PAD = 1;
/** A whole-result tab: its width, its gap from the text block's left edge, and how far it reaches above its head's baseline and below. */
export const TAB = { width: 4, gap: 8, above: 9, below: 3 };

/** The marks `records` draw on the PDF `report` describes. */
export function marksOf(records: Records | null, report: Report | null): Mark[] {
	if (!records || !report?.block) return [];
	const block = report.block;
	const at = (box: Box, id: string, kind: Mark['kind']): Mark => ({
		id,
		kind,
		page: box[0],
		left: box[1] - PAD,
		bottom: box[2] - PAD,
		right: box[3] + PAD,
		top: box[4] + PAD
	});
	const out: Mark[] = [];
	for (const n of records.notes) {
		if (n.boxes.length) out.push(...n.boxes.map((b) => at(b, n.id, 'note')));
		else if (n.state === 'whole' || n.state === 'placed') {
			const r = report.results.find((x) => x.id === n.result);
			if (!r) continue;
			const left = block.left - TAB.gap - TAB.width;
			out.push({
				id: n.id,
				kind: 'whole',
				page: r.start.page,
				left,
				right: left + TAB.width,
				bottom: r.start.y - TAB.below,
				top: r.start.y + TAB.above
			});
		}
	}
	for (const s of records.suggestions) if (s.state === 'placed') out.push(...s.boxes.map((b) => at(b, s.id, 'suggestion')));
	return out;
}

/** Where a record's card belongs beside the page: the page and height, in PDF points, of its words' first box, else of its result's head; null for a record standing on no result of this PDF. */
export function anchorOf(record: { boxes: Box[]; result: number | null }, report: Report | null): { page: number; y: number } | null {
	if (record.boxes.length) return { page: record.boxes[0][0], y: record.boxes[0][4] };
	const r = report?.results.find((x) => x.id === record.result);
	return r ? { page: r.start.page, y: r.start.y + TAB.above } : null;
}

/** Each card's top, in pixels: at its anchor, or `gap` below the card above it, in the order of their anchors. */
export function stack(cards: { id: string; anchor: number; height: number }[], gap = 8): Map<string, number> {
	const out = new Map<string, number>();
	let below = -Infinity;
	for (const c of [...cards].sort((a, b) => a.anchor - b.anchor)) {
		const top = Math.max(c.anchor, below);
		out.set(c.id, top);
		below = top + c.height + gap;
	}
	return out;
}
