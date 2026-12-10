import { describe, expect, it } from 'vitest';
import { quoted, unhyphenated } from '../../src/lib/quote';

// Quote's text: the words on one line as a Markdown quote, then the link back.

describe('a quote', () => {
	it('links a result bare by its label, so a page shows its head as it prints now', () => {
		expect(quoted('Let  X\nbe a scheme', { link: 'loom:lem:noeth', name: 'Lemma 2.9' })).toBe('> Let X be a scheme\n\n— <loom:lem:noeth>\n');
	});

	it('links a file from the quilt’s root, under its name', () => {
		expect(quoted(' even cycles ', { link: '/notes/my note.md', name: 'my note.md' })).toBe('> even cycles\n\n— [my note.md](/notes/my%20note.md)\n');
	});

	it('makes a word hyphenated at a line end whole, and keeps a hyphen inside a line or before a capital', () => {
		expect(unhyphenated('a quasi-smooth map whose vir-\ntual class is Artin-\nMumford')).toBe('a quasi-smooth map whose virtual class is Artin-\nMumford');
	});
});
