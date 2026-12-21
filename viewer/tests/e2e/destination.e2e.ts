import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

const document = 'research/math/strategy-selection/selection.tex';
const url = '/?document=' + document;
const start = { page: 3, x: 72, y: 550 };
const report = {
	block: { paper: 792, left: 72, width: 468, top: 72, height: 648 },
	results: [{ id: 1, env: 'theorem', printed: 'Theorem 1', number: '1', note: 'Worst expected advantage', labels: ['thm:paired'], file: document, lines: [84, 87], start, stop: { ...start, y: 400 } }],
	labels: [{ labels: ['sec:pair'], printed: 'Section 3', number: '3', note: 'A comparison', start }]
};
const listing = {
	quilt: 'quant',
	files: [{ path: document, opens: 'document' }, { path: 'home.html', opens: 'widget' }, { path: 'other.tex', opens: 'document' }],
	open_on: { path: 'home.html', why: null }
};

for (const label of ['thm:paired', 'sec:pair']) {
	test('a document link takes precedence over the landing page and finds ' + label, async ({ page }) => {
		const server = await serve(page, { 1: pdf(['one', 'two', 'three', 'four']) }, { 1: report }, new Set(), listing);
		await page.goto(url + '&label=' + encodeURIComponent(label));
		await expect(page.getByRole('tab', { selected: true })).toHaveText('selection.tex');
		await expect(page.locator('.page[data-page="3"] .outline')).toBeInViewport();
		await page.locator('.pages').evaluate((el) => el.scrollTo(0, 0));
		server.next({ files: 2 });
		await page.waitForTimeout(300);
		await expect(page.locator('.page[data-page="1"]')).toBeInViewport();
	});
}

test('an absent label keeps the named paper open and says what was missing', async ({ page }) => {
	await serve(page, { 1: pdf(['one']) }, { 1: { block: null, results: [] } }, new Set(), listing);
	await page.goto(url + '&label=gone');
	await expect(page.getByRole('note')).toContainText('has the label gone');
	await expect(page.getByRole('tab', { selected: true })).toHaveText('selection.tex');
});

test('a link cannot launch a widget or guess a document', async ({ page }) => {
	await serve(page, {}, {}, new Set(), listing);
	for (const path of ['home.html', '../other.tex', 'gone.tex', 'other.tex&document=gone.tex']) {
		await page.goto('/?document=' + path);
		await expect(page.getByRole('alert')).toContainText('Cannot open');
		await expect(page.getByRole('tab')).toHaveCount(0);
	}
});
