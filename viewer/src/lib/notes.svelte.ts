// The person's notes, as `loom serve` reads them from the quilt's Markdown and Org files (`/api/notes`), read again whenever the quilt's markup or its list of files changes, so a result's card and a note's page list the notes that link to them; and New note and Add a label, asked of `loom serve` for a result or a paragraph of the PDF on screen.

import { notes as read, send, type Note } from './api';
import { docs } from './words/docs';

/** How New note or Add a label went: what to say, whether it was refused, and the note written, which Docs opens. */
export type Made = { said: string; refused: boolean; path?: string };

class Kept {
	/** The folder New note writes in, quilt-relative. */
	folder = $state('notes');
	list = $state.raw<Note[]>([]);

	/** Read the notes as they stand; with no answer, those read last stay. */
	async load(get: typeof fetch = fetch): Promise<void> {
		try {
			const got = await read(get);
			this.folder = got.folder;
			this.list = got.notes;
		} catch {
			// no loom serve to ask: the notes read last, until it answers
		}
	}

	/** The notes that link to a result carrying one of `labels`. */
	linking(labels: string[]): Note[] {
		return this.list.filter((n) => n.labels.some((l) => labels.includes(l)));
	}

	/** The notes that link to the note `path`. */
	linkedFrom(path: string): Note[] {
		return this.list.filter((n) => n.links.includes(path));
	}

	/** Make a new note on `on` (`document` and `v` the PDF on screen, and a result or a paragraph of it), with its quoted source and title: `loom serve` runs the person's command, or writes the note, whose path comes back; what is said names the label loom suggested with it, where it did. */
	async make(on: object, quote: string, title: string): Promise<Made> {
		const answer = await send('/api/note', { ...on, quote, title });
		const body = answer.body as { how?: string; path?: string; suggested?: string };
		if (!answer.ok) return { said: docs.notes.refused(answer.body.error, answer.body.message), refused: true };
		if (body.how === 'wrote') void this.load();
		const also = body.suggested ? ` ${docs.notes.suggestedWith(body.suggested)}` : '';
		return body.how === 'wrote' ? { said: docs.notes.wrote(body.path ?? '') + also, refused: false, path: body.path } : { said: docs.notes.ran + also, refused: false };
	}

	/** Suggest `label` for the result `result` of `document`'s PDF `v`, as the person's suggestion, which Keep alone writes into the source. */
	async label(document: string, v: number | null, result: number, label: string): Promise<Made> {
		const answer = await send('/api/label', { document, v, result, label });
		return answer.ok ? { said: docs.notes.suggested, refused: false } : { said: docs.notes.refused(answer.body.error, answer.body.message), refused: true };
	}
}

export const noted = new Kept();
