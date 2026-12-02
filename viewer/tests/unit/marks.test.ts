import { describe, expect, it } from 'vitest';
import type { Note, Records, Report, Suggestion } from '../../src/lib/api';
import { PAD, TAB, anchorOf, marksOf, stack } from '../../src/lib/marks';

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const report: Report = {
	block,
	results: [{ id: 3, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'main.tex', lines: [4, 6], start: { page: 2, x: 72, y: 600 }, stop: null }]
};
const spot = { by: 'person', time: '2026-12-02T10:00:00+00:00', body: '', result: 3, span: null, now: '' };
const note = (id: string, state: string, boxes: Note['boxes'] = []): Note => ({ ...spot, id, state, boxes, quote: boxes.length ? 'x' : '' });
const suggestion = (id: string, state: string, boxes: Suggestion['boxes'] = []): Suggestion => ({ ...spot, id, state, boxes, old: 'a', new: 'b' });

describe('records at rest', () => {
	it('mark a note on its words, one on its result whole beside the head, and a pending suggestion on its old words', () => {
		const records: Records = {
			notes: [note('n-1', 'placed', [[2, 100, 590, 200, 600]]), note('n-2', 'whole')],
			suggestions: [suggestion('s-1', 'placed', [[2, 120, 570, 180, 580]]), suggestion('s-2', 'stale'), suggestion('s-3', 'kept')],
			problems: []
		};
		expect(marksOf(records, report)).toEqual([
			{ id: 'n-1', kind: 'note', page: 2, left: 100 - PAD, bottom: 590 - PAD, right: 200 + PAD, top: 600 + PAD },
			{ id: 'n-2', kind: 'whole', page: 2, left: 72 - TAB.gap - TAB.width, right: 72 - TAB.gap, bottom: 600 - TAB.below, top: 600 + TAB.above },
			{ id: 's-1', kind: 'suggestion', page: 2, left: 120 - PAD, bottom: 570 - PAD, right: 180 + PAD, top: 580 + PAD }
		]);
		expect(marksOf(null, report)).toEqual([]);
	});

	it('anchor a card at its words, else at its result’s head, else nowhere', () => {
		expect(anchorOf({ boxes: [[2, 100, 590, 200, 600]], result: 3 }, report)).toEqual({ page: 2, y: 600 });
		expect(anchorOf({ boxes: [], result: 3 }, report)).toEqual({ page: 2, y: 600 + TAB.above });
		expect(anchorOf({ boxes: [], result: 9 }, report)).toBeNull();
	});

	it('stack cards at their anchors, each below the one above it', () => {
		const tops = stack([
			{ id: 'b', anchor: 120, height: 50 },
			{ id: 'a', anchor: 100, height: 40 },
			{ id: 'c', anchor: 400, height: 10 }
		]);
		expect([...tops]).toEqual([
			['a', 100],
			['b', 148],
			['c', 400]
		]);
	});
});
