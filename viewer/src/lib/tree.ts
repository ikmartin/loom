// The quilt's listed files as folders, for Docs' file tree.

import type { Opens } from './api';

export type Row = { name: string; path: string; opens: Opens };
/** A folder; `empty` says, of one with no file listed in it, whether it holds nothing at all. */
export type Folder = { name: string; path: string; folders: Folder[]; files: Row[]; empty?: boolean };

const byName = (a: { name: string }, b: { name: string }) =>
	a.name.localeCompare(b.name, undefined, { sensitivity: 'base', numeric: true });

/** `files`, and the `bare` folders holding none of them, as a tree from the quilt's root: each folder's folders first, then its files, each in the order a person sorts names. */
export function tree(files: { path: string; opens: Opens }[], bare: { path: string; empty: boolean }[] = []): Folder {
	const root: Folder = { name: '', path: '', folders: [], files: [] };
	const at = new Map([['', root]]);
	const folder = (path: string): Folder => {
		let f = at.get(path);
		if (!f) {
			const cut = path.lastIndexOf('/');
			f = { name: path.slice(cut + 1), path, folders: [], files: [] };
			folder(cut < 0 ? '' : path.slice(0, cut)).folders.push(f);
			at.set(path, f);
		}
		return f;
	};
	for (const { path, opens } of files) {
		const cut = path.lastIndexOf('/');
		folder(cut < 0 ? '' : path.slice(0, cut)).files.push({ name: path.slice(cut + 1), path, opens });
	}
	for (const { path, empty } of bare) folder(path).empty = empty;
	for (const f of at.values()) {
		f.folders.sort(byName);
		f.files.sort(byName);
	}
	return root;
}

/** The folders holding `path`, outermost first: `a/b/c.tex` is in `a` and `a/b`. */
export function ancestors(path: string): string[] {
	const parts = path.split('/').slice(0, -1);
	return parts.map((_, i) => parts.slice(0, i + 1).join('/'));
}
