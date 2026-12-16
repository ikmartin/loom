import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The button at selected words, against a stand-in for `loom serve` (`stand-in.ts`): a selection shows it alone, a click opens its menu, which offers what works where the words are (Comment, Suggest, New note and Quote on the PDF; Quote alone on a file's page where loom cannot place them, its hover card saying why), each act doing what it says; neither the button nor an act ends the selection, and Escape closes the menu.

test.use({ permissions: ['clipboard-read', 'clipboard-write'], viewport: { width: 1280, height: 800 } });

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['lem:one'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const inLemma = { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 10], quote: 'Let \\(X\\)', display: false };
const listing = {
	quilt: 'paper',
	files: [
		{ path: 'draft.tex', opens: 'document' },
		{ path: 'notes/a.md', opens: 'markup' }
	]
};

/** The stand-in, a selection mapping to `picked` once `answer` (if given) resolves, and every POST the viewer sent, by path. */
async function stand(page: Page, picked: object | null = inLemma, answer?: Promise<void>): Promise<Record<string, unknown[]>> {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } }, new Set(), listing);
	const sent: Record<string, unknown[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{selection,comments,suggestions,note,label}', async (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		(sent[path] ??= []).push(route.request().postDataJSON());
		if (path === '/api/selection') await answer;
		if (path === '/api/selection' && !picked) return route.fulfill({ status: 500, json: {} });
		return route.fulfill({ json: path === '/api/selection' ? picked : {} });
	});
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html: '<h1 data-line="1">A</h1><p data-line="3">Even cycles meet every odd one.</p>', why: null, message: '', refused: [] } }));
	await page.route('**/api/source?*', (route: Route) => route.fulfill({ body: '# A\n\nEven cycles meet every odd one.\n', contentType: 'text/plain' }));
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	return sent;
}

/** Select `words` in the first text under `within` holding them, as a drag would, and let go; `keys`, as the keyboard would, with no pointer. */
async function select(page: Page, within: string, words: string, keys = false): Promise<void> {
	await page.evaluate(
		([within, words, keys]) => {
			const walk = document.createTreeWalker(document.querySelector(within)!, NodeFilter.SHOW_TEXT);
			let text = walk.nextNode();
			while (text && !text.textContent?.includes(words)) text = walk.nextNode();
			const el = text!.parentElement!;
			const range = document.createRange();
			range.setStart(text!, text!.textContent!.indexOf(words));
			range.setEnd(text!, text!.textContent!.indexOf(words) + words.length);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
			if (!keys) el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
		},
		[within, words, keys] as const
	);
}

const selected = (page: Page) => page.evaluate(() => getSelection()!.toString());
const button = (page: Page) => page.getByRole('button', { name: 'Act on the selected words' });
const menu = (page: Page) => page.getByRole('menu');
const box = (page: Page) => page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });

test('a selection on the PDF shows the button alone, hung below the end of its words; a click, never a hover, opens the menu, and Escape closes it, the words still selected', async ({ page }) => {
	await stand(page);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await expect(button(page)).toBeVisible();
	await expect(box(page)).toHaveCount(0);
	await expect(menu(page)).toHaveCount(0);
	// just below the end of the words, never on their line
	const words = await page.evaluate(() => getSelection()!.getRangeAt(0).getBoundingClientRect().toJSON());
	const at = (await button(page).boundingBox())!;
	expect(Math.abs(at.x + at.width - words.right)).toBeLessThan(2);
	expect(at.y).toBeGreaterThanOrEqual(words.bottom);
	expect(at.y).toBeLessThan(words.bottom + 4);
	expect([at.width, at.height]).toEqual([28, 28]);

	await button(page).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Comment, suggest an edit, start a note, or quote these words.');
	await page.waitForTimeout(400);
	await expect(menu(page)).toHaveCount(0);
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Comment', 'Suggest', 'New note', 'Quote']);
	expect(await selected(page)).toBe('Let X');
	await menu(page).getByRole('menuitem', { name: 'Suggest' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('only Keep writes it into your file');
	expect(await selected(page)).toBe('Let X');

	await page.keyboard.press('Escape');
	await expect(menu(page)).toHaveCount(0);
	await expect(button(page)).toBeVisible();
	expect(await selected(page)).toBe('Let X');

	// from the keyboard, the first act takes the focus and the arrows step
	await button(page).focus();
	await page.keyboard.press('Enter');
	await expect(menu(page).getByRole('menuitem', { name: 'Comment' })).toBeFocused();
	await page.keyboard.press('ArrowDown');
	await expect(menu(page).getByRole('menuitem', { name: 'Suggest' })).toBeFocused();
	await page.keyboard.press('Escape');
	await expect(menu(page)).toHaveCount(0);
	await expect(button(page)).toBeFocused();
	expect(await selected(page)).toBe('Let X');

	// Tab out of the menu closes it
	await page.keyboard.press('Enter');
	await page.keyboard.press('ArrowUp');
	await expect(menu(page).getByRole('menuitem', { name: 'Quote' })).toBeFocused();
	await page.keyboard.press('Tab');
	await expect(menu(page)).toHaveCount(0);
	expect(await selected(page)).toBe('Let X');
});

test('a selection made from the keyboard is offered the button once it settles, and again once Shift and an arrow widen it', async ({ page }) => {
	await stand(page);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X', true);
	await expect(button(page)).toBeVisible();
	await page.keyboard.press('Shift+ArrowRight');
	await expect.poll(() => selected(page)).toBe('Let X ');
	await expect(button(page)).toBeVisible();
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Comment', 'Suggest', 'New note', 'Quote']);
});

test('the button shows with Quote while loom finds the words’ source, the other acts join it once it answers without the button moving, and with no answer Quote copies the words as printed', async ({ page }) => {
	let answer = () => {};
	await stand(page, inLemma, new Promise<void>((done) => (answer = done)));
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Quote']);
	const before = await button(page).boundingBox();
	answer();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Comment', 'Suggest', 'New note', 'Quote']);
	expect(await button(page).boundingBox()).toEqual(before);
});

test('where loom serve does not say where the words come from, Quote copies them as the PDF prints them, linked to the document', async ({ page }) => {
	await stand(page, null);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await button(page).hover();
	await expect(page.getByRole('tooltip')).toContainText('nothing is filed on them yet');
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Quote']);
	await menu(page).getByRole('menuitem', { name: 'Quote' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('a link to the file draft.tex');
	await menu(page).getByRole('menuitem', { name: 'Quote' }).click();
	await expect(page.getByRole('status')).toHaveText('Copied, with a link back');
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('> Let X\n\n— [draft.tex](/draft.tex)\n');
});

for (const [act, head, field] of [
	['Comment', 'Comment on Lemma 1', 'your comment'],
	['Suggest', 'Suggest an edit to Lemma 1', 'the new text, as LaTeX'],
	['New note', 'New note on Lemma 1', 'Title']
]) {
	test(`${act} opens the filing box on the words with its kind chosen and its field in hand`, async ({ page }) => {
		await stand(page);
		await select(page, '.page[data-page="1"] .textLayer', 'Let X');
		await button(page).click();
		await menu(page).getByRole('menuitem', { name: act, exact: true }).click();
		await expect(menu(page)).toHaveCount(0);
		await expect(button(page)).toHaveCount(0);
		await expect(box(page).locator('header')).toHaveText(head);
		await expect(box(page).getByRole('button', { name: 'Comment' })).toHaveCount(0);
		await expect(box(page).getByRole('textbox', { name: field })).toBeFocused();
		// the words stay marked while the box has the focus
		await expect(page.locator('.picked')).toHaveCount(1);
		// Suggest's field holds the words' LaTeX, so they are not shown again above it, nor how they read until they change
		await expect(box(page).locator('.source')).toHaveCount(act === 'Suggest' ? 0 : 1);
		if (act !== 'Suggest') return;
		await expect(box(page).locator('.preview')).toHaveCount(0);
		await page.keyboard.type('Y');
		await expect(box(page).locator('.preview')).toBeVisible();
	});
}

test('Quote copies the words with a link back to their result, writes nothing, and keeps the selection', async ({ page }) => {
	const sent = await stand(page);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await button(page).click();
	await menu(page).getByRole('menuitem', { name: 'Quote' }).click();
	await expect(page.getByRole('status')).toHaveText('Copied, with a link back');
	// the words as their LaTeX source, since loom mapped them
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('> Let \\(X\\)\n\n— <loom:lem:one>\n');
	await expect(menu(page)).toHaveCount(0);
	expect(await selected(page)).toBe('Let X');
	expect(Object.keys(sent)).toEqual(['/api/selection']);
});

test('the menu offers only what works: no Suggest where the words stand for the whole statement, Quote alone where they have no source', async ({ page }) => {
	await stand(page, { ...inLemma, quote: '', span: null });
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await button(page).hover();
	await expect(page.getByRole('tooltip')).toContainText('no edit can be suggested on them');
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Comment', 'New note', 'Quote']);

	await page.unroute('**/api/{selection,comments,suggestions,note,label}');
	await page.route('**/api/selection', (route: Route) => route.fulfill({ json: { result: null, proof: null, paragraph: null, span: null, quote: '', display: false } }));
	await page.keyboard.press('Escape');
	await select(page, '.page[data-page="1"] .textLayer', 'be a');
	await button(page).hover();
	await expect(page.getByRole('tooltip')).toContainText('nothing is filed on them');
	await button(page).click();
	await expect(menu(page).getByRole('menuitem')).toHaveText(['Quote']);
});

for (const view of ['Rendered', 'Verbatim']) {
	test(`on a note’s words loom cannot place (${view}) the menu offers Quote alone, its hover card saying why, and copies them with a link back to the note`, async ({ page }) => {
		const sent = await stand(page, null);
		await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: '▸ notes' }).click();
		await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: 'a.md' }).click();
		await expect(page.locator('.rendered')).toContainText('Even cycles');
		if (view === 'Verbatim') {
			await page.getByRole('button', { name: 'View', exact: true }).click();
			await page.getByRole('menuitemradio', { name: 'Verbatim' }).click();
		}
		const within = view === 'Rendered' ? '.rendered' : '.source';
		await expect(page.locator(within).getByText('Even cycles meet')).toBeVisible();
		await select(page, within, 'Even cycles');
		await button(page).hover();
		await expect(page.getByRole('tooltip')).toContainText('nothing is filed on them');
		await button(page).click();
		await expect(menu(page).getByRole('menuitem')).toHaveText(['Quote']);
		await menu(page).getByRole('menuitem', { name: 'Quote' }).click();
		await expect(page.getByRole('status')).toHaveText('Copied, with a link back');
		expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('> Even cycles\n\n— [a.md](/notes/a.md)\n');
		expect(await selected(page)).toBe('Even cycles');
		// this page marks no place of its words, and a source always does
		expect(sent['/api/selection']).toEqual(view === 'Rendered' ? undefined : [{ document: 'notes/a.md', digest: '', at: [5, 16] }]);
	});
}
