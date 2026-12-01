// A pane draws its front tab, and keeps the document it showed last before it laid out behind it, never moving one already drawn.
import { expect, it } from 'vitest';
import { drawnKeys } from './slots';
import type { Item } from './item';

const doc = (id: string): Item => ({ kind: 'document', id });
const file = (id: string): Item => ({ kind: 'file', id });
const items = [doc('a.tex'), file('README.md'), doc('b.tex'), doc('c.tex')];

it('keeps the document shown last before the front tab, and no other kind', () => {
	const shown: Record<string, number> = { 'document:a.tex': 1, 'file:README.md': 2 };
	const at = (k: string) => shown[k] ?? 0;
	expect(drawnKeys(items, 'file:README.md', at, [], true)).toEqual(['file:README.md', 'document:a.tex']);
	// the file shown before is not kept behind a document
	shown['document:b.tex'] = 3;
	expect(drawnKeys(items, 'document:b.tex', at, ['document:a.tex', 'file:README.md'], true)).toEqual(['document:a.tex', 'document:b.tex']);
	// none never shown, and none while the panes are compared
	expect(drawnKeys(items, 'document:c.tex', () => 0, [], true)).toEqual(['document:c.tex']);
	expect(drawnKeys(items, 'document:b.tex', at, ['document:a.tex', 'document:b.tex'], false)).toEqual(['document:b.tex']);
});

it('never moves a key already drawn', () => {
	const shown: Record<string, number> = { 'document:a.tex': 1, 'document:b.tex': 2 };
	const at = (k: string) => shown[k] ?? 0;
	// back to a: drawn first, it stays first
	shown['document:a.tex'] = 3;
	expect(drawnKeys(items, 'document:a.tex', at, ['document:a.tex', 'document:b.tex'], true)).toEqual(['document:a.tex', 'document:b.tex']);
});
