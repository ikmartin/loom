import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The reader's bar in Docs' head, against a stand-in for `loom serve` (`stand-in.ts`): the page and its stepper, the zoom and fit to width, the stepper over notes and suggestions, each by pointer and by the leader, and the marks shown or hidden from View ▾, with a quick hover card each; as many controls as fit, the rest behind ⋯, and none moving when one is pressed or a compile runs; the zoom and the marks kept in Settings behind a gear, which the leader opens with the column folded; and at each width the pages take the pane less its margins, the column starting folded where open it would crowd them.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2.10 (Localization for stacks with many words)', start: { page: 3, x: 72, y: 640 }, stop: { page: 3, x: 300, y: 560 } };
const spot = { by: 'agent', time: '2026-12-02T10:00:00+00:00', body: 'Why?', state: 'placed', span: [0, 5] as [number, number], now: 'Let X' };
const notes = [
	{ ...spot, id: 'm-aaaaaaaa', result: 1, quote: 'Let X', boxes: [[1, 72, 590, 300, 640]] },
	{ ...spot, id: 'm-bbbbbbbb', result: 2, quote: 'Let X', boxes: [[3, 72, 590, 300, 640]] },
	{ ...spot, id: 'm-cccccccc', result: 2, quote: 'Let X', boxes: [[9, 72, 590, 300, 640]] }
];
const suggestion = { ...spot, id: 's-aaaaaaaa', result: 1, old: 'Let X', new: 'Let Y', boxes: [[1, 72, 590, 300, 640]] };
const lines = Array.from({ length: 12 }, (_, i) => (i === 0 ? 'Let X be a stack' : i === 2 || i === 8 ? 'Let X be three' : `page ${i + 1}`));

async function open(page: Page, width: number, height: number) {
	const server = await serve(page, { 1: pdf(lines) }, { 1: { block, results: [lemma, theorem] } });
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: notes, suggestions: [suggestion], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.setViewportSize({ width, height });
	await page.goto('/');
	await expect(page.locator('.reader.pages .page[data-page="1"] .mark.comment')).toHaveCount(1);
	return server;
}

/** The pane, the widest page and how far the column scrolls sideways, in one step. */
const measured = (page: Page) =>
	page.evaluate(() => {
		const s = document.querySelector('.reader.pages')!;
		return { pane: s.clientWidth, page: s.querySelector('.page')!.getBoundingClientRect().width, aside: s.scrollWidth - s.clientWidth };
	});

const bar = (page: Page) => page.getByRole('toolbar', { name: 'reader' });

/** Every control of the bar, and the pane's head's own, by its accessible name, with its box. */
const boxes = (page: Page) =>
	page.evaluate(() =>
		Object.fromEntries(
			[...document.querySelectorAll('.docs .one > header button, .docs .one > header input')]
				.filter((el) => (el as HTMLElement).offsetParent && !el.closest('[inert]'))
				.map((el) => {
					const r = el.getBoundingClientRect();
					const name = (el.getAttribute('aria-label') ?? el.textContent ?? '').split(' (')[0].replace(/ ▾$/, '');
					return [name.replace(/^(The paper and its review copy side by side|The review copy alone again).*/, 'beside').replace(/^(The review copy|Back to the paper).*/, 'copy'), [r.x, r.y, r.width, r.height]];
				})
		)
	);

for (const [width, height, column] of [
	[1440, 900, 'open'],
	[720, 900, 'folded'],
	[540, 760, 'folded'],
	[540, 760, 'opened']
] as const)
	test(`at ${width}×${height}, the column ${column}, the pages take the pane’s width less its margins, and nothing reaches past them`, async ({ page }) => {
		await open(page, width, height);
		await expect(page.getByRole('button', { name: column === 'open' ? 'Hide the column' : 'Show the column' })).toBeVisible();
		if (column === 'opened') await page.getByRole('button', { name: 'Show the column' }).click();
		await expect.poll(async () => (await measured(page)).pane - (await measured(page)).page).toBe(32);
		expect((await measured(page)).aside).toBe(0);
		if (column !== 'opened') expect((await measured(page)).page).toBeGreaterThanOrEqual(width >= 720 ? 480 : 440);
		// a note's card held open stands within the pane
		const at = (await page.locator('.page[data-page="1"] .mark.comment').boundingBox())!;
		await page.mouse.click(at.x + 10, at.y + at.height / 2);
		const card = (await page.getByRole('dialog', { name: 'comment' }).boundingBox())!;
		const pane = (await page.locator('.reader.pages').boundingBox())!;
		expect(card.x).toBeGreaterThanOrEqual(pane.x);
		expect(card.x + card.width).toBeLessThanOrEqual(pane.x + pane.width);
		// its × a 16-pixel glyph on its 28-pixel target
		const close = page.getByRole('dialog', { name: 'comment' }).getByRole('button', { name: 'Close' });
		expect((await close.boundingBox())!.width).toBe(28);
		expect((await close.locator('svg').boundingBox())!.width).toBe(16);
		if (process.env.LOOM_SHOTS) await page.screenshot({ path: `${process.env.LOOM_SHOTS}/stand-in-${width}x${height}-${column}.png` });
	});

for (const width of [1280, 720])
	test(`at ${width} wide the page box names the page shown, and its stepper moves exactly one page either way`, async ({ page }) => {
		await open(page, width, 800);
		const field = bar(page).getByRole('textbox', { name: 'Page' });
		const shown = () =>
			page.evaluate(() => {
				// the page most in view, as a reader sees it
				const s = document.querySelector('.reader.pages')!.getBoundingClientRect();
				let best = 0;
				let most = -1;
				for (const p of document.querySelectorAll<HTMLElement>('.reader.pages .page')) {
					const r = p.getBoundingClientRect();
					const seen = Math.min(r.bottom, s.bottom) - Math.max(r.top, s.top);
					if (seen > most + 0.5) [best, most] = [Number(p.dataset.page), seen];
				}
				return String(best);
			});
		await field.fill('7');
		await field.press('Enter');
		await expect(field).toHaveValue('7');
		await expect.poll(shown).toBe('7');
		for (const [name, to] of [
			['Next page', '8'],
			['Next page', '9'],
			['Previous page', '8'],
			['Previous page', '7'],
			['Previous page', '6']
		] as const) {
			await bar(page).getByRole('button', { name: new RegExp(`^${name}`) }).click();
			await expect(field).toHaveValue(to);
			await expect.poll(shown).toBe(to);
		}
		await page.keyboard.press('Control+l');
		await page.keyboard.press(']');
		await expect(field).toHaveValue('7');
		await field.fill('12');
		await field.press('Enter');
		await expect(field).toHaveValue('12');
		await bar(page).getByRole('button', { name: /^Previous page/ }).click();
		await expect(field).toHaveValue('11');
		await expect.poll(shown).toBe('11');
	});

test('the zoom and fit to width work by pointer and by the leader, a step from fit is always seen, and the zoom is kept in Settings behind a gear', async ({ page }) => {
	await open(page, 1280, 800);
	const reader = page.locator('.reader.pages');
	const zoom = bar(page).getByRole('textbox', { name: 'Zoom' });
	const fit = bar(page).getByRole('button', { name: /^Fit the pages/ });
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	const fitted = Number((await zoom.inputValue()).replace('%', ''));
	await bar(page).getByRole('button', { name: /^Zoom in/ }).click();
	await expect(fit).toHaveAttribute('aria-pressed', 'false');
	const zin = Number((await zoom.inputValue()).replace('%', ''));
	expect(zin % 10).toBe(0);
	expect(zin - fitted).toBeGreaterThanOrEqual(5);
	await page.keyboard.press('Control+l');
	await page.keyboard.press('-');
	await expect(zoom).toHaveValue(`${zin - 10}%`);
	await page.keyboard.press('Control+l');
	await page.keyboard.press('=');
	await expect(zoom).toHaveValue(`${zin}%`);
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
	await page.getByRole('dialog', { name: 'Settings' }).getByRole('button', { name: 'Reader' }).click();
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

test('the marks hide and show from View ▾, the leader and Settings, and the arrows hold each card in turn from where the reader is', async ({ page }) => {
	await open(page, 1280, 800);
	const marks = page.locator('.reader.pages .mark.comment');
	await expect(marks.first()).toBeVisible();
	// no eye in the bar: an item beneath Rendered and Verbatim, saying what it will do, with its keys and a hover card
	await expect(bar(page).getByRole('button', { name: /marks/i })).toHaveCount(0);
	const view = page.getByRole('button', { name: 'View', exact: true });
	await view.click();
	const menu = page.getByRole('menu', { name: 'View' });
	const items = menu.locator('button');
	await expect(items).toHaveText(['✓Rendered', 'VerbatimCtrl-l v', 'Hide marksCtrl-l m']);
	// one layout: each key on its item's row, ending it, at one right edge
	await expect(menu.locator(':scope > kbd')).toHaveCount(0);
	const rows = await items.evaluateAll((els) =>
		els.flatMap((el) => {
			const k = el.querySelector('kbd');
			if (!k) return [];
			const [r, b] = [k.getBoundingClientRect(), el.getBoundingClientRect()];
			return [{ inside: r.top >= b.top && r.bottom <= b.bottom, right: Math.round(r.right) }];
		})
	);
	expect(rows.map((r) => r.inside)).toEqual([true, true]);
	expect(new Set(rows.map((r) => r.right)).size).toBe(1);
	await items.nth(2).hover();
	await expect(page.getByRole('tooltip')).toContainText('Hide the marks of comments and suggestions on their words, and the glyphs in the margin, Lean’s and your notes’ (Ctrl-l m)');
	await items.nth(2).click();
	await expect(page.getByRole('menu', { name: 'View' })).toBeHidden();
	await expect(marks.first()).toBeHidden();
	await view.click();
	await expect(page.getByRole('menuitem', { name: /^Show marks/ })).toBeVisible();
	await page.keyboard.press('Escape');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('m');
	await expect(marks.first()).toBeVisible();
	await page.getByRole('button', { name: 'Settings' }).click();
	await page.getByRole('dialog', { name: 'Settings' }).getByRole('button', { name: 'Reader' }).click();
	await page.getByRole('radiogroup', { name: 'Marks on the page' }).getByRole('radio', { name: 'Hidden' }).click();
	await page.keyboard.press('Escape');
	await expect(marks.first()).toBeHidden();
	await page.reload();
	await expect(page.locator('.reader.pages .sheet')).toBeAttached();
	await expect(marks.first()).toBeHidden();

	// the arrows hold each record's card in turn, in the paper's order, scrolled to its words, hidden marks or not
	const card = page.locator('.cards .card');
	await bar(page).getByRole('button', { name: /^Next comment or suggestion/ }).click();
	await expect(card).toHaveAttribute('data-record', 'm-aaaaaaaa');
	await expect(bar(page)).toContainText('1 / 4');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('n');
	await expect(card).toHaveAttribute('data-record', 's-aaaaaaaa');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('n');
	await expect(card).toHaveAttribute('data-record', 'm-bbbbbbbb');
	await expect(bar(page).getByRole('textbox', { name: 'Page' })).toHaveValue('3');
	await expect(card).toBeInViewport();
	// closed, the next is the one after it, not the first
	await page.keyboard.press('Escape');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('n');
	await expect(card).toHaveAttribute('data-record', 'm-cccccccc');
	// from a place the reader went to, the next is the first after it, the previous the last before it
	await page.keyboard.press('Escape');
	const field = bar(page).getByRole('textbox', { name: 'Page' });
	await field.fill('6');
	await field.press('Enter');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('p');
	await expect(card).toHaveAttribute('data-record', 'm-bbbbbbbb');
	await page.keyboard.press('Escape');
	await field.fill('6');
	await field.press('Enter');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('n');
	await expect(card).toHaveAttribute('data-record', 'm-cccccccc');
});

test('nothing in the bar moves when a control is pressed or while a compile runs', async ({ page }) => {
	const server = await open(page, 1440, 900);
	await page.route('**/api/review', (route: Route) =>
		route.fulfill({ body: pdf(lines), contentType: 'application/pdf', headers: { 'X-Loom-Review': JSON.stringify({ basis: 1, red: ['s-aaaaaaaa'], unmarked: [], left: [], at: {} }) } })
	);
	await expect(page.getByRole('toolbar', { name: 'reader' })).toBeVisible();
	const at = await boxes(page);
	expect(Object.keys(at)).toEqual(expect.arrayContaining(['Previous page', 'Page', 'Zoom', 'Fit the pages to the pane’s width', 'copy', 'beside', 'View']));
	const same = async () => {
		const now = await boxes(page);
		for (const [name, box] of Object.entries(at)) expect(now[name], name).toEqual(box);
	};
	server.next({ compiling: true });
	await expect(page.locator('header .status')).toHaveText('compiling');
	await same();
	server.next({ compiling: false });
	for (const name of [/^The review copy/, /side by side/, /review copy alone/, /^Back to the paper/, /^Zoom in/, /^Fit the pages/, /^Next comment/]) {
		await bar(page).getByRole('button', { name }).click();
		await page.mouse.move(5, 5);
		await same();
	}
	// the review copy's band, and its beside, are below the bar: the bar is as it was
	await expect(page.getByRole('region', { name: /Review copy, not the paper/ })).toBeHidden();
});

test('every control of the bar and the head has a hover card, the first within 300 ms and the next at once', async ({ page }) => {
	await open(page, 1440, 900);
	const tip = page.getByRole('tooltip');
	const t0 = Date.now();
	await bar(page).getByRole('button', { name: /^Zoom in/ }).hover();
	await expect(tip).toContainText('Zoom in');
	expect(Date.now() - t0).toBeLessThan(600);
	await bar(page).getByRole('button', { name: /^Fit the pages/ }).hover();
	await expect(tip).toContainText('Fit the pages', { timeout: 150 });
	// the view names as quickly, and at once along the column
	await page.mouse.move(700, 500);
	await page.waitForTimeout(700);
	const t1 = Date.now();
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library' }).hover();
	await expect(tip).toContainText('Your works');
	expect(Date.now() - t1).toBeLessThan(600);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Web' }).hover();
	await expect(tip).toContainText('by dependency', { timeout: 150 });
	for (const name of ['Settings', 'Hide the column', 'View']) {
		await page.mouse.move(700, 500);
		await page.getByRole('button', { name, exact: true }).hover();
		await expect(tip).toBeVisible();
		expect((await tip.textContent())!.length).toBeGreaterThan(20);
	}
	// the ⋯ of a narrow bar closes on Escape and throws nothing
	await page.getByRole('button', { name: 'Hide the column' }).click();
	await page.setViewportSize({ width: 420, height: 800 });
	const more = bar(page).getByRole('button', { name: /^More of the reader/ });
	await more.hover();
	await more.click();
	await expect(bar(page).getByRole('group', { name: /^More of the reader/ })).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(bar(page).getByRole('group', { name: /^More of the reader/ })).toBeHidden();
});

test('as many controls as fit show, the rest behind ⋯ in their order, and those behind it work from there', async ({ page }) => {
	await open(page, 720, 900);
	// the column folded at this width, every control fits
	await expect(bar(page).getByRole('button', { name: /^More of the reader/ })).toHaveCount(0);
	await expect(bar(page).getByRole('button', { name: /^Zoom out/ })).toBeVisible();
	// the column opened, the zoom goes first, then the stepper over notes; the page stays
	await page.getByRole('button', { name: 'Show the column' }).click();
	const more = bar(page).getByRole('button', { name: /^More of the reader/ });
	await expect(more).toBeVisible();
	await expect(bar(page).getByRole('button', { name: /^Zoom out/ })).toHaveCount(0);
	await expect(bar(page).getByRole('textbox', { name: 'Page' })).toBeVisible();
	const used = await bar(page).evaluate((el) => el.scrollWidth <= el.clientWidth);
	expect(used).toBe(true);
	await more.click();
	const spill = bar(page).getByRole('group', { name: /^More of the reader/ });
	await spill.getByRole('button', { name: /^Zoom out/ }).click();
	// a menu: it closes once something in it is chosen
	await expect(spill).toBeHidden();
	await more.click();
	await expect(spill.getByRole('button', { name: /^Fit the pages/ })).toHaveAttribute('aria-pressed', 'false');
	await spill.getByRole('button', { name: /^Next comment/ }).click();
	await expect(spill).toBeHidden();
	await expect(page.getByRole('dialog', { name: 'comment' })).toBeVisible();
});

test('with the column folded, Settings opens from the strip’s gear and from the leader', async ({ page }) => {
	await open(page, 540, 760);
	await page.getByRole('button', { name: 'Settings' }).click();
	await expect(page.getByRole('dialog', { name: 'Settings' })).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog', { name: 'Settings' })).toBeHidden();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('s');
	await expect(page.getByRole('dialog', { name: 'Settings' })).toBeVisible();
	// the person's own fold is kept over the width's
	await page.keyboard.press('Escape');
	await page.getByRole('button', { name: 'Show the column' }).click();
	await page.reload();
	await expect(page.getByRole('button', { name: 'Hide the column' })).toBeVisible();
});
