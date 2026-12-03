import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Review against a stand-in for `loom serve` (`stand-in.ts`) that keeps what waits and closes or reopens it as the viewer's POSTs ask: one list, stated whole before it is broken down, filtered from the column, each item opened in place and decided where it stands, every act a POST from the page; and Docs drawing what Review decided.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const T = '2026-12-02T10:00:00+00:00';
const TEXT = 'Let \\(X\\) be a stack over a field, and let \\(G\\) act on it.';
const at = (words: string): [number, number] => [TEXT.indexOf(words), TEXT.indexOf(words) + words.length];
const where = { head: 'Lemma 1', text: TEXT, file: 'draft.tex', lines: [4, 6] };

type Item = Record<string, unknown> & { kind: string; id: string };

/** What waits, in the paper's order, as `/api/waiting` lists it. */
function items(): Item[] {
	return [
		{ kind: 'note', id: 'n-aaaaaaaa', state: 'placed', by: 'agent', time: T, span: at('a stack'), quote: 'a stack', now: 'a stack', body: '**Question.** Which stack?', ...where },
		{ kind: 'suggestion', id: 's-aaaaaaaa', record: 's-aaaaaaaa', state: 'placed', by: 'agent', time: T, span: at('a field'), old: 'a field', new: 'a field \\(k\\)', body: 'Name it.', now: 'a field', ...where },
		{ kind: 'suggestion', id: 's-bbbbbbbb', record: 's-bbbbbbbb', state: 'stale', by: 'agent', time: T, span: null, old: 'over k', new: 'over \\(k\\)', body: '', ...where },
		{ kind: 'check', id: 'c-aaaaaaaa', state: 'stale', time: T, result: 2, head: 'Theorem 2', text: 'Every \\(X\\) has a point.', span: null, proofs: ['By Lemma 1.'], file: 'draft.tex', lines: [10, 14], changed: ['Lemma 1, which it uses, changed'], gaps: [] },
		{ kind: 'gap', id: 'draft.tex:20', state: 'blocked', time: null, result: 3, head: 'Lemma 3', text: 'A gap.', span: null, proofs: [], file: 'draft.tex', lines: [20, 22], changed: [], gaps: [{ file: 'draft.tex', line: 21, text: 'fill' }] },
		{ kind: 'check', id: 'c-bbbbbbbb', state: 'lost', time: T, head: '', text: '', span: null, file: '', lines: null, gone: { env: 'remark', label: '' } }
	];
}

/** The stand-in's list, its records for Docs, and the POSTs the viewer sent, by path; each POST closes, reopens or turns an item as `loom serve` would, and moves the records' version on. */
async function waiting(page: Page, server: { next: (change: object) => void }) {
	let list = items();
	const closed = new Map<string, Item>();
	const sent: Record<string, Record<string, unknown>[]> = {};
	let records = 1;
	const notes = () => list.filter((i) => i.kind === 'note').map((i) => ({ ...i, result: 1, boxes: [[1, 72, 590, 300, 640]] }));
	const edits = () => list.filter((i) => i.kind === 'suggestion' || i.kind === 'task').map((i) => ({ ...i, id: i.record, result: 1, boxes: i.state === 'placed' ? [[1, 72, 540, 300, 560]] : [], task: i.kind === 'task' ? i.id : null }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdf: 1, items: list } }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: notes(), suggestions: edits(), checks: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{resolve,reopen,discard,redo,drop,keep,undo,checks}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		(sent[path] ??= []).push(body);
		const id = String(body.id ?? `c-aaaaaaaa`);
		const i = list.findIndex((x) => x.id === id || x.record === id);
		if (path === '/api/reopen' || path === '/api/undo') {
			list = items().filter((x) => x.id === id || list.some((y) => y.id === x.id));
		} else if (path === '/api/redo') list[i] = { ...list[i], kind: 'task', id: 't-aaaaaaaa' };
		else if (path === '/api/drop') list[i] = { ...list[i], kind: 'suggestion', id: String(list[i].record) };
		else if (i >= 0) closed.set(id, list.splice(i, 1)[0]);
		server.next({ records: ++records });
		return route.fulfill({ status: path === '/api/redo' || path === '/api/checks' ? 201 : 200, json: path === '/api/redo' ? { id: 't-aaaaaaaa' } : {} });
	});
	return sent;
}

const row = (page: Page, id: string) => page.locator(`.item[data-id="${id}"]`);

test('Review is one list stated whole first, filtered from its column, each item opened in place', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma, theorem] } });
	await waiting(page, server);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const views = page.getByRole('navigation', { name: 'Views' });
	await views.getByRole('button', { name: 'Review', exact: true }).hover();
	await expect(page.getByRole('tooltip')).toContainText('One list of what waits for your decision');
	await views.getByRole('button', { name: 'Review', exact: true }).click();

	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 2 suggested edits, 1 note, 2 checks and 1 gap.');
	await expect(review.locator('.item')).toHaveCount(6);
	expect(await review.locator('.item').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id))).toEqual(items().map((i) => i.id));
	await expect(row(page, 'n-aaaaaaaa')).toContainText('Note · agent');
	await expect(row(page, 'n-aaaaaaaa').locator('.gist strong')).toHaveText('Question.');
	await expect(row(page, 's-bbbbbbbb')).toContainText('its words changed');
	await expect(row(page, 'c-bbbbbbbb')).toContainText('A remark no longer in the document');

	// the column's queues: the catch-all first, then by name, each with what it holds
	const queues = page.getByRole('region', { name: 'Waiting' });
	const names = await queues.getByRole('button').evaluateAll((els) => els.map((e) => e.textContent));
	expect(names).toEqual(['Everything to decide6', 'Checks to redo or discard2', 'Gaps to fill1', 'Notes to resolve1', 'Suggestions to keep or discard2', 'Tasks for the agent0']);
	await queues.getByRole('button', { name: /Checks to redo/ }).click();
	await expect(review.locator('.item')).toHaveCount(2);
	await expect(review.locator('.only')).toHaveText('Showing checks to redo or discard.');
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 2 suggested edits, 1 note, 2 checks and 1 gap.');
	await queues.getByRole('button', { name: /Everything/ }).click();
	await expect(review.locator('.item')).toHaveCount(6);

	// opened in place: the statement typeset from source, the note's words marked, and nothing switches view
	const fold = row(page, 'n-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' });
	const box = (await fold.boundingBox())!;
	expect(box.width).toBeGreaterThanOrEqual(28);
	expect(box.height).toBeGreaterThanOrEqual(28);
	await fold.click();
	const source = row(page, 'n-aaaaaaaa').locator('.source');
	await expect(source.locator('mark')).toHaveText('a stack');
	await expect(source.locator('mjx-container').first()).toBeAttached();
	await expect(row(page, 'n-aaaaaaaa')).toContainText('draft.tex, lines 4–6');
	await row(page, 's-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row(page, 's-aaaaaaaa').locator('.source del')).toHaveText('a field');
	await expect(row(page, 's-aaaaaaaa').locator('.source ins mjx-container')).toBeAttached();
	await expect(source).not.toBeAttached(); // one item open at a time
	await expect(views.locator('[aria-current="page"]')).toHaveText('Review');
	await expect(page.locator('body')).not.toContainText(/verif|standing/i);
	expect(errors).toEqual([]);
});

test('each act is a POST from the page, its row staying where it stood with the act that takes it back, and Docs draws what was decided', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma, theorem] } });
	const sent = await waiting(page, server);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.note')).toHaveCount(1);
	const views = page.getByRole('navigation', { name: 'Views' });
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	const act = (id: string, name: string) => row(page, id).getByRole('button', { name, exact: true }).click();

	await act('n-aaaaaaaa', 'Resolve');
	await expect(row(page, 'n-aaaaaaaa')).toContainText('Resolved.');
	expect(sent['/api/resolve']).toEqual([{ id: 'n-aaaaaaaa' }]);
	await expect(page.locator('.whole')).toHaveText('Waiting for you: 2 suggested edits, 2 checks and 1 gap.');
	await act('n-aaaaaaaa', 'Reopen');
	expect(sent['/api/reopen']).toEqual([{ id: 'n-aaaaaaaa' }]);
	await expect(row(page, 'n-aaaaaaaa').getByRole('button', { name: 'Resolve' })).toBeVisible();

	await act('s-aaaaaaaa', 'Keep');
	await expect(row(page, 's-aaaaaaaa')).toContainText('Kept in the source.');
	await act('s-aaaaaaaa', 'Undo');
	expect([sent['/api/keep'], sent['/api/undo']]).toEqual([[{ id: 's-aaaaaaaa' }], [{ id: 's-aaaaaaaa' }]]);
	await act('s-aaaaaaaa', 'Discard');
	await expect(row(page, 's-aaaaaaaa')).toContainText('Discarded.');
	await act('s-aaaaaaaa', 'Undo');
	expect(sent['/api/reopen']).toEqual([{ id: 'n-aaaaaaaa' }, { id: 's-aaaaaaaa' }]);

	// a stale edit is asked of an agent, its row becoming the task in the same place, and the task dropped
	await act('s-bbbbbbbb', 'Ask an agent to redo');
	expect(sent['/api/redo']).toEqual([{ id: 's-bbbbbbbb' }]);
	await expect(row(page, 't-aaaaaaaa')).toContainText('Asked of an agent');
	await expect(page.locator('.whole')).toHaveText(/Waiting for an agent: 1 edit to redo\.$/);
	expect(await page.locator('.item').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id))).toContain('t-aaaaaaaa');
	await act('t-aaaaaaaa', 'Drop');
	expect(sent['/api/drop']).toEqual([{ id: 't-aaaaaaaa' }]);
	await expect(row(page, 's-bbbbbbbb').getByRole('button', { name: 'Ask an agent to redo' })).toBeVisible();

	// a stale check is checked again only once opened, its statement shown; a lost one is discarded
	await expect(row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Check again' })).toHaveCount(0);
	await row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row(page, 'c-aaaaaaaa').locator('.source')).toHaveCount(2);
	await act('c-aaaaaaaa', 'Check again');
	expect(sent['/api/checks']).toEqual([{ v: 1, result: 2 }]);
	await expect(row(page, 'c-aaaaaaaa')).toContainText('Checked.');
	await act('c-bbbbbbbb', 'Discard');
	expect(sent['/api/discard']).toEqual([{ id: 's-aaaaaaaa' }, { id: 'c-bbbbbbbb' }]);
	await expect(row(page, 'c-bbbbbbbb')).toContainText('Discarded.');
	await expect(row(page, 'c-bbbbbbbb').locator('.acts button')).toHaveCount(0); // a discarded check is not taken back

	// resolved in Review, the note's mark is gone from Docs at once; the stale card there asks an agent too
	await act('n-aaaaaaaa', 'Resolve');
	await views.getByRole('button', { name: 'Docs', exact: true }).click();
	await expect(page.locator('.page[data-page="1"] .mark.note')).toHaveCount(0);
	const card = page.locator('.card[data-record="s-bbbbbbbb"]');
	await card.getByRole('button', { name: 'Ask an agent to redo' }).click();
	await expect(card).toContainText('an agent is asked to redo it');
	expect(sent['/api/redo']).toEqual([{ id: 's-bbbbbbbb' }, { id: 's-bbbbbbbb' }]);
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	await expect(row(page, 'n-aaaaaaaa')).toHaveCount(0); // a row acted on stays only until Review is left
	expect(errors).toEqual([]);
});
