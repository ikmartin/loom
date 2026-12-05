// What records draw on the page at rest, each a mark on the page whose card opens over it, never a tick beside the page: each comment's words, or, on what it stands on whole (a result, a proof, a paragraph), that unit's first line; each pending suggestion's old words; a stale suggestion, its words gone, the first line of its unit; one kept, nothing.

import type { Box, Report, Records } from './api';

/** One mark, in PDF points from its page's lower left. */
export type Mark = {
	id: string;
	kind: 'comment' | 'suggestion' | 'whole' | 'stale';
	page: number;
	left: number;
	bottom: number;
	right: number;
	top: number;
};

/** Points a mark reaches past its words' boxes. */
export const PAD = 1;
/** How far a mark on a unit's first line reaches above its baseline and below. */
export const HEAD = { above: 9, below: 3 };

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
	const tab = (r: { id: string; result: number | null; at?: { page: number; y: number } | null }, kind: 'whole' | 'stale'): Mark[] => {
		const head = r.at ?? report.results.find((x) => x.id === r.result)?.start;
		return head ? [{ id: r.id, kind, page: head.page, left: block.left, right: block.left + block.width, bottom: head.y - HEAD.below, top: head.y + HEAD.above }] : [];
	};
	const out: Mark[] = [];
	for (const n of records.comments) {
		if (n.boxes.length) out.push(...n.boxes.map((b) => at(b, n.id, 'comment')));
		else if (n.state === 'whole' || n.state === 'placed') out.push(...tab(n, 'whole'));
	}
	for (const s of records.suggestions) {
		if (s.state === 'placed') out.push(...s.boxes.map((b) => at(b, s.id, 'suggestion')));
		else if (s.state === 'stale') out.push(...tab(s, 'stale'));
	}
	return out;
}

/** The ids of the records `marksOf` marks, in the paper's order: by the page of each one's first mark, then down it. */
export function ordered(marks: Mark[]): string[] {
	const first = new Map<string, Mark>();
	for (const m of marks) {
		const was = first.get(m.id);
		if (!was || m.page < was.page || (m.page === was.page && m.top > was.top)) first.set(m.id, m);
	}
	return [...first.values()].sort((a, b) => a.page - b.page || b.top - a.top || a.left - b.left).map((m) => m.id);
}

/** Where the reader goes to show a record: the page and height, in PDF points, of its words' first box, else of the head of what it stands on (`at`, else its result's); null for a record standing on nothing of this PDF. */
export function anchorOf(record: { boxes: Box[]; result: number | null; at?: { page: number; y: number } | null }, report: Report | null): { page: number; y: number } | null {
	if (record.boxes.length) return { page: record.boxes[0][0], y: record.boxes[0][4] };
	const head = record.at ?? report?.results.find((x) => x.id === record.result)?.start;
	return head ? { page: head.page, y: head.y + HEAD.above } : null;
}
