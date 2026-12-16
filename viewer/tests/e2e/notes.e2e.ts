import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The person's own notes on a result, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the notes and records what New note and Add a label send: a result naming no Lean has the mark of its notes in the margin, a small page drawn at the glyph's size, shown where a note links to it and faint while the pointer is over it otherwise, which opens its card: the notes that link to it, each opening in a tab of its own, New note, and, with no label, the label loom proposes and Add a label; the faint mark opens its card however the pointer reaches it, and stays across the result's pieces; selected words start a note from the box that files on them, titled by those words, what was done said under its buttons, which hold still; a note's page lists the notes that link to it, and its link to a result, its hover card naming the head as the paper prints it, shows the result in the paper; Settings › Notes sets the command through loom's dialog and, beside it, the quilt's notes folder, one outside the quilt refused under its field, and at 720 wide every section of Settings is in reach.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['cycle'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem] };
const listing = { quilt: 'paper', files: [{ path: 'draft.tex', opens: 'document' }, { path: 'notes/even.org', opens: 'markup' }, { path: 'notes/other.md', opens: 'markup' }] };
const even = { path: 'notes/even.org', title: 'Even cycles', ids: ['0e1f'], labels: ['cycle'], links: [] as string[] };
const other = { path: 'notes/other.md', title: 'Other thoughts', ids: [], labels: [], links: ['notes/even.org'] };
const WROTE = 'notes/2026-12-05-lemma-1.md';

/** The stand-in's notes, and what New note, Add a label and the label read were sent. */
async function noting(page: Page) {
	const kept = { notes: [even, other], sent: [] as Record<string, unknown>[], suggestions: [] as Record<string, unknown>[], how: 'wrote' };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: kept.suggestions, confirmations: [], problems: [] } }));
	await page.route('**/api/notes', (route: Route) => route.fulfill({ json: { folder: 'notes', notes: kept.notes } }));
	await page.route('**/api/label?*', (route: Route) => route.fulfill({ json: { label: 'thm:every-graph' } }));
	await page.route('**/api/{note,label,selection}', (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		const body = route.request().postDataJSON() as Record<string, unknown>;
		kept.sent.push({ path, ...body });
		if (path === '/api/selection') return route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 6], quote: 'Let \\(X\\)', display: false } });
		if (path === '/api/label') {
			kept.suggestions = [{ id: 's-aaaaaaaa', by: 'person', time: '2026-12-05T10:00:00+00:00', body: '', state: 'placed', result: 2, span: [0, 11], now: 'Every graph', old: 'Every graph', new: '\\label{thm:graphs} Every graph', boxes: [] }];
			return route.fulfill({ status: 201, json: { id: 's-aaaaaaaa' } });
		}
		if (kept.how === 'ran') return route.fulfill({ json: { how: 'ran', path: '', said: 'wrote /Users/someone/notes/x.md', link: 'loom:cycle', suggested: '' } });
		kept.notes = [...kept.notes, { path: WROTE, title: 'Lemma 1', ids: [], labels: ['cycle'], links: [] }];
		return route.fulfill({ json: { how: 'wrote', path: WROTE, said: '', link: 'loom:cycle', suggested: '' } });
	});
	await page.route('**/api/page?*', (route: Route) => {
		const path = new URL(route.request().url()).searchParams.get('path');
		const html = path === 'notes/even.org' ? '<h1 data-line="1">Even cycles</h1><p data-line="3">See <a href="loom:cycle" data-label="cycle" title="Lemma 1">the lemma</a>.</p>' : '<h1 data-line="1">Lemma 1</h1>';
		return route.fulfill({ json: { html, why: null, message: '', refused: [], labels: { cycle: [['draft.tex', 'Lemma 1']] } } });
	});
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	return kept;
}

/** Result `id`'s glyph, with the pointer first over the middle of its statement. */
async function glyphOf(page: Page, id: number) {
	const at = (await page.locator(`.outline[data-result="${id}"]`).boundingBox())!;
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	return page.locator(`.glyph[data-result="${id}"]`);
}

for (const width of [1440, 720]) {
	test(`at ${width} wide a result’s page of notes lists the notes that link to it, opens one in a tab of its own, whose link shows the result again, and New note writes one and opens it`, async ({ page }) => {
		const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'two']) }, { 1: report, 2: report }, new Set(), listing);
		const kept = await noting(page);
		let read = 0;
		page.on('request', (r) => void (r.url().includes('/api/page?') && read++));
		await page.setViewportSize({ width, height: 900 });
		await page.goto('/');

		// at rest the lemma a note links to shows its page, the theorem none until the pointer is over it
		const lemmas = page.locator('.glyph[data-result="1"]');
		await expect(lemmas).toBeVisible();
		await expect(lemmas.locator('svg')).toHaveCount(1);
		await expect(lemmas).toHaveAttribute('aria-label', 'Lemma 1: a note links here');
		await expect(page.locator('.glyph[data-result="2"]')).toBeHidden();

		// on hover the page opens the card: the note, New note, and how notes link here
		await lemmas.hover();
		const card = page.getByRole('group', { name: 'notes on this result' });
		await expect(card).toContainText('Lemma 1');
		await expect(card).toContainText('Notes link here by its label, cycle.');
		const row = card.getByRole('button', { name: /Even cycles/ });
		await expect(row).toContainText('notes/even.org');
		await card.getByRole('button', { name: 'New note' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Write a note on Lemma 1 in notes/ and open it here, linking back to it by its label, cycle.');
		const box = (await card.getByRole('button', { name: 'New note' }).boundingBox())!;
		expect([box.height >= 28, box.x + box.width <= width]).toEqual([true, true]);

		// a note opens in a tab of its own; its link to the result shows it in the paper again
		await lemmas.click();
		await row.click();
		const rendered = page.locator('.rendered[data-file="notes/even.org"]');
		await expect(rendered).toContainText('See the lemma.');
		await expect(rendered.getByRole('region', { name: 'Linked from' })).toContainText('Other thoughts');
		// a new PDF reads the page again, so its links show the heads the paper prints now
		const before = read;
		server.next({ pdf: 2 });
		await expect.poll(() => read).toBeGreaterThan(before);
		await rendered.getByRole('region', { name: 'Linked from' }).getByRole('button', { name: /Other thoughts/ }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Open notes/other.md in a tab of its own');
		const link = rendered.getByRole('link', { name: 'the lemma' });
		await expect(link).not.toHaveAttribute('title');
		await link.hover();
		await expect(page.getByRole('tooltip')).toHaveText('Show Lemma 1 in the paper');
		await link.click();
		await expect(rendered).not.toBeAttached();
		await expect(page.locator('.outline[data-result="1"].found')).toHaveCount(1);

		// New note writes one and opens it in a tab of its own
		await lemmas.click();
		await card.getByRole('button', { name: 'New note' }).click();
		await expect(page.locator(`.rendered[data-file="${WROTE}"]`)).toContainText('Lemma 1');
		expect(kept.sent.at(-1)).toEqual({ path: '/api/note', document: 'draft.tex', v: 2, result: 1, quote: '', title: '' });
	});
}

test('a result without a label is offered one, which Add a label files as the person’s suggestion', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
	const kept = await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');

	const theorems = await glyphOf(page, 2);
	await expect(theorems).toBeVisible();
	await expect(theorems.locator('svg')).toHaveCount(1);
	await theorems.click();
	const card = page.getByRole('group', { name: 'notes on this result' });
	await expect(card).toContainText('No note of yours links here yet.');
	await expect(card).toContainText('It has no label yet. A new note links to the one below, which loom suggests with it.');
	const field = card.getByRole('textbox', { name: 'the label to suggest' });
	await expect(field).toHaveValue('thm:every-graph');
	await card.getByRole('button', { name: 'New note' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('linking back to it by thm:every-graph. Theorem 2 has no label yet, so loom also suggests that one; the link reaches Theorem 2 once you keep the suggestion.');
	const add = card.getByRole('button', { name: 'Add a label' });
	await add.hover();
	await expect(page.getByRole('tooltip')).toContainText('Suggest \\label{thm:every-graph} at its head. Your file changes only when you keep the suggestion');
	const before = await add.boundingBox();
	await field.fill('thm:graphs');
	await add.click();
	await expect(card.getByRole('status')).toHaveText('Suggested. Keep it from its mark on the page, and the label stands in your file.');
	expect(kept.sent.at(-1)).toEqual({ path: '/api/label', document: 'draft.tex', v: 1, result: 2, label: 'thm:graphs' });
	expect(await add.boundingBox()).toEqual(before);
	await expect(field).toBeDisabled();
});

test('the faint page of notes opens its card when the pointer comes to rest on it from the margin, outside the result', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
	await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	const glyph = page.locator('.glyph[data-result="2"]');
	await expect(glyph).toBeAttached();
	const at = (await glyph.boundingBox())!;
	await page.mouse.move(at.x + at.width + 40, at.y + at.height / 2);
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2, { steps: 4 });
	await expect(glyph).toBeVisible();
	await expect(page.getByRole('group', { name: 'notes on this result' })).toContainText('Theorem 2');
});

test('the mark of the person’s notes is a small page at the glyph’s size: in the page’s ink at rest where a note links to the result, faint while the pointer is over one no note links to, and hidden with the glyphs', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
	await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await page.mouse.move(5, 5);
	const [lemmas, theorems] = [page.locator('.glyph[data-result="1"]'), page.locator('.glyph[data-result="2"]')];
	/** Glyph `glyph`'s look: its text, its drawing's size and offset from the target's centre, its ink's lightness and its opacity; null while a redraw of the pages replaces it, before its drawing is set. */
	const look = (glyph: typeof lemmas) =>
		glyph
			.evaluate((el) => {
				const svg = el.querySelector('svg');
				const css = getComputedStyle(el);
				const ink = css.color.match(/\d+/g)?.map(Number);
				if (!el.isConnected || !svg || !ink) return null;
				const [b, i] = [el.getBoundingClientRect(), svg.getBoundingClientRect()];
				return { text: el.textContent, target: [b.width, b.height], icon: [i.width, i.height], font: Number.parseFloat(css.fontSize), off: Math.hypot(i.x + i.width / 2 - b.x - b.width / 2, i.y + i.height / 2 - b.y - b.height / 2), light: (ink[0] + ink[1] + ink[2]) / 3, opacity: Number(css.opacity) };
			})
			.catch(() => null);
	/** Glyph `glyph`'s look once it stands drawn. */
	const settled = async (glyph: typeof lemmas) => {
		const seen = { look: null as Awaited<ReturnType<typeof look>> };
		await expect.poll(async () => (seen.look = await look(glyph))).not.toBeNull();
		return seen.look!;
	};

	// where a note links: the page at rest, in the page's ink, on a 28-pixel target, no character beside it, as wide and tall as the glyph's type
	await expect(lemmas).toBeVisible();
	await expect(theorems).toBeHidden();
	const noted = await settled(lemmas);
	expect(noted.text).toBe('');
	expect(noted.target).toEqual([28, 28]);
	expect(noted.icon.map((d) => Math.abs(d - noted.font))).toEqual([expect.closeTo(0, 1), expect.closeTo(0, 1)]);
	expect(noted.off).toBeLessThan(1);
	expect(noted.opacity).toBe(1);

	// where none links: the same page, faint, only while the pointer is over the result
	await glyphOf(page, 2);
	await expect(theorems).toBeVisible();
	const faint = await settled(theorems);
	expect(faint.text).toBe('');
	expect(faint.icon).toEqual(noted.icon);
	expect(faint.light).toBeGreaterThan(noted.light);
	expect(faint.opacity).toBeLessThan(1);
	await page.mouse.move(5, 5);
	await expect(theorems).toBeHidden();

	// the page grows with the paper's type, from 12 to 20 pixels
	const zoom = page.getByRole('toolbar', { name: 'reader' }).getByRole('textbox', { name: 'Zoom' });
	for (const [percent, px] of [
		[100, 12],
		[150, 15],
		[300, 20]
	] as const) {
		await zoom.fill(String(percent));
		await zoom.press('Enter');
		await expect.poll(async () => (await look(lemmas))?.icon.map(Math.round) ?? null).toEqual([px, px]);
	}

	// View ▾ hides it with the glyphs
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: /^Hide marks/ }).click();
	await expect(lemmas).toBeHidden();
});

test('the faint notes’ mark counts its own cell and the band between a result’s pieces across a page break as the result, so it never goes on the way', async ({ page }) => {
	const across = { ...theorem, id: 3, printed: 'Theorem 3', start: { page: 1, x: 72, y: 200 }, stop: { page: 2, x: 300, y: 650 } };
	await serve(page, { 1: pdf(['one', 'two']) }, { 1: { block, results: [theorem, across] } }, new Set(), listing);
	await noting(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	const mark = page.locator('.glyph[data-result="2"]');
	await expect(mark).toBeAttached();
	await expect(mark).toBeHidden();
	/** How often glyph `id` went faint and hidden since this was called. */
	const watch = (id: number) =>
		page.locator(`.glyph[data-result="${id}"]`).evaluate((el) => {
			const w = window as unknown as { gone: number };
			w.gone = 0;
			new MutationObserver(() => (w.gone += el.classList.contains('over') ? 0 : 1)).observe(el, { attributeFilter: ['class'] });
		});
	const gone = () => page.evaluate(() => (window as unknown as { gone: number }).gone);

	// straight into the mark's own cell from the margin, never crossing the statement
	const cell = (await mark.boundingBox())!;
	await page.mouse.move(cell.x + cell.width + 30, cell.y - 60);
	await page.mouse.move(cell.x + cell.width / 2, cell.y + cell.height / 2, { steps: 4 });
	await expect(mark).toBeVisible();
	await watch(2);
	await page.waitForTimeout(500);
	await expect(mark).toBeVisible();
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

for (const how of ['wrote', 'ran']) {
	test(`selected words start a note from the filing box, quoting their source, titled by the words until the person types another, when loom ${how} it`, async ({ page }) => {
		await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report }, new Set(), listing);
		const kept = await noting(page);
		kept.how = how;
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/');
		await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
		await page.evaluate(() => {
			const span = [...document.querySelectorAll('.page[data-page="1"] .textLayer span')].find((s) => s.textContent?.includes('Let'))!;
			const range = document.createRange();
			range.setStart(span.firstChild!, 0);
			range.setEnd(span.firstChild!, 5);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
			span.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
		});
		await page.getByRole('button', { name: 'Act on the selected words' }).click();
		await page.getByRole('menuitem', { name: 'New note' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Start a note of your own on these words');
		await page.getByRole('menuitem', { name: 'New note' }).click();
		const box = page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
		const act = box.locator('button.primary');
		await expect(act).toHaveText(/Make the note/);
		const title = box.getByRole('textbox', { name: 'Title' });
		await expect(title).toHaveValue('Let X');
		await title.hover();
		await expect(page.getByRole('tooltip')).toContainText('The note’s title: the words you selected');
		await title.fill('On X');
		const buttons = async () => [await box.getByRole('button', { name: /Cancel|Close/ }).boundingBox(), await act.boundingBox()];
		const still = await buttons();
		await act.click();
		expect(kept.sent.at(-1)).toEqual({ path: '/api/note', document: 'draft.tex', v: 1, result: 1, proof: null, paragraph: null, quote: 'Let \\(X\\)', title: 'On X' });
		if (how === 'wrote') {
			await expect(box).not.toBeAttached();
			await expect(page.locator(`.rendered[data-file="${WROTE}"]`)).toBeAttached();
			return;
		}
		await expect(box.getByRole('status')).toHaveText('Your new-note command ran.');
		expect(await buttons()).toEqual(still);
		await expect(box.getByRole('button', { name: 'Close' })).toBeVisible();
		await expect(act).toBeDisabled();
		await box.getByRole('button', { name: 'Close' }).click();
		await expect(box).not.toBeAttached();
	});
}

test('Settings › Notes sends the new-note command to be set, saying that loom’s dialog waits, and Clear removes it', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack']) }, { 1: report }, new Set(), listing);
	await noting(page);
	let answer: () => void = () => {};
	let asked = 0;
	await page.route('**/api/settings', async (route: Route) => {
		if (route.request().method() !== 'POST') return route.fallback();
		await new Promise<void>((done) => ((answer = done), asked++)); // loom's dialog, outside the browser, until the person answers
		return route.fallback();
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await page.getByRole('button', { name: 'Settings' }).click();
	const settings = page.getByRole('dialog', { name: 'Settings' });
	const status = settings.getByRole('status').first();
	await settings.getByRole('navigation').getByRole('button', { name: 'Notes' }).click();
	await expect(settings).toContainText('None set: loom writes each new note itself.');
	await expect(settings).toContainText('This one setting is the quilt’s, not yours: kept in its quilt.toml under [notes] folder');
	await settings.getByRole('textbox', { name: 'New-note command' }).fill('ed {link}');
	const set = settings.getByRole('button', { name: 'Set…' });
	await set.hover();
	await expect(page.getByRole('tooltip')).toContainText('loom asks you to confirm it in a dialog of its own, outside the browser');
	const before = await set.boundingBox();
	await set.click();
	await expect(status).toHaveText('Confirm in loom’s dialog…');
	expect(await set.boundingBox()).toEqual(before);
	await expect.poll(() => asked).toBe(1);
	answer();
	await expect(status).toHaveText('Set: loom runs ed {link}');
	expect(server.settings().notes).toEqual({ command: 'ed {link}' });
	await settings.getByRole('button', { name: 'Clear' }).click();
	await expect.poll(() => asked).toBe(2);
	answer();
	await expect(status).toHaveText('None set: loom writes each new note itself.');
});

test('Settings › Notes sets the quilt’s notes folder beside the note command, saying it is the quilt’s, and Documents no longer holds it', async ({ page }) => {
	const server = await serve(page, { 1: pdf(['Let X be a stack']) }, { 1: report }, new Set(), listing);
	await noting(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await page.getByRole('button', { name: 'Settings' }).click();
	const settings = page.getByRole('dialog', { name: 'Settings' });
	await settings.getByRole('navigation').getByRole('button', { name: 'Documents' }).click();
	await expect(settings.getByRole('radiogroup', { name: 'TeX engine' })).toBeVisible();
	await expect(settings.getByRole('textbox', { name: 'Notes folder' })).toHaveCount(0);
	await settings.getByRole('navigation').getByRole('button', { name: 'Notes' }).click();
	const command = settings.getByRole('textbox', { name: 'New-note command' });
	const folder = settings.getByRole('textbox', { name: 'Notes folder' });
	await expect(folder).toHaveValue('notes');
	expect((await folder.boundingBox())!.y).toBeGreaterThan((await command.boundingBox())!.y);
	await expect(settings.locator('p.quilt')).toHaveText('This one setting is the quilt’s, not yours: kept in its quilt.toml under [notes] folder, shared and committed with it, for everyone who opens it.');
	const refused = settings.getByRole('status', { name: 'Notes folder' });
	const placed = await folder.boundingBox();
	await folder.fill('../elsewhere');
	await folder.press('Enter');
	await expect(refused).toHaveText('The notes folder must be inside this quilt.');
	await expect(folder).toHaveValue('../elsewhere');
	expect(await folder.boundingBox()).toEqual(placed);
	expect(server.quilt().notes).toEqual({ folder: 'notes' });
	await folder.fill('zettel');
	await folder.press('Enter');
	await expect.poll(() => server.quilt().notes).toEqual({ folder: 'zettel' });
	await expect(refused).toHaveText('');
	// what is kept in the person's own file is untouched
	expect(server.settings().notes ?? {}).not.toHaveProperty('folder');
});

test('at 720 wide every section of Settings can be reached, the Quilt group’s among them', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack']) }, { 1: report }, new Set(), listing);
	await noting(page);
	await page.setViewportSize({ width: 720, height: 900 });
	await page.goto('/');
	await page.getByRole('button', { name: 'Show the column' }).click();
	await page.getByRole('button', { name: 'Settings' }).click();
	const nav = page.getByRole('dialog', { name: 'Settings' }).getByRole('navigation');
	for (const name of ['Profile', 'Notes', 'Documents', 'Agents', 'Variants']) {
		const b = (await nav.getByRole('button', { name }).boundingBox())!;
		expect(b.x >= 0 && b.x + b.width <= 720, name).toBe(true);
	}
});

test('a note’s link to a label that names no result goes to its place, as ⌘K does, one only the source has is said, and a link to a page of a PDF opens it there', async ({ page }) => {
	const at = (label: string, printed: string, n: number, note = '') => ({ labels: [label], printed, number: printed.replace(/\D/g, ''), note, start: { page: n, x: 72, y: 600 } });
	const labels = [{ ...at('sec:walks', 'Section 2', 2, 'Walks & 5% of them'), labels: ['id-7', 'sec:walks'] }, at('eq:a', '(3)', 3), at('sec:star', 'Notation', 4)];
	const pages = ['one', 'two', 'three', 'four', 'five', 'six'];
	const files = { quilt: 'paper', files: [...listing.files, { path: 'refs/b.pdf', opens: 'pdf' }] };
	await serve(page, { 1: pdf(pages) }, { 1: { ...report, labels } }, new Set(), files, { tabs: [{ path: 'draft.tex', document: true }, { path: 'notes/even.org', document: false }], shown: 0 });
	await noting(page);
	const link = (label: string) => `<p><a href="loom:${label}" data-label="${label}" title="${{ 'eq:a': '(3)', 'sec:star': 'Walks in \\(x\\)' }[label] ?? label}">${label}</a></p>`;
	const to = (n: string) => `<p><a href="refs/b.pdf#page=${n}" data-path="refs/b.pdf" data-fragment="page=${n}">page ${n}</a></p>`;
	const html = `${['cycle', 'sec:walks', 'eq:a', 'sec:star', 'new'].map(link).join('')}${['3', '5', '99', '0'].map(to).join('')}`;
	const held = Object.fromEntries(['cycle', 'sec:walks', 'eq:a', 'sec:star', 'new'].map((x) => [x, [['draft.tex', x === 'new' ? '' : x]]]));
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html, why: null, message: '', refused: [], labels: held } }));
	await page.route('**/api/file?*', (route: Route) => route.fulfill({ body: pdf(pages), contentType: 'application/pdf' }));
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	const field = page.getByRole('textbox', { name: 'Page' });
	const reads = (n: number) => expect(field).toHaveValue(String(n));
	const note = page.getByRole('tab', { name: 'even.org' });
	await note.click();

	// a hover card typesets nothing, so what holds a formula is said by its label
	await expect(page.getByRole('link', { name: 'sec:star' })).toHaveAttribute('aria-description', 'Show sec:star in the paper');
	await expect(page.getByRole('link', { name: 'eq:a' })).toHaveAttribute('aria-description', 'Show (3) in the paper');
	for (const [label, n] of [['eq:a', 3], ['sec:walks', 2], ['sec:star', 4]] as const) {
		await page.getByRole('link', { name: label }).click();
		await reads(n);
		await expect(page.locator('.over')).not.toBeAttached();
		await note.click();
	}
	// a result is shown as it is, and a label only the source has is said to be in no PDF yet
	await page.getByRole('link', { name: 'cycle' }).click();
	await expect(page.locator('.outline[data-result="1"].found')).toHaveCount(1);
	await note.click();
	await page.getByRole('link', { name: 'new' }).click();
	await expect(page.locator('.over')).toHaveText('Nothing in draft.tex has the label new, as it last compiled.');

	// ⌘K, by what a reference prints and by a title
	for (const [said, n] of [['(3)', 3], ['walks', 2]] as const) {
		await page.keyboard.press('ControlOrMeta+k');
		await page.getByRole('textbox', { name: 'result to go to' }).fill(said);
		if (said === 'walks') await expect(page.getByRole('dialog', { name: 'go to a result' }).getByRole('button')).toHaveText('Section 2 Walks & 5% of them id-7, sec:walks p. 2');
		await page.keyboard.press('Enter');
		await reads(n);
	}

	// a PDF opens at the page named, kept within it, again once its tab is open, and otherwise where it was read
	await note.click();
	for (const [name, n] of [['page 3', 3], ['page 5', 5], ['page 0', 5], ['page 99', 6], ['page 3', 3]] as const) {
		await page.getByRole('link', { name }).click();
		await expect(page.getByRole('tab', { name: 'b.pdf' })).toHaveAttribute('aria-selected', 'true');
		await reads(n);
		await note.click();
	}
	await page.getByRole('tab', { name: 'b.pdf' }).click();
	await reads(3);
});
