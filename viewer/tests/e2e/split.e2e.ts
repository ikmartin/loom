import type { Locator, Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { choose, OK, pdf, serve } from './stand-in';

// Docs' two panes, against a stand-in for `loom serve` (`stand-in.ts`): a tab goes to a side by a drag, the button at its strip's end or the leader, and comes back; each pane has its own strip, place and zoom; what is opened opens in the pane in use and what a link names in the other; what is being written stays; a window too narrow for both shows one; and the panes are there again after a reload. What a pane does to an HTML file is in `widgets.e2e.ts`.

const FILES = { quilt: 'two', files: [{ path: 'a.md', opens: 'markup' }, { path: 'b.md', opens: 'markup' }, { path: 'c.pdf', opens: 'pdf' }, { path: 'd.pdf', opens: 'pdf' }, { path: 'v1.tex', opens: 'document' }, { path: 'v2.tex', opens: 'document' }] };
const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const report = (file: string) => ({ block, results: [{ id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [file], file, lines: [4, 6], start: { page: 3, x: 72, y: 560 }, stop: { page: 3, x: 300, y: 500 } }], printed: { heads: {} } });
const pages = (name: string) => pdf(Array.from({ length: 9 }, (_, i) => `${name} ${i + 1}`));
const PROSE = Array.from({ length: 120 }, (_, i) => `<p data-line="${i + 10}">Paragraph ${i}, whose words run on for long enough that a pane half as wide breaks them over more lines than a whole one does, so its height changes.</p>`).join('');
const NOTE = `<h1 data-line="1">Reading</h1><p data-line="3"><a href="c.pdf" data-path="c.pdf" data-fragment="page=4">page 4</a> <a href="b.md" data-path="b.md" data-fragment="part">a part</a> <a href="loom:v1.tex" data-label="v1.tex">the lemma</a></p>${PROSE}`;

async function stand(page: Page, tabs: unknown = null, width = 1440) {
	await page.route('**/api/page?*', (route: Route) => {
		const b = route.request().url().includes('b.md');
		return route.fulfill({ json: { html: b ? `<h1 data-line="1">Other</h1>${PROSE}<h2 data-anchor="part" data-line="200">The part</h2>${PROSE.replaceAll('data-line="', 'data-line="2')}` : NOTE, why: null, message: '', refused: [], labels: b ? {} : { 'v1.tex': [['v1.tex', 'Lemma 1']] } } });
	});
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/file?*', (route: Route) => route.fulfill({ body: pages('file'), contentType: 'application/pdf' }));
	await page.route('**/api/records?*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], problems: [] } }));
	const server = await serve(page, { 1: pages('first'), 2: pages('second'), 3: pages('second') }, { 1: report('v1.tex'), 2: report('v2.tex'), 3: report('v2.tex') }, new Set(), FILES, tabs);
	const doc = (v: number) => ({ compiling: false, pdf: v, review: 1, gone: null, last: OK });
	server.next({ docs: { 'v1.tex': doc(1), 'v2.tex': doc(2) } });
	await page.setViewportSize({ width, height: 900 });
	await page.goto('/');
	return server;
}

/** Tabs kept of the files named, each pane's parted by a space, the first of each shown. */
const kept = (...panes: string[]) => ({ panes: panes.map((p) => ({ tabs: p.split(' ').map((path) => ({ path, document: path.endsWith('.tex') })), shown: 0 })), at: 0, split: 0.5 });
const file = (page: Page, name: string) => page.getByRole('region', { name: 'Files' }).getByRole('button', { name, exact: true });
const pane = (page: Page, side: 'left' | 'right') => page.getByRole('tablist', { name: `Open files, ${side}` });
const one = (page: Page) => page.getByRole('tablist', { name: 'Open files', exact: true });
const reader = (page: Page, name: string) => page.locator(`.one:not(.off)[data-tab="${name}"]`);
const pageOf = (page: Page, name: string) => reader(page, name).getByRole('textbox', { name: 'Page', exact: true });
const button = (page: Page) => page.getByRole('button', { name: 'Move this tab to the side' });
const box = async (l: Locator) => (await l.boundingBox())!;
async function lead(page: Page, key: string): Promise<void> {
	await page.keyboard.press('Control+l');
	await page.keyboard.press(key);
}
/** The files in each pane, the one in use in brackets, as the strips stand. */
const strips = (page: Page) => page.locator('.strip').evaluateAll((all) => all.map((s) => ((names) => (s.matches('.used') ? `[${names}]` : names))([...s.querySelectorAll('[role="tab"]')].map((t) => t.textContent + (t.getAttribute('aria-selected') === 'true' ? '*' : '')).join(' '))));

/** Take the tab named in `strip` to a point, the button still down. */
async function carry(page: Page, strip: Locator, name: string, to: { x: number; y: number }): Promise<void> {
	const from = await box(strip.getByRole('tab', { name, exact: true }));
	await page.mouse.move(from.x + 30, from.y + 12);
	await page.mouse.down();
	await page.mouse.move(from.x + 40, from.y + 40, { steps: 3 });
	await page.mouse.move(to.x, to.y, { steps: 6 });
}

test('a tab dragged to the page’s side opens a second pane there, frames showing where while it is dragged; let go elsewhere, or with Escape, it stays', async ({ page }) => {
	await stand(page, kept('a.md c.pdf'));
	const all = await box(page.locator('.readers'));
	const sides = page.locator('.side');
	const [middle, right] = [{ x: all.x + all.width / 2, y: 400 }, { x: all.x + all.width - 40, y: 400 }];

	await carry(page, one(page), 'c.pdf', middle);
	await expect(sides).toHaveCount(2);
	await expect(page.locator('.side.over')).toHaveCount(0);
	await expect(page.locator('.carried')).toHaveText('c.pdf');
	await page.mouse.up();
	await expect(sides).toHaveCount(0);
	expect(await strips(page)).toEqual(['a.md* c.pdf']);

	await carry(page, one(page), 'c.pdf', right);
	await expect(page.locator('.side.over')).toHaveAttribute('data-side', 'right');
	const frame = await box(page.locator('.side.over'));
	await page.keyboard.press('Escape');
	await expect(sides).toHaveCount(0);
	await page.mouse.up();
	expect(await strips(page)).toEqual(['a.md* c.pdf']);

	await carry(page, one(page), 'c.pdf', right);
	await page.mouse.up();
	await expect.poll(() => strips(page)).toEqual(['a.md*', '[c.pdf*]']);
	const opened = await box(reader(page, 'c.pdf'));
	expect(Math.abs(opened.x - frame.x)).toBeLessThan(2); // where its frame stood, as wide
	expect(Math.abs(opened.width - frame.width)).toBeLessThan(2);

	// with two, the pane a tab would go to is filled, whichever side it is on
	for (const [from, name, to] of [['right', 'c.pdf', 'left'], ['left', 'a.md', 'right']] as const) {
		const target = await box(reader(page, to === 'left' ? 'a.md' : 'c.pdf'));
		await carry(page, pane(page, from), name, { x: target.x + 60, y: 500 });
		await expect(sides).toHaveCount(1);
		await expect(page.locator('.side.over')).toHaveAttribute('data-side', to);
		const mark = await box(page.locator('.side.over'));
		for (const k of ['x', 'y', 'width', 'height'] as const) expect(Math.abs(mark[k] - target[k])).toBeLessThan(2);
		await page.keyboard.press('Escape');
		await page.mouse.up();
	}
	expect(await strips(page)).toEqual(['[a.md*]', 'c.pdf*']); // the one pressed last in use

	// from one strip into a gap of the other, whose pane then closes with its last tab
	const a = await box(pane(page, 'left').getByRole('tab', { name: 'a.md' }));
	await carry(page, pane(page, 'right'), 'c.pdf', { x: a.x + 5, y: a.y + 10 });
	await page.mouse.up();
	await expect.poll(() => strips(page)).toEqual(['c.pdf* a.md']);
	// a quilt's one tab, dragged to the left, opens its file there too
	await one(page).getByRole('button', { name: 'Close a.md' }).click();
	await carry(page, one(page), 'c.pdf', { x: all.x + 30, y: 500 });
	await page.mouse.up();
	await expect.poll(() => strips(page)).toEqual(['[c.pdf*]', 'c.pdf*']);
});

test('the button at a strip’s end and the leader move a tab over with no drag, and the leader goes to the other pane and the next tab', async ({ page }) => {
	await stand(page, kept('a.md b.md c.pdf'));
	await button(page).click();
	await expect.poll(() => strips(page)).toEqual(['b.md* c.pdf', '[a.md*]']);
	await lead(page, 'o');
	await lead(page, '.');
	await expect.poll(() => strips(page)).toEqual(['[b.md c.pdf*]', 'a.md*']);
	await lead(page, '.');
	await expect.poll(() => strips(page)).toEqual(['[b.md* c.pdf]', 'a.md*']);
	await lead(page, ',');
	await lead(page, '|');
	await expect.poll(() => strips(page)).toEqual(['b.md*', '[a.md c.pdf*]']);
	await lead(page, '\\'); // its file in both, at a place of its own in each
	await expect.poll(() => strips(page)).toEqual(['[b.md c.pdf*]', 'a.md c.pdf*']);
	// each pane's own tabs, the other's staying as they are
	for (const [key, stands] of [['<', '[c.pdf* b.md]'], ['>', '[b.md c.pdf*]'], [',', '[b.md* c.pdf]'], ['.', '[b.md c.pdf*]']]) {
		await lead(page, key);
		await expect.poll(() => strips(page)).toEqual([stands, 'a.md c.pdf*']);
	}
	await lead(page, 'o');
	for (const [key, stands] of [['<', '[c.pdf* a.md]'], ['.', '[c.pdf a.md*]'], [',', '[c.pdf* a.md]'], ['>', '[a.md c.pdf*]']]) {
		await lead(page, key);
		await expect.poll(() => strips(page)).toEqual(['b.md c.pdf*', stands]);
	}
	await lead(page, 'o');
	// the arrows and Space scroll the pane the leader went to
	await lead(page, 'o');
	const at = (n: number) => page.locator('.one:not(.off) .file').nth(n).evaluate((el) => el.scrollTop);
	const sides = await page.locator('.held:has(.one:not(.off))').evaluateAll((all) => all.map((h) => (h as HTMLElement).dataset.pane));
	for (const p of [0, 1]) await expect(page.locator(`.held[data-pane="${p}"] .one:not(.off) .page canvas`).first()).toBeAttached(); // each pane's PDF, which come apart
	await page.keyboard.press('PageDown');
	await expect.poll(() => at(sides.indexOf('1'))).toBeGreaterThan(100);
	expect(await at(sides.indexOf('0'))).toBe(0);
	// a pane goes with its last tab
	for (const name of ['c.pdf', 'a.md']) await pane(page, 'right').getByRole('button', { name: `Close ${name}` }).click();
	await expect.poll(() => strips(page)).toEqual(['b.md c.pdf*']);
});

test('what the tree opens opens in the pane last clicked in, or where it is open already; a link leaves the page it is on where it is', async ({ page }) => {
	const server = await stand(page, kept('a.md', 'c.pdf'));
	await expect(reader(page, 'c.pdf').locator('canvas').first()).toBeAttached();
	await page.mouse.move(1200, 500);
	await page.mouse.wheel(0, 300); // reading in the other pane, which stays as it is
	expect(await strips(page)).toEqual(['[a.md*]', 'c.pdf*']);

	await reader(page, 'a.md').getByRole('link', { name: 'page 4' }).click();
	await expect(pageOf(page, 'c.pdf')).toHaveValue('4');
	await expect.poll(() => strips(page)).toEqual(['a.md*', '[c.pdf*]']);
	await reader(page, 'a.md').getByRole('link', { name: 'the lemma' }).click();
	await expect(reader(page, 'v1.tex').locator('.outline[data-result="1"]').first()).toHaveClass(/found/);
	await expect(pageOf(page, 'v1.tex')).toHaveValue('3');
	await expect.poll(() => strips(page)).toEqual(['a.md*', '[c.pdf v1.tex*]']);
	await expect.poll(() => server.told.at(-1)).toEqual({ open: ['v1.tex'], shown: ['v1.tex'], beside: ['a.md'] });
	// from a note to a note it goes on in the pane it is in
	await reader(page, 'a.md').getByRole('link', { name: 'a part' }).click();
	await expect(reader(page, 'b.md').getByRole('heading', { name: 'The part' })).toBeInViewport();
	await expect.poll(() => strips(page)).toEqual(['[a.md b.md*]', 'c.pdf v1.tex*']);

	await file(page, 'd.pdf').click();
	await expect.poll(() => strips(page)).toEqual(['[a.md b.md d.pdf*]', 'c.pdf v1.tex*']);
	await file(page, 'c.pdf').click();
	await expect.poll(() => strips(page)).toEqual(['a.md b.md d.pdf*', '[c.pdf* v1.tex]']);
	await file(page, 'v2.tex').click();
	await expect.poll(() => strips(page)).toEqual(['a.md b.md d.pdf*', '[c.pdf v1.tex v2.tex*]']);
	await pane(page, 'left').getByRole('tab', { name: 'a.md' }).click();
	await expect.poll(() => server.told.at(-1)).toEqual({ open: ['v1.tex', 'v2.tex'], shown: [], beside: ['v2.tex'] });
	// ⌘K searches the one document on screen, and the note stays
	await page.keyboard.press('ControlOrMeta+k');
	await page.getByRole('dialog', { name: 'go to a result' }).getByRole('textbox').fill('lemma');
	await page.keyboard.press('Enter');
	await expect(reader(page, 'v2.tex').locator('.outline[data-result="1"]').first()).toHaveClass(/found/);
	await expect(reader(page, 'a.md')).toBeVisible();
});

test('each pane zooms and turns its own pages, the leader in the pane in use, and the line between them is dragged, each keeping its place', async ({ page }) => {
	await stand(page, kept('c.pdf', 'd.pdf'));
	await expect(reader(page, 'd.pdf').locator('canvas').first()).toBeAttached();
	await reader(page, 'd.pdf').locator('.page').first().click();
	for (const n of ['2', '3', '4']) {
		await lead(page, ']');
		await expect(pageOf(page, 'd.pdf')).toHaveValue(n);
	}
	await expect(pageOf(page, 'c.pdf')).toHaveValue('1');
	const zoom = (name: string) => reader(page, name).getByRole('textbox', { name: 'Zoom', exact: true }).inputValue();
	const fits = await zoom('c.pdf');
	await lead(page, '=');
	await expect.poll(() => zoom('d.pdf')).not.toBe(fits);
	expect(await zoom('c.pdf')).toBe(fits);
	await lead(page, '0');

	const line = page.getByRole('separator', { name: 'Width of the panes' });
	const at = await box(line);
	await page.mouse.move(at.x + 4, 400);
	await page.mouse.down();
	await page.mouse.move(at.x - 900, 420, { steps: 8 }); // past where the left pane would be too narrow
	await page.mouse.up();
	const [left, all] = [await box(reader(page, 'c.pdf')), await box(page.locator('.readers'))];
	expect(Math.round(left.width)).toBe(340);
	await expect.poll(async () => (await reader(page, 'd.pdf').locator('.page').first().boundingBox())?.width ?? 0).toBeGreaterThan(780); // none for a moment, as the pages are laid out anew
	await expect(pageOf(page, 'd.pdf')).toHaveValue('4');
	await line.dblclick();
	await expect.poll(async () => Math.abs((await box(reader(page, 'c.pdf'))).width - all.width / 2)).toBeLessThan(2);
	await line.focus();
	await page.keyboard.press('ArrowRight');
	await expect.poll(async () => Math.round((await box(reader(page, 'c.pdf'))).width - all.width / 2)).toBeGreaterThan(20);
});

test('a note keeps the line it is read at as its pane narrows and widens again', async ({ page }) => {
	await stand(page, kept('a.md c.pdf'));
	const view = page.locator('.text:not(.under) .rendered');
	const top = () => view.evaluate((el) => [...el.querySelectorAll('[data-line]')].find((p) => p.getBoundingClientRect().bottom > el.getBoundingClientRect().top + 20)!.textContent!.slice(0, 13));
	await view.getByText('Paragraph 60,').evaluate((el) => el.scrollIntoView({ block: 'start' }));
	await page.waitForTimeout(250);
	const was = await top();
	await carry(page, one(page), 'c.pdf', { x: 1400, y: 500 });
	await page.mouse.up();
	await expect(reader(page, 'c.pdf')).toBeVisible();
	await page.waitForTimeout(300);
	expect(await top()).toBe(was);
	const line = page.getByRole('separator', { name: 'Width of the panes' });
	await line.focus();
	for (let i = 0; i < 12; i++) await page.keyboard.press('ArrowLeft');
	await expect.poll(top).toBe(was);
	for (let i = 0; i < 12; i++) await page.keyboard.press('ArrowRight');
	await expect.poll(top).toBe(was);
});

/** Select the first words of the paper named and choose to comment on them. */
async function comment(page: Page, name: string, body: string): Promise<void> {
	const words = reader(page, name).locator('.page[data-page="1"] .textLayer span').first();
	await expect(words).toBeAttached();
	await words.evaluate((el) => {
		getSelection()!.selectAllChildren(el);
		el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
		el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
	});
	await choose(page, 'Comment');
	await reader(page, name).getByLabel('your comment').fill(body);
}

test('a comment is written in each pane at once, and neither is lost as its paper compiles, its tab moves, its pane closes or the panes are drawn wider; Escape is the pane in use’s', async ({ page }) => {
	await page.route('**/api/selection', (route: Route) => route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 5], quote: 'first', display: false, chosen: { on: {} } } }));
	const server = await stand(page, kept('v1.tex', 'v2.tex'));
	const writing = (name: string) => reader(page, name).getByLabel('your comment');
	await comment(page, 'v1.tex', 'On the first');
	await comment(page, 'v2.tex', 'On second');
	// a save compiles the paper meanwhile, and the next key goes where the caret was
	for (let i = 0; i < 6; i++) await page.keyboard.press('ArrowLeft');
	server.next({ docs: { 'v2.tex': { compiling: false, pdf: 3, review: 1, gone: null, last: OK } } });
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="3"]')).toBeAttached();
	await page.keyboard.type('the ');
	await expect(writing('v2.tex')).toHaveValue('On the second');
	// how far each box stands under the words it is on, the same however wide the pages are drawn
	const under = async (name: string) => {
		const [words, form] = [await box(reader(page, name).locator('.page[data-page="1"] .textLayer span').first()), await box(reader(page, name).locator('.composer'))];
		return form.y - words.y - words.height;
	};
	const was = [await under('v1.tex'), await under('v2.tex')];
	const line = page.getByRole('separator', { name: 'Width of the panes' });
	await line.focus();
	for (let i = 0; i < 9; i++) await page.keyboard.press('ArrowLeft');
	await page.waitForTimeout(400);
	for (const [i, name] of ['v1.tex', 'v2.tex'].entries()) expect(Math.abs((await under(name)) - was[i])).toBeLessThan(5);
	await pane(page, 'right').getByRole('button', { name: 'Close v2.tex' }).click();
	await expect.poll(() => strips(page)).toEqual(['v1.tex*']);
	// and nothing of the box out of sight is drawn over what is on screen
	const unseen = page.locator('.one.off');
	await expect(unseen.locator('.composer')).toBeAttached();
	expect(await unseen.evaluateAll((all) => all.flatMap((o) => [...o.querySelectorAll('*')]).filter((e) => getComputedStyle(e).visibility === 'visible').map((e) => e.textContent))).toEqual([]);
	await expect(writing('v1.tex')).toHaveValue('On the first');
	await file(page, 'v2.tex').click();
	await expect(writing('v2.tex')).toHaveValue('On the second');
	await button(page).click();
	await expect.poll(() => strips(page)).toEqual(['v1.tex*', '[v2.tex*]']);
	await expect(writing('v1.tex')).toHaveValue('On the first');
	await expect(writing('v2.tex')).toHaveValue('On the second');
	await writing('v2.tex').press('Escape');
	await page.getByRole('button', { name: 'Throw away' }).click({ timeout: 500 }).catch(() => {});
	await expect(writing('v1.tex')).toHaveValue('On the first');
});

test('a window too narrow for two panes shows the one in use, the button and the leader the other, and wide again it shows both as they were', async ({ page }) => {
	await stand(page, { ...kept('a.md b.md', 'c.pdf'), split: 0.6 });
	await expect(reader(page, 'c.pdf')).toBeVisible();
	const was = await box(reader(page, 'a.md'));
	await page.setViewportSize({ width: 860, height: 900 });
	await expect.poll(() => strips(page)).toEqual(['a.md* b.md']);
	await expect(reader(page, 'c.pdf')).toHaveCount(0);
	await page.getByRole('button', { name: 'Show the other pane' }).click();
	await expect.poll(() => strips(page)).toEqual(['c.pdf*']);
	await lead(page, 'o');
	await expect.poll(() => strips(page)).toEqual(['a.md* b.md']);
	await page.setViewportSize({ width: 1440, height: 900 });
	await expect.poll(() => strips(page)).toEqual(['[a.md* b.md]', 'c.pdf*']);
	expect(await box(reader(page, 'a.md'))).toEqual(was);
});

test('a reload finds both panes, the line between them, the one in use and each place again; another window on the quilt changes none of it, and a new one opens as the last used stood', async ({ page, context }) => {
	const server = await stand(page, kept('a.md', 'c.pdf d.pdf'));
	await expect(reader(page, 'c.pdf').locator('canvas').first()).toBeAttached();
	await reader(page, 'a.md').getByRole('link', { name: 'page 4' }).click();
	await expect(pageOf(page, 'c.pdf')).toHaveValue('4');
	await page.getByRole('separator', { name: 'Width of the panes' }).focus();
	for (let i = 0; i < 4; i++) await page.keyboard.press('ArrowRight');
	const width = (await box(reader(page, 'a.md'))).width;
	const same = async () => {
		await expect.poll(() => strips(page)).toEqual(['a.md*', '[c.pdf* d.pdf]']);
		await expect(pageOf(page, 'c.pdf')).toHaveValue('4');
		expect(Math.abs((await box(reader(page, 'a.md'))).width - width)).toBeLessThan(2);
	};
	await page.reload();
	await same();

	// a second window: it opens as the first stood, then closes a pane
	const other = await context.newPage();
	const theirs = await stand(other, server.panes());
	await expect.poll(() => strips(other)).toEqual(['a.md*', '[c.pdf* d.pdf]']);
	for (const name of ['c.pdf', 'd.pdf']) await pane(other, 'right').getByRole('button', { name: `Close ${name}` }).click();
	await expect.poll(() => theirs.panes()?.panes.length).toBe(1);
	// what it left is what the quilt holds, which the first, reloaded, does not take
	await page.route('**/api/tabs', (route: Route) => (route.request().method() === 'GET' ? route.fulfill({ json: theirs.panes() }) : route.fallback()));
	await page.reload();
	await same();
	await other.reload();
	await expect.poll(() => strips(other)).toEqual(['a.md*']);
});
