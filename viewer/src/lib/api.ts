// What `loom serve` says of its document, and following it as it changes.

/** How a compile ended: TeX's own message, with the file and line it stopped at, where it failed. */
export type Last = { ok: boolean; seconds: number; message: string; file: string | null; line: number | null };

/** `/api/state`: the document, whether it compiles now, how the last compile ended, the version of the last good PDF and that of the quilt's list of files. */
export type State = { version: number; document: string; compiling: boolean; pdf: number | null; files?: number; last: Last | null };

/** A point on a PDF page: the page counted from 1, then PDF points from its lower left. */
export type Point = { page: number; x: number; y: number };

/** A result as TeX placed it: what its head prints, its labels and source lines, its head's baseline (`start`) and where it ends (`stop`). */
export type Result = {
	id: number;
	env: string;
	printed: string;
	number: string;
	note: string;
	labels: string[];
	file: string;
	lines: [number, number | null];
	start: Point;
	stop: Point | null;
};

/** The text block in PDF points: the paper's height, the block's left edge and width, its top edge measured down from the paper's, and its height. */
export type Block = { paper: number; left: number; width: number; top: number; height: number };

/** `/api/report`: the results of one PDF as TeX placed them. */
export type Report = { block: Block | null; results: Result[] };

/** The report of PDF `version`; throws once a newer compile has replaced it, as the server then answers 409. */
export async function report(version: number, get: typeof fetch = fetch): Promise<Report> {
	const res = await get(`/api/report?v=${version}`, { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Report;
}

/**
 * Hand `told` each state of the server as it changes, until `signal` aborts: each request asks for a state newer than the last one, which the server answers as soon as there is one. A request that fails is told as null, and the next waits `retry` ms and asks for the state as it is.
 */
export async function follow(
	told: (state: State | null) => void,
	signal: AbortSignal,
	get: typeof fetch = fetch,
	retry = 1000
): Promise<void> {
	let since: number | null = null;
	while (!signal.aborted) {
		try {
			const res = await get(since === null ? '/api/state' : `/api/state?since=${since}`, { signal, cache: 'no-store' });
			if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
			const state = (await res.json()) as State;
			since = state.version;
			told(state);
		} catch {
			if (signal.aborted) return;
			since = null;
			told(null);
			await new Promise((done) => setTimeout(done, retry));
		}
	}
}

/** How the viewer opens a file of the quilt: as the document's PDF, in loom's reader, in its own application, or not yet. */
export type Opens = 'document' | 'pdf' | 'app' | null;

/** `/api/files`: the quilt's name, its document, and each file it lists with how it opens. */
export type Listing = { quilt: string; document: string; files: { path: string; opens: Opens }[] };

/** The quilt's files as `loom serve` lists them. */
export async function listing(get: typeof fetch = fetch): Promise<Listing> {
	const res = await get('/api/files', { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Listing;
}

/** Where a PDF of the quilt is served. */
export function fileUrl(path: string): string {
	return `/api/file?path=${encodeURIComponent(path)}`;
}

/** Ask `loom serve` to open the quilt's file `path` in its own application: null once it has, else the server's reason (`no-such-file`, `not-openable`, `unsupported`, or why it did not start). */
export async function openInApp(path: string, get: typeof fetch = fetch): Promise<string | null> {
	try {
		const res = await get('/api/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }) });
		if (res.ok) return null;
		return ((await res.json()) as { error?: string }).error ?? 'did-not-start';
	} catch {
		return 'did-not-start';
	}
}
