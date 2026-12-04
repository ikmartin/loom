import { describe, expect, it } from 'vitest';
import type { Note, Records, Report, Suggestion } from '../../src/lib/api';
import { PAD, TAB, anchorOf, marksOf, ordered } from '../../src/lib/marks';

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const report: Report = {
	block,
	results: [{ id: 3, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'main.tex', lines: [4, 6], start: { page: 2, x: 72, y: 600 }, stop: null }]
};
const spot = { by: 'person', time: '2026-12-02T10:00:00+00:00', body: '', result: 3, span: null, now: '' };
const note = (id: string, state: string, boxes: Note['boxes'] = []): Note => ({ ...spot, id, state, boxes, quote: boxes.length ? 'x' : '' });
const suggestion = (id: string, state: string, boxes: Suggestion['boxes'] = []): Suggestion => ({ ...spot, id, state, boxes, old: 'a', new: 'b' });

describe('records at rest', () => {
	it('mark a note on its words, one on its result whole beside the head, a pending suggestion on its old words and a stale one beside the head, further out', () => {
		const records: Records = {
			notes: [note('n-1', 'placed', [[2, 100, 590, 200, 600]]), note('n-2', 'whole')],
			suggestions: [suggestion('s-1', 'placed', [[2, 120, 570, 180, 580]]), suggestion('s-2', 'stale'), suggestion('s-3', 'kept')],
			problems: []
		};
		expect(marksOf(records, report)).toEqual([
			{ id: 'n-1', kind: 'note', page: 2, left: 100 - PAD, bottom: 590 - PAD, right: 200 + PAD, top: 600 + PAD },
			{ id: 'n-2', kind: 'whole', page: 2, left: 72 - TAB.gap - TAB.width, right: 72 - TAB.gap, bottom: 600 - TAB.below, top: 600 + TAB.above },
			{ id: 's-1', kind: 'suggestion', page: 2, left: 120 - PAD, bottom: 570 - PAD, right: 180 + PAD, top: 580 + PAD },
			{ id: 's-2', kind: 'stale', page: 2, left: 72 - TAB.gap - 2 * TAB.width - TAB.apart, right: 72 - TAB.gap - TAB.width - TAB.apart, bottom: 600 - TAB.below, top: 600 + TAB.above }
		]);
		expect(marksOf(null, report)).toEqual([]);
		// stepped through in the paper's order: by page, then down it
		expect(ordered(marksOf(records, report))).toEqual(['s-2', 'n-2', 'n-1', 's-1']);
	});

	it('anchor a card at its words, else at the head of what it stands on, else at its result’s head, else nowhere', () => {
		expect(anchorOf({ boxes: [[2, 100, 590, 200, 600]], result: 3 }, report)).toEqual({ page: 2, y: 600 });
		expect(anchorOf({ boxes: [], result: 3, at: { page: 3, y: 500 } }, report)).toEqual({ page: 3, y: 500 + TAB.above });
		expect(anchorOf({ boxes: [], result: 3 }, report)).toEqual({ page: 2, y: 600 + TAB.above });
		expect(anchorOf({ boxes: [], result: 9 }, report)).toBeNull();
	});

	it('mark a note on a proof or a paragraph whole beside its own head, not its result’s', () => {
		const onProof = { ...note('n-3', 'whole'), at: { page: 3, y: 500 } };
		const onProse = { ...note('n-4', 'whole'), result: null, at: { page: 4, y: 300 } };
		const left = 72 - TAB.gap - TAB.width;
		expect(marksOf({ notes: [onProof, onProse], suggestions: [], problems: [] }, report)).toEqual([
			{ id: 'n-3', kind: 'whole', page: 3, left, right: left + TAB.width, bottom: 500 - TAB.below, top: 500 + TAB.above },
			{ id: 'n-4', kind: 'whole', page: 4, left, right: left + TAB.width, bottom: 300 - TAB.below, top: 300 + TAB.above }
		]);
	});

});
