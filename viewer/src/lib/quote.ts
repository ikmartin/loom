// Quote, at a selection: the words as a Markdown quote with a link back to where they are, which a note's page follows, copied and nothing written.

/** Where quoted words are: a result by its label (`loom:LABEL`), else a quilt file from the quilt's root (`/notes/a.md`), and what a reader calls it. */
export type Source = { link: string; name: string };

/** `text` as a Markdown quote, one line, then its source: a result's link bare, so a note's page shows its head as it prints now, a file's under its name. */
export function quoted(text: string, at: Source): string {
	const words = text.split(/\s+/).join(' ').trim();
	const back = at.link.startsWith('loom:') ? `<${at.link}>` : `[${at.name}](${encodeURI(at.link)})`;
	return `> ${words}\n\n— ${back}\n`;
}

/** Copy `text` quoted from `at`; false where the browser refused the clipboard. */
export async function copyQuote(text: string, at: Source): Promise<boolean> {
	try {
		await navigator.clipboard.writeText(quoted(text, at));
		return true;
	} catch {
		return false;
	}
}
