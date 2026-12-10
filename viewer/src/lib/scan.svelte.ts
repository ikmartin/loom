// The scan of the person's folder of PDFs, run by `loom serve` in the background (`/api/library/scan`): started from the Library's column or from Settings › Library, followed every quarter second while it runs, and its one message, the same in both places, until the folder's field changes or the next scan. The scan writes nothing to the quilt, so Review reads its list again when one ends (`ended`).

import { send } from './api';
import { mine } from './mine.svelte';
import { library as words } from './words/library';

/** What the last scan said: its counts, or a refusal by its code. */
export type Said = { folder?: string; files?: number; read?: number; pdfs?: number; proposed?: number; missing?: number; error?: string; message?: string };
type Job = { running: boolean; phase?: string; seen: number; total: number; said: Said | null };

const WAIT = 250;

class Scan {
	job = $state<Job | null>(null);
	/** Whether the request to start one has not been answered yet. */
	asking = $state(false);
	/** How many scans this page saw end, for Review to read its list again on. */
	ended = $state(0);
	/** Whether the message is this page's: a scan it started or found running, not one it found ended. */
	ours = $state(false);

	/** Whether a scan runs now. */
	get running(): boolean {
		return this.asking || !!this.job?.running;
	}

	/** The one message: while it runs, how far it is; then what it found, or why it did not run; '' before the first this page saw. */
	get message(): string {
		const j = this.job;
		if (this.asking || j?.running) return words.scan.running(j?.phase ?? '', j?.seen ?? 0, j?.total ?? 0);
		return j?.said && this.ours ? words.scan.said(j.said, mine.settings.library.folder) : '';
	}

	/** Let the last message go, as the folder it named is changed. */
	forget(): void {
		if (!this.running) this.ours = false;
	}

	/** Read how the scan stands, following one that runs. */
	async load(): Promise<void> {
		const got = await this.#read();
		if (got && !this.#following) this.job = got;
		if (got?.running) this.ours = true;
		await this.#follow();
	}

	/** Start a scan, or follow the one that runs already, until it ends. */
	async start(): Promise<void> {
		if (this.running) return;
		this.asking = this.ours = true;
		const answer = await send('/api/library/scan', {});
		this.asking = false;
		this.job = answer.status ? (answer.body as unknown as Job) : GONE;
		if (this.job.running) await this.#follow();
		else this.ended += 1;
	}

	#following = false;

	async #follow(): Promise<void> {
		if (this.#following || !this.job?.running) return;
		this.#following = true;
		while (this.job?.running) {
			await new Promise((done) => setTimeout(done, WAIT));
			this.job = (await this.#read()) ?? GONE;
		}
		this.#following = false;
		this.ended += 1;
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
