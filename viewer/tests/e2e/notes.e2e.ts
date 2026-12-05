import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The person's own notes on a result, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the notes and records what New note and Add a label send: a result naming no Lean has the ¶ of its notes in the margin, shown where a note links to it and faint while the pointer is over it otherwise, which opens its card: the notes that link to it, each opening over the paper, New note, and, with no label, the label loom proposes and Add a label; selected words start a note from the box that files on them; a note's page lists the notes that link to it, and its link to a result shows the result in the paper.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['cycle'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem] };
const listing = { quilt: 'paper', document: 'draft.tex', files: [{ path: 'draft.tex', opens: 'document' }, { path: 'notes/even.org', opens: 'markup' }, { path: 'notes/other.md', opens: 'markup' }] };
const even = { path: 'notes/even.org', title: 'Even cycles', ids: ['0e1f'], labels: ['cycle'], links: [] as string[] };
const other = { path: 'notes/other.md', title: 'Other thoughts', ids: [], labels: [], links: ['notes/even.org'] };
const WROTE = 'notes/2026-12-05-lemma-1.md';

/** The stand-in's notes, and what New note, Add a label and the label read were sent. */
async function noting(page: Page) {
	const kept = { notes: [even, other], sent: [] as Record<string, unknown>[], suggestions: [] as Record<string, unknown>[] };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: kept.suggestions, confirmations: [], problems: [] } }));
	await page.route('**/api/notes', (route: Route) => route.fulfill({ json: { folder: 'notes', notes: kept.notes } }));
	await page.route('**/api/label?*', (route: Route) => route.fulfill({ json: { label: 'thm:every-graph' } }));
	await page.route('**/api/{note,label,selection}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		kept.sent.push({ path, ...body });
		if (path === '/api/selection') return route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 6], quote: 'Let \\(X\\)', display: false } });
		if (path === '/api/label') {
			kept.suggestions = [{ id: 's-aaaaaaaa', by: 'person', time: '2026-12-05T10:00:00+00:00', body: '', state: 'placed', result: 2, span: [0, 11], now: 'Every graph', old: 'Every graph', new: '\\label{thm:graphs} Every graph', boxes: [] }];
			return route.fulfill({ status: 201, json: { id: 's-aaaaaaaa' } });
		}
		kept.notes = [...kept.notes, { path: WROTE, title: 'Lemma 1', ids: [], labels: ['cycle'], links: [] }];
		return route.fulfill({ json: { how: 'wrote', path: WROTE, said: '', link: 'loom:cycle' } });
	});
	await page.route('**/api/page?*', (route: Route) => {
		const path = new URL(route.request().url()).searchParams.get('path');
		const html = path === 'notes/even.org' ? '<h1 data-line="1">Even cycles</h1><p data-line="3">See <a href="loom:cycle" data-label="cycle">Lemma 1</a>.</p>' : '<h1 data-line="1">Lemma 1</h1>';
		return route.fulfill({ json: { html, why: null, message: '', refused: [] } });
	});
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	return kept;
}

/** Result `id`'s glyph, with the pointer first over the middle of its statement. */
async function glyphOf(page: Page, id: number) {
	const at = (await page.locator(`.outline[data-result="${id}"]`).boundingBox())!;
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	return page.locator(`.glyph[data-result="${id}"]`);
}

for (const width of [1440, 720]) {
	test(`at ${width} wide a result’s ¶ lists the notes that link to it, opens one over the paper, whose link shows the result again, and New note writes one and opens it`, async ({ page }) => {
		await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
		const kept = await noting(page);
		await page.setViewportSize({ width, height: 900 });
		await page.goto('/');

		// at rest the lemma a note links to shows its ¶, the theorem none until the pointer is over it
		const lemmas = page.locator('.glyph[data-result="1"]');
		await expect(lemmas).toBeVisible();
		await expect(lemmas).toHaveText('¶');
		await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: a note links here');
		await expect(page.locator('.glyph[data-result="2"]')).toBeHidden();

		// on hover the ¶ opens the card: the note, New note, and how notes link here
		await lemmas.hover();
		const card = page.getByRole('group', { name: 'notes on this result' });
		await expect(card).toContainText('Lemma 1');
		await expect(card).toContainText('Notes link here by its label, cycle.');
		const row = card.getByRole('button', { name: /Even cycles/ });
		await expect(row).toContainText('notes/even.org');
		await card.getByRole('button', { name: 'New note' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Write a note on Lemma 1 in notes/ and open it here, linking back to it by its label.');
		const box = (await card.getByRole('button', { name: 'New note' }).boundingBox())!;
		expect([box.width >= 28 || box.height >= 28, box.x + box.width <= width]).toEqual([true, true]);

		// a note opens over the paper; its link to the result shows it in the paper again
		await lemmas.click();
		await row.click();
		const rendered = page.locator('.rendered[data-file="notes/even.org"]');
		await expect(rendered).toContainText('See Lemma 1.');
		await expect(rendered.getByRole('region', { name: 'Linked from' })).toContainText('Other thoughts');
		await rendered.getByRole('region', { name: 'Linked from' }).getByRole('button', { name: /Other thoughts/ }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Open notes/other.md here, over the paper');
		await rendered.getByRole('link', { name: 'Lemma 1' }).click();
		await expect(rendered).not.toBeAttached();
		await expect(page.locator('.outline[data-result="1"].found')).toHaveCount(1);

		// New note writes one and opens it over the paper
		await lemmas.click();
		await card.getByRole('button', { name: 'New note' }).click();
		await expect(page.locator(`.rendered[data-file="${WROTE}"]`)).toContainText('Lemma 1');
		expect(kept.sent.at(-1)).toEqual({ path: '/api/note', v: 1, result: 1, quote: '', title: '' });
	});
}

test('a result without a label is offered one, which Add a label files as the person’s suggestion', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
	const kept = await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');

	const theorems = await glyphOf(page, 2);
	await expect(theorems).toBeVisible();
	await expect(theorems).toHaveText('¶');
	await theorems.click();
	const card = page.getByRole('group', { name: 'notes on this result' });
	await expect(card).toContainText('No note of yours links here yet.');
	await expect(card).toContainText('It has no label, so a note cannot link back to it.');
	const field = card.getByRole('textbox', { name: 'the label to suggest' });
	await expect(field).toHaveValue('thm:every-graph');
	await card.getByRole('button', { name: 'New note' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Theorem 2 has no label yet, so the note will not link back to it.');
	const add = card.getByRole('button', { name: 'Add a label' });
	await add.hover();
	await expect(page.getByRole('tooltip')).toContainText('Suggest \\label{thm:every-graph} at its head. Your file changes only when you keep the suggestion');
	const before = await add.boundingBox();
	await field.fill('thm:graphs');
	await add.click();
	await expect(card.getByRole('status')).toHaveText('Suggested. Keep it from its mark on the page, and the label stands in your file.');
	expect(kept.sent.at(-1)).toEqual({ path: '/api/label', v: 1, result: 2, label: 'thm:graphs' });
	expect(await add.boundingBox()).toEqual(before);
	await expect(field).toBeDisabled();
});

test('selected words start a note from the filing box, quoting their source, titled as the person types', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
	const kept = await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	await page.evaluate(() => {
		const span = [...document.querySelectorAll('.page[data-page="1"] .textLayer span')].find((s) => s.textContent?.includes('Let'))!;
		const range = document.createRange();
		range.setStart(span.firstChild!, 0);
		range.setEnd(span.firstChild!, 5);
		getSelection()!.removeAllRanges();
		getSelection()!.addRange(range);
		span.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
	});
	const box = page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
	const act = box.locator('button.primary');
	const before = (await act.boundingBox())!;
	await box.getByRole('button', { name: 'New note' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Start a note of your own on these words');
	await box.getByRole('button', { name: 'New note' }).click();
	await expect(act).toHaveText(/Make the note/);
	expect((await act.boundingBox())!.width).toBe(before.width);
	const title = box.getByRole('textbox', { name: 'the note’s title' });
	await expect(title).toHaveValue('Lemma 1');
	await title.fill('On X');
	await act.click();
	await expect(box).not.toBeAttached();
	await expect(page.locator(`.rendered[data-file="${WROTE}"]`)).toBeAttached();
	expect(kept.sent.at(-1)).toEqual({ path: '/api/note', v: 1, result: 1, proof: null, paragraph: null, quote: 'Let \\(X\\)', title: 'On X' });
});

test('Settings › Notes sends the new-note command to be set, saying that loom’s dialog waits, and Clear removes it; Documents names the notes folder', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack']) }, { 1: report }, new Set(), listing);
	await noting(page);
	let answer: () => void = () => {};
	let asked = 0;
	await page.route('**/api/settings', async (route: Route) => {
		if (route.request().method() !== 'POST') return route.fallback();
		await new Promise<void>((done) => ((answer = done), asked++)); // loom's dialog, outside the browser, until the person answers
		return route.fallback();
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await page.getByRole('button', { name: 'Settings' }).click();
	const settings = page.getByRole('dialog', { name: 'Settings' });
	await settings.getByRole('navigation').getByRole('button', { name: 'Notes' }).click();
	await expect(settings).toContainText('None set: loom writes each new note itself.');
	await settings.getByRole('textbox', { name: 'New-note command' }).fill('ed {link}');
	const set = settings.getByRole('button', { name: 'Set…' });
	await set.hover();
	await expect(page.getByRole('tooltip')).toContainText('loom asks you to confirm it in a dialog of its own, outside the browser');
	const before = await set.boundingBox();
	await set.click();
	await expect(settings.getByRole('status')).toHaveText('Confirm in loom’s dialog…');
	expect(await set.boundingBox()).toEqual(before);
	await expect.poll(() => asked).toBe(1);
	answer();
	await expect(settings.getByRole('status')).toHaveText('Set: loom runs ed {link}');
	expect(server.settings().notes).toEqual({ command: 'ed {link}' });
	await settings.getByRole('button', { name: 'Clear' }).click();
	await expect.poll(() => asked).toBe(2);
	answer();
	await expect(settings.getByRole('status')).toHaveText('None set: loom writes each new note itself.');
	await settings.getByRole('navigation').getByRole('button', { name: 'Documents' }).click();
	await expect(settings.getByRole('textbox', { name: 'Notes folder' })).toHaveValue('notes');
});
