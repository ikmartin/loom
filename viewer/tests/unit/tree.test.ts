import { describe, expect, it } from 'vitest';
import { ancestors, tree } from '../../src/lib/tree';

describe('the file tree', () => {
	it('puts each folder’s folders first, then its files, in the order a person sorts names', () => {
		const root = tree([
			{ path: 'b.tex', opens: 'document' },
			{ path: 'notes/z.md', opens: null },
			{ path: 'a10.pdf', opens: 'pdf' },
			{ path: 'a9.pdf', opens: 'pdf' },
			{ path: 'Data/t.csv', opens: 'app' },
			{ path: 'notes/deep/x.md', opens: null }
		]);
		expect(root.folders.map((f) => f.path)).toEqual(['Data', 'notes']);
		expect(root.files.map((f) => f.name)).toEqual(['a9.pdf', 'a10.pdf', 'b.tex']);
		expect(root.folders[1].folders[0]).toMatchObject({ name: 'deep', path: 'notes/deep', files: [{ name: 'x.md', path: 'notes/deep/x.md', opens: null }] });
	});

	it('names the folders holding a path, outermost first', () => {
		expect(ancestors('paper/sections/intro.tex')).toEqual(['paper', 'paper/sections']);
		expect(ancestors('draft.tex')).toEqual([]);
	});
});
