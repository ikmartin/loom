import { describe, expect, it, vi } from 'vitest';
import { follow, type Doc, type State } from '../../src/lib/api';
import { statusOf, stoppedAt } from '../../src/lib/status';

const state: State = { version: 3, quilt: 'a', docs: {} };
const ok: Doc = { compiling: false, pdf: 1, review: 1, gone: null, last: { ok: true, seconds: 2, message: '', file: null, line: null } };
const broken: Doc = { ...ok, last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'draft.tex', line: 12 } };

describe('the pane head', () => {
	it('says nothing of a PDF that is the document as last saved, but quietly what loom supplies that the paper does not define', () => {
		expect(statusOf(true, ok, true)).toEqual({ tone: 'current', words: '' });
		expect(statusOf(true, ok, true, ['lean'])).toEqual({ tone: 'current', words: 'loom supplies \\lean, which this paper does not define; elsewhere it will not compile' });
		expect(statusOf(true, ok, true, ['lean', 'uses']).words).toMatch(/^loom supplies \\lean and \\uses, which/);
		expect(statusOf(true, broken, true, ['lean']).words).toBe('did not compile; showing the last good PDF');
	});

	it('says a compile is running, or one failed', () => {
		expect(statusOf(true, { ...broken, compiling: true }, true).words).toBe('compiling');
		expect(statusOf(true, broken, true)).toEqual({ tone: 'failed', words: 'did not compile; showing the last good PDF' });
		expect(statusOf(true, { ...broken, pdf: null }, false).words).toBe('did not compile');
		expect(statusOf(false, null, false).words).toBe('connecting');
		expect(statusOf(true, { ...ok, pdf: null, last: null }, false).words).toBe('waiting for the first compile');
	});

	it('says a document just opened waits for its first compile, and one gone is gone, whatever its last compile said', () => {
		expect(statusOf(true, null, false).words).toBe('waiting for the first compile');
		expect(statusOf(true, { ...ok, pdf: null, gone: 'missing', last: null }, true)).toEqual({ tone: 'failed', words: 'no longer in the quilt' });
		expect(statusOf(true, { ...broken, gone: 'not-document' }, true).words).toBe('no longer a document');
	});

	it('names where a failed compile stopped in the reader’s words', () => {
		expect(stoppedAt('draft.tex', 12)).toBe('draft.tex, line 12');
		expect(stoppedAt('amsmath.sty', null)).toBe('amsmath.sty');
		expect(stoppedAt(null, null)).toBe('');
	});
});

describe('following the server', () => {
	it('asks each time for a state newer than the last, and tells a failure as null before asking afresh', async () => {
		const asked: string[] = [];
		const answers: (State | 'fail')[] = [state, { ...state, version: 4 }, 'fail', { ...state, version: 1 }];
		const stop = new AbortController();
		const told: (number | null)[] = [];
		const get = vi.fn(async (url: string) => {
			asked.push(url);
			const next = answers.shift();
			if (next === undefined) {
				stop.abort();
				throw new Error('aborted');
			}
			if (next === 'fail') throw new Error('refused');
			return new Response(JSON.stringify(next));
		});
		follow((s) => told.push(s?.version ?? null), stop.signal, get as unknown as typeof fetch, 1);
		await vi.waitFor(() => expect(stop.signal.aborted).toBe(true));
		expect(told).toEqual([3, 4, null, 1]);
		expect(asked).toEqual(['/api/state', '/api/state?since=3', '/api/state?since=4', '/api/state', '/api/state?since=1']);
	});

	it('says at once which documents are open and which is on screen, and with each request after it, newer each time, without taking the request it let go for a failure', async () => {
		const asked: URLSearchParams[] = [];
		const stop = new AbortController();
		const told: (number | null)[] = [];
		const get = vi.fn((url: string, { signal }: RequestInit) => {
			asked.push(new URL(url, 'http://here').searchParams);
			if (asked.length === 1) return Promise.resolve(new Response(JSON.stringify(state)));
			return new Promise<Response>((_, refuse) => signal?.addEventListener('abort', () => refuse(new Error('aborted'))));
		});
		const attend = follow((s) => told.push(s?.version ?? null), stop.signal, get as unknown as typeof fetch, 1);
		await vi.waitFor(() => expect(asked).toHaveLength(2));
		attend(['a.tex', 'b.tex'], ['b.tex']);
		await vi.waitFor(() => expect(asked).toHaveLength(3));
		attend([], []);
		await vi.waitFor(() => expect(asked).toHaveLength(4));
		stop.abort();
		expect(asked.map((q) => [q.get('since'), q.getAll('open'), q.getAll('shown')])).toEqual([[null, [], []], ['3', [], []], ['3', ['a.tex', 'b.tex'], ['b.tex']], ['3', [], []]]);
		expect(asked[2].get('viewer')).toBe(asked[3].get('viewer'));
		expect(Number(asked[3].get('said'))).toBeGreaterThan(Number(asked[2].get('said')));
		expect(told).toEqual([3]);
	});
});
