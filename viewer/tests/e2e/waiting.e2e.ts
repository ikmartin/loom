import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// Review against a stand-in for `loom serve` (`stand-in.ts`) that keeps what waits and closes, reopens or turns an item as the viewer's POSTs ask: one list, stated whole before it is broken down, filtered from the column as mark 7 lays it out, each item opened in place and decided where it stands, every act a POST from the page, rows that never move under the pointer, a Decided queue to take any of it back, and Docs drawing what Review decided.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['stack'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem], printed: { refs: { stack: '1' }, heads: { stack: 'Lemma 1' }, cites: { rom: 'Rom05' } } };
const T = '2026-12-02T10:00:00+00:00';
const TEXT = 'Let \\(X\\) be a stack over a field, and let \\(G\\) act on it \\cite{rom}.';
const at = (words: string): [number, number] => [TEXT.indexOf(words), TEXT.indexOf(words) + words.length];
const where = { head: 'Lemma 1', text: TEXT, file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };

type Item = Record<string, unknown> & { kind: string; id: string };

/** What waits, in the paper's order, as `/api/waiting` lists it. */
function items(): Item[] {
	return [
		{ kind: 'comment', id: 'm-aaaaaaaa', state: 'placed', by: 'agent', time: T, span: at('a stack'), quote: 'a stack', now: 'a stack', body: '**Question.** Which stack? The rest of a long note, read whole once opened.', ...where },
		{ kind: 'suggestion', id: 's-aaaaaaaa', record: 's-aaaaaaaa', state: 'placed', by: 'agent', time: T, span: at('a field'), old: 'a field', new: 'a field \\(k\\)', body: 'Name it, as in Lemma~\\ref{stack}.', now: 'a field', ...where },
		{ kind: 'suggestion', id: 's-bbbbbbbb', record: 's-bbbbbbbb', state: 'stale', by: 'agent', time: T, span: null, old: 'over k', new: 'over \\(k\\)', body: '', made: false, ...where },
		{ kind: 'suggestion', id: 's-cccccccc', record: 's-cccccccc', state: 'stale', by: 'agent', time: T, span: null, old: 'e_T(E_0)', new: 'e_T(E^0)', body: '', made: true, ...where },
		{ kind: 'confirmation', id: 'c-aaaaaaaa', state: 'stale', time: T, result: 2, head: 'Theorem 2', text: 'Every \\(X\\) has a point, by Lemma~\\ref{stack}. \\lean{X.point}', span: null, proofs: [], file: 'draft.tex', lines: [10, 14], at: { page: 1, y: 500 }, changed: ['Lemma 1, which it uses, changed'], todos: [], lean: [{ name: 'X.point', said: 'Lean accepted X.point, resting on no axiom (incremental check of 2026-12-02, current)', text: 'theorem point (X : Stack) : Nonempty X', uses: [] }], unready: '', uses: [{ head: 'Lemma 1', text: 'Let \\(X\\) be a scheme.' }], parts: [{ kind: 'result', name: 'Lemma 1', via: '', was: 'Let \\(X\\) be a stack.', now: 'Let \\(X\\) be a scheme.' }] },
		{ kind: 'todo', id: 'draft.tex:20', state: 'blocked', time: null, result: 3, head: 'Lemma 3', text: 'A gap.\\todo{fill this}', span: null, proofs: [], file: 'draft.tex', lines: [20, 22], at: null, changed: [], todos: [{ file: 'draft.tex', line: 21, text: 'fill this' }] },
		{ kind: 'confirmation', id: 'lean:draft.tex:24', state: 'unconfirmed', time: null, result: 4, head: 'Lemma 4', text: 'Every \\(G\\) acts. \\lean{G.acts}', span: null, proofs: [], file: 'draft.tex', lines: [24, 26], at: null, changed: [], todos: [], lean: [{ name: 'G.acts', said: 'no Lean check has read G.acts; loom lean check G.acts reads it', text: '', uses: [] }], unready: 'Lean has not read G.acts as lean/ stands now; ask an agent to run loom lean check, then confirm' }
	];
}

/** The stand-in's list, its records for Docs (409 for a PDF it has replaced), and the POSTs the viewer sent, by path; each POST closes, reopens or turns an item as `loom serve` would, and moves the records' version on. */
async function waiting(page: Page, server: { next: (change: object) => void }) {
	let list = items();
	const decided: Item[] = [];
	const sent: Record<string, Record<string, unknown>[]> = {};
	const state = { records: 1, pdf: 1 };
	const notes = () => list.filter((i) => i.kind === 'comment').map((i) => ({ ...i, result: 1, boxes: [[1, 72, 590, 300, 640]] }));
	const edits = () => list.filter((i) => i.kind === 'suggestion' || i.kind === 'task').map((i) => ({ ...i, id: i.record, result: 1, boxes: i.state === 'placed' ? [[1, 72, 540, 300, 560]] : [], task: i.kind === 'task' ? i.id : null }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits(list, decided, state.pdf, report.printed) }));
	await page.route('**/api/records*', (route: Route) => {
		if (Number(new URL(route.request().url()).searchParams.get('v')) !== state.pdf) return route.fulfill({ status: 409, body: 'a newer PDF replaced it' });
		return route.fulfill({ json: { comments: notes(), suggestions: edits(), confirmations: [], problems: [] } });
	});
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{resolve,delete,reopen,discard,redo,drop,keep,undo,confirm,withdraw}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		(sent[path] ??= []).push(body);
		const id = String(body.id ?? 'c-aaaaaaaa');
		const i = list.findIndex((x) => x.id === id || x.record === id);
		if (path === '/api/reopen' || path === '/api/undo') {
			list = items().filter((x) => x.id === id || list.some((y) => y.id === x.id));
			decided.splice(0, decided.length, ...decided.filter((d) => d.id !== id));
		} else if (path === '/api/redo') list[i] = { ...list[i], kind: 'task', id: 't-aaaaaaaa' };
		else if (path === '/api/drop') list[i] = { ...list[i], kind: 'suggestion', id: String(list[i].record) };
		else if (i >= 0) {
			const [gone] = list.splice(i, 1);
			const done = { '/api/resolve': 'resolved', '/api/delete': 'deleted', '/api/keep': 'kept', '/api/discard': 'discarded', '/api/confirm': 'confirmed' }[path];
			if (done) decided.unshift({ ...gone, done, decided: T, ...(typeof body.new === 'string' ? { edited: body.new } : {}) });
		}
		server.next({ records: ++state.records });
		const made = path === '/api/redo' ? 't-aaaaaaaa' : path === '/api/confirm' ? 'c-cccccccc' : undefined;
		return route.fulfill({ status: made ? 201 : 200, json: made ? { id: made } : {} });
	});
	/** What an agent does meanwhile: the list changed, and the records' version moved on. */
	const change = (how: (now: Item[]) => Item[]) => ((list = how(list)), server.next({ records: ++state.records }));
	return { sent, state, list: () => list, change };
}

const row = (page: Page, id: string) => page.locator(`.item[data-id="${id}"]`);
const top = async (page: Page, id: string) => (await row(page, id).boundingBox())!.y;
/** Press act `name` on row `id` as a hand does, the pointer left on it; where the pointer rests. */
async function press(page: Page, id: string, name: string) {
	const box = (await row(page, id).getByRole('button', { name, exact: true }).boundingBox())!;
	const at = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
	await page.mouse.click(at.x, at.y);
	return at;
}
/** The button the pointer rests on. */
const beneath = (page: Page, at: { x: number; y: number }) => page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest('button')?.querySelector('span:last-child')?.textContent ?? '', at);

async function open(page: Page) {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	// the records of a PDF asked for once the page has drawn a newer one; one asked for while the newer was on its way is refused and dropped, as loom serve does
	const drawn = { pdf: 1 };
	const late: string[] = [];
	page.on('request', (r) => Number(/\/api\/records\?.*v=(\d+)/.exec(r.url())?.[1] ?? drawn.pdf) < drawn.pdf && late.push(r.url()));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'three']) }, { 1: report, 2: report });
	const stand = await waiting(page, server);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	const views = page.getByRole('navigation', { name: 'Views' });
	return { errors, late, drawn, server, stand, views };
}

test('Review is one list stated whole first, filtered from a column laid out as decision 16 has it, each item opened in place', async ({ page }) => {
	const { errors, views } = await open(page);
	await views.getByRole('button', { name: 'Review', exact: true }).hover();
	await expect(page.getByRole('tooltip')).toContainText('One list of what waits for your decision');
	await views.getByRole('button', { name: 'Review', exact: true }).click();

	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 3 suggestions, 1 comment and Lean to confirm on 2 results.');
	expect(await review.locator('.item').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id))).toEqual(items().filter((i) => i.kind !== 'todo').map((i) => i.id));
	await expect(row(page, 'm-aaaaaaaa').locator('.gist strong')).toHaveText('Question.');
	// a comment and a suggestion without a variant read as the page draws them: their kind's word in its plain look
	await expect(row(page, 'm-aaaaaaaa').locator('.kind .look-sample')).toHaveText('Comment');
	await expect(row(page, 'm-aaaaaaaa').locator('.kind .look-sample')).toHaveClass(/look-highlight/);
	await expect(row(page, 's-aaaaaaaa').locator('.kind .look-sample')).toHaveText('Suggestion');
	await expect(row(page, 's-aaaaaaaa').locator('.kind .look-sample')).toHaveClass(/look-underline/);
	await expect(row(page, 's-aaaaaaaa').locator('.gist ins mjx-container')).toBeAttached(); // an insertion: nothing struck
	await expect(row(page, 's-cccccccc')).toContainText('already made');
	await expect(row(page, 's-cccccccc').locator('.acts button')).toHaveText(['Discard']);
	await expect(row(page, 's-bbbbbbbb').locator('.acts button')).toHaveText(['Leave for an agent to redo', 'Discard']);
	await expect(row(page, 'lean:draft.tex:24').locator('.kind')).toHaveText('Lean to confirm');
	await expect(row(page, 'lean:draft.tex:24').locator('.gist')).toHaveText('Its Lean: G.acts');
	await expect(review.locator('mjx-container:not([tabindex="-1"])')).toHaveCount(0); // a formula is no Tab stop, nor a display that scrolls

	// the column: its label, Everything, the kinds that wait for the person by name, a rule, the to-dos in the paper and what waits for an agent, and Decided at its foot, each with a hover card
	const queues = page.getByRole('region', { name: 'Waiting for you' });
	expect(await queues.getByRole('button').evaluateAll((els) => els.map((e) => e.textContent))).toEqual([
		'Everything6',
		'Suggestions to keep or discard3',
		'Comments to answer or resolve1',
		'Lean to confirm2',
		'PDFs to copy0',
		'Works to add0',
		'To-dos in the source1',
		'Waiting for an agent0',
		'Comments for agents0',
		'Decided0'
	]);
	await queues.getByRole('button', { name: /Waiting for an agent/ }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Work you asked of an agent that none has finished. Nothing here needs you.');
	await queues.getByRole('button', { name: /Lean to confirm/ }).click();
	await expect(review.locator('.item')).toHaveCount(2);
	await expect(review.locator('.only')).toHaveText('Showing Lean to confirm.');
	await queues.getByRole('button', { name: /To-dos in the source/ }).click();
	await expect(review.locator('.item')).toHaveCount(1);
	await expect(row(page, 'draft.tex:20')).toContainText('To-do');
	await row(page, 'draft.tex:20').getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row(page, 'draft.tex:20').locator('.source mark.todo')).toHaveText('fill this'); // a \todo marked in place
	await queues.getByRole('button', { name: /Everything/ }).click();

	// a note opens to its whole words first, then what it stands on with its words marked, the gist gone
	const fold = row(page, 'm-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' });
	expect((await fold.boundingBox())!.height).toBeGreaterThanOrEqual(28);
	await fold.click();
	await expect(row(page, 'm-aaaaaaaa').locator('.said-whole')).toContainText('The rest of a long note, read whole once opened.');
	await expect(row(page, 'm-aaaaaaaa').locator('.gist')).toHaveCount(0);
	await expect(row(page, 'm-aaaaaaaa').locator('.source mark')).toHaveText('a stack');
	await expect(row(page, 'm-aaaaaaaa').locator('.source')).toContainText('[Rom05]'); // a citation as the PDF prints it

	// an edit opens to its statement, the old struck and the new in place, its reason with its reference printed
	await row(page, 's-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row(page, 's-aaaaaaaa').locator('.source del')).toHaveText('a field');
	await expect(row(page, 's-aaaaaaaa').locator('.source ins mjx-container')).toBeAttached();
	await expect(row(page, 's-aaaaaaaa')).toContainText('Name it, as in Lemma 1.');

	// a stale confirmation: at rest "Confirm…" opens it, to what was confirmed, what changed, marked, the statement beside its Lean, and the question
	await row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Confirm…' }).click();
	const story = row(page, 'c-aaaaaaaa');
	await expect(story.locator('h3')).toHaveText(['You confirmed the Lean of Theorem 2 on 2026-12-02.', 'What changed since', 'Does its Lean still state what Theorem 2 states?']);
	await expect(story.locator('.source del')).toHaveText('stack.');
	await expect(story.locator('.source ins')).toHaveText('scheme.');
	await expect(story.getByRole('region', { name: 'The paper' })).toContainText('Every');
	await expect(story.getByRole('region', { name: 'The paper' })).toContainText('It uses Lemma 1:');
	await expect(story.locator('.part')).toHaveText(['Lemma 1, which it uses']);
	await expect(story.getByRole('region', { name: 'Lean' }).locator('pre')).toHaveText('theorem point (X : Stack) : Nonempty X');
	await expect(story.getByRole('button', { name: 'Confirm', exact: true })).toBeVisible();
	// an unmade one whose Lean no Lean check has read yet: Confirm waits, saying why
	await row(page, 'lean:draft.tex:24').getByRole('button', { name: 'Confirm…' }).click();
	await expect(row(page, 'lean:draft.tex:24')).toContainText('ask an agent to run loom lean check, then confirm');
	await expect(row(page, 'lean:draft.tex:24').getByRole('button', { name: 'Confirm', exact: true })).toBeDisabled();
	await row(page, 'lean:draft.tex:24').getByRole('button', { name: 'Hide what it stands on' }).click();
	await row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' }).click();

	// see it in draft.tex: the PDF at that place over Review, closed without leaving it
	await story.getByRole('button', { name: 'see it in draft.tex' }).click();
	const glance = page.getByRole('dialog', { name: 'see it in draft.tex' });
	await expect(glance.locator('canvas').first()).toBeAttached();
	await glance.getByRole('button', { name: 'Close' }).click();
	await expect(glance).not.toBeAttached();
	await expect(views.locator('[aria-current="page"]')).toHaveText('Review');

	// j and k move between rows; the sentence stays atop
	await page.locator('body').click({ position: { x: 1300, y: 880 } });
	await page.keyboard.press('j');
	await expect(row(page, 'm-aaaaaaaa').getByRole('button', { name: /what it stands on/ })).toBeFocused();
	await page.keyboard.press('j');
	await expect(row(page, 's-aaaaaaaa').getByRole('button', { name: /what it stands on/ })).toBeFocused();
	await page.keyboard.press('k');
	await expect(row(page, 'm-aaaaaaaa').getByRole('button', { name: /what it stands on/ })).toBeFocused();
	await review.evaluate((el) => (el.scrollTop = 400));
	expect((await review.locator('.whole').boundingBox())!.y).toBeLessThan(40);
	await expect(page.locator('body')).not.toContainText(/verif|standing/i);
	expect(errors).toEqual([]);
});

test('each act is a POST from the page, its row holding still with the act that takes it back, the Decided queue takes any back later, and Docs draws what was decided', async ({ page }) => {
	const { errors, late, drawn, server, stand, views } = await open(page);
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	const act = (id: string, name: string) => row(page, id).getByRole('button', { name, exact: true }).click();
	const { sent } = stand;

	// a row acted on holds still, and so does the one after it
	const y = [await top(page, 'm-aaaaaaaa'), await top(page, 's-aaaaaaaa')];
	await act('m-aaaaaaaa', 'Resolve');
	await expect(row(page, 'm-aaaaaaaa')).toContainText('Resolved.');
	expect([await top(page, 'm-aaaaaaaa'), await top(page, 's-aaaaaaaa')]).toEqual(y);
	expect(sent['/api/resolve']).toEqual([{ id: 'm-aaaaaaaa' }]);
	await expect(page.locator('.whole')).toHaveText('Waiting for you: 3 suggestions and Lean to confirm on 2 results.');
	await act('m-aaaaaaaa', 'Reopen');
	await expect(row(page, 'm-aaaaaaaa').getByRole('button', { name: 'Resolve' })).toBeVisible();

	// Keep, then a recompile, then Undo: the row says it is undone, offers nothing, and holds until the list places it again
	await act('s-aaaaaaaa', 'Keep');
	await expect(row(page, 's-aaaaaaaa')).toContainText('Kept in the source.');
	stand.state.pdf = 2;
	server.next({ pdf: 2, pages: 2 });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	drawn.pdf = 2;
	await act('s-aaaaaaaa', 'Undo');
	await expect(row(page, 's-aaaaaaaa')).toContainText('Undone. It stands here again once the source compiles.');
	await expect(row(page, 's-aaaaaaaa').locator('.acts button')).toHaveCount(0);
	await page.mouse.move(1400, 880); // the pointer off the rows: the list read is shown, the edit back as it was
	await expect(row(page, 's-aaaaaaaa').getByRole('button', { name: 'Keep' })).toBeVisible();
	expect([sent['/api/keep'], sent['/api/undo']]).toEqual([[{ document: 'draft.tex', id: 's-aaaaaaaa' }], [{ id: 's-aaaaaaaa' }]]);

	// a stale edit is left for an agent, its row becoming the task in the same place, the words to tell one said, the sentence atop the list still one line
	const slot = await top(page, 's-bbbbbbbb');
	const header = (await page.locator('.review header').boundingBox())!.height;
	await act('s-bbbbbbbb', 'Leave for an agent to redo');
	expect(sent['/api/redo']).toEqual([{ document: 'draft.tex', id: 's-bbbbbbbb' }]);
	await expect(row(page, 't-aaaaaaaa')).toContainText('Left for an agent to redo');
	await expect(row(page, 's-bbbbbbbb')).toHaveCount(0);
	await expect(page.locator('.whole')).toHaveText(/Waiting for an agent: 1 edit to redo\.$/);
	expect([await top(page, 't-aaaaaaaa'), (await page.locator('.review header').boundingBox())!.height]).toEqual([slot, header]); // the task stands where the edit stood
	await expect(page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Everything/ })).toHaveText('Everything5');
	await row(page, 't-aaaaaaaa').getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row(page, 't-aaaaaaaa')).toContainText('Tell one “do the tasks I left you in loom”');
	await act('t-aaaaaaaa', 'Drop');
	expect(sent['/api/drop']).toEqual([{ id: 't-aaaaaaaa' }]);

	// a stale confirmation made again, then withdrawn: the new confirmation is the one taken back
	await row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Confirm…' }).click();
	await act('c-aaaaaaaa', 'Confirm');
	expect(sent['/api/confirm']).toEqual([{ document: 'draft.tex', v: 2, result: 2 }]);
	await expect(row(page, 'c-aaaaaaaa')).toContainText('Confirmed.');
	await expect(row(page, 'c-aaaaaaaa').locator('.kind')).toHaveText('Your confirmation of its Lean');
	await act('c-aaaaaaaa', 'Withdraw');
	expect(sent['/api/withdraw']).toEqual([{ id: 'c-cccccccc' }]);

	// what was decided, taken back from the column's foot after leaving Review: a comment deleted beside Resolve comes back by Undo
	await act('m-aaaaaaaa', 'Delete');
	await expect(row(page, 'm-aaaaaaaa')).toContainText('Deleted.');
	expect(sent['/api/delete']).toEqual([{ id: 'm-aaaaaaaa' }]);
	await act('s-cccccccc', 'Discard');
	await views.getByRole('button', { name: 'Docs', exact: true }).click();
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(0); // the deleted comment's mark is gone at once
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Decided/ }).click();
	await expect(page.locator('.whole')).toHaveText(/^Decided in the last seven days: \d items, newest first/);
	await expect(row(page, 'm-aaaaaaaa')).toContainText('Deleted.');
	await row(page, 'm-aaaaaaaa').getByRole('button', { name: 'Undo' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Take it back');
	await act('m-aaaaaaaa', 'Undo');
	await expect(row(page, 'm-aaaaaaaa')).toContainText('Taken back.');
	expect(sent['/api/reopen']).toEqual([{ id: 'm-aaaaaaaa' }, { id: 'm-aaaaaaaa' }]);

	// Docs: the stale card, held from its tab, leaves the edit for an agent
	await views.getByRole('button', { name: 'Docs', exact: true }).click();
	const tick = (await page.locator('.mark.stale[data-record="s-bbbbbbbb"]').boundingBox())!;
	await page.mouse.click(tick.x + tick.width / 2, tick.y + tick.height / 2);
	await expect(page.locator('.card[data-record="s-bbbbbbbb"]').getByRole('button')).toHaveText(['', 'Preview', 'Reply', 'Leave for an agent to redo', 'Discard']);
	expect(late).toEqual([]); // no request for the records of a PDF once a newer one is drawn
	expect(errors).toEqual([]);
});

test('a suggestion kept with the person’s edit on its card reads so under Decided, what the agent proposed beside what was kept', async ({ page }) => {
	const { errors, views, stand } = await open(page);
	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').first().boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await card.getByRole('button', { name: 'Edit' }).click();
	await card.getByRole('textbox').fill('a field \\(K\\)');
	await card.getByRole('button', { name: 'Keep' }).click();
	await expect(card).toContainText('Kept in the source, with your edit.');
	expect(stand.sent['/api/keep']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa', new: 'a field \\(K\\)' }]);
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Decided/ }).click();
	const kept = row(page, 's-aaaaaaaa');
	await expect(kept).toContainText('Kept in the source, with your edit.');
	await expect(kept.locator('.gist')).toContainText('Proposed');
	await expect(kept.getByRole('button', { name: 'Undo' })).toBeVisible();
	expect(errors).toEqual([]);
});

test('Review keeps the draft edited on a suggestion card, showing it before and after Keep', async ({ page }) => {
	const { errors, views, stand } = await open(page);
	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').first().boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await card.getByRole('button', { name: 'Edit' }).click();
	await card.getByRole('textbox').fill('an algebraically closed field');
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	const suggestion = row(page, 's-aaaaaaaa');
	await expect(suggestion.locator('.gist')).toContainText('algebraically closed');
	await suggestion.getByRole('button', { name: 'Keep', exact: true }).click();
	expect(stand.sent['/api/keep']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa', new: 'an algebraically closed field' }]);
	await expect(suggestion).toContainText('Kept in the source, with your edit.');
	await expect(suggestion.locator('.gist')).toContainText('algebraically closed');
	await expect(suggestion.locator('.gist')).toContainText('Proposed');
	await suggestion.getByRole('button', { name: 'Undo', exact: true }).click();
	await views.getByRole('button', { name: 'Docs', exact: true }).click();
	const again = (await page.locator('.page[data-page="1"] .mark.suggestion').first().boundingBox())!;
	await page.mouse.click(again.x + again.width / 2, again.y + again.height / 2);
	await card.getByRole('button', { name: 'Edit' }).click();
	await expect(card.getByRole('textbox')).toHaveValue('a field \\(k\\)');
	expect(errors).toEqual([]);
});

test('a row decided beside one decided before the list was read again holds its place with the act taking it back under the pointer, a row the logs moved on from offers nothing, and an opened confirmation is made again from within', async ({ page }) => {
	const { errors, stand, views } = await open(page);
	await views.getByRole('button', { name: 'Review', exact: true }).click();
	const order = () => page.locator('.item').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id));

	// Keep, then the pointer leaves the list and comes back: the edit below is discarded where it stood, Undo under the pointer
	const y = [await top(page, 's-aaaaaaaa'), await top(page, 's-bbbbbbbb')];
	const kept = await press(page, 's-aaaaaaaa', 'Keep');
	await expect(row(page, 's-aaaaaaaa')).toContainText('Kept in the source.');
	expect(await beneath(page, kept)).toBe('Undo');
	await page.mouse.move(1400, 880);
	await expect.poll(() => stand.list().some((i) => i.id === 's-aaaaaaaa')).toBe(false);
	const discarded = await press(page, 's-bbbbbbbb', 'Discard');
	await expect(row(page, 's-bbbbbbbb')).toContainText('Discarded.');
	expect(await beneath(page, discarded)).toBe('Undo');
	expect([await top(page, 's-aaaaaaaa'), await top(page, 's-bbbbbbbb')]).toEqual(y);
	expect((await order()).slice(0, 3)).toEqual(['m-aaaaaaaa', 's-aaaaaaaa', 's-bbbbbbbb']);

	// an agent redoes an edit while the pointer rests on the list: its row says so and offers nothing, until the pointer leaves
	const slot = await top(page, 's-cccccccc');
	stand.change((now) => now.map((i) => (i.id === 's-cccccccc' ? { ...i, id: 's-dddddddd', record: 's-dddddddd', redoes: 's-cccccccc', state: 'placed', made: false } : i)));
	await expect(row(page, 's-cccccccc')).toContainText('An agent redid this edit; move off the list to see it');
	await expect(row(page, 's-cccccccc').locator('.acts button')).toHaveCount(0);
	await page.mouse.move(1400, 880);
	await expect(row(page, 's-dddddddd')).toContainText('redone by an agent');
	expect(await top(page, 's-dddddddd')).toBe(slot);

	// an opened stale confirmation offers Confirm within it alone
	await row(page, 'c-aaaaaaaa').getByRole('button', { name: 'Confirm…' }).click();
	await expect(row(page, 'c-aaaaaaaa').locator('.row .acts button')).toHaveCount(0);
	await expect(row(page, 'c-aaaaaaaa').locator('.body').getByRole('button', { name: 'Confirm', exact: true })).toBeVisible();
	expect(errors).toEqual([]);
});
