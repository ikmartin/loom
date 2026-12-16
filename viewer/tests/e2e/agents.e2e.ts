import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// Comments filed for agents (V062), against a stand-in for `loom serve` (`stand-in.ts`): Review keeps them out of what waits for the person, counts them beside it and lists them apart; what an agent resolved stands in Decided with who and why; on the page they are marked quieter, counted beside the stepper, which takes them in when asked, a click on words both kinds stand on opens the person's, one the person replies to is theirs, and one an agent resolves while they write on it keeps what they wrote

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const T = '2026-12-15T10:00:00+00:00';
const where = { state: 'placed', time: T, result: 1, head: 'Lemma 1', text: 'Let X be a stack.', span: [0, 5], now: 'Let X', quote: 'Let X', file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };
const comments = () => [
	{ kind: 'comment', id: 'm-aaaaaaaa', by: 'agent', called: '', agents: false, body: 'Is this true?', thread: [], boxes: [[1, 72, 590, 130, 640]], ...where },
	{ kind: 'comment', id: 'm-bbbbbbbb', by: 'agent', called: 'referee', agents: true, body: 'Cite the source.', thread: [], boxes: [] as number[][], ...where, state: 'whole', at: { page: 1, y: 400 } },
	{ kind: 'comment', id: 'm-cccccccc', by: 'agent', called: '', agents: true, body: 'A comma is missing.', thread: [] as object[], boxes: [[1, 260, 590, 330, 640]], ...where }
];
const closed = { ...comments()[1], id: 'm-dddddddd', body: 'The bound is off by one.', done: 'resolved', decided: T, closing: { by: 'agent', called: 'fixer', name: '', time: T, body: 'Corrected the bound.', id: '' } };

async function open(page: Page) {
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	let list = comments();
	let decided: object[] = [closed];
	let version = 1;
	let lost = false;
	const sent: object[] = [];
	const unlisted = { 'cold.tex': { agents: 2, resolved: 3 } };
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { ...waits(list, decided), unplaced: { 'cold.tex': 5 }, unlisted } }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: list, closed: Object.fromEntries(decided.map((d) => [(d as { id: string }).id, (d as { closing: object }).closing])), suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{reply,reopen}', (route: Route) => {
		const { id, body, reply } = route.request().postDataJSON() as { id: string; body: string; reply: string };
		sent.push(route.request().postDataJSON() as object);
		const said = { by: 'person', name: '', called: '', time: T, body, id: reply };
		const back = decided.find((d) => (d as { id: string }).id === id) as typeof closed | undefined;
		if (back) (decided = decided.filter((d) => d !== back)), (list = [...list, { ...back, agents: false, closing: undefined, thread: [{ ...back.closing, closed: true, id: 'closed-0' }, ...(body ? [said] : [])] } as never]);
		else list = list.map((c) => (c.id === id ? { ...c, agents: false, thread: [said] } : c));
		server.next({ records: ++version });
		if (lost) return (lost = false), route.abort();
		return route.fulfill({ status: 201, json: { reply: said } });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark')).toHaveCount(3);
	/** An agent resolves comment `id` meanwhile. */
	const resolves = (id: string) => {
		const c = list.find((x) => x.id === id)!;
		list = list.filter((x) => x !== c);
		decided = [{ ...c, done: 'resolved', decided: T, closing: { ...closed.closing, body: 'Nothing to do.' } }, ...decided];
		server.next({ records: ++version });
	};
	/** An agent files one more for agents, on the same words as the person's and filed after it. */
	const files = () => ((list = [...list, { ...comments()[0], id: 'm-eeeeeeee', agents: true, body: 'A smaller matter.', boxes: [[1, 80, 592, 120, 630]] }]), server.next({ records: ++version }));
	/** The answer to the next reply never reaches the page. */
	const loses = () => (lost = true);
	return { sent, resolves, files, loses };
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
	await expect(row.locator('.gist')).toHaveText('The bound is off by one. Resolved by an agent calling itself “fixer”: Corrected the bound.');
	await expect(page.locator('.only').first()).toHaveText('Not listed: 3 comments agents resolved on cold.tex, which is not compiled here or no longer in the quilt.');
	await page.getByRole('button', { name: 'Show only what you decided' }).click();
	await expect(row).toHaveCount(0);
	await expect(page.locator('p.whole')).toHaveText('You decided nothing in the last seven days.');
	await page.getByRole('button', { name: 'Show what agents resolved too (1)' }).click();
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row.locator('.body')).toContainText('The bound is off by one.');
	await expect(row.locator('.body')).toContainText('Resolved by an agent calling itself “fixer”: Corrected the bound.');
	await row.getByRole('button', { name: 'Reopen' }).click();
	await expect(row).toContainText('Reopened. It is yours now: no agent resolves it.');
	await expect(theirs).toHaveText('Comments for agents2');
	await queues.getByRole('button', { name: /^Comments to answer/ }).click();
	expect(await ids(page)).toEqual(['m-aaaaaaaa', 'm-dddddddd']);
	await expect(row.locator('.thread')).toContainText('agent calling itself “fixer” resolved it · 2026-12-15Corrected the bound.');
	await expect(page.locator('.only').last()).toContainText('cold.tex (5, 2 for agents) has comments or suggestions loom has not placed');
});

test('on the page a comment for agents is marked quieter, counted beside the stepper, which takes it in when asked, and is the person’s once they reply', async ({ page }) => {
	await open(page);
	const marks = page.locator('.page[data-page="1"] .mark');
	await expect(page.locator('.mark.quiet')).toHaveCount(2);
	const drawn = (id: string) => page.locator(`.mark[data-record="${id}"]`).evaluate((el) => getComputedStyle(el).borderBottom);
	expect(await drawn('m-aaaaaaaa')).not.toContain('dotted');
	for (const id of ['m-bbbbbbbb', 'm-cccccccc']) expect(await drawn(id)).toContain('2px dotted'); // on its statement whole, and on words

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

test('a click on words the person’s comment and one for agents both stand on opens the person’s', async ({ page }) => {
	const { files } = await open(page);
	files();
	await expect(page.locator('.page[data-page="1"] .mark')).toHaveCount(4);
	const at = (await page.locator('.mark[data-record="m-eeeeeeee"]').boundingBox())!;
	await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2);
	await expect(page.getByRole('dialog', { name: 'comment' })).toContainText('Is this true?');
});

test('a comment an agent resolves while the person writes on it keeps its card and their words, says who resolved it and why, and Reopen and send does both at once', async ({ page }) => {
	const { resolves, sent } = await open(page);
	const at = (await page.locator('.mark[data-record="m-cccccccc"]').boundingBox())!;
	await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	await card.getByRole('button', { name: 'Reply' }).click();
	await page.keyboard.type('Leave it');
	resolves('m-cccccccc');
	await expect(card).toContainText('Agent calling itself “fixer” resolved this while you had it open: Nothing to do.');
	await page.keyboard.type(' out.');
	await expect(card.getByRole('textbox')).toHaveValue('Leave it out.');
	await page.mouse.move(5, 5);
	await card.getByRole('button', { name: 'Reopen and send' }).click();
	expect(sent).toEqual([{ id: 'm-cccccccc', body: 'Leave it out.', reply: expect.stringMatching(/^r-[a-z2-7]{8}$/), reopen: true }]);
	await expect(card).not.toContainText('while you had it open');
	await page.mouse.move(5, 5); // a thread waits while the pointer is on its card
	await expect(card).toContainText('agent calling itself “fixer” resolved it · 2026-12-15');
	await expect(card).toContainText('Leave it out.');
	await expect(page.locator('.mark[data-record="m-cccccccc"]:not(.quiet)')).toHaveCount(1);
});

test('a row of Review the person writes on stays, their words with it, once an agent resolves its comment, the pointer on it or off', async ({ page }) => {
	const { resolves, sent } = await open(page);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /^Comments for agents/ }).click();
	for (const [id, off] of [['m-cccccccc', false], ['m-bbbbbbbb', true]] as const) {
		const row = page.locator(`.item[data-id="${id}"]`);
		await row.getByRole('button', { name: 'Show what it stands on' }).click();
		await row.getByRole('button', { name: 'Reply' }).click();
		await page.keyboard.type('Leave it');
		if (off) await page.mouse.move(5, 5);
		resolves(id);
		await expect(row).toContainText('Resolved by an agent calling itself “fixer”: Nothing to do.');
		await page.keyboard.type(' out.');
		await expect(row.getByRole('textbox')).toHaveValue('Leave it out.');
		await row.getByRole('button', { name: 'Reopen and send' }).click();
		await expect(row.getByRole('textbox')).toHaveCount(0);
		expect(sent.pop()).toEqual({ id, body: 'Leave it out.', reply: expect.stringMatching(/^r-[a-z2-7]{8}$/), reopen: true });
	}
});

test('a reply that reopened a comment, its answer lost, shows as sent once the page hears of it, and is sent once', async ({ page }) => {
	const { resolves, sent, loses } = await open(page);
	const at = (await page.locator('.mark[data-record="m-cccccccc"]').boundingBox())!;
	await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	await card.getByRole('button', { name: 'Reply' }).click();
	await page.keyboard.type('Leave it out.');
	resolves('m-cccccccc');
	await expect(card).toContainText('while you had it open');
	loses();
	await card.getByRole('button', { name: 'Reopen and send' }).click();
	await expect(card.locator('.answer')).toContainText('Leave it out.');
	await expect(card.getByRole('button', { name: 'Undo' })).toBeVisible();
	await expect(card.getByRole('textbox')).toHaveCount(0);
	await expect(card).not.toContainText('while you had it open');
	expect(sent.length).toBe(1);
});

test('a reply that reopens a comment keeps its card, sent, while the page cannot read the records', async ({ page }) => {
	const errors: string[] = [];
	page.on('pageerror', (e) => errors.push(e.message));
	const { resolves } = await open(page);
	const at = (await page.locator('.mark[data-record="m-cccccccc"]').boundingBox())!;
	await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	await card.getByRole('button', { name: 'Reply' }).click();
	await page.keyboard.type('Leave it out.');
	resolves('m-cccccccc');
	await expect(card).toContainText('while you had it open');
	await page.route('**/api/records*', (route: Route) => route.abort());
	await card.getByRole('button', { name: 'Reopen and send' }).click();
	await expect(card.locator('.answer')).toContainText('Leave it out.');
	await expect(card.getByRole('button', { name: 'Undo' })).toBeVisible();
	expect(errors).toEqual([]);
});

test('in Review a reply whose answer was lost shows as sent, and the row no longer says loom did not answer', async ({ page }) => {
	const { sent, loses } = await open(page);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const row = page.locator('.item[data-id="m-aaaaaaaa"]');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await row.getByRole('button', { name: 'Reply' }).click();
	await page.keyboard.type('It is.');
	loses();
	await row.getByRole('button', { name: 'Send' }).click();
	await expect(row).toContainText('loom serve did not answer.');
	await page.mouse.move(5, 5); // the list waits while the pointer is on it
	await expect(row.locator('.answer')).toContainText('It is.');
	await expect(row.getByRole('button', { name: 'Undo' })).toBeVisible();
	await expect(row).not.toContainText('loom serve did not answer.');
	expect(sent.length).toBe(1);
});
