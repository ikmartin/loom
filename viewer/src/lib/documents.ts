// Which of the quilt's documents is meant where several could be, by the rule `loom serve` and the commands follow (`loom.documents.settled`): never a guess; and how documents and files are told apart by name.

/** The one document meant among `fit`: the one on screen, else the only one of them open, else the only one there is; null where none of these settles it. */
export function settled(fit: string[], open: string[], shown: string | null): string | null {
	if (shown !== null && fit.includes(shown)) return shown;
	const one = fit.length === 1 ? fit : fit.filter((d) => open.includes(d));
	return one.length === 1 ? one[0] : null;
}

/** Each of `paths` by its file's name, with as many of the folders above it as tell it from the others of that name: `v1/main.tex` beside `v2/main.tex`. */
export function named(paths: string[]): Record<string, string> {
	const tail = (path: string, n: number) => path.split('/').slice(-n).join('/');
	return Object.fromEntries(
		paths.map((path) => {
			let n = 1;
			while (paths.some((p) => p !== path && tail(p, n) === tail(path, n)) && n < path.split('/').length) n++;
			return [path, tail(path, n)];
		})
	);
}

/** Whether `path` is an image a tab shows as itself, by its name. */
export const isImage = (path: string): boolean => /\.(png|jpe?g|gif|webp|svg)$/i.test(path);

/** Whether `path` is a Markdown or Org file, by its name. */
export const isNote = (path: string): boolean => /\.(md|markdown|org)$/i.test(path);

/** Whether `path` is read as a page, a Markdown, Org or HTML file, by its name. */
export const isPage = (path: string): boolean => isNote(path) || /\.html?$/i.test(path);
