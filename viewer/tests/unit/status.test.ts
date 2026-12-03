import { describe, expect, it, vi } from 'vitest';
import { follow, type State } from '../../src/lib/api';
import { statusOf, stoppedAt } from '../../src/lib/status';

const ok: State = { version: 3, document: 'draft.tex', compiling: false, pdf: 1, last: { ok: true, seconds: 2, message: '', file: null, line: null } };
const broken: State = { ...ok, last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'draft.tex', line: 12 } };

describe('the pane head', () => {
	it('says nothing of a PDF that is the document as last saved, but quietly what loom supplies that the paper does not define', () => {
		expect(statusOf(ok, true)).toEqual({ tone: 'current', words: '' });
		expect(statusOf(ok, true, ['lean'])).toEqual({ tone: 'current', words: 'loom supplies \\lean, which this paper does not define; elsewhere it will not compile' });
		expect(statusOf(ok, true, ['lean', 'uses']).words).toMatch(/^loom supplies \\lean and \\uses, which/);
		expect(statusOf(broken, true, ['lean']).words).toBe('did not compile; showing the last good PDF');
	});

	it('says a compile is running, or one failed', () => {
		expect(statusOf({ ...broken, compiling: true }, true).words).toBe('compiling');
		expect(statusOf(broken, true)).toEqual({ tone: 'failed', words: 'did not compile; showing the last good PDF' });
		expect(statusOf({ ...broken, pdf: null }, false).words).toBe('did not compile');
		expect(statusOf(null, false).words).toBe('connecting');
		expect(statusOf({ ...ok, pdf: null, last: null }, false).words).toBe('waiting for the first compile');
	});

	it('says nothing of a compile in a quilt without a document, which has none', () => {
		expect(statusOf({ ...ok, document: null, pdf: null, last: null }, false)).toEqual({ tone: 'current', words: '' });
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
		const answers: (State | 'fail')[] = [ok, { ...ok, version: 4 }, 'fail', { ...ok, version: 1 }];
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
		await follow((s) => told.push(s?.version ?? null), stop.signal, get as unknown as typeof fetch, 1);
		expect(told).toEqual([3, 4, null, 1]);
		expect(asked).toEqual(['/api/state', '/api/state?since=3', '/api/state?since=4', '/api/state', '/api/state?since=1']);
	});
});
