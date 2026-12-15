import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The strip of Docs' tabs against a stand-in for `loom serve` (`stand-in.ts`), in a browser set to show scrollbars always: none stands in it with two tabs or twenty, a wheel scrolls it and the tab shown is brought into view; and a tab is dragged, or moved by the leader's < and >, to another place, kept over a reload.

// Playwright hides a headless Chromium's scrollbars unless told not to
test.use({ launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } });

const names = Array.from({ length: 20 }, (_, i) => `note-${String(i + 1).padStart(2, '0')}.md`);
const listing = { quilt: 'paper', document: 'draft.tex', files: [{ path: 'draft.tex', opens: 'document' }, ...names.map((path) => ({ path, opens: 'markup' }))] };

async function stand(page: Page, open: number) {
	await page.route('**/api/page?*', (route) => route.fulfill({ json: { html: `<p data-line="1">${new URL(route.request().url()).searchParams.get('path')}</p>`, why: null, message: '', refused: [] } }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	await serve(page, { 1: pdf(['one']) }, {}, new Set(), listing);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	for (const name of names.slice(0, open)) await page.getByRole('region', { name: 'Files' }).getByRole('button', { name }).click();
}

const strip = (page: Page) => page.getByRole('tablist', { name: 'Open files' });
const tabs = (page: Page) => strip(page).getByRole('tab');
const tab = (page: Page, name: string) => strip(page).getByRole('tab', { name });
/** The space its scrollbars take, across and down, and how far its content overflows it down. */
const bars = (page: Page) => strip(page).evaluate((el: HTMLElement) => [el.offsetHeight - el.clientHeight, el.offsetWidth - el.clientWidth, el.scrollHeight - el.clientHeight]);

/** Press on tab `name` and move to `to` pixels right of its middle, in steps. */
async function grab(page: Page, name: string, to: number): Promise<void> {
	const at = (await tab(page, name).boundingBox())!;
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	await page.mouse.down();
	await page.mouse.move(at.x + at.width / 2 + to, at.y + at.height / 2 + 4, { steps: 6 });
}

/** How far right the middle of tab `b` stands from the middle of tab `a`. */
async function apart(page: Page, a: string, b: string): Promise<number> {
	const [x, y] = [(await tab(page, a).boundingBox())!, (await tab(page, b).boundingBox())!];
	return y.x + y.width / 2 - x.x - x.width / 2;
}

test('no scrollbar stands in the strip with two tabs or with twenty, which a wheel scrolls, the tab shown brought into view', async ({ page }) => {
	await stand(page, 1);
	// the browser does show scrollbars, or the rest says nothing
	expect(await page.evaluate(() => {
		const box = document.body.appendChild(document.createElement('div'));
		box.style.cssText = 'width:100px; height:100px; overflow:scroll; position:absolute';
		const width = box.offsetWidth - box.clientWidth;
		box.remove();
		return width;
	})).toBeGreaterThan(0);
	await expect(tabs(page)).toHaveCount(2);
	expect(await bars(page)).toEqual([0, 0, 0]);
	// the tab shown covers the strip's line, down to its foot
	expect(await strip(page).evaluate((el) => el.getBoundingClientRect().bottom - el.querySelector('.tab.on')!.getBoundingClientRect().bottom)).toBe(0);

	for (const name of names.slice(1)) await page.getByRole('region', { name: 'Files' }).getByRole('button', { name }).click();
	await expect(tabs(page)).toHaveCount(21);
	expect(await bars(page)).toEqual([0, 0, 0]);
	await expect(tab(page, 'note-20.md')).toBeInViewport({ ratio: 1 });
	await expect(tab(page, 'draft.tex')).not.toBeInViewport();
	await strip(page).hover();
	await page.mouse.wheel(0, -5000);
	await expect(tab(page, 'draft.tex')).toBeInViewport({ ratio: 1 });
	await expect(tab(page, 'note-20.md')).not.toBeInViewport();
	// another tab closed leaves the strip where it is, under the pointer
	await strip(page).getByRole('button', { name: 'Close note-02.md' }).click();
	await expect(tabs(page)).toHaveCount(20);
	await page.waitForTimeout(100);
	expect(await strip(page).evaluate((el) => el.scrollLeft)).toBe(0);
	// a file opened again from the tree brings its tab back into view
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: 'note-15.md' }).click();
	await expect(tab(page, 'note-15.md')).toBeInViewport({ ratio: 1 });
	await page.reload();
	await expect(tab(page, 'note-15.md')).toBeInViewport({ ratio: 1 });

	// the Library's strip is the same one
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library' }).click();
	const library = page.getByRole('region', { name: 'Library' }).getByRole('tablist');
	expect(await library.evaluate((el: HTMLElement) => [el.offsetHeight - el.clientHeight, el.offsetWidth - el.clientWidth, el.scrollHeight - el.clientHeight])).toEqual([0, 0, 0]);
});

test('a tab is dragged to another place, a bar standing where it will land, the one shown staying shown and the order kept over a reload', async ({ page }) => {
	await stand(page, 4);
	await tab(page, 'note-02.md').click();
	await grab(page, 'note-01.md', (await apart(page, 'note-01.md', 'note-03.md')) + 40);
	await expect(strip(page)).toHaveAttribute('data-landing', '');
	const bar = await strip(page).evaluate((el: HTMLElement) => el.getBoundingClientRect().left - el.scrollLeft + parseFloat(el.style.getPropertyValue('--landing')));
	expect(Math.abs(bar - (await strip(page).locator('.tab').nth(4).boundingBox())!.x)).toBeLessThan(1);
	await expect(page.getByRole('tooltip')).toHaveCount(0);
	await page.mouse.up();
	const order = ['draft.tex', 'note-02.md', 'note-03.md', 'note-01.md', 'note-04.md'];
	await expect(tabs(page)).toHaveText(order);
	await expect(strip(page)).not.toHaveAttribute('data-landing');
	await expect(tab(page, 'note-02.md')).toHaveAttribute('aria-selected', 'true');
	await expect(page.locator('.rendered')).toHaveText('note-02.md');
	await page.reload();
	await expect(tabs(page)).toHaveText(order);
	await expect(tab(page, 'note-02.md')).toHaveAttribute('aria-selected', 'true');

	// a click still selects, and an × still closes
	await tab(page, 'note-04.md').click();
	await expect(tab(page, 'note-04.md')).toHaveAttribute('aria-selected', 'true');
	await strip(page).getByRole('button', { name: 'Close note-03.md' }).click();
	await expect(tabs(page)).toHaveText(['draft.tex', 'note-02.md', 'note-01.md', 'note-04.md']);
});

test('Escape drops a drag, selecting nothing, and a drag let go where it began is a click', async ({ page }) => {
	await stand(page, 3);
	const order = ['draft.tex', 'note-01.md', 'note-02.md', 'note-03.md'];
	await grab(page, 'note-01.md', (await apart(page, 'note-01.md', 'note-03.md')) + 40);
	await expect(strip(page)).toHaveAttribute('data-landing', '');
	await page.keyboard.press('Escape');
	await expect(strip(page)).not.toHaveAttribute('data-landing');
	await page.mouse.up();
	await expect(tabs(page)).toHaveText(order);
	await expect(tab(page, 'note-03.md')).toHaveAttribute('aria-selected', 'true');
	await grab(page, 'note-01.md', 12);
	await expect(strip(page)).toHaveAttribute('data-dragging', '');
	await expect(strip(page)).not.toHaveAttribute('data-landing');
	await page.mouse.up();
	await expect(tabs(page)).toHaveText(order);
	await expect(tab(page, 'note-01.md')).toHaveAttribute('aria-selected', 'true');
});

test('a drag held at the end of a full strip scrolls it, and the leader’s < and > move the tab shown one place', async ({ page }) => {
	await stand(page, 20);
	const own = (await strip(page).boundingBox())!;
	await expect(tab(page, 'note-20.md')).toBeInViewport({ ratio: 1 });
	await grab(page, 'note-20.md', -80);
	await page.mouse.move(own.x + 6, own.y + 18, { steps: 4 });
	await expect(tab(page, 'draft.tex')).toBeInViewport({ ratio: 1 });
	await page.mouse.up();
	await expect(tabs(page).first()).toHaveText('note-20.md');
	await expect(tab(page, 'note-20.md')).toBeInViewport({ ratio: 1 });

	const lead = async (key: string) => {
		await page.keyboard.press('Control+l');
		await page.keyboard.press(key);
	};
	await lead('>');
	await expect(tabs(page).nth(1)).toHaveText('note-20.md');
	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('move this tab left');
	await page.keyboard.press('<');
	await expect(tabs(page).first()).toHaveText('note-20.md');
	// the first tab goes no further left
	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).not.toContainText('move this tab left');
	await page.keyboard.press('Escape');
	await page.reload();
	await expect(tabs(page).first()).toHaveText('note-20.md');
});
