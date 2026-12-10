// The scan of the person's folder of PDFs, run by `loom serve` in the background (`/api/library/scan`): started from the Library's column or from Settings › Library, followed every quarter second while it runs, and its one message, the same in both places, until the next scan.

import { send } from './api';
import { mine } from './mine.svelte';
import { library as words } from './words/library';

/** What the last scan said: its counts, or a refusal by its code. */
export type Said = { folder?: string; files?: number; read?: number; pdfs?: number; proposed?: number; missing?: number; error?: string; message?: string };
type Job = { running: boolean; seen: number; total: number; said: Said | null };

const WAIT = 250;

class Scan {
	job = $state<Job | null>(null);
	/** Whether the request to start one has not been answered yet. */
	asking = $state(false);

	/** Whether a scan runs now. */
	get running(): boolean {
		return this.asking || !!this.job?.running;
	}

	/** The one message: while it runs, how far it is; then what it found, or why it did not run; '' before the first. */
	get message(): string {
		const j = this.job;
		if (this.asking || j?.running) return words.scan.running(j?.seen ?? 0, j?.total ?? 0);
		return j?.said ? words.scan.said(j.said, mine.settings.library.folder) : '';
	}

	/** Read how the scan stands, as a page opened while one runs or after one ran finds it. */
	async load(): Promise<void> {
		const got = await this.#read();
		if (got && !this.#following) this.job = got;
		await this.#follow();
	}

	/** Start a scan, or follow the one that runs already, until it ends. */
	async start(): Promise<void> {
		if (this.running) return;
		this.asking = true;
		const answer = await send('/api/library/scan', {});
		this.asking = false;
		this.job = answer.status ? (answer.body as unknown as Job) : GONE;
		await this.#follow();
	}

	#following = false;

	async #follow(): Promise<void> {
		if (this.#following) return;
		this.#following = true;
		while (this.job?.running) {
			await new Promise((done) => setTimeout(done, WAIT));
			this.job = (await this.#read()) ?? GONE;
		}
		this.#following = false;
	}

	/** How `loom serve` says the scan stands; null where it does not answer so. */
	async #read(): Promise<Job | null> {
		const res = await fetch('/api/library/scan', { cache: 'no-store' }).catch(() => null);
		const got = res?.ok ? await res.json().catch(() => null) : null;
		return got && typeof got.running === 'boolean' ? (got as Job) : null;
	}
}

/** A scan whose server stopped answering. */
const GONE: Job = { running: false, seen: 0, total: 0, said: { error: 'unanswered' } };

export const scan = new Scan();
