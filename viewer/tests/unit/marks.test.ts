import { describe, expect, it } from 'vitest';
import type { Comment, Records, Report, Suggestion } from '../../src/lib/api';
import { PLAIN, type Variant } from '../../src/lib/looks';
import { HEAD, PAD, anchorOf, marksOf, ordered } from '../../src/lib/marks';

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const report: Report = {
	block,
	results: [{ id: 3, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'main.tex', lines: [4, 6], start: { page: 2, x: 72, y: 600 }, stop: null }]
};
const spot = { by: 'person', time: '2026-12-02T10:00:00+00:00', body: '', result: 3, span: null, now: '' };
const comment = (id: string, state: string, boxes: Comment['boxes'] = []): Comment => ({ ...spot, id, state, boxes, quote: boxes.length ? 'x' : '' });
const suggestion = (id: string, state: string, boxes: Suggestion['boxes'] = []): Suggestion => ({ ...spot, id, state, boxes, old: 'a', new: 'b' });

describe('records at rest', () => {
	it('mark a comment on its words, one on its result whole on the result’s first line, a pending suggestion on its old words and a stale one on the first line too, never beside the page', () => {
		const records: Records = {
			comments: [comment('m-1', 'placed', [[2, 100, 590, 200, 600]]), comment('m-2', 'whole')],
			suggestions: [suggestion('s-1', 'placed', [[2, 120, 570, 180, 580]]), suggestion('s-2', 'stale'), suggestion('s-3', 'kept')],
			problems: []
		};
		expect(marksOf(records, report)).toEqual([
			{ id: 'm-1', kind: 'comment', page: 2, left: 100 - PAD, bottom: 590 - PAD, right: 200 + PAD, top: 600 + PAD, look: PLAIN.comment },
			{ id: 'm-2', kind: 'whole', page: 2, left: 72, right: 72 + 468, bottom: 600 - HEAD.below, top: 600 + HEAD.above, look: PLAIN.comment },
			{ id: 's-1', kind: 'suggestion', page: 2, left: 120 - PAD, bottom: 570 - PAD, right: 180 + PAD, top: 580 + PAD, look: PLAIN.suggestion },
			{ id: 's-2', kind: 'stale', page: 2, left: 72, right: 72 + 468, bottom: 600 - HEAD.below, top: 600 + HEAD.above, look: PLAIN.suggestion }
		]);
		expect(marksOf(null, report)).toEqual([]);
		// stepped through in the paper's order: by page, then down it
		expect(ordered(marksOf(records, report))).toEqual(['m-2', 's-2', 'm-1', 's-1']);
	});

	it('a comment for agents is marked where any is, quieter, and a suggestion or a comment of the person’s never is', () => {
		const words: Comment['boxes'] = [[2, 100, 590, 200, 600]];
		const records: Records = { comments: [{ ...comment('m-1', 'placed', words), agents: true }, { ...comment('m-2', 'whole'), agents: true }, { ...comment('m-3', 'placed', words), agents: false }], suggestions: [suggestion('s-1', 'placed', words)], problems: [] };
		expect(marksOf(records, report).map((m) => [m.id, !!m.quiet])).toEqual([['m-1', true], ['m-2', true], ['m-3', false], ['s-1', false]]);
	});

	it('several comments for agents on the same words are drawn as one line, the widest’s, and one for agents never hides the person’s', () => {
		const on = (id: string, left: number, right: number, agents = true, bottom = 590) => ({ ...comment(id, 'placed', [[2, left, bottom, right, bottom + 10]]), agents });
		const of = (...comments: Comment[]) => marksOf({ comments, suggestions: [], problems: [] }, report).filter((m) => m.covered).map((m) => m.id);
		expect(of(on('m-1', 100, 200), on('m-2', 100, 200), on('m-3', 100, 200))).toEqual(['m-2', 'm-3']);
		expect(of(on('m-1', 120, 160), on('m-2', 100, 200))).toEqual(['m-1']);
		expect(of(on('m-1', 100, 200), on('m-2', 100, 200, true, 560), on('m-3', 100, 200, false))).toEqual([]);
	});

	it('anchor a card at its words, else at the head of what it stands on, else at its result’s head, else nowhere', () => {
		expect(anchorOf({ boxes: [[2, 100, 590, 200, 600]], result: 3 }, report)).toEqual({ page: 2, y: 600 });
		expect(anchorOf({ boxes: [], result: 3, at: { page: 3, y: 500 } }, report)).toEqual({ page: 3, y: 500 + HEAD.above });
		expect(anchorOf({ boxes: [], result: 3 }, report)).toEqual({ page: 2, y: 600 + HEAD.above });
		expect(anchorOf({ boxes: [], result: 9 }, report)).toBeNull();
	});

	it('mark a comment on a proof or a paragraph whole on its own first line, not its result’s', () => {
		const onProof = { ...comment('m-3', 'whole'), at: { page: 3, y: 500 } };
		const onProse = { ...comment('m-4', 'whole'), result: null, at: { page: 4, y: 300 } };
		const [left, right] = [72, 72 + 468];
		expect(marksOf({ comments: [onProof, onProse], suggestions: [], problems: [] }, report)).toEqual([
			{ id: 'm-3', kind: 'whole', page: 3, left, right, bottom: 500 - HEAD.below, top: 500 + HEAD.above, look: PLAIN.comment },
			{ id: 'm-4', kind: 'whole', page: 4, left, right, bottom: 300 - HEAD.below, top: 300 + HEAD.above, look: PLAIN.comment }
		]);
	});

	it('draw a record in the look of the variant it carries, of its own kind; one the quilt no longer has, or of the other kind, in the plain look', () => {
		const revision: Variant = { id: 'revision', name: 'Revision', kind: 'comment', colour: 'purple', style: 'underline', thickness: 3, when: '' };
		const records: Records = {
			comments: [{ ...comment('m-1', 'placed', [[2, 100, 590, 200, 600]]), variant: 'revision' }, { ...comment('m-2', 'placed', [[2, 100, 570, 200, 580]]), variant: 'gone' }],
			suggestions: [{ ...suggestion('s-1', 'placed', [[2, 120, 550, 180, 560]]), variant: 'revision' }],
			problems: []
		};
		expect(marksOf(records, report, [revision]).map((m) => [m.id, m.look])).toEqual([
			['m-1', { colour: 'purple', style: 'underline', thickness: 3 }],
			['m-2', PLAIN.comment],
			['s-1', PLAIN.suggestion]
		]);
	});
});
