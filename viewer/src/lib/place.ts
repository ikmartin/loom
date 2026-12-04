// Where the reader is in a column of pages, kept across a new PDF or a new width: the page at the top of the view and how far down it the view begins, as a fraction of its height.

export type Place = { page: number; fraction: number };

/** Pixels between two pages, and above the first and below the last. */
export const GAP = 12;

/** Each page's top in a column of pages of these heights, and the column's height. */
export function layout(heights: number[], gap = GAP): { tops: number[]; total: number } {
	const tops: number[] = [];
	let y = gap;
	for (const h of heights) {
		tops.push(y);
		y += h + gap;
	}
	return { tops, total: y };
}

/** The place a view scrolled to `scrollTop` shows: the last page whose top is at or above it, else the first. */
export function placeAt(scrollTop: number, tops: number[], heights: number[]): Place {
	let page = 0;
	while (page + 1 < tops.length && tops[page + 1] <= scrollTop) page++;
	return { page, fraction: heights.length ? (scrollTop - tops[page]) / heights[page] : 0 };
}

/** Where to scroll to show `place` in a column laid out so; a page past the last is the last. */
export function scrollFor(place: Place, tops: number[], heights: number[]): number {
	if (!tops.length) return 0;
	const page = Math.min(place.page, tops.length - 1);
	return Math.max(0, tops[page] + place.fraction * heights[page]);
}

/** The pages a view from `top` of `height` pixels shows any of. */
export function visible(top: number, height: number, tops: number[], heights: number[]): number[] {
	return tops.flatMap((t, i) => (t < top + height && t + heights[i] > top ? [i] : []));
}

/** The page the view shows, counted from 0: the one with the most of its height in a view from `top` of `height` pixels, the upper of two that show alike. */
export function shownPage(top: number, height: number, tops: number[], heights: number[]): number {
	let best = 0;
	let most = -1;
	tops.forEach((t, i) => {
		const seen = Math.min(t + heights[i], top + height) - Math.max(t, top);
		if (seen > most + 0.5) [best, most] = [i, seen];
	});
	return best;
}
