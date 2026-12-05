import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Replies, against a stand-in for `loom serve` (`stand-in.ts`) that keeps each record's thread as the viewer's POSTs to `/api/reply` add to it: a card shows its thread under its words and takes a reply from its field, leaving text and never a control where the pointer was; Review gives a comment its last word as its gist, opens its thread in place, and holds a row replied from where it stood, saying an agent is left to answer.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const T = '2026-12-05T10:00:00+00:00';
const TEXT = 'Let \\(X\\) be a stack over a field.';
type Reply = { by: string; name?: string; time: string; body: string };

/** The stand-in's agent's comment on Lemma 1, its thread, and the replies the viewer sent; a reply of the person's leaves an agent to answer it, and the records' version moves on. */
async function threaded(page: Page, next: (change: object) => void, thread: Reply[] = []) {
	const state = { records: 1, task: null as string | null };
	const comment = () => ({ id: 'm-aaaaaaaa', by: 'agent', time: T, body: 'Which stack?', quote: 'a stack', state: 'placed', result: 1, span: [11, 18], now: 'a stack', boxes: [[1, 72, 590, 300, 640]], thread, answering: state.task });
	const sent: Record<string, unknown>[] = [];
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [comment()], suggestions: [], confirmations: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/waiting', (route: Route) => {
		const where = { head: 'Lemma 1', text: TEXT, file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 }, span: [11, 18] };
		const item = { ...comment(), kind: 'comment', ...where };
		const items = state.task ? [{ ...item, kind: 'task', id: state.task, record: 'm-aaaaaaaa', asks: 'reply' }] : [item];
		return route.fulfill({ json: { pdf: 1, items, decided: [] } });
	});
	await page.route('**/api/resolve', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/reply', (route: Route) => {
		const body = route.request().postDataJSON() as { id: string; body: string };
		sent.push(body);
		const reply = { by: 'person', name: 'Ada Lovelace', time: T, body: body.body };
		thread.push(reply);
		state.task = 't-aaaaaaaa';
		next({ records: ++state.records });
		return route.fulfill({ status: 201, json: { task: state.task, reply } });
	});
	return sent;
}

test('a card shows its thread under its words and takes a reply, which leaves an agent to answer it and text where the pointer was', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const sent = await threaded(page, (c) => server.next(c), [{ by: 'person', name: 'Ada Lovelace', time: T, body: 'The one of Lemma 1.' }, { by: 'agent', time: T, body: 'Then say so: \\(X\\) is algebraic.' }]);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const mark = (await page.locator('.page[data-page="1"] .mark.comment').boundingBox())!;
	await page.mouse.click(mark.x + 20, mark.y + mark.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	const thread = card.getByRole('list', { name: 'replies' });
	await expect(thread.locator('li')).toHaveCount(2);
	await expect(thread.locator('li').first()).toContainText('Ada Lovelace · 2026-12-05');
	await expect(thread.locator('li').last()).toContainText('agent · 2026-12-05');
	await expect(thread.locator('li').last().locator('mjx-container')).toBeAttached();
	await expect(card).not.toContainText('Left for an agent');

	// Reply explains itself, and waits for words
	const send = card.getByRole('button', { name: 'Reply', exact: true });
	await expect(send).toBeDisabled();
	await card.getByRole('textbox', { name: 'your reply' }).fill('Algebraic in which sense?');
	await send.hover();
	await expect(page.getByRole('tooltip')).toContainText('Add your reply below the others');
	const box = (await send.boundingBox())!;
	const at = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
	const top = (await card.boundingBox())!.y;
	await page.mouse.click(at.x, at.y);
	await expect.poll(() => sent).toEqual([{ id: 'm-aaaaaaaa', body: 'Algebraic in which sense?' }]);
	await expect(thread.locator('li')).toHaveCount(3);
	await expect(thread.locator('li').last()).toContainText('Algebraic in which sense?');
	await expect(card).toContainText('Left for an agent to answer. Tell one “do the tasks I left you in loom”.');
	await expect(card.getByRole('textbox', { name: 'your reply' })).toHaveValue('');
	// the card holds its place, and grew below the pointer: what is under it now is words, not a control
	expect((await card.boundingBox())!.y).toBe(top);
	expect(await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest('button, textarea') ?? null, at)).toBeNull();

	// ⌘Enter sends as well
	await card.getByRole('textbox', { name: 'your reply' }).fill('Or as a stack?');
	await page.keyboard.press('ControlOrMeta+Enter');
	await expect(thread.locator('li')).toHaveCount(4);
	expect(sent.at(-1)).toEqual({ id: 'm-aaaaaaaa', body: 'Or as a stack?' });

	// Resolve closes it, the field's place and the line's held empty, so Reopen stands where Resolve was
	const resolve = (await card.getByRole('button', { name: 'Resolve' }).boundingBox())!;
	await card.getByRole('button', { name: 'Resolve' }).click();
	await expect(card).toContainText('Resolved.');
	await expect(card.getByRole('textbox', { name: 'your reply' })).toBeHidden();
	expect(await card.getByRole('button', { name: 'Reopen' }).boundingBox()).toEqual(resolve);
	expect(errors).toEqual([]);
});

test('Review gives a comment its last word as its gist, opens its thread in place, and holds a row replied from where it stood', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const sent = await threaded(page, (c) => server.next(c), [{ by: 'person', name: 'Ada Lovelace', time: T, body: 'The one of Lemma 1.' }, { by: 'agent', time: T, body: 'Then say so.' }]);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const row = page.locator('.item[data-id="m-aaaaaaaa"]');
	await expect(row.locator('.gist')).toHaveText('An agent replied: Then say so.');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(2);
	await row.getByRole('textbox', { name: 'your reply' }).fill('Done; resolve it?');
	const before = (await row.boundingBox())!.y;
	await row.getByRole('button', { name: 'Reply', exact: true }).click();
	await expect.poll(() => sent).toEqual([{ id: 'm-aaaaaaaa', body: 'Done; resolve it?' }]);
	// the row stays where it stood, its thread grown and its reply field gone, saying an agent is left to answer
	await expect(row.locator('.acts')).toHaveText('Replied; left for an agent to answer.');
	await expect(row.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(3);
	await expect(row.getByRole('textbox', { name: 'your reply' })).toHaveCount(0);
	expect((await row.boundingBox())!.y).toBe(before);
	// once the pointer leaves, the list says what waits for an agent, the reply's task in the comment's place
	await page.mouse.move(5, 5);
	await expect(page.locator('.whole')).toContainText('Waiting for an agent: 1 reply to answer.');
	await page.getByRole('button', { name: /Waiting for an agent/ }).click();
	const task = page.locator('.item[data-id="t-aaaaaaaa"]');
	await expect(task.locator('.kind')).toHaveText('Left for an agent: answer your reply');
	await expect(task.locator('.gist')).toHaveText('You replied: Done; resolve it?');
	await expect(task.getByRole('button', { name: 'Drop' })).toBeVisible();
	expect(errors).toEqual([]);
});
