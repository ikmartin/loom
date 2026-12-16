import { describe, expect, it } from 'vitest';
import type { Block, Labelled, Result } from '../../src/lib/api';
import { ABOVE, BELOW, CELL, EDGE, LINE, NEAR, SIDE, boxes, cellFor, glyphAt, inkColumns } from '../../src/lib/outline';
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

describe('a Lean glyph', () => {
	it('stands beside the outline’s edges, level with the middle of the head’s line, on the head’s page', () => {
		const r = result(1, 'Theorem 2', [1, 200], [3, 650]);
		const { left, right } = boxes(r, block)[0];
		expect(glyphAt(r, block)).toEqual({ page: 1, left, right, y: 200 + LINE });
		expect(LINE).toBeGreaterThan(0);
		expect(LINE).toBeLessThan(ABOVE);
	});

	/** A page 600 pixels wide whose text block's outline runs from 100 to 500, inked over the spans given. */
	const page = (...spans: [number, number][]) => (x: number) => spans.some(([a, b]) => x < b && x + CELL > a);
	const outline = { left: 100, right: 500 };

	it('takes the right margin’s first cell where the paper leaves it clear', () => {
		expect(cellFor(page(), outline, 600)).toEqual({ x: 500 + NEAR, backed: false });
	});

	it('scans outward past a note in the right margin to the first clear cell', () => {
		const at = cellFor(page([502, 540]), outline, 600);
		expect(at.backed).toBe(false);
		expect(at.x).toBeGreaterThanOrEqual(540);
		expect(at.x).toBeLessThan(540 + 4);
		expect(at.x + CELL).toBeLessThanOrEqual(600 - EDGE);
	});

	it('goes to the left margin by the head where the right is inked to the page’s edge, scanning outward from the text', () => {
		expect(cellFor(page([502, 600]), outline, 600)).toEqual({ x: 100 - NEAR - CELL, backed: false });
		const at = cellFor(page([502, 600], [60, 98]), outline, 600);
		expect(at.x + CELL).toBeLessThanOrEqual(60);
		expect(at.x).toBeGreaterThanOrEqual(EDGE);
	});

	it('stands backed in the right margin’s first cell where both margins are inked', () => {
		expect(cellFor(page([0, 100], [500, 600]), outline, 600)).toEqual({ x: 500 + NEAR, backed: true });
	});

	it('reads ink from the drawing’s pixels: any opaque pixel darker than paper, a filled box as well as a stroke', () => {
		const px = (...rgba: number[][]) => new Uint8ClampedArray(rgba.flat());
		// two rows of four columns: white, orange fill, transparent, a faint grey from antialiasing; then black in the last column
		const band = px([255, 255, 255, 255], [255, 128, 0, 255], [0, 0, 0, 0], [240, 240, 240, 255], [255, 255, 255, 255], [255, 255, 255, 255], [255, 255, 255, 255], [0, 0, 0, 255]);
		expect([...inkColumns(band, 4)]).toEqual([0, 1, 0, 1]);
	});
});

const labelled = (label: string, printed: string, number = '', note = ''): Labelled => ({ labels: [label], printed, number, note, start: { page: 1, x: 72, y: 500 } });

describe('finding a result', () => {
	const results = [
		result(1, 'Lemma 3.2', [1, 500], null, { labels: ['lem:glue'] }),
		result(2, 'Lemma 3.20', [2, 500], null),
		result(3, 'Theorem 3.21', [3, 500], null, { note: 'Petersson trace formula' }),
		result(4, 'Remark', [4, 500], null, { labels: ['rmk:three'] })
	];
	const ids = (q: string, labels: Labelled[] = []) => find(q, results, labels).map((r) => ('id' in r ? r.id : r.labels[0]));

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

	it('finds any other label by its name, what a reference to it prints, its number or its title, after the results that answer as well', () => {
		const labels = [labelled('sec:walks', 'Section 3.2', '3.2', 'Walks'), labelled('eq:a', '(3.2)', '3.2'), labelled('sec:star', 'Notation'), labelled('only', '')];
		expect(ids('sec:walks', labels)).toEqual(['sec:walks']);
		expect(ids('section 3.2', labels)).toEqual(['sec:walks']);
		expect(ids('walks', labels)).toEqual(['sec:walks']);
		expect(ids('notation', labels)).toEqual(['sec:star']);
		expect(ids('only', labels)).toEqual(['only']);
		// Lemma 3.2 answers as well as they do; Lemma 3.20 and Theorem 3.21 only hold the number
		expect(ids('3.2', labels)).toEqual([1, 'sec:walks', 'eq:a', 2, 3]);
		// a label that only begins so comes after a result that only holds it
		expect(ids('three', [labelled('three:steps', 'Section 9', '9')])).toEqual([4, 'three:steps']);
	});

	it('finds a title’s quotes and dashes as they are typed', () => {
		const labels = [labelled('euler', 'Section 4', '4', 'Euler’s “sum” — a first–order term')];
		for (const q of ['euler\'s "sum"', 'sum" - a', 'sum" --- a', 'first-order', 'first–order']) expect(ids(q, labels)).toEqual(['euler']);
	});

	it('gives labels that answer in part the rows results leave, or two where results would fill the list, and those that answer exactly up to half', () => {
		const many = (n: number) => Array.from({ length: n }, (_, i) => result(i + 1, `Lemma 1.${i + 1}`, [1, 500], null));
		const steps = Array.from({ length: 20 }, (_, i) => labelled(`step:${i}`, `Step 1.${i + 1}`, `1.${i + 1}`));
		const told = (q: string, n: number, labels: Labelled[]) => find(q, many(n), labels).map((r) => ('id' in r ? r.id : r.labels[0]));
		expect(told('1.', 20, steps)).toEqual([1, 2, 3, 4, 5, 6, 'step:0', 'step:1']);
		expect(told('1.', 7, steps)).toEqual([1, 2, 3, 4, 5, 6, 7, 'step:0']);
		expect(told('1.', 5, steps)).toEqual([1, 2, 3, 4, 5, 'step:0', 'step:1', 'step:2']);
		expect(told('step', 20, steps)).toHaveLength(8);
		const same = Array.from({ length: 6 }, (_, i) => labelled(`eq:${i}`, '(1.1)', '1.1'));
		expect(told('1.1', 20, [...steps, ...same])).toEqual([1, 'step:0', 'eq:0', 'eq:1', 'eq:2', 10, 11, 12]);
		// seven results hold it and three labels answer exactly, so a label that only holds it has no row
		expect(told('1.1', 15, [...steps.slice(9, 10), ...same.slice(0, 3)])).toEqual([1, 'eq:0', 'eq:1', 'eq:2', 10, 11, 12, 13]);
	});
});
