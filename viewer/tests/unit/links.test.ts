import { describe, expect, it } from 'vitest';
import { fileOf, heightOf, targetOf } from '../../src/lib/links';

describe('what a link of a PDF leads to', () => {
	it('takes a named or an explicit destination for a place in the PDF', () => {
		expect(targetOf({ subtype: 'Link', dest: 'section.2' })).toEqual({ to: 'place', dest: 'section.2' });
		const explicit = [{ num: 11, gen: 0 }, { name: 'XYZ' }, 72, 700, null];
		expect(targetOf({ subtype: 'Link', dest: explicit })).toEqual({ to: 'place', dest: explicit });
	});

	it('takes the address PDF.js made absolute for the web, and the address as written for a file', () => {
		expect(targetOf({ subtype: 'Link', url: 'https://example.org/widgets', unsafeUrl: 'https://example.org/widgets' })).toEqual({ to: 'web', url: 'https://example.org/widgets' });
		expect(targetOf({ subtype: 'Link', unsafeUrl: 'notes/a.md' })).toEqual({ to: 'file', raw: 'notes/a.md' });
		expect(targetOf({ subtype: 'Link', unsafeUrl: 'run:../outside.txt' })).toEqual({ to: 'file', raw: 'run:../outside.txt' });
	});

	it('follows nothing else', () => {
		expect(targetOf({ subtype: 'Widget', url: 'https://example.org' })).toBeNull();
		expect(targetOf({ subtype: 'Link' })).toBeNull();
		expect(targetOf({ subtype: 'Link', dest: null, url: '' })).toBeNull();
	});
});

describe('the height a destination names on its page', () => {
	const page = 792;
	const at = (dest: unknown[]) => heightOf(dest, 0, page);
	const ref = { num: 4, gen: 0 };

	it('is XYZ’s top, FitH’s and FitBH’s, and FitR’s upper edge', () => {
		expect(at([ref, { name: 'XYZ' }, 133.8, 646.9, null])).toBe(646.9);
		expect(at([ref, { name: 'FitH' }, 500])).toBe(500);
		expect(at([ref, { name: 'FitBH' }, 420])).toBe(420);
		expect(at([ref, { name: 'FitR' }, 72, 100, 540, 300])).toBe(300);
	});

	it('is the page’s top for a whole page, and for a height left null', () => {
		expect(at([ref, { name: 'Fit' }])).toBe(page);
		expect(at([ref, { name: 'FitB' }])).toBe(page);
		expect(at([ref, { name: 'FitV' }, 72])).toBe(page);
		expect(at([ref, { name: 'XYZ' }, 72, null, 0])).toBe(page);
		expect(at([ref, { name: 'FitH' }, null])).toBe(page);
	});

	it('is within a view box that does not start at 0', () => {
		expect(heightOf([ref, { name: 'Fit' }], 36, 756)).toBe(756);
		expect(heightOf([ref, { name: 'XYZ' }, 0, 10, null], 36, 756)).toBe(36);
	});

	it('stays on the page', () => {
		expect(at([ref, { name: 'XYZ' }, 0, 9000, null])).toBe(page);
		expect(at([ref, { name: 'XYZ' }, 0, -20, null])).toBe(0);
	});
});

describe('the file of the quilt a link names', () => {
	const files = new Set(['notes/a.md', 'doc/refs.md', 'doc/sub/x.tex', 'refs.md', 'a b.md']);
	const has = (p: string) => files.has(p);

	it('reads a path from the PDF’s folder first', () => {
		expect(fileOf('refs.md', 'doc', has)).toEqual({ path: 'doc/refs.md', anchor: null });
		expect(fileOf('sub/x.tex', 'doc', has)).toEqual({ path: 'doc/sub/x.tex', anchor: null });
		expect(fileOf('./sub/../refs.md', 'doc', has)).toEqual({ path: 'doc/refs.md', anchor: null });
	});

	it('else from the quilt’s top', () => {
		expect(fileOf('notes/a.md', 'doc', has)).toEqual({ path: 'notes/a.md', anchor: null });
		expect(fileOf('../notes/a.md', 'doc', has)).toEqual({ path: 'notes/a.md', anchor: null });
		expect(fileOf('refs.md', '', has)).toEqual({ path: 'refs.md', anchor: null });
	});

	it('sets aside run: and file:, keeps what follows # as the anchor, and reads an escaped name', () => {
		expect(fileOf('run:notes/a.md', 'doc', has)).toEqual({ path: 'notes/a.md', anchor: null });
		expect(fileOf('file:refs.md#sec', 'doc', has)).toEqual({ path: 'doc/refs.md', anchor: 'sec' });
		expect(fileOf('a%20b.md', '', has)).toEqual({ path: 'a b.md', anchor: null });
	});

	it('opens nothing outside the quilt, nor a file it does not hold', () => {
		expect(fileOf('../outside.txt', 'doc', has)).toEqual({ outside: '../outside.txt' });
		expect(fileOf('../../notes/a.md', 'doc', has)).toEqual({ outside: '../../notes/a.md' });
		expect(fileOf('/etc/passwd', 'doc', has)).toEqual({ outside: '/etc/passwd' });
		expect(fileOf('file:///Users/someone/a.md', '', has)).toEqual({ outside: 'file:///Users/someone/a.md' });
		expect(fileOf('~/notes/a.md', '', has)).toEqual({ outside: '~/notes/a.md' });
		expect(fileOf('missing.md', 'doc', has)).toEqual({ outside: 'missing.md' });
	});
});
