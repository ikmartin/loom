import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The reader's bar in Docs' head, against a stand-in for `loom serve` (`stand-in.ts`): the page and its stepper, the zoom and fit to width, the marks shown or hidden and the stepper over notes and suggestions, each by pointer and by the leader, the zoom and the marks kept in Settings behind a gear; and at each width the pages take the pane less its margins, nothing reaching past them.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2.10 (Localization for stacks with many words)', start: { page: 3, x: 72, y: 640 }, stop: { page: 3, x: 300, y: 560 } };
const spot = { by: 'agent', time: '2026-12-02T10:00:00+00:00', body: 'Why?', state: 'placed', span: [0, 5] as [number, number], now: 'Let X' };
const notes = [
	{ ...spot, id: 'n-aaaaaaaa', result: 1, quote: 'Let X', boxes: [[1, 72, 590, 300, 640]] },
	{ ...spot, id: 'n-bbbbbbbb', result: 2, quote: 'Let X', boxes: [[3, 72, 590, 300, 640]] }
];

async function open(page: Page, width: number, height: number) {
	await serve(page, { 1: pdf(['Let X be a stack', 'two', 'Let X be three', 'four']) }, { 1: { block, results: [lemma, theorem] } });
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes, suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.setViewportSize({ width, height });
	await page.goto('/');
	await expect(page.locator('.reader.pages .page[data-page="1"] .mark.note')).toHaveCount(1);
}

/** The pane, the widest page and how far the column scrolls sideways, in one step. */
const measured = (page: Page) =>
	page.evaluate(() => {
		const s = document.querySelector('.reader.pages')!;
		return { pane: s.clientWidth, page: s.querySelector('.page')!.getBoundingClientRect().width, aside: s.scrollWidth - s.clientWidth };
	});

const bar = (page: Page) => page.getByRole('toolbar', { name: 'reader' });

for (const [width, height, folded] of [
	[1440, 900, false],
	[720, 900, false],
	[540, 760, false],
	[540, 760, true]
] as const)
	test(`at ${width}×${height}${folded ? ', the column folded,' : ''} the pages take the pane’s width less its margins, and nothing reaches past them`, async ({ page }) => {
		await open(page, width, height);
		if (folded) await page.getByRole('button', { name: 'Hide the column' }).click();
		await expect.poll(async () => (await measured(page)).pane - (await measured(page)).page).toBe(32);
		expect((await measured(page)).aside).toBe(0);
		// a note's card held open stands within the pane
		const at = (await page.locator('.page[data-page="1"] .mark.note').boundingBox())!;
		await page.mouse.click(at.x + 10, at.y + at.height / 2);
		const card = (await page.getByRole('dialog', { name: 'note' }).boundingBox())!;
		const pane = (await page.locator('.reader.pages').boundingBox())!;
		expect(card.x).toBeGreaterThanOrEqual(pane.x);
		expect(card.x + card.width).toBeLessThanOrEqual(pane.x + pane.width);
		if (process.env.LOOM_SHOTS) await page.screenshot({ path: `${process.env.LOOM_SHOTS}/stand-in-${width}x${height}${folded ? '-folded' : ''}.png` });
	});

test('the page stepper, the zoom and fit to width work by pointer and by the leader, and the zoom is kept in Settings behind a gear', async ({ page }) => {
	await open(page, 1280, 800);
	const reader = page.locator('.reader.pages');
	const field = bar(page).getByRole('textbox', { name: 'Page' });
	await expect(field).toHaveValue('1');
	await expect(bar(page)).toContainText('/ 4');

	await bar(page).getByRole('button', { name: /^Next page/ }).click();
	await expect(field).toHaveValue('2');
	await page.keyboard.press('Control+l');
	await page.keyboard.press(']');
	await expect(field).toHaveValue('3');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('[');
	await expect(field).toHaveValue('2');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('g');
	await expect(field).toBeFocused();
	await page.keyboard.type('4');
	await page.keyboard.press('Enter');
	await expect(field).toHaveValue('4');
	await bar(page).getByRole('button', { name: /^Previous page/ }).click();
	await expect(field).toHaveValue('3');

	// the zoom: out and in by a tenth, typed, and fit to the width again; a page wider than the pane scrolls sideways
	const zoom = bar(page).getByRole('textbox', { name: 'Zoom' });
	const fit = bar(page).getByRole('button', { name: /^Fit the pages/ });
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	const fitted = await zoom.inputValue();
	await bar(page).getByRole('button', { name: /^Zoom out/ }).click();
	await expect(fit).toHaveAttribute('aria-pressed', 'false');
	const out = Number((await zoom.inputValue()).replace('%', ''));
	expect(out % 10).toBe(0);
	expect(out).toBeLessThan(Number(fitted.replace('%', '')));
	await expect(field).toHaveValue('3'); // the place is kept
	await page.keyboard.press('Control+l');
	await page.keyboard.press('=');
	await expect(zoom).toHaveValue(`${out + 10}%`);
	await page.keyboard.press('Control+l');
	await page.keyboard.press('-');
	await expect(zoom).toHaveValue(`${out}%`);
	await zoom.fill('250');
	await zoom.press('Enter');
	await expect(zoom).toHaveValue('250%');
	await expect.poll(async () => (await measured(page)).aside).toBeGreaterThan(0);
	await expect.poll(() => reader.evaluate((el) => el.scrollLeft)).toBeGreaterThan(0);

	// kept across a reload, and shown in Settings, whose button is a gear of a 28-pixel target
	await page.reload();
	await expect(zoom).toHaveValue('250%');
	const gear = page.getByRole('button', { name: 'Settings' });
	expect((await gear.boundingBox())!.width).toBe(28);
	await expect(gear.locator('svg path')).toHaveCount(1);
	await gear.click();
	const zooms = page.getByRole('radiogroup', { name: 'Zoom' });
	await expect(zooms.getByRole('radio', { name: '250%' })).toHaveAttribute('aria-checked', 'true');
	await zooms.getByRole('radio', { name: 'Fit to width' }).click();
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	await page.keyboard.press('Escape');
	await bar(page).getByRole('button', { name: /^Zoom in/ }).click();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('0');
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	await expect.poll(async () => (await measured(page)).aside).toBe(0);
});

test('the marks hide and show by the eye, the leader and Settings, and the arrows hold each note’s card in turn, marks shown or not', async ({ page }) => {
	await open(page, 1280, 800);
	const marks = page.locator('.reader.pages .mark.note');
	const eye = bar(page).getByRole('button', { name: /marks of notes and suggestions/ });
	await expect(marks.first()).toBeVisible();
	await eye.click();
	await expect(marks.first()).toBeHidden();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('m');
	await expect(marks.first()).toBeVisible();
	await page.getByRole('button', { name: 'Settings' }).click();
	await page.getByRole('radiogroup', { name: 'Marks on the page' }).getByRole('radio', { name: 'Hidden' }).click();
	await page.keyboard.press('Escape');
	await expect(marks.first()).toBeHidden();
	await page.reload();
	await expect(page.locator('.reader.pages .sheet')).toBeAttached();
	await expect(marks.first()).toBeHidden();

	// the arrows hold each note's card in turn, scrolled to its words, hidden marks or not
	const card = page.getByRole('dialog', { name: 'note' });
	await bar(page).getByRole('button', { name: /^Next note or suggestion/ }).click();
	await expect(card).toHaveAttribute('data-record', 'n-aaaaaaaa');
	await expect(bar(page)).toContainText('1 / 2');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('n');
	await expect(card).toHaveAttribute('data-record', 'n-bbbbbbbb');
	await expect(bar(page).getByRole('textbox', { name: 'Page' })).toHaveValue('3');
	await expect(card).toBeInViewport();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('p');
	await expect(card).toHaveAttribute('data-record', 'n-aaaaaaaa');
});

test('at a narrow width the zoom and the stepper over notes go into the bar’s ⋯, and work from there', async ({ page }) => {
	await open(page, 720, 900);
	await expect(bar(page).getByRole('button', { name: /^Zoom out/ })).toHaveCount(0);
	const more = bar(page).getByRole('button', { name: /^More of the reader/ });
	await more.click();
	const spill = bar(page).getByRole('group', { name: /^More of the reader/ });
	await spill.getByRole('button', { name: /^Zoom out/ }).click();
	await expect(bar(page).getByRole('button', { name: /^Fit the pages/ }).first()).toHaveAttribute('aria-pressed', 'false');
	await spill.getByRole('button', { name: /^Next note or suggestion/ }).click();
	await expect(page.getByRole('dialog', { name: 'note' })).toBeVisible();
});
