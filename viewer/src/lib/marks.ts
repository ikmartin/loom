// What records draw on the page at rest, each a mark whose card opens over the page: each note's words, or a tab beside the head of what it stands on whole (a result, a proof, a paragraph); each pending suggestion's old words; a stale suggestion a tab of its own beside that head, never in the text; one kept, nothing.

import type { Box, Report, Records } from './api';

/** One mark, in PDF points from its page's lower left. */
export type Mark = {
	id: string;
	kind: 'note' | 'suggestion' | 'whole' | 'stale';
	page: number;
	left: number;
	bottom: number;
	right: number;
	top: number;
};

/** Points a mark reaches past its words' boxes. */
export const PAD = 1;
/** A whole-result tab: its width, its gap from the text block's left edge, and how far it reaches above its head's baseline and below; a stale suggestion's stands `apart` further out. */
export const TAB = { width: 4, gap: 8, above: 9, below: 3, apart: 3 };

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
		const left = block.left - TAB.gap - TAB.width - (kind === 'stale' ? TAB.width + TAB.apart : 0);
		return head ? [{ id: r.id, kind, page: head.page, left, right: left + TAB.width, bottom: head.y - TAB.below, top: head.y + TAB.above }] : [];
	};
	const out: Mark[] = [];
	for (const n of records.notes) {
		if (n.boxes.length) out.push(...n.boxes.map((b) => at(b, n.id, 'note')));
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
	return head ? { page: head.page, y: head.y + TAB.above } : null;
}
