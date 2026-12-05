import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// A result's Lean and the person's confirmation of it, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the confirmations the viewer records: no result is outlined or named at rest; a glyph in the page's right margin by the first line of a result whose \lean names its Lean says how the confirmation stands (◐ confirmed while Lean has not accepted the proof, ✓ confirmed and accepted, ↻ stale after an edit, ! blocked by a \todo in the statement) and opens the statement beside its Lean over the page below it, its outline held while the card is open; one not yet confirmed shows a faint ○ there only while the pointer is over it, whose card confirms it; a result naming no Lean shows the ¶ of the person's notes there instead (`notes.e2e.ts`); and View ▾ hides the glyphs with the marks.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['cycle'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem] };
const TIME = '2026-12-02T10:00:00+00:00';
const UNSEEN = 'rgba(0, 0, 0, 0)';
const SAID = 'Lean accepted G.cubic, resting on no axiom (incremental check of 2026-12-02, current)';
const LEAN = [{ name: 'G.cubic', said: SAID, text: 'theorem cubic : Cubic 3', uses: [{ name: 'G.Cubic', text: 'def Cubic (n : Nat) : Prop := n = 3' }] }];

type Part = { kind: string; name: string; via: string; was: string; now: string };
type Confirmation = { result: number; state: string; id: string | null; time: string | null; changed: string[]; parts: Part[]; todos: { file: string; line: number; text: string }[]; unready: string; statement: string; uses: { head: string; text: string }[]; lean: typeof LEAN; proof: boolean };

/** Result `result`'s Lean, as `/api/records` gives it, unconfirmed unless `more` says otherwise. */
const leaned = (result: number, more: Partial<Confirmation> = {}): Confirmation => ({ result, state: 'unconfirmed', id: null, time: null, changed: [], parts: [], todos: [], unready: '', statement: 'A cubic graph has a cycle. \\lean{G.cubic}', uses: [], lean: LEAN, proof: true, ...more });

/** The stand-in's confirmations, which the test changes as an edit or a Lean check would, and the POSTs to `/api/confirm` and `/api/withdraw`, a withdrawal leaving the result unconfirmed. */
async function confirming(page: Page, results: number[] = [1]) {
	const kept: { confirmations: Confirmation[]; sent: Record<string, unknown>[] } = { confirmations: results.map((r) => leaned(r)), sent: [] };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], confirmations: kept.confirmations, problems: [] } }));
	await page.route('**/api/confirm', (route: Route) => {
		kept.sent.push(route.request().postDataJSON() as Record<string, unknown>);
		kept.confirmations = kept.confirmations.map((c) => (c.result === 1 ? { ...c, state: 'formalized', id: 'c-aaaaaaaa', time: TIME } : c));
		return route.fulfill({ status: 201, json: { id: 'c-aaaaaaaa' } });
	});
	await page.route('**/api/withdraw', (route: Route) => {
		kept.sent.push(route.request().postDataJSON() as Record<string, unknown>);
		kept.confirmations = kept.confirmations.map((c) => (c.result === 1 ? leaned(1) : c));
		return route.fulfill({ json: {} });
	});
	return kept;
}

/** Result `id`'s glyph, with the pointer first over the middle of its statement, so an unconfirmed one's ○ shows. */
async function glyphOf(page: Page, id: number) {
	const at = (await page.locator(`.outline[data-result="${id}"]`).boundingBox())!;
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	return page.locator(`.glyph[data-result="${id}"]`);
}

const border = (page: Page, id: number) => page.locator(`.outline[data-result="${id}"]`).evaluate((el) => getComputedStyle(el).borderTopColor);

test('a result’s Lean opens from its glyph in the margin: a faint ○ while the pointer is over it unconfirmed, ✓ once confirmed and accepted, ◐ while Lean has not accepted its proof, ↻ after an edit and ! for a \\todo; a result naming no Lean shows a faint ¶ instead', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'three']) }, { 1: report, 2: report });
	const kept = await confirming(page);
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
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: Lean not confirmed');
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

	// resting on the ○ opens its card, the statement beside its Lean, and the result's outline shows as the found flash draws it, held while the card is open
	const card = page.getByRole('group', { name: 'Lean confirmation' });
	await expect(card).toContainText('Lemma 1');
	await expect(card).toContainText('You have not confirmed that its Lean states what it states.');
	await expect(card.getByRole('region', { name: 'The paper' })).toHaveText(/^The paper\s*A cubic graph has a cycle\.\s*$/);
	const lean = card.getByRole('region', { name: 'Lean' });
	await expect(lean.locator('pre')).toHaveText(['theorem cubic : Cubic 3', 'def Cubic (n : Nat) : Prop := n = 3']);
	await expect(lean).toContainText('It uses G.Cubic:');
	await expect(lean).toContainText(SAID);
	await expect(outline).toHaveClass(/open/);
	expect(await border(page, 1)).toBe('rgb(58, 123, 213)');
	await lemmas.click();
	// the card stands over the page below the statement, as wide as the text block
	const below = () =>
		page.evaluate(() => {
			const outline = document.querySelector('.outline[data-result="1"]')!.getBoundingClientRect();
			const sheet = document.querySelector('.page[data-page="1"]')!.getBoundingClientRect();
			const card = document.querySelector('[aria-label="Lean confirmation"]')!.getBoundingClientRect();
			return card.top >= outline.bottom && card.left < sheet.right && card.width > 400;
		});
	await expect.poll(below).toBe(true);
	// its one act stands in its head, and Confirm becomes Withdraw in the same place, the same size, under the pointer
	const button = card.locator('header button.act');
	await expect(button).toHaveAccessibleName('Confirm');
	const before = (await button.boundingBox())!;
	expect(before.height).toBeGreaterThanOrEqual(22);
	await button.click();
	await expect(card).toContainText('You confirmed on 2026-12-02 that its Lean states what it states, and Lean accepted its proof on its standard axioms.');
	expect(kept.sent).toEqual([{ v: 1, result: 1 }]);
	await expect(button).toHaveAccessibleName('Withdraw');
	expect(await button.boundingBox()).toEqual(before);
	await expect(card.getByRole('button', { name: /Confirm/ })).toHaveCount(0);
	await expect(lemmas).toHaveText('✓');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: Lean confirmed, its proof accepted');
	// Withdraw takes it back, in the same place again
	await button.click();
	expect(kept.sent.at(-1)).toEqual({ id: 'c-aaaaaaaa' });
	await expect(button).toHaveAccessibleName('Confirm');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: Lean not confirmed');
	expect(await button.boundingBox()).toEqual(before);
	await button.click();
	await expect(lemmas).toHaveText('✓');

	// closed, the outline goes and the ✓ stays; a result naming no Lean shows its faint ¶ while the pointer is over it, and no Lean card
	await page.mouse.move(5, 5);
	await page.keyboard.press('Escape');
	await expect(card).not.toBeAttached();
	await expect(outline).not.toHaveClass(/open/);
	expect(await border(page, 1)).toBe(UNSEEN);
	await expect(lemmas).toBeVisible();
	const theorems = await glyphOf(page, 2);
	await expect(theorems).toBeVisible();
	await expect(theorems).toHaveText('¶');
	await page.waitForTimeout(400);
	await expect(card).not.toBeAttached();

	// a Lean check that has not accepted its proof: ◐ at rest
	kept.confirmations = [{ ...kept.confirmations[0], state: 'confirmed' }];
	server.next({ pdf: 2, pages: 2 });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	await expect(lemmas).toHaveText('◐');
	await page.mouse.move(5, 5);
	await expect(lemmas).toBeVisible();
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: Lean confirmed, its proof not yet accepted');
	await lemmas.click();
	await expect(card).toContainText('Lean has not accepted its proof on its standard axioms in a check of lean/ as it stands.');
	await page.keyboard.press('Escape');

	// an edit to a result its statement uses: stale, saying what changed
	const parts = [
		{ kind: 'result', name: 'Theorem 2', via: '', was: 'Every graph has a cycle.', now: 'Every graph has two cycles.' },
		{ kind: 'meant', name: 'G.Cubic', via: '', was: 'def Cubic (n : Nat) : Prop := n = 3', now: 'def Cubic (n : Nat) : Prop := n = 1 + 2' }
	];
	const uses = [{ head: 'Theorem 2', text: 'Every graph has two cycles.' }];
	kept.confirmations = [{ ...kept.confirmations[0], state: 'stale', changed: ['Theorem 2, which it uses, changed', "Lean's G.Cubic, which it uses, changed"], parts, uses }];
	server.next({ pages: 3 });
	await expect(lemmas).toHaveText('↻');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: Lean confirmation stale');
	await lemmas.click();
	await expect(card).toContainText('You confirmed its Lean on 2026-12-02. Since then:');
	// what changed, part by part, as Review shows it: the paper's words marked, the Lean as it was above the Lean as it is; and the result it uses beside the statement
	await expect(card.locator('.part')).toHaveText(['Theorem 2, which it uses', 'Lean’s G.Cubic, which it uses']);
	await expect(card.locator('.source del')).toHaveText('a cycle.');
	await expect(card.locator('.source ins')).toHaveText('two cycles.');
	await expect(card.locator('.source pre.was')).toHaveText('def Cubic (n : Nat) : Prop := n = 3');
	await expect(card.getByRole('region', { name: 'The paper' })).toHaveText(/It uses Theorem 2:\s*Every graph has two cycles\./);
	await expect(card.getByRole('button', { name: 'Confirm again' })).toBeVisible();
	await page.keyboard.press('Escape');

	// a \todo saved in its statement, which does not compile: no new PDF, and its ! shows at rest, its card with no Confirm
	kept.confirmations = [{ ...kept.confirmations[0], state: 'blocked', changed: [], parts: [], todos: [{ file: 'draft.tex', line: 5, text: '' }] }];
	server.next({ pages: 4, last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'draft.tex', line: 5 } });
	await expect(lemmas).toHaveText('!');
	await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: blocked by a \\todo');
	await lemmas.click();
	await expect(card).toContainText('You confirmed its Lean on 2026-12-02. A \\todo stands in its statement now:');
	await expect(card.locator('li')).toHaveText(['\\todo at draft.tex line 5']);
	await expect(card.getByRole('button', { name: /Confirm/ })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(card).not.toBeAttached();

	// View ▾ hides the glyphs with the marks, and the leader shows them again
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: /^Hide marks/ }).click();
	await expect(lemmas).toBeHidden();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('m');
	await expect(lemmas).toBeVisible();
	await expect(page.locator('body')).not.toContainText(/verif|standing|\bgap\b/i);
});

test('the statement and its Lean stand side by side where the card has room and one above the other where it has not, and Confirm waits, saying why, until Lean has read the Lean as it stands', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report });
	const kept = await confirming(page);
	const why = 'Lean has not read G.cubic as lean/ stands now; ask an agent to run loom lean check, then confirm';
	kept.confirmations = [leaned(1, { unready: why })];
	const sides = () =>
		page.evaluate(() => {
			const [paper, lean] = [...document.querySelectorAll('[aria-label="Lean confirmation"] section')].map((s) => s.getBoundingClientRect());
			return { beside: Math.abs(paper.top - lean.top) < 1 && lean.left >= paper.right, under: lean.top >= paper.bottom };
		});
	for (const [width, beside] of [
		[1440, true],
		[720, false]
	] as const) {
		await page.setViewportSize({ width, height: 900 });
		await page.goto('/');
		await (await glyphOf(page, 1)).click();
		const card = page.getByRole('group', { name: 'Lean confirmation' });
		await expect(card).toContainText(why);
		await expect(card.getByRole('button', { name: 'Confirm' })).toBeDisabled();
		await expect.poll(sides).toEqual({ beside, under: !beside });
	}
	expect(kept.sent).toEqual([]);
});

test('the ○ counts its own cell and the band between a result’s pieces across a page break as the result, so it never goes on the way', async ({ page }) => {
	const across = { ...lemma, id: 3, printed: 'Theorem 3', start: { page: 1, x: 72, y: 200 }, stop: { page: 2, x: 300, y: 650 } };
	await serve(page, { 1: pdf(['one', 'two']) }, { 1: { block, results: [lemma, across] } });
	await confirming(page, [1, 3]);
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
	await expect(ring).toHaveAttribute('data-state', 'unconfirmed');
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

test('the hover cards inside a Lean card open away from its result, below a card under it and above a card over it', async ({ page }) => {
	const low = { ...lemma, id: 3, printed: 'Lemma 3', start: { page: 1, x: 72, y: 220 }, stop: { page: 1, x: 300, y: 170 } };
	await serve(page, { 1: pdf(['one', 'two']) }, { 1: { block, results: [lemma, low] } });
	await confirming(page, [1, 3]);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const card = page.getByRole('group', { name: 'Lean confirmation' });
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
	expect(await away(1, /^Confirm/)).toBe(true);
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
	expect(await away(3, /^Confirm/)).toBe(true);
	expect(await away(3, /^Close/)).toBe(true);
});

test('a glyph never covers the paper’s ink: past a note in the right margin, else in the left margin by the head, else on a backing; and it is the body type at the zoom, from 12 to 20 pixels', async ({ page }) => {
	// three results, each heading a page whose margins a drawing inks at its head's line: a note near the text, a note to the page's edge, and both margins
	const at = (n: number) => ({ ...lemma, id: n, printed: `Lemma ${n}`, start: { page: n, x: 72, y: 640 }, stop: { page: n, x: 300, y: 560 } });
	const fill = (...boxes: [number, number][]) => `1 0.5 0 rg ${boxes.map(([a, b]) => `${a} 628 ${b - a} 30 re f`).join(' ')}`;
	const notes: [number, number][][] = [[[548, 580]], [[548, 612]], [[0, 66], [548, 612]]];
	const drawn = Object.fromEntries(notes.map((boxes, i) => [i, fill(...boxes)]));
	await serve(page, { 1: pdf(['one', 'two', 'three'], drawn) }, { 1: { block, results: [at(1), at(2), at(3)] } });
	const confirmations = [1, 2, 3].map((result) => leaned(result, { state: 'formalized', id: `c-${result}`, time: TIME, proof: result !== 3 }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], confirmations, problems: [] } }));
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
	// a definition's Lean has no proof: Lean accepted it, not its proof
	await expect(page.locator('.glyph[data-result="3"]')).toHaveAttribute('aria-label', 'Lemma 3: Lean confirmed and accepted');
	await page.locator('.glyph[data-result="3"]').click();
	await expect(page.getByRole('group', { name: 'Lean confirmation' })).toContainText('and Lean accepted it on its standard axioms.');
	await page.keyboard.press('Escape');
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
