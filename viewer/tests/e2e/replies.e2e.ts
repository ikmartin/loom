import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// Replies, against a stand-in for `loom serve` (`stand-in.ts`) that keeps each record's thread as the viewer's POSTs to `/api/reply` and `/api/unreply` change it: a card no one has replied to gains only a quiet Reply among its acts, which opens a field under them; a draft is kept by its record, so it follows no other card and outlives the card's closing; a reply sent stands in the field's place with Undo where Send was; an agent's answer waits while the pointer rests on the card; a long thread shows its last two replies, the card held inside the window with its thread scrolling; Review keeps a suggestion replied to under Waiting for you, with its task beside it under Waiting for an agent; and an agent's revision, on the card and in Review, unfolds the suggestion it revises with that one's thread.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const T = '2026-12-05T10:00:00+00:00';
const TEXT = 'Let \\(X\\) be a stack over a field.';
type Reply = { by: string; name?: string; time: string; body: string; id: string };
type Box = [number, number, number, number, number];
type Rec = { id: string; kind: 'comment' | 'suggestion'; by: string; thread: Reply[]; boxes: Box[]; dropped?: boolean; revises?: { id: string; old: string; new: string; body: string; thread: Reply[] } };

/** The stand-in's records, each with its thread, and the POSTs the viewer sent, by path; a reply of the person's where an agent has spoken leaves a task for one, and the records' version moves on with each change. */
async function threaded(page: Page, next: (change: object) => void, held: Rec[]) {
	const state = { records: 1 };
	const sent: Record<string, Record<string, unknown>[]> = {};
	/** Whether the next reply is filed and its answer lost, the page not told that the records changed. */
	const lost = { next: false };
	const spoken = (r: Rec) => r.by !== 'person' || r.thread.some((x) => x.by !== 'person');
	const task = (r: Rec) => (r.thread.at(-1)?.by === 'person' && spoken(r) && !r.dropped ? `t-${r.id.slice(2)}` : null);
	const spot = (r: Rec) => ({ id: r.id, by: r.by, time: T, body: 'Which stack?', state: 'placed', result: 1, span: [11, 18], now: 'a stack', boxes: r.boxes, thread: r.thread, answering: task(r) });
	await page.route('**/api/records*', (route: Route) =>
		route.fulfill({
			json: {
				comments: held.filter((r) => r.kind === 'comment').map((r) => ({ ...spot(r), quote: 'a stack' })),
				suggestions: held.filter((r) => r.kind === 'suggestion').map((r) => ({ ...spot(r), old: 'a stack', new: 'a stack \\(X\\)', task: null, made: false, revises: r.revises ?? null })),
				confirmations: [],
				problems: []
			}
		})
	);
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/waiting', (route: Route) => {
		const where = { head: 'Lemma 1', text: TEXT, file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };
		const items = held.flatMap((r) => {
			const item = { ...spot(r), kind: r.kind, record: r.id, quote: 'a stack', old: 'a stack', new: 'a stack \\(X\\)', redoes: r.revises?.id ?? '', revises: r.revises ?? null, ...where };
			const asked = task(r) ? [{ ...item, kind: 'task', id: task(r), asks: 'reply' }] : [];
			return r.kind === 'suggestion' ? [...asked, item] : asked.length ? asked : spoken(r) ? [item] : [];
		});
		return route.fulfill({ json: waits(items, []) });
	});
	await page.route('**/api/{reply,unreply,resolve,drop}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as { id: string; body?: string; reply: string };
		(sent[path] ??= []).push(body);
		const r = held.find((x) => x.id === body.id || task(x) === body.id)!;
		let answer: object = {};
		if (path === '/api/reply') {
			const was = r.thread.find((x) => x.id === body.reply);
			const reply = was ?? { by: 'person', time: T, body: String(body.body), id: body.reply };
			if (!was) r.thread.push(reply);
			r.dropped = false;
			answer = { task: task(r), reply };
			if (lost.next) {
				lost.next = false;
				return route.abort();
			}
		} else if (path === '/api/unreply') r.thread = r.thread.filter((x) => x.id !== body.reply);
		else if (path === '/api/drop') r.dropped = true;
		next({ records: ++state.records });
		return route.fulfill({ status: path === '/api/reply' ? 201 : 200, json: answer });
	});
	/** An agent answers in record `id`'s thread, as `loom comment --reply` does, heard by the page as the records' version moving on. */
	const answers = (id: string, body: string) => {
		const r = held.find((x) => x.id === id)!;
		r.thread.push({ by: 'agent', time: T, body, id: `r-agent${r.thread.length}` });
		next({ records: ++state.records });
	};
	return { sent, answers, lost, tells: () => next({ records: ++state.records }) };
}

async function open(page: Page, held: Rec[], size = { width: 1440, height: 900 }) {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const stand = await threaded(page, (c) => server.next(c), held);
	await page.setViewportSize(size);
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark').first()).toBeAttached();
	return { errors, ...stand };
}

const box = async (page: Page, selector: string) => (await page.locator(selector).boundingBox())!;
const comment = (id: string, top: number, thread: Reply[] = []): Rec => ({ id, kind: 'comment', by: 'agent', thread, boxes: [[1, 72, top - 40, 300, top]] });

test('a card no one has replied to gains only Reply among its acts, whose field opens under them and keeps its draft by its record, and a reply sent can be taken back where Send was', async ({ page }) => {
	const { errors, sent } = await open(page, [comment('m-aaaaaaaa', 640), comment('m-bbbbbbbb', 440)]);
	const first = page.locator('.card[data-record="m-aaaaaaaa"]');
	const mark = await box(page, '.mark[data-record="m-aaaaaaaa"]');
	await page.mouse.click(mark.x + 20, mark.y + mark.height / 2);
	await expect(first.getByRole('button', { name: 'Resolve' })).toBeVisible();
	// at rest the card holds no field, no thread and no empty room: Reply is one quiet act beside Resolve and Delete
	await expect(first.getByRole('textbox')).toHaveCount(0);
	await expect(first.getByRole('list', { name: 'replies' })).toHaveCount(0);
	await expect(first.locator('.actions button')).toHaveCount(3);
	await expect(first.locator('.actions .lead').getByRole('button')).toHaveText('Reply');
	const actsBottom = (await box(page, '.card[data-record="m-aaaaaaaa"] .actions')).y + (await box(page, '.card[data-record="m-aaaaaaaa"] .actions')).height;
	const cardBottom = (await first.boundingBox())!.y + (await first.boundingBox())!.height;
	expect(cardBottom - actsBottom).toBeLessThan(12);
	await first.getByRole('button', { name: 'Reply' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Write a reply, kept in a thread under this. Where an agent has spoken here, your reply is left for an agent to answer.');

	// pressed, its field opens under the acts, which stay where they were
	const resolve = await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")');
	await first.getByRole('button', { name: 'Reply' }).click();
	const field = first.getByRole('textbox', { name: 'your reply' });
	await expect(field).toBeFocused();
	expect((await field.boundingBox())!.y).toBeGreaterThan(resolve.y + resolve.height);
	expect(await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")')).toEqual(resolve);
	await page.keyboard.type('Meant for the first only');

	// the next card keeps no draft of the first's; back on the first, its draft stands
	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	const second = page.locator('.card[data-record="m-bbbbbbbb"]');
	await expect(second).toBeVisible();
	await expect(second.getByRole('textbox')).toHaveCount(0);
	await second.getByRole('button', { name: 'Reply' }).click();
	await expect(second.getByRole('textbox', { name: 'your reply' })).toHaveValue('');
	await page.getByRole('button', { name: /^Previous comment or suggestion/ }).click();
	await expect(first.getByRole('textbox', { name: 'your reply' })).toHaveValue('Meant for the first only');
	// Escape closes the card; opened again, the draft is still there
	await page.keyboard.press('Escape');
	await expect(first).toHaveCount(0);
	const again = await box(page, '.mark[data-record="m-aaaaaaaa"]'); // the arrows scrolled to each card's words
	await page.mouse.click(again.x + 20, again.y + again.height / 2);
	await expect(first.getByRole('textbox', { name: 'your reply' })).toHaveValue('Meant for the first only');

	// sent, the reply stands in the field's place, signed "you", with Undo where Send was
	const send = await box(page, '.card[data-record="m-aaaaaaaa"] .answer button');
	const held = await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")');
	await first.getByRole('button', { name: 'Send' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Send this reply (⌘Enter)');
	await page.mouse.click(send.x + send.width / 2, send.y + send.height / 2);
	await expect.poll(() => sent['/api/reply']).toEqual([{ id: 'm-aaaaaaaa', body: 'Meant for the first only', reply: expect.stringMatching(/^r-[a-z2-7]{8}$/) }]);
	await expect(first.locator('.answer')).toContainText('you · 2026-12-05');
	await expect(first.locator('.answer')).toContainText('Meant for the first only');
	await expect(first.getByRole('button', { name: 'Undo' })).toBeVisible();
	expect(await box(page, '.card[data-record="m-aaaaaaaa"] .answer button')).toEqual(send);
	await expect(first).toContainText('Left for an agent to answer.');
	expect(await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")')).toEqual(held);
	// Undo takes it back and puts its words in the field again, Send where Undo was
	await first.getByRole('button', { name: 'Undo' }).click();
	await expect.poll(() => sent['/api/unreply']).toEqual([{ id: 'm-aaaaaaaa', reply: sent['/api/reply'][0].reply }]);
	await expect(first.getByRole('textbox', { name: 'your reply' })).toHaveValue('Meant for the first only');
	expect(await box(page, '.card[data-record="m-aaaaaaaa"] .answer button')).toEqual(send);
	await expect(first).not.toContainText('Left for an agent to answer.');
	expect(errors).toEqual([]);
});

test('an agent’s answer waits while the pointer rests on the card, and shows once it leaves', async ({ page }) => {
	const { errors, answers } = await open(page, [comment('m-aaaaaaaa', 640, [{ by: 'person', time: T, body: 'Which one?', id: 'r-aaaaaaaa' }])]);
	const card = page.locator('.card[data-record="m-aaaaaaaa"]');
	const mark = await box(page, '.mark[data-record="m-aaaaaaaa"]');
	await page.mouse.click(mark.x + 20, mark.y + mark.height / 2);
	await expect(card.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(1);
	await expect(card.locator('.who').first()).toHaveText('you · 2026-12-05');
	const resolve = await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")');
	await page.mouse.move(resolve.x + 10, resolve.y + resolve.height / 2);
	answers('m-aaaaaaaa', 'The stack of Lemma 1.');
	await page.waitForTimeout(600);
	await expect(card.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(1);
	expect(await box(page, '.card[data-record="m-aaaaaaaa"] .actions button:has-text("Resolve")')).toEqual(resolve);
	await card.locator('header').hover(); // still on the card
	await page.waitForTimeout(300);
	await expect(card.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(1);
	await page.mouse.move(resolve.x + resolve.width + 400, resolve.y - 200); // off it, the card held
	await expect(card.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(2);
	await expect(card.getByRole('list', { name: 'replies' }).locator('li').last()).toContainText('agent · 2026-12-05');
	expect(errors).toEqual([]);
});

for (const size of [
	{ width: 1440, height: 900 },
	{ width: 720, height: 900 }
]) {
	test(`a long thread shows its last two replies, unfolds the rest in place, and keeps the card inside the window at ${size.width}`, async ({ page }) => {
		const thread = Array.from({ length: 8 }, (_, n) => ({ by: n % 2 ? 'agent' : 'person', time: T, body: `Reply ${n + 1}: ${'a longer line of words to fill the card, '.repeat(3)}`, id: `r-aaaaaaa${'abcdefgh'[n]}` }));
		const { errors } = await open(page, [comment('m-aaaaaaaa', 200, thread)], size);
		// the window's foot just under the words
		const scroller = page.locator('.reader.pages');
		const mark = await box(page, '.mark[data-record="m-aaaaaaaa"]');
		await scroller.evaluate((el, by) => (el.scrollTop += by), mark.y + mark.height - (size.height - 60));
		const at = await box(page, '.mark[data-record="m-aaaaaaaa"]');
		await page.mouse.click(at.x + 20, at.y + at.height / 2);
		const card = page.locator('.card[data-record="m-aaaaaaaa"]');
		const list = card.getByRole('list', { name: 'replies' });
		await expect(list.locator('li')).toHaveCount(2);
		await expect(list.locator('li').last()).toContainText('Reply 8');
		await card.getByRole('button', { name: '6 earlier replies' }).click();
		await expect(list.locator('li')).toHaveCount(8);
		// placed again for its new height, inside the window
		await expect.poll(async () => ((b) => b.y + b.height)((await card.boundingBox())!)).toBeLessThanOrEqual(size.height);
		await card.getByRole('button', { name: 'Reply', exact: true }).click();
		await expect(card.getByRole('textbox', { name: 'your reply' })).toBeVisible();
		// placed again once it has measured the field it grew by, which a slow machine does a frame or two later
		await expect.poll(async () => ((f, k) => f.y + f.height - (k.y + k.height))(await box(page, '.card[data-record="m-aaaaaaaa"] .answer'), (await card.boundingBox())!)).toBeLessThanOrEqual(1);
		const c = (await card.boundingBox())!;
		// inside the window, off its words where either side has room for it and over them where neither has, its head, acts and field in view, the thread scrolling
		expect(c.y).toBeGreaterThanOrEqual(0);
		expect(c.y + c.height).toBeLessThanOrEqual(size.height);
		const room = Math.max(at.y - 72, size.height - (at.y + at.height)) - 14;
		if (c.height <= room) expect(c.y + c.height <= at.y + 1 || c.y >= at.y + at.height - 1).toBe(true);
		for (const part of ['header', '.actions', '.answer']) {
			const b = await box(page, `.card[data-record="m-aaaaaaaa"] ${part}`);
			expect(b.y).toBeGreaterThanOrEqual(c.y);
			expect(b.y + b.height).toBeLessThanOrEqual(c.y + c.height + 1);
		}
		// the thread scrolls where the card has reached its tallest, which the fonts of the machine decide; short of that it shows whole
		const [scrolls, tallest] = await card.locator('.replies').evaluate((el) => [el.scrollHeight > el.clientHeight + 1, ((k) => k.offsetHeight >= parseFloat(getComputedStyle(k).maxHeight) - 2)(el.closest('.card') as HTMLElement)]);
		expect(scrolls).toBe(tallest);
		await page.screenshot({ path: `test-results/replies-long-${size.width}.png` });
		expect(errors).toEqual([]);
	});
}

test('Review keeps a suggestion replied to under Waiting for you, with Keep and Discard, its task beside it, and a comment replied to under Waiting for an agent', async ({ page }) => {
	const edit: Rec = { id: 's-aaaaaaaa', kind: 'suggestion', by: 'agent', thread: [], boxes: [[1, 72, 590, 300, 640]] };
	const { errors, sent } = await open(page, [edit, comment('m-cccccccc', 440, [{ by: 'person', time: T, body: 'Which one?', id: 'r-aaaaaaaa' }, { by: 'agent', time: T, body: 'Then say so.', id: 'r-bbbbbbbb' }])]);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const note = page.locator('.item[data-id="m-cccccccc"]');
	await expect(note.locator('.gist')).toHaveText('An agent replied: Then say so.');
	const row = page.locator('.item[data-id="s-aaaaaaaa"]');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row.getByRole('textbox')).toHaveCount(0); // folded behind Reply
	await row.getByRole('button', { name: 'Reply', exact: true }).click();
	await row.getByRole('textbox', { name: 'your reply' }).fill('Why name it?');
	await row.getByRole('button', { name: 'Send' }).click();
	await expect.poll(() => sent['/api/reply']).toEqual([{ id: 's-aaaaaaaa', body: 'Why name it?', reply: expect.stringMatching(/^r-[a-z2-7]{8}$/) }]);
	await expect(row.getByRole('button', { name: 'Undo' })).toBeVisible();
	await expect(row.locator('.acts button')).toHaveText(['Keep', 'Discard']);
	await page.mouse.move(5, 5);
	await expect(page.locator('.whole')).toContainText('Waiting for an agent: 1 reply to answer.');
	await expect(page.locator('.item[data-id="s-aaaaaaaa"] .acts button')).toHaveText(['Keep', 'Discard']);
	// the comment, replied to from its row, waits for an agent, its row held where it stood
	await note.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(note.getByRole('list', { name: 'replies' }).locator('li')).toHaveCount(2);
	await note.getByRole('button', { name: 'Reply', exact: true }).click();
	await note.getByRole('textbox', { name: 'your reply' }).fill('Done; resolve it?');
	const before = (await note.boundingBox())!.y;
	await note.getByRole('button', { name: 'Send' }).click();
	await expect(note.locator('.acts')).toHaveText('Replied; left for an agent to answer.');
	expect((await note.boundingBox())!.y).toBe(before);
	await page.mouse.move(5, 5);
	await page.getByRole('button', { name: /Waiting for an agent/ }).click();
	const tasks = page.locator('.item[data-kind="task"]');
	await expect(tasks).toHaveCount(2);
	const task = page.locator('.item[data-id="t-cccccccc"]');
	await expect(task.locator('.kind')).toHaveText('Left for an agent: answer your reply');
	await expect(task.locator('.gist')).toHaveText('You replied: Done; resolve it?');
	await task.getByRole('button', { name: 'Drop' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Ask no agent to answer your reply; it stays in the thread, and the comment or the suggestion waits for you again');
	expect(errors).toEqual([]);
});

test('an agent’s revision names the suggestion it revises, on its card and in Review, and unfolds it with its thread, read only', async ({ page }) => {
	const asked = { by: 'person', time: T, body: 'Name the field.', id: 'r-aaaaaaaa' };
	const revision: Rec = { id: 's-bbbbbbbb', kind: 'suggestion', by: 'agent', thread: [], boxes: [[1, 72, 590, 300, 640]], revises: { id: 's-aaaaaaaa', old: 'a field', new: 'a big field', body: 'Say which.', thread: [asked] } };
	const { errors } = await open(page, [revision]);
	const card = page.locator('.card[data-record="s-bbbbbbbb"]');
	const mark = await box(page, '.mark[data-record="s-bbbbbbbb"]');
	await page.mouse.click(mark.x + 20, mark.y + mark.height / 2);
	const named = card.getByRole('button', { name: 'Revises the suggestion you replied on' });
	await expect(named).toHaveAttribute('aria-expanded', 'false');
	await expect(card.getByRole('list', { name: 'replies' })).toHaveCount(0);
	await named.click();
	await expect(named).toHaveAttribute('aria-expanded', 'true');
	await expect(card.locator('.revised')).toContainText('Say which.');
	await expect(card.locator('.revised').getByRole('list', { name: 'replies' })).toContainText('Name the field.');
	await expect(card.locator('.revised').getByRole('textbox')).toHaveCount(0);
	await expect(card.locator('.actions button')).toHaveText(['Preview', 'Edit', 'Reply', 'Discard', 'Keep']); // it is kept or discarded as any other
	await page.keyboard.press('Escape');
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const row = page.locator('.item[data-id="s-bbbbbbbb"]');
	await expect(row.locator('.kind')).toContainText('redone by an agent');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await row.getByRole('button', { name: 'Revises the suggestion you replied on' }).click();
	await expect(row.locator('.revised').getByRole('list', { name: 'replies' })).toContainText('Name the field.');
	expect(errors).toEqual([]);
});

test('a reply whose answer is lost is filed once: sent again under the same id, or shown as sent once the page hears of it; and words changed since go as a reply of their own', async ({ page }) => {
	const held = [comment('m-aaaaaaaa', 640)];
	const { errors, sent, lost, tells } = await open(page, held);
	const at = await box(page, '.mark[data-record="m-aaaaaaaa"]');
	await page.mouse.click(at.x + 20, at.y + at.height / 2);
	const card = page.locator('.card[data-record="m-aaaaaaaa"]');
	const field = card.getByRole('textbox', { name: 'your reply' });
	const said = () => held[0].thread.map((x) => x.body);
	/** Open the field, type `words` and Send, the answer lost. */
	const loses = async (words: string) => {
		await card.getByRole('button', { name: 'Reply' }).click();
		await page.keyboard.type(words);
		lost.next = true;
		await card.getByRole('button', { name: 'Send' }).click();
		await expect(card).toContainText('loom serve did not answer.');
		await expect(field).toHaveValue(words);
	};
	await loses('One');
	await card.getByRole('button', { name: 'Send' }).click();
	await expect(field).toHaveCount(0);
	expect(said()).toEqual(['One']);
	expect(new Set(sent['/api/reply'].map((x) => x.reply)).size).toBe(1);
	// taken back and sent again, it is another reply
	await card.getByRole('button', { name: 'Undo' }).click();
	await card.getByRole('button', { name: 'Send' }).click();
	await expect(field).toHaveCount(0);
	expect(said()).toEqual(['One']);

	await page.keyboard.press('Escape');
	await page.mouse.click(at.x + 20, at.y + at.height / 2);
	await loses('Two');
	tells();
	await expect(card.locator('.answer')).toContainText('Two');
	await expect(card).not.toContainText('loom serve did not answer.');
	await expect(field).toHaveCount(0);
	expect(said()).toEqual(['One', 'Two']);

	await page.keyboard.press('Escape');
	await page.mouse.click(at.x + 20, at.y + at.height / 2);
	await loses('Three');
	await field.press('End');
	await page.keyboard.type(' and four');
	await card.getByRole('button', { name: 'Send' }).click();
	await expect(card.locator('.answer')).toContainText('Three and four');
	expect(said()).toEqual(['One', 'Two', 'Three', 'Three and four']);
	expect(errors).toEqual([]);
});
