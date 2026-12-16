import { describe, expect, it } from 'vitest';
import { ancestors, tree } from '../../src/lib/tree';

describe('the file tree', () => {
	it('puts each folder’s folders first, then its files, in the order a person sorts names', () => {
		const root = tree([
			{ path: 'b.tex', opens: 'document' },
			{ path: 'notes/z.md', opens: 'markup' },
			{ path: 'a10.pdf', opens: 'pdf' },
			{ path: 'a9.pdf', opens: 'pdf' },
			{ path: 'Data/t.csv', opens: 'app' },
			{ path: 'notes/deep/x.md', opens: 'markup' }
		]);
		expect(root.folders.map((f) => f.path)).toEqual(['Data', 'notes']);
		expect(root.files.map((f) => f.name)).toEqual(['a9.pdf', 'a10.pdf', 'b.tex']);
		expect(root.folders[1].folders[0]).toMatchObject({ name: 'deep', path: 'notes/deep', files: [{ name: 'x.md', path: 'notes/deep/x.md', opens: 'markup' }] });
	});

	it('places a folder with no file listed among the others, saying whether it is empty', () => {
		const root = tree([{ path: 'b/x.md', opens: 'markup' }], [{ path: 'a', empty: true }, { path: 'b/logs', empty: false }, { path: 'c', empty: false }, { path: 'c/d', empty: true }]);
		expect(root.folders.map((f) => [f.name, f.empty])).toEqual([['a', true], ['b', undefined], ['c', false]]);
		expect(root.folders[1].folders).toEqual([{ name: 'logs', path: 'b/logs', folders: [], files: [], empty: false }]);
		expect(root.folders[2].folders.map((f) => f.path)).toEqual(['c/d']);
	});

	it('names the folders holding a path, outermost first', () => {
		expect(ancestors('paper/sections/intro.tex')).toEqual(['paper', 'paper/sections']);
		expect(ancestors('draft.tex')).toEqual([]);
	});
});
