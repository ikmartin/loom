import type { Locator, Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Each result TeX reported is placed on its page, its outline unseen at rest; ⌘K goes to one by its printed number or a label, its outline flashing, and a new PDF whose result moved moves its outline; against a stand-in for `loom serve` (`stand-in.ts`).

/** A letter page whose text block starts an inch from the top and the left. */
const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };

function result(id: number, printed: string, start: [number, number], stop: [number, number], labels: string[] = []) {
	const [name, number = ''] = printed.split(' ');
	return {
		id,
		env: name.toLowerCase(),
		printed,
		number,
		note: '',
		labels,
		file: 'draft.tex',
		lines: [id * 10, id * 10 + 3],
		start: { page: start[0], x: 72, y: start[1] },
		stop: { page: stop[0], x: 300, y: stop[1] }
	};
}

const first = {
	block,
	results: [
		result(1, 'Lemma 1', [1, 600], [1, 500], ['lem:one']),
		result(2, 'Theorem 2', [2, 300], [3, 650]),
		result(3, 'Remark', [4, 700], [4, 650], ['rmk:last'])
	]
};
/** The same document after a save that moved Lemma 1 to the second page. */
const moved = { block, results: [result(1, 'Lemma 1', [2, 600], [2, 500], ['lem:one']), ...first.results.slice(1)] };

/** Where `outline` sits on its page, as fractions of the page's width and height from its top left. */
async function placed(outline: Locator): Promise<{ left: number; top: number; bottom: number }> {
	return outline.evaluate((el) => {
		const o = el.getBoundingClientRect();
		const p = (el.closest('.page') as HTMLElement).getBoundingClientRect();
		return { left: (o.left - p.left) / p.width, top: (o.top - p.top) / p.height, bottom: (o.bottom - p.top) / p.height };
	});
}

/** Open ⌘K, ask for `query` and press Enter. */
async function jump(page: Page, query: string): Promise<void> {
	await page.keyboard.press('ControlOrMeta+k');
	await page.getByRole('textbox', { name: 'result to go to' }).fill(query);
	await page.keyboard.press('Enter');
	await expect(page.getByRole('dialog', { name: 'go to a result' })).not.toBeAttached();
}

/** Whether `outline` is drawn at all: its border not fully transparent. */
async function seen(outline: Locator): Promise<boolean> {
	return outline.evaluate((el) => getComputedStyle(el).borderTopColor !== 'rgba(0, 0, 0, 0)');
}

/** How far below the view's top edge `outline` begins, in pixels. */
async function belowTop(page: Page, outline: Locator): Promise<number> {
	const view = await page.locator('.pages').boundingBox();
	const box = await outline.boundingBox();
	return (box?.y ?? 0) - (view?.y ?? 0);
}

test('each result is outlined on its page, ⌘K goes to it, and a save that moves it moves its outline', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const pages = ['one', 'two', 'three', 'four'];
	const server = await serve(page, { 1: pdf(pages), 2: pdf(pages), 3: pdf(pages) }, { 1: first, 2: moved, 3: moved }, new Set([3]));
	await page.setViewportSize({ width: 900, height: 700 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();

	// placed on its page, but unseen and unnamed at rest
	const lemma = page.locator('.page[data-page="1"] .outline[data-result="1"]');
	await expect(lemma).toHaveText('');
	expect(await seen(lemma)).toBe(false);
	const at = await placed(lemma);
	expect(at.left).toBeCloseTo((72 - 4) / 612, 2);
	expect(at.top).toBeCloseTo((792 - 610) / 792, 2);
	expect(at.bottom).toBeCloseTo((792 - 497) / 792, 2);
	await expect(page.locator('.outline[data-result="2"]')).toHaveCount(2);
	await expect(page.locator('.page[data-page="3"] .outline[data-result="2"]')).toHaveClass(/after/);
	await expect(page.locator('.page[data-page="4"] .glyph[data-result="3"]')).toHaveAttribute('aria-label', 'Remark: not checked');

	// ⌘K flashes it, and the flash leaves it unseen again
	const remark = page.locator('.outline[data-result="3"]');
	await jump(page, 'rmk:last');
	await expect(remark).toHaveClass(/found/);
	expect(await seen(remark)).toBe(true);
	expect(await belowTop(page, remark)).toBeGreaterThanOrEqual(0);
	expect(await belowTop(page, remark)).toBeLessThan(40);
	await expect.poll(() => seen(remark), { timeout: 4000 }).toBe(false);

	const theorem = page.locator('.page[data-page="2"] .outline[data-result="2"]');
	await jump(page, 'theorem 2');
	await expect(theorem).toHaveClass(/found/);
	await expect(remark).not.toHaveClass(/found/);
	expect(await belowTop(page, theorem)).toBeLessThan(40);

	await page.keyboard.press('ControlOrMeta+k');
	await page.getByRole('textbox', { name: 'result to go to' }).fill('Corollary 9');
	await expect(page.getByRole('dialog', { name: 'go to a result' })).toContainText('no result is named so');
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog', { name: 'go to a result' })).not.toBeAttached();

	server.next({ pdf: 2 });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	await expect(page.locator('.page[data-page="2"] .outline[data-result="1"]')).toBeAttached();
	await expect(page.locator('.page[data-page="2"] .glyph[data-result="1"]')).toBeAttached();
	await expect(page.locator('.page[data-page="1"] :is(.outline, .glyph)')).toHaveCount(0);

	// a report the server refused as replaced is asked for again with the next state
	const refusal = page.waitForResponse((r) => r.url().includes('/api/report?v=3') && r.status() === 409);
	server.next({ pdf: 3 });
	await refusal;
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	server.next({ compiling: true });
	await expect(page.locator('.sheet[data-pdf="3"] .outline[data-result="1"]')).toBeAttached();
	await jump(page, 'Lemma 1');
	await expect(page.locator('.page[data-page="2"] .outline[data-result="1"]')).toHaveClass(/found/);
	expect(errors).toEqual([]);
});
