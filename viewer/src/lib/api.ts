// What `loom serve` says of its document, and following it as it changes.

/** How a compile ended: TeX's own message, with the file and line it stopped at, where it failed. */
export type Last = { ok: boolean; seconds: number; message: string; file: string | null; line: number | null };

/** `/api/state`: the document, whether it compiles now, how the last compile ended, and the version of the last good PDF. */
export type State = { version: number; document: string; compiling: boolean; pdf: number | null; last: Last | null };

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
