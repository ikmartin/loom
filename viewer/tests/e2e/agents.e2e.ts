import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// Comments filed for agents (V062), against a stand-in for `loom serve` (`stand-in.ts`): Review keeps them out of what waits for the person, counts them beside it and lists them apart; what an agent resolved stands in Decided with who and why; on the page they are marked quieter, counted beside the stepper, which takes them in when asked, and one the person replies to is theirs

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const T = '2026-12-15T10:00:00+00:00';
const where = { state: 'placed', time: T, result: 1, head: 'Lemma 1', text: 'Let X be a stack.', span: [0, 5], now: 'Let X', quote: 'Let X', file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };
const comments = () => [
	{ kind: 'comment', id: 'm-aaaaaaaa', by: 'agent', called: '', agents: false, body: 'Is this true?', thread: [], boxes: [[1, 72, 590, 130, 640]], ...where },
	{ kind: 'comment', id: 'm-bbbbbbbb', by: 'agent', called: 'referee', agents: true, body: 'Cite the source.', thread: [], boxes: [] as number[][], ...where, state: 'whole', at: { page: 1, y: 400 } },
	{ kind: 'comment', id: 'm-cccccccc', by: 'agent', called: '', agents: true, body: 'A comma is missing.', thread: [] as object[], boxes: [[1, 260, 590, 330, 640]], ...where }
];
const closed = { ...comments()[1], id: 'm-dddddddd', body: 'The bound is off by one.', done: 'resolved', decided: T, closing: { by: 'agent', called: 'fixer', name: '', time: T, body: 'Corrected the bound.', n: 0 } };

async function open(page: Page) {
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	let list = comments();
	let decided: object[] = [closed];
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits(list, decided) }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: list, suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{reply,reopen}', (route: Route) => {
		const { id, body } = route.request().postDataJSON() as { id: string; body: string };
		const said = { by: 'person', name: '', called: '', time: T, body, n: 0 };
		if (route.request().url().endsWith('/reopen')) (decided = []), (list = [...list, { ...closed, kind: 'comment' } as never]);
		else list = list.map((c) => (c.id === id ? { ...c, agents: false, thread: [said] } : c));
		server.next({ records: list.length + decided.length + 10 });
		return route.fulfill({ status: 201, json: { reply: said } });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark')).toHaveCount(3);
}
const ids = (page: Page) => page.locator('.item').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id));

test('Review keeps the comments for agents out of what waits for the person, with a count beside it and a list of their own, and Decided says which agent resolved one and why', async ({ page }) => {
	await open(page);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	await expect(page.locator('p.whole')).toHaveText('Waiting for you: 1 comment. For agents: 2 comments.');
	expect(await ids(page)).toEqual(['m-aaaaaaaa']);
	const queues = page.getByRole('region', { name: 'Waiting for you' });
	await expect(queues.getByRole('button', { name: /^Everything/ })).toHaveText('Everything1');
	await expect(queues.getByRole('button', { name: /^Comments to answer/ })).toHaveText('Comments to answer or resolve1');
	const theirs = queues.getByRole('button', { name: /^Comments for agents/ });
	await expect(theirs).toHaveText('Comments for agents2');
	await theirs.click();
	expect(await ids(page)).toEqual(['m-bbbbbbbb', 'm-cccccccc']);
	await expect(page.locator('.item[data-id="m-bbbbbbbb"] .kind')).toHaveText('Comment · agent calling itself “referee”');

	await queues.getByRole('button', { name: /^Decided/ }).click();
	const row = page.locator('.item[data-id="m-dddddddd"]');
	await expect(row.locator('.gist')).toHaveText('Resolved by an agent calling itself “fixer”: Corrected the bound.');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row.locator('.body')).toContainText('The bound is off by one.');
	await expect(row.locator('.body')).toContainText('Resolved by an agent calling itself “fixer”: Corrected the bound.');
	await row.getByRole('button', { name: 'Reopen' }).click();
	await expect(theirs).toHaveText('Comments for agents3');
});

test('on the page a comment for agents is marked quieter, counted beside the stepper, which takes it in when asked, and is the person’s once they reply', async ({ page }) => {
	await open(page);
	const marks = page.locator('.page[data-page="1"] .mark');
	await expect(page.locator('.mark.quiet')).toHaveCount(2);
	const drawn = (id: string) => page.locator(`.mark[data-record="${id}"]`).evaluate((el) => getComputedStyle(el).background);
	expect(await drawn('m-aaaaaaaa')).not.toContain('repeating-linear-gradient');
	for (const id of ['m-bbbbbbbb', 'm-cccccccc']) expect(await drawn(id)).toContain('repeating-linear-gradient'); // on its statement whole, and on words

	const bar = page.getByRole('toolbar', { name: 'reader' });
	const card = page.getByRole('dialog', { name: 'comment' });
	await expect(bar.locator('.count')).toHaveText('1');
	await bar.getByRole('button', { name: /^Next comment/ }).click();
	await expect(card).toContainText('Is this true?');
	await bar.getByRole('button', { name: /^Next comment/ }).click();
	await expect(bar.locator('.count')).toHaveText('1 / 1');
	const more = bar.getByRole('button', { name: /^2 more comments here are for agents/ });
	await expect(more).toHaveText('+2');
	await more.click();
	await expect(bar.locator('.count')).toHaveText('1 / 3');
	await bar.getByRole('button', { name: /^Next comment/ }).click();
	await expect(card).toContainText('A comma is missing.');
	await bar.getByRole('button', { name: /^Next comment/ }).click();
	await expect(card.locator('header')).toContainText('agent calling itself “referee” · 2026-12-15');
	await expect(card).toContainText('Filed for an agent to settle. Reply, and it is yours.');
	await bar.getByRole('button', { name: /^Step through yours alone/ }).click();
	await expect(bar.locator('.count')).toHaveText('1');

	// the same switch hides both kinds
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Hide marks' }).click();
	await expect(marks.first()).toBeHidden();
	await expect(page.locator('.mark.quiet').first()).toBeHidden();
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Show marks' }).click();

	await bar.getByRole('button', { name: /^Next comment/ }).click();
	await expect(card).toContainText('Is this true?');
	const words = (await page.locator('.mark[data-record="m-cccccccc"]').boundingBox())!;
	await page.mouse.click(words.x + words.width / 2, words.y + words.height / 2);
	await card.getByRole('button', { name: 'Reply' }).click();
	await page.keyboard.type('Leave it out.');
	await card.getByRole('button', { name: 'Send' }).click();
	await expect(page.locator('.mark.quiet')).toHaveCount(1);
	await expect(bar.getByRole('button', { name: /^1 more comment here is for agents/ })).toHaveText('+1');
	await expect(card).not.toContainText('Filed for an agent to settle');
});
