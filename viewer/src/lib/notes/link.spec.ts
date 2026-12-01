import { describe, expect, it } from 'vitest';
import { pageLink, quoteLink } from './link';
import { quiltParts } from '$lib/workspace/links';

describe('a quote link', () => {
	it('is written as loom link writes it', () => {
		// loom link main.tex --quote "the (first) case. It's done!" prints the same body
		expect(quoteLink('paper/main.tex', 'dm-0003', "the (first)  case. It's done!")).toBe('quilt:paper/main.tex#dm-0003&quote=the%20%28first%29%20case%2E%20It%27s%20done%21');
		expect(quoteLink('notes/a b.pdf', 'page=2', 'x')).toBe('quilt:notes/a%20b.pdf#page=2&quote=x');
		expect(quoteLink('dm-0003', '', 'x & y')).toBe('quilt:dm-0003#quote=x%20%26%20y');
		expect(quoteLink('Bellamy19-0A1B-ref', 'page=2')).toBe('quilt:Bellamy19-0A1B-ref#page=2');
		expect(quoteLink('main.tex')).toBe('quilt:main.tex');
	});

	it('carries a region drawn on a page, its corners rounded to a point, as a page link', () => {
		expect(pageLink('Casella-0A1B-ref', 3, '', [72.4, 99.6, 300, 180.2])).toBe('quilt:Casella-0A1B-ref#page=3&box=72,100,300,180');
		expect(pageLink('notes/a.pdf', 2, 'x')).toBe('quilt:notes/a.pdf#page=2&quote=x');
	});

	it('reads back as the key, the place and the words', () => {
		const words = 'an & in them, (brackets) and a full stop.';
		expect(quiltParts(quoteLink('notes/a b.pdf', 'page=2', words).slice('quilt:'.length))).toEqual({ key: 'notes/a b.pdf', place: 'page=2', quote: words });
	});
});
