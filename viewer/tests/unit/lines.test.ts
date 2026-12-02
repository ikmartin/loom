import { describe, expect, it } from 'vitest';
import { heightOf, lineAt, type Mark } from '../../src/lib/lines';

// A page's blocks, each with the line it begins on, and its source's lines, read and set at one place.

/** Three paragraphs of a rendered note: lines 1, 4 and 9, 100 pixels apart, a list item inside the second at line 6. */
const page: Mark[] = [
	{ line: 1, top: 0 },
	{ line: 4, top: 100 },
	{ line: 6, top: 150 },
	{ line: 9, top: 200 }
];

describe('the line at a height and the height of a line', () => {
	it('reads the line of the block above, and the way to the next', () => {
		expect(lineAt(page, 0)).toBe(1);
		expect(lineAt(page, 50)).toBe(2.5);
		expect(lineAt(page, 125)).toBe(5);
		expect(lineAt(page, 260)).toBe(9);
		expect(lineAt(page, -10)).toBe(1);
		expect(lineAt([], 40)).toBe(1);
	});

	it('sets a line at its block, or the way to the next', () => {
		expect(heightOf(page, 1)).toBe(0);
		expect(heightOf(page, 2.5)).toBe(50);
		expect(heightOf(page, 5)).toBe(125);
		expect(heightOf(page, 12)).toBe(200);
		expect(heightOf([], 3)).toBe(0);
	});

	it('takes a page to its source and back to the same place', () => {
		const source: Mark[] = Array.from({ length: 12 }, (_, i) => ({ line: i + 1, top: i * 20 }));
		for (const y of [0, 30, 110, 175, 200]) {
			const line = lineAt(page, y);
			expect(lineAt(source, heightOf(source, line))).toBeCloseTo(line);
			expect(heightOf(page, line)).toBeCloseTo(y);
		}
	});

	it('takes the first block of a line written twice, as a heading and the section that opens with it', () => {
		const nested: Mark[] = [
			{ line: 3, top: 40 },
			{ line: 3, top: 40 },
			{ line: 5, top: 90 }
		];
		expect(heightOf(nested, 4)).toBe(65);
		expect(lineAt(nested, 65)).toBe(4);
	});
});
