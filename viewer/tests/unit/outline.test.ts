import { describe, expect, it } from 'vitest';
import type { Block, Result } from '../../src/lib/api';
import { ABOVE, BELOW, LINE, SIDE, boxes, glyphAt } from '../../src/lib/outline';
import { find } from '../../src/lib/search';

/** A letter page whose text block starts an inch from the top and the left. */
const block: Block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };

function result(id: number, printed: string, start: [number, number], stop: [number, number] | null, more: Partial<Result> = {}): Result {
	const [name, number = ''] = printed.split(' ');
	return {
		id,
		env: name.toLowerCase(),
		printed,
		number,
		note: '',
		labels: [],
		file: 'main.tex',
		lines: [1, 2],
		start: { page: start[0], x: 72, y: start[1] },
		stop: stop && { page: stop[0], x: 300, y: stop[1] },
		...more
	};
}

describe('a result’s outline', () => {
	it('spans the text block from just above its head to just below its end', () => {
		expect(boxes(result(1, 'Lemma 1', [2, 500], [2, 430]), block)).toEqual([
			{ page: 2, left: 72 - SIDE, right: 540 + SIDE, top: 500 + ABOVE, bottom: 430 - BELOW, first: true, last: true }
		]);
	});

	it('is cut at each page break, the pages between covered whole', () => {
		const [a, b, c] = boxes(result(1, 'Theorem 2', [1, 200], [3, 650]), block);
		expect([a.page, a.top, a.bottom, a.first, a.last]).toEqual([1, 200 + ABOVE, 72 - BELOW, true, false]);
		expect([b.page, b.top, b.bottom, b.first, b.last]).toEqual([2, 720 + BELOW, 72 - BELOW, false, false]);
		expect([c.page, c.top, c.bottom, c.first, c.last]).toEqual([3, 720 + BELOW, 650 - BELOW, false, true]);
	});

	it('keeps to the head’s line where the end is missing or comes before the head', () => {
		for (const stop of [null, [2, 520] as [number, number], [1, 300] as [number, number]]) {
			expect(boxes(result(1, 'Remark', [2, 500], stop), block)).toMatchObject([{ page: 2, top: 500 + ABOVE, bottom: 500 - BELOW }]);
		}
	});
});

describe('a check’s glyph', () => {
	it('stands at the outline’s right edge, level with the middle of the head’s line, on the head’s page', () => {
		const r = result(1, 'Theorem 2', [1, 200], [3, 650]);
		const right = boxes(r, block)[0].right;
		expect(glyphAt(r, block)).toEqual({ page: 1, x: right, y: 200 + LINE });
		expect(LINE).toBeGreaterThan(0);
		expect(LINE).toBeLessThan(ABOVE);
	});
});

describe('finding a result', () => {
	const results = [
		result(1, 'Lemma 3.2', [1, 500], null, { labels: ['lem:glue'] }),
		result(2, 'Lemma 3.20', [2, 500], null),
		result(3, 'Theorem 3.21', [3, 500], null, { note: 'Petersson trace formula' }),
		result(4, 'Remark', [4, 500], null, { labels: ['rmk:three'] })
	];
	const ids = (q: string) => find(q, results).map((r) => r.id);

	it('takes what the head prints or a label, in any case, with or without a closing period', () => {
		expect(ids('Lemma 3.2')[0]).toBe(1);
		expect(ids('lemma  3.2.')[0]).toBe(1);
		expect(ids('lem:glue')).toEqual([1]);
		expect(ids('Remark')).toEqual([4]);
	});

	it('takes the number alone, or after the start of the name', () => {
		expect(ids('3.2')[0]).toBe(1);
		expect(ids('lem 3.20')).toEqual([2]);
		expect(ids('3.21')).toEqual([3]);
	});

	it('then lists what begins or holds the query, in the document’s order', () => {
		expect(ids('lemma 3')).toEqual([1, 2]);
		expect(ids('trace')).toEqual([3]);
		expect(ids('three')).toEqual([4]);
		expect(ids('')).toEqual([]);
		expect(ids('Corollary 9')).toEqual([]);
	});
});
