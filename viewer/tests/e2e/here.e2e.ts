import type { Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Where the person reads, told to `loom serve` for an agent to ask (`loom here`), against a stand-in for it (`stand-in.ts`): the PDF's points at the edges of the view once it holds, the selected words with their box, and the view another view puts on screen.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
type Told = { view: string; opened: string | null; verbatim: boolean; v: number | null; top: { page: number; y: number } | null; bottom: { page: number; y: number } | null; selection: { page: number; text: string; box: number[] } | null };

test('the viewer tells the server the edges of the view on the PDF, the selected words, and another view', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two', 'three']) }, { 1: { block, results: [lemma] } });
	const told: Told[] = [];
	await page.route('**/api/here', (route: Route) => {
		told.push(route.request().postDataJSON() as Told);
		return route.fulfill({ status: 204, body: '' });
	});
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], problems: [] } }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdf: 1, items: [], decided: [] } }));
	await page.route('**/api/selection', (route: Route) => route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 3], quote: 'Let', display: false } }));
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();

	await expect.poll(() => told.at(-1)).toMatchObject({ view: 'docs', opened: null, verbatim: false, v: 1, top: { page: 1 }, selection: null });
	const first = told.at(-1)!;
	expect(first.top!.y).toBeGreaterThan(first.bottom!.y);

	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	await page.evaluate(() => {
		const span = [...document.querySelectorAll('.page[data-page="1"] .textLayer span')].find((s) => s.textContent?.includes('Let X'))!;
		const range = document.createRange();
		range.setStart(span.firstChild!, 0);
		range.setEnd(span.firstChild!, 5);
		getSelection()!.removeAllRanges();
		getSelection()!.addRange(range);
		span.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
	});
	await expect.poll(() => told.at(-1)?.selection?.text).toBe('Let X');
	const [left, bottom, right, top] = told.at(-1)!.selection!.box;
	expect(left).toBeGreaterThan(60);
	expect(right).toBeGreaterThan(left);
	expect(bottom).toBeLessThan(605);
	expect(top).toBeGreaterThan(620);
	await page.keyboard.press('Escape');

	await page.locator('.reader.pages').evaluate((el) => (el.scrollTop = (el.querySelector('.page[data-page="2"]') as HTMLElement).offsetTop + 100));
	await expect.poll(() => told.at(-1)?.top?.page).toBe(2);
	expect(told.at(-1)!.selection).toBeNull();

	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	await expect.poll(() => told.at(-1)).toMatchObject({ view: 'review', top: null, bottom: null, selection: null });
});
