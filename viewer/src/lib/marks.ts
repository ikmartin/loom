// What records draw on the page at rest, each a mark on the page whose card opens over it, never a tick beside the page, in its variant's look (`looks.ts`): each comment's words, or, on what it stands on whole (a result, a proof, a paragraph), that unit's first line; each pending suggestion's old words; a stale suggestion, its words gone, the first line of its unit; one kept, nothing. A comment for agents is drawn quieter than the person's (`quiet`), and where several stand on the same words one line is drawn for all.

import type { Box, Report, Records } from './api';
import { lookOf, type Look, type Variant } from './looks';

/** One mark, in PDF points from its page's lower left, and the look it is drawn in. */
export type Mark = {
	id: string;
	kind: 'comment' | 'suggestion' | 'whole' | 'stale';
	page: number;
	left: number;
	bottom: number;
	right: number;
	top: number;
	look: Look;
	/** Whether it is a comment for agents, drawn quieter and stepped through only when asked. */
	quiet?: boolean;
	/** Whether another quiet mark's line covers its own, which is then not drawn. */
	covered?: boolean;
};

/** The classes a mark is drawn with. */
export const classes = (m: Mark) => `mark ${m.kind} look-${m.look.style}${m.quiet ? ' quiet' : ''}${m.covered ? ' covered' : ''}`;

/** Points a mark reaches past its words' boxes. */
export const PAD = 1;
/** How far a mark on a unit's first line reaches above its baseline and below. */
export const HEAD = { above: 9, below: 3 };

/** The marks `records` draw on the PDF `report` describes, each in the look of the variant it names among `variants`. */
export function marksOf(records: Records | null, report: Report | null, variants: Variant[] = []): Mark[] {
	if (!records || !report?.block) return [];
	const block = report.block;
	const at = (box: Box, id: string, kind: Mark['kind'], look: Look): Mark => ({
		id,
		kind,
		page: box[0],
		left: box[1] - PAD,
		bottom: box[2] - PAD,
		right: box[3] + PAD,
		top: box[4] + PAD,
		look
	});
	const tab = (r: { id: string; result: number | null; at?: { page: number; y: number } | null }, kind: 'whole' | 'stale', look: Look): Mark[] => {
		const head = r.at ?? report.results.find((x) => x.id === r.result)?.start;
		return head ? [{ id: r.id, kind, page: head.page, left: block.left, right: block.left + block.width, bottom: head.y - HEAD.below, top: head.y + HEAD.above, look }] : [];
	};
	const out: Mark[] = [];
	for (const n of records.comments) {
		const look = lookOf('comment', n.variant, variants);
		const drawn = n.boxes.length ? n.boxes.map((b) => at(b, n.id, 'comment', look)) : n.state === 'whole' || n.state === 'placed' ? tab(n, 'whole', look) : [];
		out.push(...(n.agents ? drawn.map((m) => ({ ...m, quiet: true })) : drawn));
	}
	const quiet = out.filter((m) => m.quiet);
	const covers = (a: Mark, b: Mark) => a.page === b.page && Math.abs(a.bottom - b.bottom) < 1 && a.left <= b.left && a.right >= b.right;
	quiet.forEach((m, i) => (m.covered = quiet.some((o, j) => o !== m && covers(o, m) && (j < i || !covers(m, o))) || undefined));
	for (const s of records.suggestions) {
		const look = lookOf('suggestion', s.variant, variants);
		if (s.state === 'placed') out.push(...s.boxes.map((b) => at(b, s.id, 'suggestion', look)));
		else if (s.state === 'stale') out.push(...tab(s, 'stale', look));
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
