import type { Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// A macro of a document's own preamble, which `/api/macros?document=` gives with the quilt's, reaches the cards of that document's records and of no other's, against a stand-in for `loom serve` (`stand-in.ts`): a suggestion using `\potE` sets it on its card in Docs and in Review, and the same words filed on a second document show it as MathJax shows a macro it does not know.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['stack'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const T = '2026-12-02T10:00:00+00:00';
const TEXT = 'Let \\(\\potE\\) be a complex over a field.';
const span = [TEXT.indexOf('a complex'), TEXT.indexOf('a complex') + 9];
const edit = { kind: 'suggestion', id: 's-aaaaaaaa', record: 's-aaaaaaaa', state: 'placed', by: 'agent', time: T, span, old: 'a complex', new: 'the complex \\(\\potE^f\\)', body: '', now: 'a complex', head: 'Lemma 1', text: TEXT, file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };
const other = { ...edit, id: 's-bbbbbbbb', record: 's-bbbbbbbb', document: 'other.tex', file: 'other.tex' };
const UNKNOWN = '[data-mml-node="mtext"][fill="red"]';

test('a document’s own macro is set on its cards and unknown to another document’s', async ({ page }) => {
	await serve(page, { 1: pdf(['Let E be a complex', 'two']) }, { 1: { block, results: [lemma], printed: {} } });
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [{ ...edit, id: 's-aaaaaaaa', result: 1, boxes: [[1, 72, 590, 300, 640]] }], problems: [] } }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits([edit, other]) }));
	const asked: string[] = [];
	await page.route('**/api/macros*', (route: Route) => {
		const document = new URL(route.request().url()).searchParams.get('document');
		if (document) asked.push(document);
		return route.fulfill({ json: document === 'draft.tex' ? { potE: '\\check{E}' } : {} });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');

	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.getByRole('dialog', { name: 'suggestion', exact: true });
	await expect(card.locator('mjx-container[data-tex*="check{E}"]')).not.toHaveCount(0);
	await expect(card.locator(UNKNOWN)).toHaveCount(0);

	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const own = page.locator('.item[data-id="s-aaaaaaaa"]');
	const theirs = page.locator('.item[data-id="s-bbbbbbbb"]');
	await expect(own.locator('mjx-container[data-tex*="check{E}"]')).not.toHaveCount(0);
	await expect(own.locator(UNKNOWN)).toHaveCount(0);
	await expect(theirs.locator(UNKNOWN)).not.toHaveCount(0);
	expect(asked).toEqual(expect.arrayContaining(['draft.tex', 'other.tex']));
});
