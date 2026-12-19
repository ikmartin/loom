import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { OK, pdf, serve } from './stand-in';

// The viewer against a stand-in for `loom serve` (`stand-in.ts`): a new PDF swapped in at the same place, a failed compile, and a server that does not answer.

/** The drawn pixels of the page the view shows at its middle. */
async function drawn(page: Page): Promise<string> {
	return page.evaluate(() => {
		const view = document.querySelector('.pages') as HTMLElement;
		const y = view.getBoundingClientRect().top + view.clientHeight / 2;
		const el = [...document.querySelectorAll('.page')].find((p) => {
			const r = p.getBoundingClientRect();
			return r.top <= y && r.bottom >= y;
		});
		return el?.querySelector('canvas')?.toDataURL() ?? '';
	});
}

test('a new PDF replaces the old at the same place, and a failed compile keeps it and shows TeX’s message', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['one 1', 'one 2', 'one 3']), 2: pdf(['two 1', 'two 2', 'two 3']) });
	await page.setViewportSize({ width: 900, height: 700 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'draft.tex' })).toHaveAttribute('aria-selected', 'true');
	const view = page.locator('.pages');
	const middleOfPage2 = await page.locator('.page[data-page="2"]').evaluate((el) => (el as HTMLElement).offsetTop + el.clientHeight / 2);
	await view.evaluate((el, y) => (el.scrollTop = y), middleOfPage2);
	await expect.poll(() => drawn(page)).not.toBe('');
	const before = { top: await view.evaluate((el) => el.scrollTop), pixels: await drawn(page) };

	server.next({ compiling: true });
	await expect(page.locator('header')).toContainText('compiling');
	server.next({ compiling: false, pdf: 2, last: OK });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	expect(await page.locator('.sheet').count()).toBe(1);
	expect(await view.evaluate((el) => el.scrollTop)).toBe(before.top);
	const after = await drawn(page);
	expect(after).not.toBe('');
	expect(after).not.toBe(before.pixels);
	await expect(page.locator('header')).not.toContainText('compiling');

	const message = 'Undefined control sequence.\nl.12 \\foo';
	server.next({ last: { ok: false, seconds: 1, message, file: 'draft.tex', line: 12 } });
	const failed = page.getByRole('region', { name: 'compile error' });
	await expect(failed).toContainText('Undefined control sequence.');
	await expect(failed).toContainText('l.12 \\foo');
	await expect(failed).toContainText('draft.tex, line 12');
	await expect(page.locator('header')).toContainText('did not compile; showing the last good PDF');
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	expect(await drawn(page)).toBe(after);

	server.next({ last: OK });
	await expect(failed).not.toBeAttached();
	expect(errors).toEqual([]);
});

test('a band atop the panes says when loom serve stops answering, and goes once it answers again', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['one 1']) });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	const band = page.getByRole('alert').filter({ hasText: 'loom serve is not answering.' });
	await expect(page.locator('header')).not.toContainText('connecting');
	const down = (route: Route) => route.abort();
	await page.route('**/api/state*', down);
	server.next({});
	await expect(band).toBeVisible();
	await expect(page.locator('header')).toContainText('connecting');
	await page.unroute('**/api/state*', down);
	await expect(band).not.toBeAttached();
	await expect(page.locator('header')).not.toContainText('connecting');
});

test('a server that never answers is said to be not answering from the start', async ({ page }) => {
	await page.route('**/api/state*', (route) => route.abort());
	await page.goto('/');
	await expect(page.getByRole('alert')).toContainText('loom serve is not answering.');
});
