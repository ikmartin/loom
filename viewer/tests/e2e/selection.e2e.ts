import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The button at selected words, against a stand-in for `loom serve` (`stand-in.ts`): a selection shows it alone, a click opens its menu, which offers what works where the words are (Comment, Suggest, New note and Quote on the PDF; Quote alone on a file's page or source, its hover card saying why), each act doing what it says; neither the button nor an act ends the selection, and Escape closes the menu.

test.use({ permissions: ['clipboard-read', 'clipboard-write'], viewport: { width: 1280, height: 800 } });

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['lem:one'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const inLemma = { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 5], quote: 'Let X', display: false };
const listing = {
	quilt: 'paper',
	document: 'draft.tex',
	files: [
		{ path: 'draft.tex', opens: 'document' },
		{ path: 'notes/a.md', opens: 'markup' }
	]
};

/** The stand-in, a selection mapping to `picked`, and every POST the viewer sent, by path. */
async function stand(page: Page, picked: object = inLemma): Promise<Record<string, unknown[]>> {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } }, new Set(), listing);
	const sent: Record<string, unknown[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{selection,comments,suggestions,note,label}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		(sent[path] ??= []).push(route.request().postDataJSON());
		return route.fulfill({ json: path === '/api/selection' ? picked : {} });
	});
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html: '<h1 data-line="1">A</h1><p data-line="3">Even cycles meet every odd one.</p>', why: null, message: '', refused: [] } }));
	await page.route('**/api/source?*', (route: Route) => route.fulfill({ body: '# A\n\nEven cycles meet every odd one.\n', contentType: 'text/plain' }));
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	return sent;
}

/** Select `words` in the first text under `within` holding them, as a drag would, and let go. */
async function select(page: Page, within: string, words: string): Promise<void> {
	await page.evaluate(
		([within, words]) => {
			const walk = document.createTreeWalker(document.querySelector(within)!, NodeFilter.SHOW_TEXT);
			let text = walk.nextNode();
			while (text && !text.textContent?.includes(words)) text = walk.nextNode();
			const el = text!.parentElement!;
			const range = document.createRange();
			range.setStart(text!, text!.textContent!.indexOf(words));
			range.setEnd(text!, text!.textContent!.indexOf(words) + words.length);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
			el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
		},
		[within, words]
	);
}

const selected = (page: Page) => page.evaluate(() => getSelection()!.toString());
const button = (page: Page) => page.getByRole('button', { name: 'Act on the selected words' });
const menu = (page: Page) => page.getByRole('menu');
const box = (page: Page) => page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });

test('a selection on the PDF shows the button alone at its end; a click, never a hover, opens the menu, and Escape closes it, the words still selected', async ({ page }) => {
	await stand(page);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await expect(button(page)).toBeVisible();
	await expect(box(page)).toHaveCount(0);
	await expect(menu(page)).toHaveCount(0);
	// at the end of the words, on their line
	const words = await page.evaluate(() => getSelection()!.getRangeAt(0).getBoundingClientRect().toJSON());
	const at = (await button(page).boundingBox())!;
	expect(at.x).toBeGreaterThanOrEqual(words.right);
	expect(at.x).toBeLessThan(words.right + 12);
	expect(at.y + at.height / 2).toBeCloseTo(words.top + words.height / 2, -1);
	expect(at.width).toBe(28);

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
	expect(await selected(page)).toBe('Let X');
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
	});
}

test('Quote copies the words with a link back to their result, writes nothing, and keeps the selection', async ({ page }) => {
	const sent = await stand(page);
	await select(page, '.page[data-page="1"] .textLayer', 'Let X');
	await button(page).click();
	await menu(page).getByRole('menuitem', { name: 'Quote' }).click();
	await expect(menu(page).getByRole('status')).toHaveText('Copied, with a link back');
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('> Let X\n\n— <loom:lem:one>\n');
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
	test(`on a note’s page (${view}) the menu offers Quote alone, its hover card saying why, and Quote links back to the note`, async ({ page }) => {
		const sent = await stand(page);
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
		await expect(page.getByRole('tooltip')).toContainText('Comments, suggestions and new notes start from words on the document’s PDF');
		await button(page).click();
		await expect(menu(page).getByRole('menuitem')).toHaveText(['Quote']);
		await menu(page).getByRole('menuitem', { name: 'Quote' }).click();
		await expect(menu(page).getByRole('status')).toHaveText('Copied, with a link back');
		expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('> Even cycles\n\n— [a.md](/notes/a.md)\n');
		expect(await selected(page)).toBe('Even cycles');
		expect(sent['/api/selection']).toBeUndefined();
	});
}
