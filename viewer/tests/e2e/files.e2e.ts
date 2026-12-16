import { mkdirSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';
import type { Page } from '@playwright/test';
import { SERVED } from '../../playwright.config';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The files of no kind of loom's own, against the real `loom serve` (`served.py`), each test on files of its own in its quilt: any text file opens as its source, only the beginning of a long one, following its saves, and at the line a note's link names; an image opens as itself, an SVG running nothing; and one that is not text is greyed, and says why.

const served = `http://127.0.0.1:${SERVED}`;
/** A PNG of one pixel. */
const PIXEL = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');

/** The quilt's page, its folder of this test's own open, holding `files`; that folder on the disk. */
async function course(page: Page, files: Record<string, string | Buffer>): Promise<string> {
	await page.route('**/api/tabs', (route) => route.fulfill({ json: null }));
	const { quilt } = (await (await page.request.get(`${served}/api/here`)).json()) as { quilt: string };
	const folder = `f${Math.random().toString(36).slice(2, 10)}`;
	for (const [name, held] of Object.entries(files)) {
		mkdirSync(dirname(join(quilt, folder, name)), { recursive: true });
		writeFileSync(join(quilt, folder, name), held);
	}
	await page.goto(`${served}/`);
	await page.getByRole('button', { name: `▸ ${folder}` }).click();
	return join(quilt, folder);
}

const file = (page: Page, name: string) => page.getByRole('region', { name: 'Files' }).getByRole('button', { name, exact: true });
const source = (page: Page) => page.locator('.one:not(.off) .source');
/** The line at the top of the source on screen. */
const top = (page: Page) => source(page).evaluate((el) => Number([...el.querySelectorAll<HTMLElement>('[data-line]')].find((l) => l.getBoundingClientRect().bottom > el.getBoundingClientRect().top + 24)?.dataset.line));

test('a text file of any name opens as its source, and one that is not text is greyed and says why', async ({ page }) => {
	await course(page, { 'settings.toml': '﻿[tex]\r\n\r\nengine = "lualatex"\r\n', Makefile: 'all:\n\ttrue\n', 'repo/main.go': 'package main\n', 'old.bib': Buffer.from('M\xf6bius\n', 'latin1'), empty: '', 'out.o': Buffer.from([0x7f, 0x45, 0, 1]) });
	await file(page, 'settings.toml').click();
	await expect(source(page).locator('.line')).toHaveText(['1[tex]', '2 ', '3engine = "lualatex"']);
	await expect(page.locator('.one .status')).toHaveCount(0);
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toHaveAttribute('title', /no page of its own/);
	await page.keyboard.press('Escape');
	await file(page, 'Makefile').click();
	await expect(source(page)).toContainText('true');
	await page.getByRole('button', { name: '▸ repo' }).click();
	await file(page, 'main.go').click();
	await expect(source(page)).toContainText('package main');
	await file(page, 'old.bib').click();
	await expect(source(page)).toContainText('M�bius');
	await file(page, 'empty').click();
	await expect(source(page).locator('.line')).toHaveText(['1 ']);

	await expect(file(page, 'out.o')).toHaveCount(0);
	// the folders of tests that run beside this one move the row from under the pointer
	await expect(async () => {
		await page.locator('.file.inert', { hasText: 'out.o' }).hover();
		await expect(page.getByRole('tooltip')).toHaveText('Loom can’t show out.o: it isn’t text.', { timeout: 1000 });
	}).toPass();
});

test('of a long file, or a file of one long line, the beginning shows at once and the head says how much it is', async ({ page }) => {
	const folder = await course(page, { 'run.txt': 'a line of forty characters and a newline\n'.repeat(1_250_000), 'line.json': 'word '.repeat(10_000_000), 'short.txt': 'one\n' });
	for (const [name, lines, said] of [['run.txt', 10_000, 'Showing the first 410 KB of 51 MB'], ['line.json', 1, 'Showing the first 500 KB of 50 MB']] as const) {
		const was = Date.now();
		await file(page, name).click();
		await expect(page.locator('.one .status')).toHaveText(said);
		await expect(source(page).locator('.line')).toHaveCount(lines);
		expect(Date.now() - was).toBeLessThan(5000);
	}
	// a place inside the one line is kept, over a save and another tab
	const place = () => source(page).evaluate((el) => Math.round(el.scrollTop));
	await source(page).evaluate((el) => (el.scrollTop = 20_000));
	writeFileSync(join(folder, 'line.json'), 'sword '.repeat(100_000));
	await expect(page.locator('.one .status')).toHaveText('Showing the first 500 KB of 600 KB');
	await expect.poll(place).toBeGreaterThan(15_000);
	await source(page).evaluate((el) => (el.scrollTop = 20_000));
	await file(page, 'short.txt').click();
	await expect(source(page)).toContainText('one');
	await file(page, 'line.json').click();
	await expect.poll(place).toBeGreaterThan(19_990);
	expect(await place()).toBeLessThan(20_010);
	await file(page, 'short.txt').click();
	await expect(source(page)).toContainText('one');
	await expect(page.locator('.one .status')).toHaveCount(0);
	rmSync(folder, { recursive: true });
});

test('a source follows its file’s saves, and its going and coming back, at the same place', async ({ page }) => {
	const text = (word: string) => Array.from({ length: 400 }, (_, i) => `${word} ${i + 1}\n`).join('');
	const folder = await course(page, { 'run.py': text('first') });
	const put = (held: string | Buffer) => (writeFileSync(join(folder, '.part'), held), renameSync(join(folder, '.part'), join(folder, 'run.py')));
	await file(page, 'run.py').click();
	await expect(source(page)).toContainText('first 400');
	await source(page).locator('[data-line="200"]').evaluate((el) => el.scrollIntoView());
	const line = await top(page);
	expect(line).toBeGreaterThan(190);
	put(text('second'));
	await expect(source(page)).toContainText('second 400');
	expect(await top(page)).toBe(line);
	put(Buffer.from([0, 1, 2]));
	await expect(source(page)).toHaveText(/^ ?Loom can’t show .*run\.py: it isn’t text\. ?$/);
	rmSync(join(folder, 'run.py'));
	await expect(source(page)).toHaveText(/run\.py is no longer in the quilt, or loom can’t read it\. ?$/);
	put(text('third'));
	await expect(source(page)).toContainText('third 400');
	expect(await top(page)).toBe(line);
});

test('a source is read again once loom is started again, which follows only the files it served', async ({ page }) => {
	await page.route('**/api/source?*', (route) => route.fulfill({ body: text, contentType: 'text/plain' }));
	let text = 'first\n';
	const server = await serve(page, { 1: pdf(['one']) }, {}, new Set(), { quilt: 'q', files: [{ path: 'run.py', opens: 'text' }] });
	await page.goto('/');
	await file(page, 'run.py').click();
	await expect(source(page)).toContainText('first');
	text = 'second\n';
	server.next({ run: 'another' });
	await expect(source(page)).toContainText('second');
});

test('a note’s link opens a text file at the line it names', async ({ page }) => {
	await course(page, { 'a.md': 'The [loop](run.py#L120) and [the file](run.py), and [far](long.txt#L500000).\n', 'run.py': 'x = 1\n'.repeat(400), 'long.txt': 'x = 1\n'.repeat(20_000) });
	await file(page, 'a.md').click();
	await page.getByRole('link', { name: 'loop' }).click();
	await expect(page.getByRole('tab', { selected: true })).toHaveText('run.py');
	await expect.poll(() => top(page)).toBe(120);
	await expect(source(page).locator('.found')).toHaveAttribute('data-line', '120');
	await page.getByRole('tab', { name: 'a.md' }).click();
	await page.getByRole('link', { name: 'the file' }).click();
	await expect.poll(() => top(page)).toBe(120);
	await expect(source(page).locator('.found')).toHaveCount(0);
	// one past what is shown says so
	await page.getByRole('tab', { name: 'a.md' }).click();
	await page.getByRole('link', { name: 'far' }).click();
	await expect(page.locator('.one .status')).toHaveText('Showing the first 60 KB of 120 KB, which ends before line 500,000');
});

test('an image that can’t be shown says so, also where the code for PDFs comes after it', async ({ page }) => {
	await course(page, { 'bad.png': 'no image' });
	let late = 0;
	await page.route('**/_app/immutable/**', async (route) => {
		await new Promise((r) => setTimeout(r, 1000));
		late++;
		await route.continue();
	});
	await file(page, 'bad.png').click();
	await expect(page.getByText('This image could not be shown.')).toBeVisible();
	await expect.poll(() => late).toBeGreaterThan(0);
	await page.waitForTimeout(500);
	await expect(page.getByText('This image could not be shown.')).toBeVisible();
});

test('an image opens as itself, fitted to its tab, and follows a save; an SVG’s script and what it names elsewhere do nothing', async ({ page }) => {
	const svg = (width: number, inside = '') => `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="1500" viewBox="0 0 ${width} 1500" onload="fetch('/ran')">${inside}<rect width="90%" height="90%" fill="teal"/></svg>`;
	const folder = await course(page, { 'dot.png': PIXEL, 'bad.png': 'no image', 'plot.svg': svg(3000, '<script>fetch("/ran")</script><image href="/ran" width="9" height="9"/>') });
	const ran: string[] = [];
	page.on('request', (r) => r.url().endsWith('/ran') && ran.push(r.url()));
	const image = page.locator('.reader.image img');
	const width = () => image.evaluate((el: HTMLImageElement) => el.naturalWidth);
	await file(page, 'dot.png').click();
	await expect.poll(width).toBe(1);
	expect((await image.boundingBox())!.width).toBe(1);
	await file(page, 'plot.svg').click();
	await expect.poll(width).toBe(3000);
	const [drawn, pane] = [(await image.boundingBox())!, (await page.locator('.reader.image').boundingBox())!];
	expect(drawn.width / drawn.height).toBeCloseTo(2, 1);
	expect(drawn.width).toBeGreaterThan(pane.width / 2);
	expect(drawn.x).toBeGreaterThanOrEqual(pane.x);
	expect(drawn.x + drawn.width).toBeLessThanOrEqual(pane.x + pane.width);
	expect(drawn.y + drawn.height).toBeLessThanOrEqual(pane.y + pane.height);
	// its own save alone fetches it again
	const asked: string[] = [];
	page.on('request', (r) => r.url().includes('/api/file?') && asked.push(r.url()));
	const dot = `${basename(folder)}/dot.png`;
	const told = page.waitForResponse(async (r) => r.url().includes('/api/state') && !!((await r.json()) as { texts: Record<string, number> }).texts[dot]);
	writeFileSync(join(folder, 'dot.png'), PIXEL);
	await told;
	await page.waitForTimeout(300);
	expect(asked).toEqual([]);
	writeFileSync(join(folder, 'plot.svg'), svg(1000));
	await expect.poll(width).toBe(1000);
	await file(page, 'bad.png').click();
	await expect(page.getByText('This image could not be shown.')).toBeVisible();
	writeFileSync(join(folder, 'bad.png'), PIXEL);
	await expect(page.getByText('This image could not be shown.')).toBeHidden();
	expect(ran).toEqual([]);
});
