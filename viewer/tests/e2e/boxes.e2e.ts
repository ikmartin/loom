import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import type { Page, TestInfo } from '@playwright/test';
import { SERVED } from '../../playwright.config';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The checkboxes of a note, against the real `loom serve` (`served.py`), whose quilt each test writes a note of its own into: a click writes the one character in the file, the page keeping its place, and one on a file changed since it was drawn writes nothing, says so and shows the file as it stands. Those no click checks are drawn against a stand-in.

const served = `http://127.0.0.1:${SERVED}`;
const tail = Array.from({ length: 40 }, (_, i) => `Paragraph ${i + 1}. ${'Some words of it. '.repeat(20)}\r\n\r\n`).join('');
const NOTE = `# Plan\r\n\r\n- [ ] first, with $x^2$\r\n  - [x] under it\r\n- [ ] second\r\n\r\n${tail}- [ ] far down\r\n- [ ] the last\r\n`;

/** A note of this test's own in the served quilt, opened; its path on the disk. */
async function note(page: Page, info: TestInfo): Promise<string> {
	const { quilt } = (await (await page.request.get(`${served}/api/here`)).json()) as { quilt: string };
	const name = `boxes-${info.testId}-${info.repeatEachIndex}-${info.retry}.md`;
	mkdirSync(`${quilt}/boxes`, { recursive: true });
	writeFileSync(`${quilt}/boxes/${name}`, NOTE);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto(`${served}/`);
	await page.getByRole('button', { name: '▸ boxes' }).click();
	await page.getByRole('button', { name, exact: true }).click();
	await expect(page.locator('.rendered mjx-container svg')).toBeAttached();
	return `${quilt}/boxes/${name}`;
}

const box = (page: Page, name: string) => page.locator('.rendered').getByRole('checkbox', { name });
const top = (page: Page) => page.locator('.rendered').evaluate((el) => el.scrollTop);

test('a click on a box writes its mark in the file and nothing else, a second takes it back, and the page keeps its place', async ({ page }, info) => {
	const path = await note(page, info);
	await expect(box(page, 'under it')).toBeChecked();
	await expect(box(page, 'first, with')).not.toBeChecked();
	await expect(page.locator('.rendered').getByRole('checkbox')).toHaveCount(5);
	await box(page, 'far down').scrollIntoViewIfNeeded();
	const at = await top(page);
	expect(at).toBeGreaterThan(500);
	const far = (await page.locator('.rendered h1').elementHandle())!;

	const pages = page.waitForResponse(/\/api\/page/);
	// one right after the other, each on the file the one before left
	await box(page, 'far down').click();
	await box(page, 'the last').press('Space');
	await expect(box(page, 'far down')).toBeChecked();
	const both = NOTE.replace('[ ] far down', '[x] far down').replace('[ ] the last', '[x] the last');
	await expect.poll(() => readFileSync(path, 'utf8')).toBe(both);
	// the page is read again once loom serve sees the save, and moves nothing
	await pages;
	await expect(box(page, 'the last')).toBeChecked();
	expect(await top(page)).toBe(at);
	expect(await far.evaluate((el) => el.isConnected)).toBe(true);
	await expect(page.getByRole('alert')).toHaveCount(0);

	await box(page, 'far down').click();
	await box(page, 'the last').click();
	await expect.poll(() => readFileSync(path, 'utf8')).toBe(NOTE);
	await expect(box(page, 'far down')).not.toBeChecked();
	expect(await top(page)).toBe(at);
});

test('a click on a file changed since the page was drawn writes nothing, says so, and the page shows the file as it stands', async ({ page }, info) => {
	const path = await note(page, info);
	const edited = NOTE.replace('- [ ] second', '- [x] second\r\n- [ ] a third');
	// saved in an editor just before the click: loom serve's news of it has not reached the page
	await page.route('**/api/state*', () => {});
	await page.route('**/api/box', async (route) => {
		writeFileSync(path, edited);
		await route.fallback();
	});
	await box(page, 'first, with').click();
	const said = page.getByRole('alert');
	await expect(said).toContainText(/^boxes\/boxes-\S+ changed since this page was drawn, so your click wrote nothing\. This is the file as it stands now\.$/);
	await expect(box(page, 'a third')).toBeVisible();
	expect(await top(page)).toBe(0);
	await expect(box(page, 'second')).toBeChecked();
	await expect(box(page, 'first, with')).not.toBeChecked();
	expect(readFileSync(path, 'utf8')).toBe(edited);

	// the next click is on the file as it stands, and takes the words away
	await page.unroute('**/api/box');
	await box(page, 'a third').click();
	await expect(said).toHaveCount(0);
	await expect.poll(() => readFileSync(path, 'utf8')).toBe(edited.replace('[ ] a third', '[x] a third'));
});

test('a half-done box and another file’s are drawn, no click checks them, and their hover cards say why; one loom serve does not answer for goes back', async ({ page }) => {
	const html = '<ul data-line="1"><li data-line="1"><input type="checkbox" data-half> half<ul><li data-line="2"><input type="checkbox" data-box="2"> open</li></ul></li></ul><ul><li><input type="checkbox" data-away checked> elsewhere</li></ul>';
	await page.route('**/api/page?*', (route) => route.fulfill({ json: { html, why: null, message: '', refused: [], digest: 'd' } }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	const sent: unknown[] = [];
	await page.route('**/api/box', (route) => (sent.push(route.request().postDataJSON()), route.abort()));
	await serve(page, { 1: pdf(['one']) }, {}, new Set(), { quilt: 'paper', document: 'draft.tex', files: [{ path: 'draft.tex', opens: 'document' }, { path: 'b.org', opens: 'markup' }] });
	await page.goto('/');
	await page.getByRole('button', { name: 'b.org', exact: true }).click();
	const half = box(page, 'half');
	await expect(half).toHaveJSProperty('indeterminate', true);
	await half.click({ force: true });
	await expect(half).toHaveJSProperty('indeterminate', true);
	await box(page, 'elsewhere').click({ force: true });
	await expect(box(page, 'elsewhere')).toBeChecked();
	await page.mouse.move(5, 5);
	await half.hover();
	await expect(page.getByRole('tooltip')).toContainText('Org’s half-done mark. loom leaves it as it is; Org updates it in Emacs.');
	await box(page, 'elsewhere').hover();
	await expect(page.getByRole('tooltip')).toContainText('Open that file to check it.');
	expect(sent).toEqual([]);

	await box(page, 'open').click();
	await expect(page.getByRole('alert')).toContainText('Nothing was written: loom serve did not answer.');
	await expect(box(page, 'open')).not.toBeChecked();
	expect(sent).toEqual([{ path: 'b.org', digest: 'd', line: 2, checked: true }]);
	await page.getByRole('button', { name: 'Dismiss' }).click();
	await expect(page.getByRole('alert')).toHaveCount(0);
});
