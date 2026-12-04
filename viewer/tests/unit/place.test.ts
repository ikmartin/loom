import { describe, expect, it } from 'vitest';
import { GAP, layout, placeAt, scrollFor, shownPage, visible } from '../../src/lib/place';

describe('a place in a column of pages', () => {
	const heights = [100, 100, 200];
	const { tops, total } = layout(heights);

	it('stacks the pages with a gap above, between and below them', () => {
		expect(tops).toEqual([GAP, 2 * GAP + 100, 3 * GAP + 200]);
		expect(total).toBe(4 * GAP + 400);
	});

	it('is the page at the top of the view and how far down it the view begins', () => {
		expect(placeAt(tops[1] + 25, tops, heights)).toEqual({ page: 1, fraction: 0.25 });
		expect(placeAt(0, tops, heights).page).toBe(0);
		expect(placeAt(10_000, tops, heights).page).toBe(2);
	});

	it('is found again in a column of other heights, as when the page width changes', () => {
		const place = placeAt(tops[2] + 50, tops, heights);
		const wider = heights.map((h) => h * 2);
		const relaid = layout(wider).tops;
		expect(scrollFor(place, relaid, wider)).toBe(relaid[2] + 100);
		expect(placeAt(scrollFor(place, relaid, wider), relaid, wider)).toEqual(place);
	});

	it('falls on the last page when the new PDF has fewer pages', () => {
		const shorter = layout([100, 100]).tops;
		expect(scrollFor({ page: 2, fraction: 0.5 }, shorter, [100, 100])).toBe(shorter[1] + 50);
		expect(scrollFor({ page: 0, fraction: 0 }, [], [])).toBe(0);
	});

	it('names the pages a view shows any of', () => {
		expect(visible(0, 50, tops, heights)).toEqual([0]);
		expect(visible(tops[1] - GAP - 5, GAP + 10, tops, heights)).toEqual([0, 1]);
		expect(visible(tops[2] + 10, 1000, tops, heights)).toEqual([2]);
	});

	it('shows the page most in view, whatever a pixel of rounding leaves of the one above, the upper of two alike', () => {
		const h = [100, 100, 100, 100];
		const { tops: t } = layout(h);
		expect(shownPage(t[2] - 1, 80, t, h)).toBe(2);
		expect(shownPage(t[2] - 30, 80, t, h)).toBe(2);
		expect(shownPage(t[2] - 60, 80, t, h)).toBe(1);
		expect(shownPage(0, 1000, t, h)).toBe(0);
	});
});
