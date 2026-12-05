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
		expect(rectOf(boxes, geometry)).toEqual({ left: 16 + 144, right: 16 + 600, top: 1608 + (792 - 610) * 2, bottom: 1608 + (792 - 586) * 2 });
		expect(rectOf([{ page: 5, left: 0, bottom: 0, right: 1, top: 1 }], geometry)).toBeNull();
		expect(rectOf([], geometry)).toBeNull();
	});

	it('floats below its words where it fits the view, above them where only that fits, and never past the view’s sides', () => {
		const view = { left: 0, top: 1000, right: 500, bottom: 1600 };
		const size = { width: 300, height: 200 };
		expect(float({ left: 100, top: 1100, right: 200, bottom: 1120 }, size, view)).toEqual({ left: 100, top: 1126, room: 1600 - 1126 - 8 });
		expect(float({ left: 100, top: 1500, right: 200, bottom: 1520 }, size, view)).toEqual({ left: 100, top: 1500 - 6 - 200, room: 200 });
		// room enough on neither side: the one with more, its height held to it, above never reaching the words
		expect(float({ left: 100, top: 1100, right: 200, bottom: 1500 }, size, view)).toMatchObject({ top: 1506, room: 86 });
		expect(float({ left: 100, top: 1500, right: 200, bottom: 1520 }, { width: 300, height: 800 }, view)).toMatchObject({ top: 1000, room: 494 });
		expect(float({ left: 100, top: 1100, right: 200, bottom: 1120 }, { width: 300, height: 800 }, view)).toMatchObject({ top: 1126, room: 466 });
		expect(float({ left: 400, top: 1100, right: 450, bottom: 1120 }, size, view).left).toBe(500 - 300 - 8);
		expect(float({ left: -50, top: 1100, right: 50, bottom: 1120 }, size, view).left).toBe(8);
	});
});
