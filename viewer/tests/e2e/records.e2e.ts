import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Notes and suggested edits on the page, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the records the viewer files: a selection files a note, in a result or in the prose outside every result, which is drawn on its words and opens beside them, never on them; a suggestion's card keeps it and undoes it.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
/** Where the stand-in's line of text prints on its page: 40 pt Helvetica at (72, 600). */
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];

type Spot = { id: string; by: string; time: string; body: string; state: string; result: number | null; span: [number, number] | null; now: string; boxes: [number, number, number, number, number][] };

/** Where the stand-in says a selection came from: Lemma 1's first words. */
const inLemma = { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 18], quote: 'Let \\(\\cX\\) be a', display: false };

/** The stand-in's records and the POSTs the viewer sent, by path; a selection comes from `picked`. */
async function keeping(page: Page, suggestions: (Spot & { old: string; new: string })[] = [], picked: Record<string, unknown> = inLemma) {
	const notes: (Spot & { quote: string })[] = [];
	const sent: Record<string, Record<string, unknown>[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes, suggestions, problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: { cX: '\\mathcal{X}' } }));
	await page.route('**/api/{selection,notes,suggestions,keep,undo}', async (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		(sent[path] ??= []).push(body);
		if (path === '/api/selection') return route.fulfill({ json: picked });
		if (path === '/api/notes') {
			const result = (body.result as number | null) ?? null;
			notes.push({ id: 'n-aaaaaaaa', by: 'person', time: '2026-12-02T10:00:00+00:00', body: String(body.body), state: 'placed', result, span: [0, 18], now: String(body.quote), boxes: [words], quote: String(body.quote) });
			return route.fulfill({ status: 201, json: { id: 'n-aaaaaaaa' } });
		}
		const s = suggestions.find((x) => x.id === body.id);
		if (s) s.state = path === '/api/keep' ? 'kept' : 'placed';
		return route.fulfill({ json: { act: 'k-aaaaaaaa' } });
	});
	return sent;
}

/** Select the words from `from` to the end of `to` in the first page's text, as a drag would, and let go. */
async function select(page: Page, from: string, to: string): Promise<string> {
	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	return page.evaluate(
		([from, to]) => {
			const spans = [...document.querySelectorAll('.page[data-page="1"] .textLayer span')].filter((s) => s.firstChild?.nodeType === 3);
			const a = spans.find((s) => s.textContent?.includes(from))!;
			const b = spans.find((s) => s.textContent?.includes(to))!;
			const range = document.createRange();
			range.setStart(a.firstChild!, a.textContent!.indexOf(from));
			range.setEnd(b.firstChild!, b.textContent!.indexOf(to) + to.length);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
			b.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
			return range.toString();
		},
		[from, to]
	);
}

function overlaps(a: { x: number; y: number; width: number; height: number }, b: { x: number; y: number; width: number; height: number }): boolean {
	return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

/** The first page's note mark, read in one step, since each refresh of the records draws it anew in the same place: its box in the view, and its edges as fractions of its page. */
function noteMark(page: Page) {
	return page.evaluate(() => {
		const el = document.querySelector('.page[data-page="1"] .mark.note')!;
		const m = el.getBoundingClientRect();
		const p = el.closest('.page')!.getBoundingClientRect();
		return { box: { x: m.x, y: m.y, width: m.width, height: m.height }, left: (m.left - p.left) / p.width, top: (m.top - p.top) / p.height, bottom: (m.bottom - p.top) / p.height };
	});
}

test('a selection files a note as the LaTeX it came from, drawn on its words and opened beside them', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const sent = await keeping(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();

	expect(await select(page, 'Let', 'be a')).toContain('Let');
	const box = page.getByRole('dialog', { name: 'note or suggestion on the selection' });
	await expect(box).toContainText('Lemma 1');
	await expect(box.locator('.source')).toHaveText('Let \\(\\cX\\) be a');
	expect(sent['/api/selection'][0]).toMatchObject({ v: 1, page: 1 });
	const at = sent['/api/selection'][0] as { x: number; y: number };
	expect(at.y).toBeGreaterThan(590);
	expect(at.y).toBeLessThan(650);
	// the box stands below the selected words, not on them
	const picked = await page.locator('.picked').first().boundingBox();
	expect(overlaps(picked!, (await box.boundingBox())!)).toBe(false);

	await page.keyboard.type('Is X algebraic?');
	const filedOn = await page.locator('.sheet').elementHandle();
	await box.getByRole('button', { name: 'File' }).click();
	await expect(box).not.toBeAttached();
	expect(sent['/api/notes']).toEqual([{ v: 1, result: 1, proof: null, paragraph: null, quote: 'Let \\(\\cX\\) be a', span: [0, 18], body: 'Is X algebraic?' }]);
	// the first note opens the column its card stands in, so the pages are laid out anew beside it, in a sheet that replaces the one the note was filed on
	await expect.poll(() => filedOn!.evaluate((sheet) => sheet.isConnected)).toBe(false);

	// drawn on its words, at rest, and nothing else
	await expect(page.locator('.page[data-page="1"] .mark.note')).toHaveCount(1);
	const placed = await noteMark(page);
	expect(placed.left).toBeCloseTo(71 / 612, 2);
	expect(placed.top).toBeCloseTo((792 - 641) / 792, 2);
	expect(placed.bottom).toBeCloseTo((792 - 589) / 792, 2);
	await expect(page.getByRole('dialog', { name: 'note' })).not.toBeAttached();
	await expect(page.locator('.card')).toHaveCount(0);

	// opened by a click on its words, beside them
	await page.mouse.click(placed.box.x + 20, placed.box.y + placed.box.height / 2);
	const opened = page.getByRole('dialog', { name: 'note' });
	await expect(opened).toContainText('Is X algebraic?');
	expect(overlaps((await opened.boundingBox())!, (await noteMark(page)).box)).toBe(false);
	await page.keyboard.press('Escape');
	await expect(opened).not.toBeAttached();
	expect(errors).toEqual([]);
});

test('a suggestion’s card, its new text typeset, keeps it and undoes it', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const suggestion = { id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: 'Name the stack.', state: 'placed', result: 1, span: [4, 15] as [number, number], now: 'a stack', boxes: [words], old: 'a stack', new: 'a stack \\(\\cX\\)' };
	const stale = { ...suggestion, id: 's-bbbbbbbb', state: 'stale', span: null, now: '', boxes: [], old: 'over', new: 'above', body: '' };
	const sent = await keeping(page, [suggestion, stale]);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	// a stale suggestion is listed beside its statement, never drawn in the text, and cannot be kept
	const gone = page.locator('.card[data-record="s-bbbbbbbb"]');
	await expect(gone).toContainText('it cannot be kept');
	await expect(gone.getByRole('button', { name: 'Keep' })).toHaveCount(0);

	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await expect(card).toContainText('Name the stack.');
	await expect(card.locator('.edit ins mjx-container')).toBeAttached();
	await expect(page.locator('.page[data-page="1"] .mark.suggestion')).toHaveCount(1);
	expect(overlaps((await card.boundingBox())!, (await page.locator('.page[data-page="1"]').boundingBox())!)).toBe(false);
	expect(overlaps((await card.boundingBox())!, (await gone.boundingBox())!)).toBe(false);

	await card.getByRole('button', { name: 'Keep' }).click();
	await expect(card).toContainText('Kept in the source.');
	expect(sent['/api/keep']).toEqual([{ id: 's-aaaaaaaa' }]);
	await expect(page.locator('.mark.suggestion')).toHaveCount(0);

	await card.getByRole('button', { name: 'Undo' }).click();
	await expect(card.getByRole('button', { name: 'Keep' })).toBeVisible();
	expect(sent['/api/undo']).toEqual([{ id: 's-aaaaaaaa' }]);
	await expect(page.locator('.mark.suggestion')).toHaveCount(1);
	expect(errors).toEqual([]);
});

test('words in the prose outside every result file a note on their paragraph, named by its section', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [] } });
	const prose = { result: null, proof: null, paragraph: 4, head: 'Subsection 3.1 (Euler classes)', span: [0, 18], quote: 'Let \\(\\cX\\) be a', display: false };
	const sent = await keeping(page, [], prose);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();

	await select(page, 'Let', 'be a');
	const box = page.getByRole('dialog', { name: 'note or suggestion on the selection' });
	await expect(box).toContainText('Subsection 3.1 (Euler classes)');
	await expect(box.getByRole('button', { name: 'Suggest an edit' })).toBeEnabled();
	await page.keyboard.type('Which letters?');
	await box.getByRole('button', { name: 'File' }).click();
	await expect(box).not.toBeAttached();
	expect(sent['/api/notes']).toEqual([{ v: 1, result: null, proof: null, paragraph: 4, quote: 'Let \\(\\cX\\) be a', span: [0, 18], body: 'Which letters?' }]);
	await expect(page.locator('.page[data-page="1"] .mark.note')).toHaveCount(1);
	expect(errors).toEqual([]);
});
