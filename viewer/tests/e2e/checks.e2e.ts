import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The person's check of a result, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the checks the viewer records: no result is outlined or named at rest; a glyph in the page's right margin by a result's first line says how its check stands (✓ current, ↻ stale after an edit, ! blocked by a \todo) and opens it over the page below the statement, its outline held while the card is open; an unchecked result shows a faint ○ there only while the pointer is over it, whose card checks it; and View ▾ hides the glyphs with the marks.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['cycle'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem] };
const TIME = '2026-12-02T10:00:00+00:00';
const UNSEEN = 'rgba(0, 0, 0, 0)';

type Checked = { result: number; state: string; id: string | null; time: string | null; changed: string[]; gaps: { file: string; line: number; text: string }[] };

/** The stand-in's checks, which the test changes as an edit would, and the POSTs to `/api/checks`. */
async function checking(page: Page) {
	const kept: { checks: Checked[]; sent: Record<string, unknown>[] } = { checks: [], sent: [] };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], checks: kept.checks, problems: [] } }));
	await page.route('**/api/checks', (route: Route) => {
		kept.sent.push(route.request().postDataJSON() as Record<string, unknown>);
		kept.checks = [{ result: 1, state: 'current', id: 'c-aaaaaaaa', time: TIME, changed: [], gaps: [] }];
		return route.fulfill({ status: 201, json: { id: 'c-aaaaaaaa' } });
	});
	return kept;
}

/** Result `id`'s glyph, with the pointer first over the middle of its statement, so an unchecked one's ○ shows. */
async function glyphOf(page: Page, id: number) {
	const at = (await page.locator(`.outline[data-result="${id}"]`).boundingBox())!;
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	return page.locator(`.glyph[data-result="${id}"]`);
}

const border = (page: Page, id: number) => page.locator(`.outline[data-result="${id}"]`).evaluate((el) => getComputedStyle(el).borderTopColor);

test('a check opens from its glyph in the margin: a faint ○ while the pointer is over an unchecked result, then ✓, ↻ after an edit and ! for a \\todo; the outline shows only while its card is open', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'three']) }, { 1: report, 2: report });
	const kept = await checking(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	// at rest: no outline, no name, no glyph, and no column beside the page
	const outline = page.locator('.outline[data-result="1"]');
	await expect(outline).toBeAttached();
	expect(await border(page, 1)).toBe(UNSEEN);
	await expect(page.locator('.sheet')).not.toContainText('Lemma 1');
	const lemmas = page.locator('.glyph[data-result="1"]');
	await expect(lemmas).toBeHidden();
	await expect(page.locator('.card')).toHaveCount(0);

	// over the statement its ○ shows, and stays while the pointer crosses its lines and goes out to the ○
	const at = (await outline.boundingBox())!;
	await page.mouse.move(at.x + 40, at.y + 6);
	await expect(lemmas).toBeVisible();
	await expect(lemmas).toHaveText('○');
	await lemmas.evaluate((el) => {
		const w = window as unknown as { gone: number };
		w.gone = 0;
		new MutationObserver(() => (w.gone += el.classList.contains('over') ? 0 : 1)).observe(el, { attributeFilter: ['class'] });
	});
	for (let y = at.y + 6; y < at.y + at.height - 2; y += 7) await page.mouse.move(at.x + 40 + ((3 * y) % 400), y);
	await page.mouse.move(at.x + at.width - 2, at.y + 12, { steps: 6 });
	const g = (await lemmas.boundingBox())!;
	await page.mouse.move(g.x + g.width / 2, g.y + g.height / 2, { steps: 4 });
	expect(await page.evaluate(() => (window as unknown as { gone: number }).gone)).toBe(0);

	// in the page's right margin, never on the text, centred on the head's line: a 28-pixel target round a glyph the size of the paper's body type at this zoom
	const place = await page.evaluate(() => {
		const sheet = document.querySelector('.page[data-page="1"]')!.getBoundingClientRect();
		const glyph = document.querySelector('.glyph[data-result="1"]')!;
		const r = glyph.getBoundingClientRect();
		const scale = sheet.width / 612;
		return { text: r.left - (sheet.left + 540 * scale), past: sheet.right - r.right, size: [r.width, r.height], line: (r.top + r.bottom) / 2 - (sheet.top + (792 - 643) * scale), font: Number.parseFloat(getComputedStyle(glyph).fontSize) - Math.min(20, Math.max(12, 10 * scale)) };
	});
	expect(place.text).toBeGreaterThan(0);
	expect(place.past).toBeGreaterThan(0);
	expect(place.size).toEqual([28, 28]);
	expect(Math.abs(place.line)).toBeLessThan(1.5);
	expect(Math.abs(place.font)).toBeLessThan(0.1);

	// resting on the ○ opens its card, and the result's outline shows as the found flash draws it, held while the card is open
	const card = page.getByRole('group', { name: 'your check' });
	await expect(card).toContainText('Lemma 1');
	await expect(card).toContainText('You have not checked this.');
	await expect(outline).toHaveClass(/open/);
	expect(await border(page, 1)).toBe('rgb(58, 123, 213)');
	await expect(page.locator('.outline[data-result="2"]')).not.toHaveClass(/open/);
	await lemmas.click();
	// the card stands over the page below the statement, which keeps its width
	const below = () =>
		page.evaluate(() => {
			const outline = document.querySelector('.outline[data-result="1"]')!.getBoundingClientRect();
			const sheet = document.querySelector('.page[data-page="1"]')!.getBoundingClientRect();
			const card = document.querySelector('[aria-label="your check"]')!.getBoundingClientRect();
			return card.top >= outline.bottom && card.left < sheet.right;
		});
	await expect.poll(below).toBe(true);
	const button = card.getByRole('button', { name: 'Check' });
	expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(22);
	await button.click();
	await expect(card).toContainText('You checked this on 2026-12-02. Nothing in it, its proof or what it uses has changed since.');
	expect(kept.sent).toEqual([{ v: 1, result: 1 }]);
	await expect(card.getByRole('button', { name: 'Check again' })).toBeVisible();
	await expect(lemmas).toHaveText('✓');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: checked');

	// closed, the outline goes; the ✓ stays with the pointer away, and an unchecked result's ○ goes once the pointer leaves it
	await page.mouse.move(5, 5);
	await page.keyboard.press('Escape');
	await expect(card).not.toBeAttached();
	await expect(outline).not.toHaveClass(/open/);
	expect(await border(page, 1)).toBe(UNSEEN);
	await expect(lemmas).toBeVisible();
	const theorems = await glyphOf(page, 2);
	await expect(theorems).toHaveText('○');
	await expect(theorems).toBeVisible();
	await page.mouse.move(5, 5);
	await expect(theorems).toBeHidden();
	await expect(lemmas).toBeVisible();

	// an edit to a result it uses: a new PDF, on which the check reads stale and says what changed
	kept.checks = [{ ...kept.checks[0], state: 'stale', changed: ['Theorem 2, which it uses, changed'] }];
	server.next({ pdf: 2, pages: 2 });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	await expect(lemmas).toHaveText('↻');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: check stale');
	await expect(card).not.toBeAttached();
	await lemmas.click();
	await expect(card).toContainText('You checked this on 2026-12-02. Since then:');
	await expect(card.locator('li')).toHaveText(['Theorem 2, which it uses, changed']);
	await expect(card.getByRole('button', { name: 'Check again' })).toBeVisible();
	await page.keyboard.press('Escape');

	// a \todo saved in the theorem, which does not compile: no new PDF, and the theorem's ! shows at rest, its card with no Check
	kept.checks = [...kept.checks, { result: 2, state: 'blocked', id: null, time: null, changed: [], gaps: [{ file: 'draft.tex', line: 12, text: '' }] }];
	server.next({ pages: 3, last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'draft.tex', line: 12 } });
	await expect(theorems).toHaveText('!');
	await expect(theorems).toBeVisible();
	await expect(theorems).toHaveAttribute('aria-label', 'Theorem 2: blocked by a \\todo');
	await theorems.click();
	await expect(card).toContainText('A \\todo stands in it, so it cannot be checked:');
	await expect(card.locator('li')).toHaveText(['\\todo at draft.tex line 12']);
	await expect(card.getByRole('button', { name: /Check/ })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(card).not.toBeAttached();

	// View ▾ hides the glyphs with the marks, and the leader shows them again
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: /^Hide marks/ }).click();
	await expect(lemmas).toBeHidden();
	await expect(theorems).toBeHidden();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('m');
	await expect(lemmas).toBeVisible();
	await expect(theorems).toBeVisible();
	await expect(page.locator('body')).not.toContainText(/verif|standing/i);
});

test('the ○ counts its own cell and the band between a result’s pieces across a page break as the result, so it never goes on the way', async ({ page }) => {
	const across = { ...lemma, id: 3, printed: 'Theorem 3', start: { page: 1, x: 72, y: 200 }, stop: { page: 2, x: 300, y: 650 } };
	await serve(page, { 1: pdf(['one', 'two']) }, { 1: { block, results: [lemma, across] } });
	await checking(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const ring = page.locator('.glyph[data-result="1"]');
	await expect(ring).toBeHidden();
	/** How often glyph `id` lost its ○ since this was called. */
	const watch = (id: number) =>
		page.locator(`.glyph[data-result="${id}"]`).evaluate((el) => {
			const w = window as unknown as { gone: number };
			w.gone = 0;
			new MutationObserver(() => (w.gone += el.classList.contains('over') ? 0 : 1)).observe(el, { attributeFilter: ['class'] });
		});
	const gone = () => page.evaluate(() => (window as unknown as { gone: number }).gone);

	// straight into the ○'s own cell from the margin, never crossing the statement
	const cell = (await ring.boundingBox())!;
	await page.mouse.move(cell.x + cell.width + 30, cell.y - 60);
	await page.mouse.move(cell.x + cell.width / 2, cell.y + cell.height / 2, { steps: 4 });
	await expect(ring).toBeVisible();
	await watch(1);
	await page.waitForTimeout(500);
	await expect(ring).toBeVisible();
	expect(await gone()).toBe(0);

	// down a result that crosses a page break, slowly, through the band between its two pieces
	await page.mouse.move(5, 5);
	await page.evaluate(() => {
		const view = document.querySelector('.reader.pages')!;
		view.scrollTop += document.querySelector('.page[data-page="2"]')!.getBoundingClientRect().top - view.getBoundingClientRect().top - 400;
	});
	const pieces = page.locator('.outline[data-result="3"]');
	const [a, b] = [(await pieces.nth(0).boundingBox())!, (await pieces.nth(1).boundingBox())!];
	await page.mouse.move(a.x + 60, a.y + a.height - 20);
	await expect(page.locator('.glyph[data-result="3"]')).toHaveClass(/over/);
	await watch(3);
	for (let y = a.y + a.height - 20; y <= b.y + 20; y += 25) {
		await page.mouse.move(a.x + 60, y);
		await page.waitForTimeout(60);
	}
	expect(await gone()).toBe(0);
	await expect(page.locator('.glyph[data-result="3"]')).toHaveClass(/over/);
});

test('the hover cards inside a check card open away from its result, below a card under it and above a card over it', async ({ page }) => {
	const low = { ...lemma, id: 3, printed: 'Lemma 3', start: { page: 1, x: 72, y: 220 }, stop: { page: 1, x: 300, y: 170 } };
	await serve(page, { 1: pdf(['one', 'two']) }, { 1: { block, results: [lemma, low] } });
	await checking(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const card = page.getByRole('group', { name: 'your check' });
	const tip = page.getByRole('tooltip');
	/** Whether the hover card of the card's `name` button stands clear of result `id`'s outline, on the side away from it. */
	const away = async (id: number, name: RegExp) => {
		await card.getByRole('button', { name }).hover();
		await expect(tip).toBeVisible();
		const [t, o, c] = [(await tip.boundingBox())!, (await page.locator(`.outline[data-result="${id}"]`).boundingBox())!, (await card.boundingBox())!];
		const below = c.y >= o.y + o.height;
		await page.mouse.move(5, 5);
		await expect(tip).toBeHidden();
		return below ? t.y >= o.y + o.height : t.y + t.height <= o.y;
	};

	// the lemma near the view's top: its card below it, the hover cards below their buttons
	await (await glyphOf(page, 1)).click();
	await expect(card).toContainText('Lemma 1');
	expect(await away(1, /^Check/)).toBe(true);
	expect(await away(1, /^Close/)).toBe(true);
	await page.keyboard.press('Escape');

	// the low lemma at the view's foot: its card stands above it, and the hover cards above their buttons
	await page.evaluate(() => {
		const view = document.querySelector('.reader.pages')!;
		view.scrollTop += document.querySelector('.outline[data-result="3"]')!.getBoundingClientRect().bottom - view.getBoundingClientRect().bottom + 20;
	});
	await (await glyphOf(page, 3)).click();
	await expect(card).toContainText('Lemma 3');
	const [c, o] = [(await card.boundingBox())!, (await page.locator('.outline[data-result="3"]').boundingBox())!];
	expect(c.y + c.height).toBeLessThanOrEqual(o.y);
	expect(await away(3, /^Check/)).toBe(true);
	expect(await away(3, /^Close/)).toBe(true);
});

test("a result whose \\lean names its Lean shows how that Lean stands, quietly, under the person's check", async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report });
	const said = ['Lean accepted Small.two, resting on no axiom (incremental check of 2026-12-02, not current: lean/ changed since)', 'no Lean check has read Small.gone; loom lean check Small.gone reads it'];
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], checks: [], lean: [{ result: 1, said }], problems: [] } }));
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	await (await glyphOf(page, 1)).click();
	const card = page.getByRole('group', { name: 'your check' });
	await expect(card).toContainText('You have not checked this.');
	const lean = card.getByRole('region', { name: 'Lean' });
	await expect(lean.locator('li')).toHaveText(said);
	// under the person's check and its button, measured in one step since the card is placed anew once it has its height
	const below = () =>
		page.evaluate(() => {
			const card = document.querySelector('[aria-label="your check"]')!;
			return card.querySelector('.lean')!.getBoundingClientRect().top >= card.querySelector('button.primary')!.getBoundingClientRect().bottom;
		});
	await expect.poll(below).toBe(true);

	await page.keyboard.press('Escape');
	await (await glyphOf(page, 2)).click();
	await expect(card).toBeVisible();
	await expect(card.getByRole('region', { name: 'Lean' })).toHaveCount(0);
});

test('a glyph never covers the paper’s ink: past a note in the right margin, else in the left margin by the head, else on a backing; and it is the body type at the zoom, from 12 to 20 pixels', async ({ page }) => {
	// three results, each heading a page whose margins a drawing inks at its head's line: a note near the text, a note to the page's edge, and both margins
	const at = (n: number) => ({ ...lemma, id: n, printed: `Lemma ${n}`, start: { page: n, x: 72, y: 640 }, stop: { page: n, x: 300, y: 560 } });
	const fill = (...boxes: [number, number][]) => `1 0.5 0 rg ${boxes.map(([a, b]) => `${a} 628 ${b - a} 30 re f`).join(' ')}`;
	const notes: [number, number][][] = [[[548, 580]], [[548, 612]], [[0, 66], [548, 612]]];
	const drawn = Object.fromEntries(notes.map((boxes, i) => [i, fill(...boxes)]));
	await serve(page, { 1: pdf(['one', 'two', 'three'], drawn) }, { 1: { block, results: [at(1), at(2), at(3)] } });
	const checks = [1, 2, 3].map((result) => ({ result, state: 'current', id: `c-${result}`, time: TIME, changed: [], gaps: [] }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], checks, problems: [] } }));
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	/** Where glyph `id` stands on its page, in the page's points, and whether it is backed. */
	const where = (id: number) =>
		page.evaluate((id) => {
			const glyph = document.querySelector(`.glyph[data-result="${id}"]`)!;
			const sheet = glyph.closest('.page')!.getBoundingClientRect();
			const r = glyph.getBoundingClientRect();
			const scale = sheet.width / 612;
			return { left: (r.left - sheet.left) / scale, right: (r.right - sheet.left) / scale, backed: glyph.classList.contains('backed'), background: getComputedStyle(glyph).backgroundColor };
		}, id);
	const clear = (g: { left: number; right: number }, boxes: [number, number][]) => boxes.every(([a, b]) => g.right <= a || g.left >= b);
	for (const id of [1, 2]) {
		await page.locator(`.page[data-page="${id}"]`).scrollIntoViewIfNeeded();
		await expect.poll(async () => clear(await where(id), notes[id - 1])).toBe(true);
	}
	const past = await where(1);
	expect(past.left).toBeGreaterThanOrEqual(580);
	expect(past.right).toBeLessThanOrEqual(612);
	const left = await where(2);
	expect(left.right).toBeLessThanOrEqual(72);
	expect(left.left).toBeGreaterThan(0);
	await page.locator('.page[data-page="3"]').scrollIntoViewIfNeeded();
	await expect.poll(async () => (await where(3)).backed).toBe(true);
	const backed = await where(3);
	expect(backed.left).toBeGreaterThanOrEqual(540);
	expect(backed.background).toBe('rgb(255, 255, 255)');
	expect((await where(1)).backed).toBe(false);

	// the glyph the paper's body type at its zoom, within 12 and 20 pixels, on a target of 28
	const size = (id: number) => page.locator(`.glyph[data-result="${id}"]`).evaluate((el) => [Number.parseFloat(getComputedStyle(el).fontSize), el.getBoundingClientRect().width]);
	const zoom = page.getByRole('toolbar', { name: 'reader' }).getByRole('textbox', { name: 'Zoom' });
	for (const [percent, px] of [
		[100, 12],
		[150, 15],
		[300, 20]
	] as const) {
		await zoom.fill(String(percent));
		await zoom.press('Enter');
		await expect.poll(() => size(1)).toEqual([px, 28]);
	}
});
