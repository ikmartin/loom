// What the form of `edit details…` holds (`EditDetails.svelte`): one work's entry as the person has it, as fields and as BibTeX. Whichever of the two is typed in, `loom serve` answers both a moment after (`/api/library/details`), and what it answers stands everywhere but where the person is typing, until they leave that field; nothing is written before Save. It stays as the person leaves the Library and comes back, and changed text goes only once they say so.

import { send } from './api';
import { hovercards } from './hovercards.svelte';
import { shelf } from './shelf.svelte';

export type Name = 'title' | 'people' | 'year' | 'arxiv' | 'doi' | 'key';
/** What `loom serve` says of an entry, as `loom.library.correct` does: its text, its fields, whether its people are authors or editors, why its key stays and whether another was written for it (`kept`), the work it is another copy of, the fields typed that cannot be set, and the problem that keeps it from being saved, a key's with the work that has it (`by`). */
type Answered = { entry?: string; fields?: Record<Name, string>; who?: 'author' | 'editor'; fixed?: string; kept?: boolean; held?: Held | null; unset?: Name[]; problem?: string; by?: Held };
export type Held = { id: string; key: string; by: string };

class Details {
	/** The work being corrected; null while the form is closed. */
	work = $state<string | null>(null);
	entry = $state('');
	fields = $state<Record<Name, string>>({ title: '', people: '', year: '', arxiv: '', doi: '', key: '' });
	/** What `loom serve` last said of it. */
	now = $state.raw<Answered>({});
	/** The number a look-up is under way of, or that Save is. */
	busy = $state<'' | 'arxiv' | 'doi' | 'save'>('');
	/** How the last look-up ended, by `loom serve`'s code, and where it asked. */
	looked = $state<{ state: string; kind: 'arxiv' | 'doi' } | null>(null);
	/** Whether the person is asked to let what they changed go, and the work whose form opens once they do, from which control. */
	leaving = $state<{ to?: [string, HTMLElement | null | undefined] } | null>(null);
	/** What was typed in the fields and is not in the entry yet. */
	#typed = $state<Partial<Record<Name, string>>>({});
	/** What was typed in the fields since a look-up was asked for, which what it gives does not replace; and that, until the form has it. */
	#since: Partial<Record<Name, string>> = {};
	#over = '';
	/** The entry as the form opened with it, and as last answered. */
	#first = $state('');
	#was = '';
	/** Where the person is typing, and the control the form was opened from, which has the focus back. */
	#in: Name | 'entry' | '' = '';
	#from: HTMLElement | null | undefined;
	#timer: ReturnType<typeof setTimeout> | undefined;
	/** Counts what is asked, so that only the last is heard. */
	#turn = 0;

	get changed(): boolean {
		return this.entry !== this.#first || Object.keys(this.#typed).length > 0;
	}

	/** Open the form on work `id`, from the control `from`, once the person lets go of what another holds. */
	async edit(id: string, from?: HTMLElement | null): Promise<void> {
		if (this.work === id) return;
		if (this.work && this.changed) return void (this.leaving = { to: [id, from] });
		this.#shut();
		const entry = shelf.work(id)?.entry ?? '';
		const turn = ++this.#turn;
		const got = await send('/api/library/details', { work: id, entry });
		if (turn !== this.#turn) return;
		this.#hear(got.ok ? (got.body as Answered) : { problem: 'serve' });
		[this.work, this.entry, this.#first, this.#from] = [id, this.now.entry ?? entry, this.now.entry ?? entry, from];
	}

	type(name: Name | 'entry', value: string): void {
		this.#in = name;
		if (name === 'entry') this.entry = value;
		else this.fields[name] = this.#typed[name] = this.#since[name] = value;
		[this.looked, this.leaving] = [null, null];
		clearTimeout(this.#timer);
		this.#turn += 1;
		this.#timer = setTimeout(() => void this.#ask(), 200);
	}

	/** The field the person leaves takes what was answered, as a link pasted becomes its number. */
	left(): void {
		this.#in = '';
		if (this.changed && this.busy !== 'save') void this.#ask();
	}

	/** Set what a look-up gave and then what was typed in the entry; false where that was not answered, or the entry does not read. */
	async #ask(): Promise<boolean> {
		clearTimeout(this.#timer);
		const turn = ++this.#turn;
		const over = this.#over;
		const said = over ? { ...this.#since, ...this.#typed } : { ...this.#typed };
		const got = await send('/api/library/details', { work: this.work, entry: this.entry, was: this.#was, said, over });
		if (turn !== this.#turn) return false;
		this.#hear(got.ok ? (got.body as Answered) : { problem: got.status ? 'refused' : 'serve' }, !!over || Object.keys(said).length > 0);
		return !!this.now.entry;
	}

	#hear(now: Answered, set = false): void {
		if (!now.entry || !now.fields) return void (this.now = { ...this.now, entry: undefined, held: null, problem: now.problem });
		this.now = now;
		this.#was = now.entry;
		this.#over = '';
		const unset = now.unset ?? [];
		this.#typed = Object.fromEntries(Object.entries(this.#typed).filter(([name]) => unset.includes(name as Name)));
		if (set || this.#in !== 'entry') this.entry = now.entry;
		for (const name of Object.keys(now.fields) as Name[]) if (name !== this.#in && !unset.includes(name)) this.fields[name] = now.fields[name];
	}

	/** Fill the form with what arXiv or doi.org says of the number in `name`, but for what is typed meanwhile. */
	async lookUp(name: 'arxiv' | 'doi'): Promise<void> {
		if (this.busy || !this.fields[name].trim()) return;
		[this.busy, this.looked, this.#since] = [name, null, {}];
		const [work, value] = [this.work, this.fields[name]];
		const kind = /10\.48550\/arxiv\./i.test(value) ? 'arxiv' : name;
		const got = await send('/api/library/lookup', { kind, values: [value] });
		if (work !== this.work) return;
		const [row] = (got.body.rows ?? []) as { state: string; entry?: string }[];
		this.busy = '';
		if (row?.entry) {
			this.#over = row.entry;
			await this.#ask();
		}
		if (work === this.work && !this.#over) this.looked = { kind, state: got.status === 409 ? 'bad' : got.status ? (row?.state ?? 'unanswered') : 'serve' };
	}

	/** Write what the form holds; where it cannot be, the form stays and says why, as it does where only a key that stays was written anew. */
	async save(): Promise<void> {
		if (this.busy || !this.work) return;
		[this.busy, this.#in, this.leaving] = ['save', '', null];
		if ((await this.#ask()) && !this.now.problem && !(this.now.kept && !this.changed)) {
			const got = this.changed ? await shelf.correct(this.work, this.entry) : null;
			if (!got || (got.ok && !got.body.problem)) return this.#shut();
			this.now = { ...this.now, ...(got.ok ? got.body : { problem: got.status ? 'refused' : 'serve' }) };
		}
		this.busy = '';
	}

	/** Close the form, asking first where the person changed something. */
	leave(): void {
		if (this.changed) this.leaving = {};
		else this.#shut();
	}
	discard(): void {
		const to = this.leaving?.to;
		this.#shut();
		if (to) void this.edit(...to);
	}

	#shut(): void {
		clearTimeout(this.#timer);
		this.#turn += 1;
		const from = this.#from;
		queueMicrotask(() => (from?.focus({ preventScroll: true }), hovercards.disarm()));
		[this.work, this.busy, this.looked, this.leaving, this.#typed, this.#in, this.#over, this.#from] = [null, '', null, null, {}, '', '', null];
	}
}

export const details = new Details();
