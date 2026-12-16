import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The strip of Docs' tabs against a stand-in for `loom serve` (`stand-in.ts`), in a browser set to show scrollbars always: none stands in it with two tabs or twenty, a wheel scrolls it and the tab shown is brought into view; and a tab is dragged, or moved by the leader's < and >, to another place, kept over a reload. Every tab has one width, narrower as more open, held while the pointer closes several in a row.

// Playwright hides a headless Chromium's scrollbars unless told not to
test.use({ launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } });

const numbered = Array.from({ length: 20 }, (_, i) => `note-${String(i + 1).padStart(2, '0')}.md`);

async function stand(page: Page, open: number, names = numbered) {
	const listing = { quilt: 'paper', files: [{ path: 'draft.tex', opens: 'document' }, ...names.map((path) => ({ path, opens: 'markup' }))] };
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

	for (const name of numbered.slice(1)) await page.getByRole('region', { name: 'Files' }).getByRole('button', { name }).click();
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

/** Names of every length, from one letter to far more than a tab holds. */
const uneven = Array.from({ length: 39 }, (_, i) => `${'a long name for a note '.repeat(4).slice(0, (i * 7) % 60)}${i + 10}.md`);
/** Each tab's left and right in the window, to a hundredth of a pixel. */
const spans = (page: Page) => strip(page).locator('.tab').evaluateAll((els) => els.map((el) => [el.getBoundingClientRect().left, el.getBoundingClientRect().right].map((x) => Math.round(x * 100) / 100)));
/** The one width the tabs have. */
async function width(page: Page): Promise<number> {
	const widths = (await spans(page)).map(([left, right]) => right - left);
	expect(Math.max(...widths) - Math.min(...widths)).toBeLessThan(0.05);
	return widths[0];
}
/** The name of the tab whose × is under the point `x`, `y`, or null. */
const under = (page: Page, x: number, y: number) => page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.closest('.tabs .icon-button')?.getAttribute('aria-label') ?? null, [x, y]);

test('tabs have one width whatever their names: the standard for two, narrower for twelve, the least for forty, with no scrollbar', async ({ page }) => {
	await stand(page, 1, uneven);
	expect(await width(page)).toBe(180);
	const open = async (from: number, to: number) => {
		for (const name of uneven.slice(from, to)) await page.getByRole('region', { name: 'Files' }).getByRole('button', { name, exact: true }).click();
		await expect(tabs(page)).toHaveCount(to + 1);
	};
	await open(1, 11);
	const twelve = await width(page);
	expect(twelve).toBeGreaterThan(72);
	expect(twelve).toBeLessThan(120);
	// they fill the strip, which does not scroll
	expect(await strip(page).evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
	expect(await bars(page)).toEqual([0, 0, 0]);
	// a wider window fits them again, and a narrower one
	await page.setViewportSize({ width: 1600, height: 800 });
	await expect.poll(() => width(page)).toBeGreaterThan(twelve + 20);
	await page.setViewportSize({ width: 1280, height: 800 });
	await expect.poll(() => width(page)).toBeCloseTo(twelve, 1);
	await open(11, 39);
	expect(await width(page)).toBe(72);
	expect(await bars(page)).toEqual([0, 0, 0]);
	await expect(tabs(page).last()).toBeInViewport({ ratio: 1 });
});

test('a narrow tab, the one shown too, shows its × under the pointer or with the keyboard on it, its name staying where it was', async ({ page }) => {
	await stand(page, 15);
	const cross = (name: string) => strip(page).getByRole('button', { name: `Close ${name}` });
	await page.mouse.move(600, 500);
	await expect(cross('note-15.md')).toHaveCSS('opacity', '0');
	await expect(cross('note-05.md')).toHaveCSS('opacity', '0');
	const was = await tab(page, 'note-05.md').boundingBox();
	await tab(page, 'note-05.md').hover();
	await expect(cross('note-05.md')).toHaveCSS('opacity', '1');
	expect(await tab(page, 'note-05.md').boundingBox()).toEqual(was);
	await expect(page.getByRole('tooltip')).toHaveText('note-05.md');
	await page.mouse.move(600, 500);
	await expect(cross('note-05.md')).toHaveCSS('opacity', '0');
	await tab(page, 'note-05.md').focus();
	await page.keyboard.press('Tab');
	await expect(cross('note-05.md')).toBeFocused();
	await expect(cross('note-05.md')).toHaveCSS('opacity', '1');
});

for (const [still, motion] of [[false, 'no-preference'], [true, 'reduce']] as const)
	test(`tabs close in a row under a pointer that stays still, and take their new width once it leaves${still ? ', at once under reduced motion' : ''}`, async ({ page }) => {
		await page.emulateMedia({ reducedMotion: motion });
		// every tab's move to its new width, counted
		await page.addInitScript(() => {
			const { animate } = Element.prototype;
			Element.prototype.animate = function (...a) {
				document.documentElement.dataset.moves = `${Number(document.documentElement.dataset.moves ?? 0) + 1}`;
				return animate.apply(this, a);
			};
		});
		await stand(page, 13);
		const narrow = await width(page);
		const [, right] = (await spans(page))[4];
		const y = (await strip(page).boundingBox())!.y + 20;
		await page.mouse.move(right - 16, y);
		for (const [i, name] of ['note-04.md', 'note-05.md', 'note-06.md', 'note-07.md'].entries()) {
			await expect.poll(() => under(page, right - 16, y)).toBe(`Close ${name}`);
			await page.mouse.down();
			await page.mouse.up();
			await expect(tabs(page)).toHaveCount(13 - i);
			expect(await width(page)).toBeCloseTo(narrow, 1);
		}
		await page.waitForTimeout(300);
		expect(await width(page)).toBeCloseTo(narrow, 1);
		await page.mouse.move(600, 500);
		await expect.poll(() => width(page)).toBeGreaterThan(narrow + 20);
		expect(await page.evaluate(() => document.documentElement.dataset.moves ?? null)).toBe(still ? null : '10');
		await expect.poll(() => strip(page).evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0);
		expect(await strip(page).evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
	});

/** Each tab's name as far as its tab draws it, cut where its end is faded or, after its beginning, by an ellipsis. */
const drawn = (page: Page) =>
	tabs(page).evaluateAll((all) =>
		all.map((b) => {
			const end = b.getBoundingClientRect().right - 10;
			const lead = b.querySelector<HTMLElement>('.lead')!;
			const rest = lead.nextSibling!;
			const seen = [...rest.textContent!].filter((_, i) => {
				const r = document.createRange();
				r.setStart(rest, i);
				r.setEnd(rest, i + 1);
				return r.getBoundingClientRect().right <= end + 0.5;
			});
			return (lead.scrollWidth > lead.clientWidth ? '…' : lead.textContent) + seen.join('');
		})
	);

test('in the narrowest tabs, the one shown among them, what tells a name from the others is drawn, its beginning cut where the whole has no room', async ({ page }) => {
	const days = Array.from({ length: 19 }, (_, i) => `day-${String(i + 1).padStart(2, '0')}.md`);
	await stand(page, 23, [...days, 'maximal-inequality.md', 'maximal-inequality2.md', 'martingale-closed.md', 'martingale-open.md']);
	await expect(tabs(page)).toHaveCount(24);
	expect(Math.round(await width(page))).toBe(72);
	await page.mouse.move(600, 500);
	const names = await drawn(page);
	for (const [i, d] of days.entries()) expect(names[i + 1]).toContain(d.slice(0, 6));
	expect(names.slice(21).map((n) => n.slice(0, 5))).toEqual([expect.stringMatching(/^…2/), '…clos', '…open']);
	await tab(page, 'day-12.md').click();
	await page.mouse.move(600, 500);
	expect((await drawn(page))[12]).toContain('day-12');
});

test('the last tab closed again and again keeps an × under the pointer, until the tabs reach the standard width', async ({ page }) => {
	await stand(page, 20);
	await expect(tab(page, 'note-20.md')).toBeInViewport({ ratio: 1 });
	const [, right] = (await spans(page)).at(-1)!;
	const y = (await strip(page).boundingBox())!.y + 20;
	await page.mouse.move(right - 16, y);
	// the strip is scrolled on the frame after a close, so each × is waited for; 21 tabs in a strip that scrolls, to six that fill it
	for (let left = 20; left >= 6; left--) {
		await expect.poll(() => under(page, right - 16, y)).toBe(`Close note-${String(left).padStart(2, '0')}.md`);
		await page.mouse.down();
		await page.mouse.up();
		await expect(tabs(page)).toHaveCount(left);
	}
	expect(await width(page)).toBeLessThanOrEqual(180);
});

test('in a strip scrolled to its end, tabs closed in a row leave the next × under the pointer, the strip fitting once it leaves', async ({ page }) => {
	await stand(page, 16);
	await expect(tab(page, 'note-16.md')).toBeInViewport({ ratio: 1 });
	expect(await strip(page).evaluate((el) => el.scrollLeft)).toBeGreaterThan(0);
	const [, right] = (await spans(page))[9];
	const y = (await strip(page).boundingBox())!.y + 20;
	await page.mouse.move(right - 16, y);
	for (const [i, name] of ['note-09.md', 'note-10.md', 'note-11.md', 'note-12.md', 'note-13.md'].entries()) {
		await expect.poll(() => under(page, right - 16, y)).toBe(`Close ${name}`);
		await page.mouse.down();
		await page.mouse.up();
		await expect(tabs(page)).toHaveCount(16 - i);
	}
	await page.mouse.move(600, 500);
	await expect.poll(() => strip(page).evaluate((el) => [el.scrollLeft, el.scrollWidth - el.clientWidth])).toEqual([0, 0]);
	await expect.poll(() => width(page)).toBeGreaterThan(80);
});

test('a narrow tab is dragged to where its bar stands', async ({ page }) => {
	await stand(page, 18);
	await expect(tab(page, 'note-18.md')).toBeInViewport({ ratio: 1 });
	expect(await width(page)).toBe(72);
	await grab(page, 'note-16.md', (await apart(page, 'note-16.md', 'note-12.md')) - 20);
	await expect(strip(page)).toHaveAttribute('data-landing', '');
	const bar = await strip(page).evaluate((el: HTMLElement) => el.getBoundingClientRect().left - el.scrollLeft + parseFloat(el.style.getPropertyValue('--landing')));
	expect(Math.abs(bar - (await strip(page).locator('.tab').nth(12).boundingBox())!.x)).toBeLessThan(1);
	await page.mouse.up();
	await expect(tabs(page)).toHaveText(['draft.tex', ...numbered.slice(0, 11), 'note-16.md', ...numbered.slice(11, 15), 'note-17.md', 'note-18.md']);
	expect(await width(page)).toBe(72);
});
