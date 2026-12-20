import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { choose, pdf, serve } from './stand-in';

// Comments and suggestions on the page, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the records the viewer files: a selection files a note, in a result or in the prose outside every result, which is drawn on its words; hovering a mark shows its card over the page, by its words and never on them, and a click holds it until ×, Escape or a click elsewhere; a note's card resolves it, a suggestion's keeps, undoes and discards it, its changed formulas shown whole, struck then as they are now, typeset within its card, an `align`'s rows as a display; and nothing takes a column beside the page.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
/** Where the stand-in's line of text prints on its page: 40 pt Helvetica at (72, 600). */
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];

type Spot = { id: string; by: string; name?: string; time: string; body: string; state: string; result: number | null; span: [number, number] | null; now: string; boxes: [number, number, number, number, number][] };

/** Where the stand-in says a selection came from: Lemma 1's first words. */
const inLemma = { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 18], quote: 'Let \\(\\cX\\) be a', display: false };

/** The stand-in's records and the POSTs the viewer sent, by path; a selection comes from `picked`. */
async function keeping(page: Page, suggestions: (Spot & { old: string; new: string })[] = [], picked: Record<string, unknown> = inLemma) {
	const notes: (Spot & { quote: string })[] = [];
	const sent: Record<string, Record<string, unknown>[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: notes.filter((n) => n.state !== 'resolved'), suggestions: suggestions.filter((x) => x.state !== 'discarded'), problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: { cX: '\\mathcal{X}' } }));
	await page.route('**/api/{selection,comments,suggestions,keep,undo,resolve,reopen,discard}', async (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		(sent[path] ??= []).push(body);
		if (path === '/api/selection') return route.fulfill({ json: picked });
		if (path === '/api/comments') {
			const result = (body.result as number | null) ?? null;
			notes.push({ id: 'm-aaaaaaaa', by: 'person', name: 'Ada Lovelace', time: '2026-12-02T10:00:00+00:00', body: String(body.body), state: 'placed', result, span: [0, 18], now: String(body.quote), boxes: [words], quote: String(body.quote) });
			return route.fulfill({ status: 201, json: { id: 'm-aaaaaaaa' } });
		}
		const s = suggestions.find((x) => x.id === body.id) as ((typeof suggestions)[number] & { made?: boolean }) | undefined;
		// an undone Keep reads as already made until the compile after it places the edit again, as loom serve says
		if (s) s.state = path === '/api/keep' ? 'kept' : path === '/api/discard' ? 'discarded' : path === '/api/undo' ? 'stale' : 'placed';
		if (s) s.made = path === '/api/undo';
		const n = notes.find((x) => x.id === body.id);
		if (n) n.state = path === '/api/resolve' ? 'resolved' : 'placed';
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

/** The middle of the first page's first mark of `kind`. */
async function middleOf(page: Page, kind: string): Promise<{ x: number; y: number }> {
	const b = (await page.locator(`.page[data-page="1"] .mark.${kind}`).first().boundingBox())!;
	return { x: b.x + b.width / 2, y: b.y + b.height / 2 };
}

/** The first page's note mark, read in one step, since each refresh of the records draws it anew in the same place: its box in the view, and its edges as fractions of its page. */
function noteMark(page: Page) {
	return page.evaluate(() => {
		const el = document.querySelector('.page[data-page="1"] .mark.comment')!;
		const m = el.getBoundingClientRect();
		const p = el.closest('.page')!.getBoundingClientRect();
		return { box: { x: m.x, y: m.y, width: m.width, height: m.height }, left: (m.left - p.left) / p.width, top: (m.top - p.top) / p.height, bottom: (m.bottom - p.top) / p.height };
	});
}

test('a selection files a note as the LaTeX it came from, drawn on its words, its card shown over the page on hover and held on a click', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const sent = await keeping(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();

	expect(await select(page, 'Let', 'be a')).toContain('Let');
	await choose(page, 'Comment');
	const box = page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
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
	const wide = (await page.locator('.page[data-page="1"]').boundingBox())!.width;
	await box.getByRole('button', { name: 'File' }).click();
	await expect(box).not.toBeAttached();
	expect(sent['/api/comments']).toEqual([{ document: 'draft.tex', v: 1, result: 1, proof: null, paragraph: null, quote: 'Let \\(\\cX\\) be a', span: [0, 18], body: 'Is X algebraic?' }]);

	// drawn on its words, at rest, and nothing else; the pages keep their width, as nothing is kept beside them
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	const placed = await noteMark(page);
	expect(placed.left).toBeCloseTo(71 / 612, 2);
	expect(placed.top).toBeCloseTo((792 - 641) / 792, 2);
	expect(placed.bottom).toBeCloseTo((792 - 589) / 792, 2);
	await expect(page.getByRole('dialog', { name: 'comment' })).not.toBeAttached();
	await expect(page.locator('.card')).toHaveCount(0);
	expect(await filedOn!.evaluate((sheet) => sheet.isConnected)).toBe(true);
	expect((await page.locator('.page[data-page="1"]').boundingBox())!.width).toBe(wide);

	// hovered, its card shows over the page, by its words and not on them, and goes once the pointer leaves both
	const opened = page.getByRole('dialog', { name: 'comment' });
	await page.mouse.move(placed.box.x + 20, placed.box.y + placed.box.height / 2);
	await expect(opened).toContainText('Is X algebraic?');
	// filed by the person, it names them as their settings do
	await expect(opened.locator('header')).toContainText('Ada Lovelace · 2026-12-02');
	const card = (await opened.boundingBox())!;
	expect(overlaps(card, (await noteMark(page)).box)).toBe(false);
	expect(overlaps(card, (await page.locator('.page[data-page="1"]').boundingBox())!)).toBe(true);
	await page.mouse.move(card.x + 20, card.y + 10, { steps: 4 }); // into the card, which stays
	await page.waitForTimeout(400);
	await expect(opened).toBeVisible();
	await page.mouse.move(5, 790);
	await expect(opened).not.toBeAttached();

	// clicked, it is held: the pointer leaving does not take it, and ×, Escape or a click elsewhere on the pages does
	for (const shut of ['×', 'Escape', 'elsewhere']) {
		await page.mouse.click(placed.box.x + 20, placed.box.y + placed.box.height / 2);
		await page.mouse.move(5, 790);
		await page.waitForTimeout(400);
		await expect(opened).toBeVisible();
		if (shut === '×') await opened.getByRole('button', { name: 'Close' }).click();
		else if (shut === 'Escape') await page.keyboard.press('Escape');
		else await page.mouse.click(placed.box.x + 20, placed.box.y + 300);
		await expect(opened).not.toBeAttached();
	}

	// its card resolves it, says so, and reopens it in the same place
	await page.mouse.click(placed.box.x + 20, placed.box.y + placed.box.height / 2);
	await opened.getByRole('button', { name: 'Resolve' }).click();
	expect(sent['/api/resolve']).toEqual([{ document: 'draft.tex', id: 'm-aaaaaaaa' }]);
	await expect(opened).toContainText('Resolved.');
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(0);
	await opened.getByRole('button', { name: 'Reopen' }).click();
	expect(sent['/api/reopen']).toEqual([{ document: 'draft.tex', id: 'm-aaaaaaaa' }]);
	await expect(opened.getByRole('button', { name: 'Resolve' })).toBeVisible();
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	expect(errors).toEqual([]);
});

test('a suggestion’s card, its new text typeset, keeps it, undoes it and discards it without moving, and a stale one’s card opens from the line of its statement', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] }, 2: { block, results: [lemma] } });
	const suggestion = { id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: 'Name the stack.', state: 'placed', result: 1, span: [4, 15] as [number, number], now: 'a stack', boxes: [words], old: 'a stack', new: 'a stack \\(\\cX\\)' };
	const stale = { ...suggestion, id: 's-bbbbbbbb', state: 'stale', span: null, now: '', boxes: [], old: 'the hypothesis that \\(\\mathcal X\\) have affine diagonal cannot simply be dropped', new: 'the hypothesis that \\(\\mathcal X\\) has affine diagonal cannot be dropped', body: '' };
	const sent = await keeping(page, [suggestion, stale]);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	// at rest, no card: the pending one marks its words, the stale one the first line of its statement, on the page and never beside it
	await expect(page.locator('.page[data-page="1"] .mark.suggestion')).toHaveCount(1);
	await expect(page.locator('.page[data-page="1"] .mark.stale')).toHaveCount(1);
	await expect(page.locator('.card')).toHaveCount(0);
	const [tick, sheet] = [(await page.locator('.mark.stale').boundingBox())!, (await page.locator('.page[data-page="1"]').boundingBox())!];
	expect(tick.x).toBeGreaterThan(sheet.x + 0.1 * sheet.width);
	expect(tick.width).toBeGreaterThan(0.5 * sheet.width);

	// the stale one's card, held from that line, cannot be kept, and typesets its words
	await page.mouse.click((await middleOf(page, 'stale')).x, (await middleOf(page, 'stale')).y);
	const gone = page.locator('.card[data-record="s-bbbbbbbb"]');
	await expect(gone).toContainText('it cannot be kept.');
	await expect(gone.locator('.edit mjx-container')).toBeAttached();
	await expect(gone.locator('.edit')).not.toContainText('\\(');
	await expect(gone.getByRole('button', { name: 'Keep' })).toHaveCount(0);
	await page.keyboard.press('Escape');

	const at = await middleOf(page, 'suggestion');
	await page.mouse.click(at.x, at.y);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await expect(card).toContainText('Name the stack.');
	await expect(card.locator('.edit ins mjx-container')).toBeAttached();
	expect(overlaps((await card.boundingBox())!, (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!)).toBe(false);

	await card.getByRole('button', { name: 'Keep' }).click();
	await expect(card).toContainText('Kept in the source.');
	expect(sent['/api/keep']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa' }]);
	await expect(page.locator('.mark.suggestion')).toHaveCount(0);

	// undone, it says so and offers nothing until the compile places it again, drawn nowhere meanwhile; nothing moves
	const was = (await card.boundingBox())!;
	await card.getByRole('button', { name: 'Undo' }).click();
	await expect(card).toContainText('Undone. It stands here again once the source compiles.');
	expect(sent['/api/undo']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa' }]);
	await expect(card.getByRole('button')).toHaveCount(1); // its × alone
	await expect(page.locator('.mark.suggestion, .mark.stale[data-record="s-aaaaaaaa"]')).toHaveCount(0);
	expect([(await card.boundingBox())!.x, (await card.boundingBox())!.y]).toEqual([was.x, was.y]);
	suggestion.state = 'placed';
	server.next({ pdf: 2, pages: 2 });
	await expect(card.getByRole('button', { name: 'Keep' })).toBeVisible();
	await expect(page.locator('.mark.suggestion')).toHaveCount(1);
	expect([(await card.boundingBox())!.x, (await card.boundingBox())!.y]).toEqual([was.x, was.y]);

	await card.getByRole('button', { name: 'Discard' }).click();
	await expect(card).toContainText('Discarded.');
	expect(sent['/api/discard']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa' }]);
	await expect(page.locator('.mark.suggestion')).toHaveCount(0);
	await card.getByRole('button', { name: 'Reopen' }).click();
	await expect(card.getByRole('button', { name: 'Keep' })).toBeVisible();
	expect(errors).toEqual([]);
});

test('a suggestion’s Edit makes its new text editable as source, Escape leaves the agent’s, and Keep writes the person’s, read as kept with their edit beside what was proposed', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const suggestion = { id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: 'Name the stack.', state: 'placed', result: 1, span: [4, 15] as [number, number], now: 'a stack', boxes: [words], old: 'a stack', new: 'a stack \\(\\cX\\)' };
	const sent = await keeping(page, [suggestion]);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const at = await middleOf(page, 'suggestion');
	await page.mouse.click(at.x, at.y);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	const field = card.getByRole('textbox', { name: 'the new text, as LaTeX' });

	// Edit opens the agent's text as source, focused; Escape leaves it as it was, the card still held
	await card.getByRole('button', { name: 'Edit' }).click();
	await expect(field).toBeFocused();
	await expect(field).toHaveValue('a stack \\(\\cX\\)');
	await field.fill('a stack \\(\\cY\\)');
	await page.keyboard.press('Escape');
	await expect(field).toHaveCount(0);
	await expect(card).toBeVisible();
	await expect(card.getByRole('button', { name: 'Discard' })).toBeVisible();
	await card.getByRole('button', { name: 'Edit' }).click();
	await expect(field).toHaveValue('a stack \\(\\cX\\)');

	// the typeset change follows the field; Cancel and Keep stand in Discard's place
	await field.fill('an algebraic stack');
	await expect(card.locator('.edit ins')).toContainText('algebraic');
	await expect(card.locator('.edit mjx-container')).toHaveCount(0);
	await expect(card.getByRole('button', { name: 'Discard' })).toHaveCount(0);
	await expect(card.getByRole('button', { name: 'Cancel' })).toBeVisible();
	if (process.env.LOOM_SHOTS) await card.screenshot({ path: `${process.env.LOOM_SHOTS}/card-editing.png` });
	await card.getByRole('button', { name: 'Keep' }).click();
	await expect(card).toContainText('Kept in the source, with your edit.');
	expect(sent['/api/keep']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa', new: 'an algebraic stack' }]);
	await expect(card.locator('.edit ins')).toContainText('algebraic');
	await expect(card.locator('.proposed')).toContainText('Proposed');
	await expect(card.locator('.proposed ins mjx-container')).toBeAttached();
	await expect(field).toHaveCount(0);
	if (process.env.LOOM_SHOTS) await card.screenshot({ path: `${process.env.LOOM_SHOTS}/card-kept-edited.png` });
	await card.getByRole('button', { name: 'Undo' }).click();
	expect(sent['/api/undo']).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa' }]);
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
	await choose(page, 'Comment');
	const box = page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
	await expect(box).toContainText('Comment on Subsection 3.1 (Euler classes)');
	await page.keyboard.type('Which letters?');
	await box.getByRole('button', { name: 'File' }).click();
	await expect(box).not.toBeAttached();
	expect(sent['/api/comments']).toEqual([{ document: 'draft.tex', v: 1, result: null, proof: null, paragraph: 4, quote: 'Let \\(\\cX\\) be a', span: [0, 18], body: 'Which letters?' }]);
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	expect(errors).toEqual([]);
});

/** The suggestions of the author's review of relloc: formulas changed inside them, and an `align`'s rows changed. */
const ALIGN = String.raw`&h^{-1}(\iota^*L_{\mathcal Y^T/\mathcal Y})^f \to h^{-1}(L_{M^T/\mathcal Y})^f \xrightarrow{h^{-1}(\beta^f)} h^{-1}(L_{M^T/\mathcal Y^T})^f \to \dots\\\dots \to ~& h^{0}(\iota^*L_{\mathcal Y^T/\mathcal Y})^f`;
const FAULTS: [string, string, string, number][] = [
	['formulas changed inside them', String.raw`Because \(T\) acts trivially on \(\mathcal M^T\) and \(\mathcal Y^T\), \(L_{\mathcal M^T/\mathcal Y^T}\) is of pure weight zero`, String.raw`Because \(T\) acts trivially on \(M^T\) and \(\mathcal Y^T\), \(L_{M^T/\mathcal Y^T}\) is of pure weight zero`, 0],
	['an align’s rows', ALIGN, ALIGN.replaceAll('\\iota^*', '(\\pi^T)^*'), 2]
];
for (const [name, old, now, displays] of FAULTS) {
	test(`a suggestion on ${name} shows each changed formula whole, struck then as it is now, typeset with no error and within the card`, async ({ page }) => {
		await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
		await keeping(page, [{ id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: '', state: 'placed', result: 1, span: [4, 15], now: old, boxes: [words], old, new: now }]);
		await page.setViewportSize({ width: 1280, height: 800 });
		await page.goto('/');
		const at = await middleOf(page, 'suggestion');
		await page.mouse.click(at.x, at.y);
		const card = page.locator('.card[data-record="s-aaaaaaaa"]');
		const edit = card.locator('.edit');
		await expect(edit.locator('del mjx-container').first()).toBeAttached();
		await expect(edit.locator('ins mjx-container').first()).toBeAttached();
		await expect(edit.locator('mjx-container[display="true"]')).toHaveCount(displays);
		await expect(edit.locator('[data-mml-node="merror"], code.unset')).toHaveCount(0);
		await expect(edit).not.toContainText('\\');
		const box = (await card.boundingBox())!;
		for (const f of await edit.locator('mjx-container').all()) {
			const b = (await f.boundingBox())!;
			expect(b.x >= box.x && b.x + b.width <= box.x + box.width).toBe(true);
		}
		// a display scrolls sideways inside the card should it be wider than the card, which at the text block's width it need not be
		for (const f of await edit.locator('mjx-container[display="true"]').all()) expect(await f.evaluate((e) => getComputedStyle(e).overflowX)).toBe('auto');
	});
}
