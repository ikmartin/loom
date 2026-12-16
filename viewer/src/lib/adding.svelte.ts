// What the panel of `add works…` holds: a row for each thing pasted, chosen or dropped, as `loom serve` reads it (`/api/library/read` and `read-pdf`), its details then looked up at arXiv or doi.org (`lookup`), corrected as BibTeX by the person, and added to the library, its PDF with it, only once they choose so. The rows, their PDFs among them, are this page's alone and go when the panel closes.

import { send, sendFile } from './api';
import { short } from './library';
import { shelf } from './shelf.svelte';
import { library as words } from './words/library';

/** Where a row's entry came from: a service, a BibTeX text, the PDF itself, the person's corrections, or nowhere yet (`hand`, theirs to fill in). */
export type From = 'arxiv' | 'doi' | 'bibtex' | 'pdf' | 'hand' | 'you';
/** The entry loom would keep, as `loom.library.add` says it, and the work the library holds that it is (`held`). */
type Read = { entry: string; from: From; key: string; title: string; authors: string; year: string; untitled: boolean; held: { id: string; key: string; title: string; by: 'arxiv' | 'doi' | 'title' | 'key' | 'pdf'; pdf: boolean } | null; free: string; lookup?: ['arxiv' | 'doi', string] };
/** A row: its entry, or what could not be read (`problem`, about `text`, whole), an entry among them open as `draft` to correct; its PDF; its BibTeX as the person has it (`draft`), shown while `open`; what runs on it, and what the service or loom last said of it, by code. */
export type Row = Partial<Read> & { n: number; problem?: string; text?: string; file?: File; draft: string; open: boolean; busy: '' | 'look' | 'add'; said: string };

/** DOIs asked for at once. */
const ABREAST = 4;

class Adding {
	open = $state(false);
	rows = $state<Row[]>([]);
	/** How many files and texts are being read. */
	reading = $state(0);
	/** What the last Add did, while rows are left. */
	said = $state('');
	#n = 0;
	/** Counts the panel's closings, so that what was being read for one closed goes nowhere. */
	#closed = 0;

	/** Whether a row can be added as it stands: its entry names a work the library lacks, and nothing runs on it. */
	ready = (r: Row) => !r.problem && !r.busy && !r.held && (!r.untitled || r.draft !== r.entry);

	close(): void {
		this.#closed += 1;
		[this.open, this.rows, this.said, this.reading] = [false, [], '', 0];
	}
	leave(r: Row): void {
		this.rows = this.rows.filter((x) => x.n !== r.n);
	}

	/** Read what was pasted or typed; false where it was not read, for the field to have it back. */
	async paste(text: string): Promise<boolean> {
		if (!text.trim()) return true;
		const rows = await this.#read(() => send('/api/library/read', { text }));
		void this.#look(rows ?? []);
		return !!rows;
	}

	/** Files dropped on work `id`: one PDF alone is that work's, and any other goes to the panel. */
	async drop(id: string, files: File[]): Promise<void> {
		if (files.length === 1 && (await isPdf(files[0]))) await shelf.give(id, files[0]);
		else if (files.length) await this.files(files);
	}

	/** Read files chosen or dropped: a PDF by its first bytes, a `.bib` file by its name, and any other said to be neither. */
	async files(files: Iterable<File>): Promise<void> {
		this.open = true;
		const closed = this.#closed;
		const rows: Row[] = [];
		for (const file of files) {
			const pdf = await isPdf(file);
			if (closed !== this.#closed) return;
			if (pdf) rows.push(...((await this.#read(() => sendFile('/api/library/read-pdf', file), file)) ?? []));
			else if (/\.bib$/i.test(file.name)) rows.push(...((await this.#read(async () => send('/api/library/read', { text: await textOf(file), file: true }), file)) ?? []));
			else this.#put([{ problem: 'neither', text: file.name }]);
		}
		await this.#look(rows);
	}

	/** The rows `ask`'s answer makes, put in the panel; null where nothing was read, which a row says. */
	async #read(ask: () => ReturnType<typeof send>, file?: File): Promise<Row[] | null> {
		const closed = this.#closed;
		this.said = '';
		this.reading += 1;
		const got = await ask();
		if (closed !== this.#closed) return [];
		this.reading -= 1;
		if (!got.ok) {
			this.#put([{ problem: (got.body.error as string) ?? 'unanswered', text: file?.name ?? '' }]);
			return null;
		}
		return this.#put((got.body.rows as (Read & { problem?: string; text?: string })[]).map((r) => (r.problem ? { ...r, text: r.text || file?.name } : { ...r, file: r.from === 'pdf' ? file : undefined })));
	}

	/** Put rows at the panel's end, or in the place of row `instead`; one to fill in or correct is open. */
	#put(read: Partial<Row>[], instead?: Row): Row[] {
		const from = instead ? this.rows.findIndex((r) => r.n === instead.n) : this.rows.length;
		if (from < 0) return [];
		this.rows.splice(from, instead ? 1 : 0, ...read.map((r) => ({ ...r, n: ++this.#n, draft: r.entry ?? r.text ?? '', open: r.problem === 'entry' || (!!r.untitled && !r.held && !r.lookup), busy: r.lookup ? ('look' as const) : ('' as const), said: '' })));
		return this.rows.slice(from, from + read.length);
	}

	/** Ask again for the details of a row whose service gave no answer. */
	async again(r: Row): Promise<void> {
		[r.busy, r.said] = ['look', ''];
		await this.#look([r]);
	}

	/** Ask for the details of the rows that name an identifier: arXiv once for all its numbers, doi.org a few at a time. One without an answer keeps what it had, opened to be filled in. */
	async #look(rows: Row[]): Promise<void> {
		const closed = this.#closed;
		const of = (kind: string) => rows.filter((r) => r.lookup?.[0] === kind);
		const ask = async (kind: string, some: Row[]) => {
			const got = await send('/api/library/lookup', { kind, values: some.map((r) => r.lookup![1]) });
			const said = (got.ok ? got.body.rows : []) as (Read & { state: string })[];
			some.forEach((r, i) => {
				const { state = 'unanswered', ...read } = said[i] ?? {};
				if (state === 'found') Object.assign(r, read, { draft: read.entry, open: false });
				else Object.assign(r, { said: state, open: !!r.untitled && !r.held });
				r.busy = '';
			});
		};
		const dois = of('doi');
		const asked = of('arxiv').length ? ask('arxiv', of('arxiv')) : null;
		for (let i = 0; i < dois.length && closed === this.#closed; i += ABREAST) await Promise.all(dois.slice(i, i + ABREAST).map((r) => ask('doi', [r])));
		await asked;
	}

	/** Read a row's BibTeX again as the person left it; whether it reads as one entry. What did not read before is read as if pasted, its rows in this one's place. */
	async correct(r: Row): Promise<boolean> {
		const draft = r.draft;
		if (r.problem) {
			if (draft === r.text) return false;
			const got = await send('/api/library/read', { text: draft });
			if (got.ok && r.draft === draft) void this.#look(this.#put(got.body.rows as Read[], r));
			return false;
		}
		if (draft === r.entry) return true;
		const got = await send('/api/library/read', { text: draft, from: 'you' });
		const rows = (got.body.rows ?? []) as Row[];
		const ok = got.ok && rows.length === 1 && !rows[0].problem && !!rows[0].entry && !rows[0].lookup;
		if (r.draft !== draft) return ok; // typed in meanwhile
		Object.assign(r, ok ? { ...rows[0], draft: rows[0].entry, said: '' } : { said: got.status ? 'entry' : 'serve', open: true });
		return ok;
	}

	/** Add rows to the library in one write, each PDF kept as its work's after; a row added goes, and the panel with the last of them. `another` adds one the library looks to hold as a work of its own. */
	async add(rows: Row[], another = false): Promise<void> {
		rows = (await Promise.all(rows.map(async (r) => ((r.busy = 'add'), (await this.correct(r)) || (r.busy = ''), r)))).filter((r) => r.busy);
		if (!rows.length) return;
		const closed = this.#closed;
		const got = await send('/api/library/add', { items: rows.map((r) => ({ entry: r.entry, from: r.from, another })) });
		const done = (got.ok ? got.body.rows : []) as { id?: string; error?: string; row?: Read }[];
		const ids: string[] = [];
		let lost = 0;
		for (const [i, r] of rows.entries()) {
			const d = done[i] ?? { error: got.status ? 'refused' : 'serve' };
			if (d.id) {
				ids.push(d.id);
				if (r.file && !(await sendFile(`/api/library/drop?work=${encodeURIComponent(d.id)}`, r.file)).ok) lost += 1;
				this.leave(r);
			} else Object.assign(r, d.row ?? {}, { said: d.error === 'held' ? '' : d.error, open: d.error !== 'held' && d.error !== 'serve' });
			r.busy = '';
		}
		await shelf.load();
		if (!ids.length) return;
		shelf.reveal(ids);
		const first = shelf.work(ids[0]);
		const said = words.add.added(ids.length, first ? short(first) : '', lost);
		if (this.rows.length) return void (this.said = said);
		shelf.said = { work: ids[0], text: said, running: false };
		if (closed === this.#closed && !this.reading) this.open = false;
	}

	/** Give the work a row is, which lacks a PDF, the row's. */
	async give(r: Row): Promise<void> {
		const id = r.held!.id;
		r.busy = 'add';
		await shelf.give(id, r.file!);
		r.busy = '';
		if (!shelf.work(id)?.pdf) return;
		this.leave(r);
		if (!this.rows.length && !this.reading) this.open = false;
	}
}

/** Whether a file is a PDF, by its first bytes. */
const isPdf = async (file: File) => (await file.slice(0, 5).text().catch(() => '')) === '%PDF-';

/** A `.bib` file's text: UTF-8, or Windows' Latin letters where it is not. */
async function textOf(file: File): Promise<string> {
	const bytes = await file.arrayBuffer();
	try {
		return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
	} catch {
		return new TextDecoder('windows-1252').decode(bytes);
	}
}

export const adding = new Adding();
