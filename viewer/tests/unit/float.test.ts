import { describe, expect, it } from 'vitest';
import { float, rectOf } from '../../src/lib/float';
import type { Geometry } from '../../src/lib/pdf';

const geometry: Geometry = {
	version: 1,
	scale: 2,
	pages: [
		{ top: 12, left: 16, width: 1224, height: 1584, points: [612, 792] },
		{ top: 1608, left: 16, width: 1224, height: 1584, points: [612, 792] }
	]
};

describe('a card over the pages', () => {
	it('stands on the box round its words on the first page that holds them, in the pages’ pixels', () => {
		const boxes = [
			{ page: 2, left: 100, bottom: 600, right: 300, top: 610 },
			{ page: 2, left: 72, bottom: 586, right: 150, top: 596 },
			{ page: 3, left: 72, bottom: 700, right: 90, top: 710 }
		];
		expect(rectOf(boxes, geometry)).toEqual({ left: 16 + 144, right: 16 + 600, top: 1608 + (792 - 610) * 2, bottom: 1608 + (792 - 586) * 2, line: 1608 + (792 - 600) * 2 });
		// a statement's one box: its first line is its head's, LINE points under its top
		expect(rectOf([{ page: 1, left: 72, bottom: 100, right: 540, top: 700 }], geometry)?.line).toBe(12 + (792 - 676) * 2);
		expect(rectOf([{ page: 5, left: 0, bottom: 0, right: 1, top: 1 }], geometry)).toBeNull();
		expect(rectOf([], geometry)).toBeNull();
	});

	it('floats below its words where it fits the view, above them where only that fits, else over them below their first line, and never past the view’s sides', () => {
		const view = { left: 0, top: 1000, right: 500, bottom: 1600 };
		const size = { width: 300, height: 200 };
		const words = (top: number, bottom: number, left = 100) => ({ left, top, right: left + 100, bottom, line: top + 20 });
		expect(float(words(1100, 1120), size, view)).toEqual({ left: 100, top: 1126 });
		expect(float(words(1500, 1520), size, view)).toEqual({ left: 100, top: 1500 - 6 - 200 });
		// room on neither side: over the words, below their first line, never shrunk
		expect(float(words(1100, 1500), size, view)).toEqual({ left: 100, top: 1126 });
		// a card as tall as most of the view: below the first line as far as the view's foot lets it, else at the view's top
		expect(float(words(1100, 1120), { width: 300, height: 500 }, view).top).toBe(1600 - 8 - 500);
		expect(float(words(600, 3000), size, view).top).toBe(1008);
		// words wholly above or below the view: the card at the view's edge nearest them
		expect(float(words(400, 500), size, view).top).toBe(1008);
		expect(float(words(2000, 2100), size, view).top).toBe(1600 - 8 - 200);
		expect(float(words(1100, 1120, 400), size, view).left).toBe(500 - 300 - 8);
		expect(float(words(1100, 1120, -50), size, view).left).toBe(8);
	});
});
