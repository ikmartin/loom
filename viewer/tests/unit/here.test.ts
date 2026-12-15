import { afterEach, describe, expect, it, vi } from 'vitest';
import { VIEWER } from '../../src/lib/api';
import { back, leave, tell, type Place } from '../../src/lib/here';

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
		expect(post.mock.calls).toEqual([['/api/here', { ...place, viewer: VIEWER }]]);
		tell({ ...place }, post);
		vi.advanceTimersByTime(400);
		expect(post).toHaveBeenCalledTimes(1);
		tell({ ...place, view: 'review' }, post);
		vi.advanceTimersByTime(400);
		expect(post).toHaveBeenLastCalledWith('/api/here', { ...place, view: 'review', viewer: VIEWER });
	});

	it('says the page is gone, telling no place it was about to, and says the place again where the page is brought back', () => {
		vi.useFakeTimers();
		const post = vi.fn(async (..._: unknown[]) => ({ ok: true, status: 204, body: {} }));
		tell({ ...place, v: 7 }, post);
		vi.advanceTimersByTime(400);
		tell({ ...place, v: 8 }, post);
		leave(post);
		vi.advanceTimersByTime(400);
		expect(post).toHaveBeenLastCalledWith('/api/here', { viewer: VIEWER, gone: true }, undefined, true);
		back(post);
		expect(post).toHaveBeenLastCalledWith('/api/here', { ...place, v: 7, viewer: VIEWER });
		expect(post).toHaveBeenCalledTimes(3);
	});
});
