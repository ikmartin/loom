import { afterEach, describe, expect, it, vi } from 'vitest';
import { tell, type Place } from '../../src/lib/here';

const place: Place = { view: 'docs', opened: null, verbatim: false, v: 1, top: { page: 2, y: 600 }, bottom: { page: 2, y: 100 }, selection: null, passage: null };

describe('telling the server where the person reads', () => {
	afterEach(() => void vi.useRealTimers());

	it('tells a place once it has held, once, and again only when it changes', () => {
		vi.useFakeTimers();
		const post = vi.fn(async () => ({ ok: true, status: 204, body: {} }));
		tell({ ...place, top: { page: 1, y: 700 } }, post);
		tell(place, post);
		vi.advanceTimersByTime(399);
		expect(post).not.toHaveBeenCalled();
		vi.advanceTimersByTime(1);
		expect(post.mock.calls).toEqual([['/api/here', place]]);
		tell({ ...place }, post);
		vi.advanceTimersByTime(400);
		expect(post).toHaveBeenCalledTimes(1);
		tell({ ...place, view: 'review' }, post);
		vi.advanceTimersByTime(400);
		expect(post).toHaveBeenLastCalledWith('/api/here', { ...place, view: 'review' });
	});
});
