import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The review copy, against a stand-in for `loom serve` (`stand-in.ts`): the bar's toggle, or the leader's c, puts it in place of the paper at the same place, banded as not the paper and saying which suggestion was left out and why, and takes it away again; one copy, asked for by a POST once for the source and suggestions as they stand, serves the toggle and each suggestion's comparison, which crops it beside the paper where the suggestion prints and says so while it compiles; the copy closes itself once the source or the suggestions change, and where the pane is wide enough it can stand beside the paper.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];
const placed = { id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: '', state: 'placed', result: 1, span: [4, 15] as [number, number], now: 'a stack', boxes: [words], old: 'a stack', new: 'a stack \\(X\\)' };
const stale = { ...placed, id: 's-bbbbbbbb', state: 'stale', span: null, now: '', boxes: [], old: 'over', new: 'above' };

/** The stand-in's records, and its answer to each POST for the review copy, which it counts; each answer waits for `hold` where a test sets it, and `drop` requests go unanswered, as when a laptop sleeps. */
async function reviewing(page: Page, suggestions: object[] = [placed, stale], at: Record<string, number[]> = { [placed.id]: [1, 640, 590, 72, 300] }, spans?: Record<string, number[][]>) {
	const asked: string[] = [];
	const gate: { hold: Promise<void> | null; basis: number; drop: number } = { hold: null, basis: 1, drop: 0 };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions, problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/review', async (route: Route) => {
		asked.push(route.request().method());
		if (gate.drop > 0) return void (gate.drop--, route.abort('connectionreset'));
		await gate.hold;
		const said = { basis: gate.basis, red: [placed.id], unmarked: [], left: [{ id: stale.id, why: 'stale', message: 'its old text no longer stands once at its place' }], at, spans };
		return route.fulfill({ body: pdf(['Review copy here', 'its second page']), contentType: 'application/pdf', headers: { 'X-Loom-Review': JSON.stringify(said) } });
	});
	return { asked, gate };
}

const toggle = (page: Page) => page.getByRole('toolbar', { name: 'reader' }).getByRole('button', { name: /^(The review copy|Back to the paper)/ });

test('the review copy takes the paper’s place by the bar or the leader, banded as not the paper, compiled once for both', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const { asked, gate } = await reviewing(page);
	await page.setViewportSize({ width: 1000, height: 800 });
	await page.goto('/');
	await expect(page.locator('.reader.pages .sheet[data-pdf="1"]')).toBeAttached();
	await page.locator('.reader.pages').evaluate((el) => (el.scrollTop = 300));
	const paperAt = (await page.locator('.reader.pages .page[data-page="1"]').boundingBox())!.y;

	await toggle(page).click();
	const band = page.getByRole('region', { name: /Review copy, not the paper/ });
	await expect(band).toBeVisible();
	expect(asked).toEqual(['POST']);
	// the copy stands where the paper stood, the band over its top rather than pushing it
	// NaN until the copy's page is laid out, so the poll waits for it rather than failing on a box not there yet
	const copyAt = () => page.locator('.reader.file .page[data-page="1"]').boundingBox().then((b) => b?.y ?? Number.NaN);
	await expect.poll(copyAt).toBeCloseTo(paperAt, 0);
	await expect(page.locator('header .name')).toHaveText('Review copy of draft.tex');
	await expect(page.locator('.reader.file .page')).toHaveCount(2);
	await expect(page.locator('.reader.file')).toBeVisible();
	await expect(page.locator('.reader.pages')).toBeHidden();
	await expect(toggle(page)).toHaveAttribute('aria-pressed', 'true');
	// a line high: what it left out is counted, and opens to a sentence each, over the pages rather than pushing them
	expect((await band.boundingBox())!.height).toBeLessThan(64);
	await band.getByRole('button', { name: /^1 left out/ }).click();
	await expect(band.locator(`li[data-record="${stale.id}"]`)).toHaveText('Lemma 1: the edit “over” → “above” is left out: its words have changed since it was filed.');
	expect(await copyAt()).toBeCloseTo(paperAt, 0);
	await band.getByRole('button', { name: /^1 left out/ }).click();
	await page.setViewportSize({ width: 540, height: 760 });
	await expect.poll(async () => (await band.boundingBox())?.height ?? Number.NaN).toBeLessThan(64);
	await page.setViewportSize({ width: 1000, height: 800 });

	// the copy laid out again for the width it was given back, at the place it stood before the narrow width, once that layout has settled
	await expect.poll(copyAt).toBeCloseTo(paperAt, 0);
	const readTo = paperAt;
	await band.getByRole('button', { name: 'Back to the paper' }).click();
	await expect(band).toBeHidden();
	await expect(page.locator('.reader.pages')).toBeVisible();
	await expect(page.locator('.reader.file')).toBeHidden();
	// the paper's head names nothing its tab does not
	await expect(page.locator('header .name')).toHaveCount(0);
	// back at the place the copy was read to
	await expect.poll(async () => (await page.locator('.reader.pages .page[data-page="1"]').boundingBox())?.y ?? Number.NaN).toBeCloseTo(readTo, 0);

	// by the leader's c, both ways, from the copy already made
	await page.keyboard.press('Control+l');
	await page.keyboard.press('c');
	await expect(band).toBeVisible();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('c');
	await expect(band).toBeHidden();
	expect(asked).toEqual(['POST']);

	// shown again, it is closed once a save or a suggestion outdates it
	await toggle(page).click();
	await expect(band).toBeVisible();
	gate.basis = 2;
	server.next({ review: 2 });
	await expect(band).toBeHidden();
	await expect(page.getByRole('note')).toHaveText(/The review copy was closed/);
	await expect(page.locator('.reader.pages')).toBeVisible();
	expect(errors).toEqual([]);
});

/** The window comparing a suggestion, its two sides, and what is drawn on each. */
const compared = (page: Page) => page.getByRole('dialog', { name: 'the suggestion compared' });
const sideOf = (page: Page, name: 'As the paper prints it now' | 'With this edit kept') => compared(page).getByRole('region', { name });

test('Preview opens the suggestion compared over the frame: the paper’s passage beside the review copy’s at one width, or its source as a diff, saying so while the copy compiles', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const { asked, gate } = await reviewing(page);
	let open: () => void = () => {};
	gate.hold = new Promise((done) => (open = done));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.suggestion')).toHaveCount(1);
	expect(asked).toEqual([]);

	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await expect(card).toBeVisible();
	await expect.poll(() => asked).toEqual(['POST']); // asked for as the card shows, before any press
	await card.getByRole('button', { name: 'Preview' }).click();
	await expect(compared(page)).toBeVisible();
	await expect(compared(page)).toBeFocused();
	await expect(page.locator('.frame')).toHaveAttribute('inert', '');
	// the paper's side at once, the copy's once it has compiled, the two at one width
	await expect(sideOf(page, 'As the paper prints it now').locator('canvas')).toBeVisible();
	await expect(sideOf(page, 'With this edit kept')).toContainText('Compiling the review copy…');
	open();
	await expect(sideOf(page, 'With this edit kept').locator('canvas')).toBeVisible();
	await expect(sideOf(page, 'With this edit kept')).not.toContainText('Compiling');
	const [now, kept] = [(await sideOf(page, 'As the paper prints it now').locator('canvas').boundingBox())!, (await sideOf(page, 'With this edit kept').locator('canvas').boundingBox())!];
	expect(now.width).toBeCloseTo(kept.width, 0);
	expect(now.width).toBeGreaterThan(400);
	expect(kept.x).toBeGreaterThan(now.x + now.width);
	// the source as a diff, the added formula marked on its line
	await compared(page).getByRole('radio', { name: 'Source' }).click();
	await expect(compared(page).getByRole('listitem', { name: 'removed' })).toHaveText('-a stack');
	await expect(compared(page).getByRole('listitem', { name: 'added' }).locator('mark')).toHaveText(' \\(X\\)');
	// Escape closes it alone, the card staying held; it opens again on the view last chosen, compiling nothing
	await page.keyboard.press('Escape');
	await expect(compared(page)).toHaveCount(0);
	await expect(card).toBeVisible();
	await expect(page.locator('.frame')).not.toHaveAttribute('inert', '');
	await card.getByRole('button', { name: 'Preview' }).click();
	await expect(compared(page).getByRole('listitem', { name: 'added' })).toBeVisible();
	await compared(page).getByRole('radio', { name: 'Side by side' }).click();
	await expect(sideOf(page, 'With this edit kept').locator('canvas')).toBeVisible();
	expect(asked).toEqual(['POST']);
	// the backdrop closes it too
	await page.mouse.click(8, 8);
	await expect(compared(page)).toHaveCount(0);
	await expect(card).toBeVisible();

	// the stale one opens on its source, says on the other view why it cannot be shown as it would print, and cannot be kept
	await page.keyboard.press('Escape');
	const tick = (await page.locator('.mark.stale').boundingBox())!;
	await page.mouse.click(tick.x + tick.width / 2, tick.y + tick.height / 2);
	const gone = page.locator('.card[data-record="s-bbbbbbbb"]');
	await expect(gone).toContainText('it cannot be kept.');
	await gone.getByRole('button', { name: 'Preview' }).click();
	await expect(compared(page).getByRole('listitem', { name: 'added' })).toHaveText('+above');
	await expect(gone).toBeHidden(); // under the window, which holds its acts
	await compared(page).getByRole('radio', { name: 'Side by side' }).click();
	await expect(compared(page)).toContainText('Its words have changed since it was filed, so it cannot be shown as it would print.');
	await expect(compared(page).locator('canvas')).toHaveCount(0);
	await expect(compared(page).getByRole('button', { name: 'Keep' })).toHaveCount(0);
	await expect(compared(page).getByRole('button', { name: 'Discard' })).toBeVisible();
	expect(errors).toEqual([]);
});

test('Keep from the window keeps the suggestion and closes it, the card saying so with Undo; a refusal is said in the window', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	await reviewing(page);
	const sent: object[] = [];
	let refuse = true;
	await page.route('**/api/keep', (route: Route) => {
		sent.push(route.request().postDataJSON() as object);
		return refuse ? route.fulfill({ status: 409, json: { error: 'stale', message: 'Its old text no longer stands once at its place.' } }) : route.fulfill({ json: { act: 'k-aaaaaaaa' } });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await card.getByRole('button', { name: 'Preview' }).click();
	await compared(page).getByRole('button', { name: 'Keep' }).click();
	await expect(compared(page).getByRole('alert')).toHaveText('Its old text no longer stands once at its place.');
	refuse = false;
	await compared(page).getByRole('button', { name: 'Keep' }).click();
	await expect(compared(page)).toHaveCount(0);
	await expect(card).toContainText('Kept in the source.');
	await expect(card.getByRole('button', { name: 'Undo' })).toBeVisible();
	expect(sent).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa' }, { document: 'draft.tex', id: 's-aaaaaaaa' }]);
});

/** A proof of 42 lines filling the first page, one box to a line, and a suggestion on it long enough, displays and all, to be taller than the view; and a short one on the second page's line. */
const lines: [number, number, number, number, number][] = Array.from({ length: 42 }, (_, i) => [1, 72, 728 - 16 * i, 540, 740 - 16 * i]);
const PARAGRAPH = String.raw`Fix a complex \(G_\bullet = [G_0 \to G_1]\) of quasicoherent sheaves and morphisms \(\phi : E_\bullet \to G_\bullet\) exhibiting the isomorphism, and a locally free sheaf \(A_1\) with a morphism \(\chi : A_1 \to G_1\) whose induced map is surjective. \[ A^\chi_\bullet = [A_0 \xrightarrow{d_A} A_1] \] `;
const proof = { ...placed, id: 's-cccccccc', body: 'The pullback argument is shorter and names every map it uses.', span: [0, 2000] as [number, number], boxes: lines, old: PARAGRAPH.repeat(8), new: PARAGRAPH.repeat(8).replaceAll('quasicoherent', 'coherent').replaceAll('surjective', 'onto') };
const short = { ...placed, id: 's-dddddddd', boxes: [[2, 72, 590, 300, 640] as [number, number, number, number, number]] };

/** Whether box `a` stands wholly inside box `b`, to half a pixel. */
const within = (a: { x: number; y: number; width: number; height: number }, b: { x: number; y: number; width: number; height: number }) => a.x >= b.x - 0.5 && a.y >= b.y - 0.5 && a.x + a.width <= b.x + b.width + 0.5 && a.y + a.height <= b.y + b.height + 0.5;

test('a card is as tall as what it holds: on a long proof its text keeps several lines and its buttons stay in view at every place, a reply box stays inside it, and a short card stands clear of its words', async ({ page }) => {
	await serve(page, { 1: pdf(['Proof', 'two', 'three']) }, { 1: { block, results: [lemma] } });
	await reviewing(page, [proof, short], { [proof.id]: [1, 740, 300, 72, 540] });
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const marks = page.locator(`.mark[data-record="${proof.id}"]`);
	await expect(marks).toHaveCount(42);
	const scroller = page.locator('.reader.pages');
	const view = (await scroller.boundingBox())!;
	const card = page.locator(`.card[data-record="${proof.id}"]`);
	/** Scroll so the proof's first line stands `y` pixels from the view's top, and hold the card from the mark nearest the view's middle. */
	const open = async (y: number) => {
		await page.keyboard.press('Escape');
		await expect(card).toHaveCount(0);
		const first = (await marks.first().boundingBox())!;
		await scroller.evaluate((el, dy) => (el.scrollTop += dy), first.y - view.y - y);
		const all = await marks.evaluateAll((ms) => ms.map((m) => m.getBoundingClientRect()).map((r) => ({ x: r.x + r.width / 2, y: r.y + r.height / 2 })));
		const middle = view.y + view.height / 2;
		const at = all.reduce((a, b) => (Math.abs(b.y - middle) < Math.abs(a.y - middle) ? b : a));
		await page.mouse.click(at.x, at.y);
		await expect(card.locator('.edit mjx-container').first()).toBeAttached();
	};
	/** Everything the card holds stands inside it, the card in the view, its text several lines tall, and its buttons in view. */
	const whole = async () => {
		const box = (await card.boundingBox())!;
		expect(within(box, view)).toBe(true);
		expect((await card.locator('.scroll').boundingBox())!.height).toBeGreaterThan(80);
		for (const name of ['Close', 'Preview', 'Reply', 'Discard', 'Keep']) expect(within((await card.getByRole('button', { name, exact: true }).boundingBox())!, box)).toBe(true);
		for (const el of await card.locator(':scope > *').all()) expect(within((await el.boundingBox())!, box)).toBe(true);
		return box;
	};

	// the proof's first line near the view's top: the card covers the proof below that line, never shrunk to its head
	await open(40);
	const first = (await marks.first().boundingBox())!;
	expect((await whole()).y).toBeGreaterThanOrEqual(first.y + first.height);
	// deep in the proof, and at its end
	await open(-400);
	await whole();
	await open(-900);
	await whole();

	// a reply box opened stays inside the card
	await card.getByRole('button', { name: 'Reply', exact: true }).click();
	await expect(card.getByRole('textbox')).toBeVisible();
	await whole();

	// a short card on a line of the next page stands clear of its words
	await page.keyboard.press('Escape');
	const one = page.locator(`.mark[data-record="${short.id}"]`);
	await one.scrollIntoViewIfNeeded();
	const word = (await one.boundingBox())!;
	await page.mouse.click(word.x + word.width / 2, word.y + word.height / 2);
	const small = page.locator(`.card[data-record="${short.id}"]`);
	await expect(small).toBeVisible();
	const clear = async () => ((s) => s.y >= word.y + word.height || s.y + s.height <= word.y)((await small.boundingBox())!);
	expect(await clear()).toBe(true);
	// and still does with its reply box open, on whichever side it stood
	await small.getByRole('button', { name: 'Reply', exact: true }).click();
	await expect(small.getByRole('textbox')).toBeVisible();
	await expect.poll(clear).toBe(true);
});

test('a long suggestion heavy in displays reads side by side, on every page each side prints it on, the two scrolling together, and as a diff of its source', async ({ page }) => {
	await serve(page, { 1: pdf(['Proof', 'two', 'three']) }, { 1: { block, results: [lemma] } });
	await reviewing(page, [proof, short], { [proof.id]: [1, 740, 72, 72, 540] }, { [proof.id]: [[1, 740, 72], [2, 720, 400]] });
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const marks = page.locator(`.mark[data-record="${proof.id}"]`);
	await expect(marks).toHaveCount(42);
	const at = (await marks.nth(20).boundingBox())!;
	await page.mouse.click(at.x + 4, at.y + at.height / 2);
	await page.locator(`.card[data-record="${proof.id}"]`).getByRole('button', { name: 'Preview' }).click();
	const [now, kept] = [sideOf(page, 'As the paper prints it now').locator('canvas'), sideOf(page, 'With this edit kept').locator('canvas')];
	await expect(now).toHaveCount(1);
	await expect(kept).toHaveCount(2);
	const [a, b] = [(await now.boundingBox())!, (await kept.first().boundingBox())!];
	expect(a.width).toBeCloseTo(b.width, 0);
	// the whole first page's text block, at the scale the second page's crop shares
	expect(a.height / a.width).toBeCloseTo((720 - 72 + 28) / (468 + 12), 2);
	expect((await kept.nth(1).boundingBox())!.width).toBeCloseTo(b.width, 0);
	// the old words inked red on the paper's side
	const inked = await now.evaluate((c: HTMLCanvasElement) => {
		const d = c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data;
		for (let i = 0; i < d.length; i += 4) if (d[i] > 150 && d[i + 1] < 90 && d[i + 2] < 90) return true;
		return false;
	});
	expect(inked).toBe(true);
	// one scroll moves both sides alike
	const body = compared(page).locator('.body');
	await body.evaluate((el) => (el.scrollTop = 300));
	const [a2, b2] = [(await now.boundingBox())!, (await kept.first().boundingBox())!];
	expect(a.y - a2.y).toBeCloseTo(300, 0);
	expect(b.y - b2.y).toBeCloseTo(300, 0);
	// as a diff: one line removed and one added, each change marked on it
	await compared(page).getByRole('radio', { name: 'Source' }).click();
	const removed = compared(page).getByRole('listitem', { name: 'removed' });
	const added = compared(page).getByRole('listitem', { name: 'added' });
	await expect(removed).toHaveCount(1);
	await expect(added).toHaveCount(1);
	await expect(removed.locator('mark')).toHaveText(Array.from({ length: 8 }, () => ['quasicoherent', 'surjective']).flat());
	await expect(added.locator('mark')).toHaveText(Array.from({ length: 8 }, () => ['coherent', 'onto']).flat());
	await expect(added).toContainText('\\[ A^\\chi_\\bullet = [A_0 \\xrightarrow{d_A} A_1] \\]');
	// its why at the foot, typeset
	await expect(compared(page).locator('footer')).toContainText('The pullback argument is shorter');
});

test('Preview while the person edits a suggestion’s new text compares their text: a copy compiled with it, its source as a diff, and Keep writing it', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const { asked } = await reviewing(page);
	const bodies: unknown[] = [];
	const kept: unknown[] = [];
	await page.route('**/api/review', (route: Route) => (bodies.push(route.request().postDataJSON()), route.fallback()));
	await page.route('**/api/keep', (route: Route) => (kept.push(route.request().postDataJSON()), route.fulfill({ json: { act: 'k-aaaaaaaa' } })));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await expect.poll(() => asked).toEqual(['POST']);
	await card.getByRole('button', { name: 'Edit' }).click();
	await card.getByRole('textbox').fill('a stack \\(Y\\)');
	await card.getByRole('button', { name: 'Preview' }).click();
	await expect.poll(() => bodies).toEqual([{ document: 'draft.tex', edits: {} }, { document: 'draft.tex', edits: { 's-aaaaaaaa': 'a stack \\(Y\\)' } }]);
	await expect(compared(page)).toContainText('With your edit, which Keep writes in place of the agent’s text.');
	await expect(sideOf(page, 'With this edit kept').locator('canvas')).toBeVisible();
	await compared(page).getByRole('radio', { name: 'Source' }).click();
	await expect(compared(page).getByRole('listitem', { name: 'added' }).locator('mark')).toHaveText(' \\(Y\\)');
	await compared(page).getByRole('button', { name: 'Keep' }).click();
	await expect(compared(page)).toHaveCount(0);
	expect(kept).toEqual([{ document: 'draft.tex', id: 's-aaaaaaaa', new: 'a stack \\(Y\\)' }]);
	await expect(card).toContainText('Kept in the source, with your edit.');
	expect(errors).toEqual([]);
});

test('a request for the review copy that got no answer is asked again at the next press, by the bar and by Preview', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const { asked, gate } = await reviewing(page);
	await page.setViewportSize({ width: 1000, height: 800 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.suggestion')).toHaveCount(1);
	const band = page.getByRole('region', { name: /Review copy, not the paper/ });

	// the bar: a dropped request says so, and the next press asks again
	gate.drop = 1;
	await toggle(page).click();
	await expect(page.getByRole('note')).toHaveText('No review copy: loom serve did not answer.');
	await toggle(page).click();
	await expect(band).toBeVisible();
	expect(asked).toEqual(['POST', 'POST']);
	await toggle(page).click();

	// Preview, once the suggestions change: the request its card made is dropped, and Preview asks again
	gate.basis = 2;
	gate.drop = 1;
	server.next({ review: 2 });
	await expect(page.locator('.reader.pages')).toBeVisible();
	await expect(page.locator('.page[data-page="1"] .mark.suggestion')).toBeVisible();
	await page.waitForTimeout(200);
	const mark = (await page.locator('.page[data-page="1"] .mark.suggestion').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.locator('.card[data-record="s-aaaaaaaa"]');
	await expect.poll(() => asked.length).toBe(3);
	await card.getByRole('button', { name: 'Preview' }).click();
	await expect(sideOf(page, 'With this edit kept').locator('canvas')).toBeVisible();
	expect(asked).toEqual(['POST', 'POST', 'POST', 'POST']);
});

test('where the pane is wide enough, the review copy stands beside the paper and scrolls with it', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two', 'three']) }, { 1: { block, results: [lemma] } });
	await reviewing(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.reader.pages .sheet[data-pdf="1"]')).toBeAttached();
	await toggle(page).click();
	await expect(page.locator('.reader.file .page')).toHaveCount(2);

	const beside = page.getByRole('toolbar', { name: 'reader' }).getByRole('button', { name: /side by side/ });
	await beside.click();
	const paper = page.locator('.reader.pages');
	const copy = page.locator('.reader.file');
	await expect(paper).toBeVisible();
	await expect(copy).toBeVisible();
	const [p, c] = [(await paper.boundingBox())!, (await copy.boundingBox())!];
	expect(Math.abs(p.width - c.width)).toBeLessThan(2);
	expect(c.x).toBeGreaterThanOrEqual(p.x + p.width - 1);
	// once both are laid out for their half, a scroll of the paper takes the copy with it
	const half = (el: HTMLElement) => el.querySelector('.page')!.getBoundingClientRect().width < el.clientWidth;
	await expect.poll(() => paper.evaluate(half)).toBe(true);
	await expect.poll(() => copy.evaluate(half)).toBe(true);
	await page.waitForTimeout(200);
	await paper.evaluate((el) => (el.scrollTop = 700));
	await expect.poll(() => copy.evaluate((el) => el.scrollTop)).toBeGreaterThan(500);

	// the choice is kept, as Settings shows
	await page.getByRole('button', { name: 'Settings' }).click();
	await page.getByRole('dialog', { name: 'Settings' }).getByRole('button', { name: 'Reader' }).click();
	await expect(page.getByRole('radiogroup', { name: 'Review copy' }).getByRole('radio', { name: 'Beside the paper' })).toHaveAttribute('aria-checked', 'true');
});
