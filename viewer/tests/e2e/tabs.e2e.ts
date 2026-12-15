import type { Locator, Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, QUILT, serve } from './stand-in';

// Docs' tabs against a stand-in for `loom serve` (`stand-in.ts`): the main document's first, then one for each file opened from the file tree, a file already open shown rather than opened twice; each keeping its own place, zoom and Rendered or Verbatim; each closed by its × or the leader's x, the main document's too, which the file tree opens again; the tabs and the one shown kept across a reload; and `loom here` told the tab shown, or that none is open.

const listing = {
	quilt: 'paper',
	document: 'draft.tex',
	files: [
		{ path: 'draft.tex', opens: 'document' },
		{ path: 'figures/sketch.pdf', opens: 'pdf' },
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'notes/b.org', opens: 'markup' }
	]
};

/** A note's page: a heading, then sixty paragraphs, each two lines of the file. */
const html = (name: string) => `<h1 data-line="1">${name}</h1>` + Array.from({ length: 60 }, (_, i) => `<p data-line="${2 * i + 3}">Paragraph ${i + 1} of ${name}. ${'Some words of it. '.repeat(30)}</p>`).join('');
const source = Array.from({ length: 122 }, (_, i) => `line ${i + 1} of the file`).join('\n') + '\n';
const six = (name: string) => Array.from({ length: 6 }, (_, i) => `${name} ${i + 1}`);

async function stand(page: Page) {
	await page.route('**/api/file?*', (route) => route.fulfill({ body: pdf(six('sketch')), contentType: 'application/pdf' }));
	await page.route('**/api/page?*', (route) => route.fulfill({ json: { html: html(new URL(route.request().url()).searchParams.get('path') ?? ''), why: null, message: '', refused: [] } }));
	await page.route('**/api/source?*', (route) => route.fulfill({ body: source, contentType: 'text/plain' }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	const server = await serve(page, { 1: pdf(six('paper')) }, {}, new Set(), listing);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	return server;
}

const tree = (page: Page) => page.getByRole('region', { name: 'Files' });
const strip = (page: Page) => page.getByRole('tablist', { name: 'Open files' });
const bar = (page: Page) => page.getByRole('toolbar', { name: 'reader' });

/** Open the files named from the tree, its folders first. */
async function opened(page: Page, ...names: string[]): Promise<void> {
	for (const folder of ['figures', 'notes']) {
		const fold = tree(page).getByRole('button', { name: `▸ ${folder}` });
		if (await fold.count()) await fold.click();
	}
	for (const name of names) await tree(page).getByRole('button', { name, exact: true }).click();
}

/** How far below the top of `scroller` the block marked `line` begins, in pixels; infinitely far before it is drawn. */
function below(scroller: Locator, line: number): Promise<number> {
	return scroller.evaluate((el, n) => (el.querySelector(`[data-line="${n}"]`)?.getBoundingClientRect().top ?? Infinity) - el.getBoundingClientRect().top, line);
}

/** Scroll `scroller` so the block marked `line` stands 24 pixels below its top. */
function toLine(scroller: Locator, line: number): Promise<void> {
	return scroller.evaluate((el, n) => void (el.scrollTop += el.querySelector(`[data-line="${n}"]`)!.getBoundingClientRect().top - el.getBoundingClientRect().top - 24), line);
}

const near = async (scroller: Locator, line: number) => Math.abs((await below(scroller, line)) - 24);
const top = (scroller: Locator) => scroller.evaluate((el) => el.scrollTop);

test('a PDF, two notes and the paper stand open together, and each tab returns to its own place, zoom and Rendered or Verbatim', async ({ page }) => {
	await stand(page);
	const [paper, file] = [page.locator('.reader.pages'), page.locator('.reader.file')];
	const zoom = bar(page).getByRole('textbox', { name: 'Zoom' });
	const fit = bar(page).getByRole('button', { name: /^Fit the pages/ });

	await opened(page, 'sketch.pdf');
	await expect(file.locator('.sheet')).toBeAttached();
	await zoom.fill('150');
	await zoom.press('Enter');
	await expect(zoom).toHaveValue('150%');
	await expect(fit).toHaveAttribute('aria-pressed', 'false');
	await file.evaluate((el) => (el.scrollTop = 1500));

	await opened(page, 'a.md');
	const [rendered, verbatim] = [page.locator('.rendered'), page.locator('.source')];
	await expect(rendered).toContainText('Paragraph 60 of notes/a.md');
	await toLine(rendered, 61);
	await page.keyboard.press('Control+l');
	await page.keyboard.press('v');
	await expect(verbatim).toContainText('line 122 of the file');
	await expect.poll(() => near(verbatim, 61)).toBeLessThan(3);

	await opened(page, 'b.org');
	await expect(rendered).toContainText('Paragraph 60 of notes/b.org');
	await toLine(rendered, 41);

	await strip(page).getByRole('tab', { name: 'draft.tex' }).click();
	await expect(paper).toBeVisible();
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	await paper.evaluate((el) => (el.scrollTop = 900));
	await expect(strip(page).getByRole('tab')).toHaveText(['draft.tex', 'sketch.pdf', 'a.md', 'b.org']);

	await strip(page).getByRole('tab', { name: 'sketch.pdf' }).click();
	await expect(zoom).toHaveValue('150%');
	await expect.poll(async () => Math.abs((await top(file)) - 1500)).toBeLessThan(3);
	await strip(page).getByRole('tab', { name: 'a.md' }).click();
	await expect(verbatim).toBeVisible();
	await expect(page.locator('header .name')).toHaveCount(0);
	await expect.poll(() => near(verbatim, 61)).toBeLessThan(3);
	await strip(page).getByRole('tab', { name: 'b.org' }).click();
	await expect(rendered).toContainText('Paragraph 60 of notes/b.org');
	await expect(verbatim).toBeHidden();
	await expect.poll(() => near(rendered, 41)).toBeLessThan(3);
	await strip(page).getByRole('tab', { name: 'draft.tex' }).click();
	await expect(fit).toHaveAttribute('aria-pressed', 'true');
	expect(await top(paper)).toBe(900);
	await expect(strip(page).getByRole('tab', { name: 'draft.tex' })).toHaveAttribute('aria-selected', 'true');
});

test('a file already open is shown in its tab, at its place, rather than opened twice', async ({ page }) => {
	await stand(page);
	await opened(page, 'a.md');
	const rendered = page.locator('.rendered');
	await expect(rendered).toContainText('Paragraph 60');
	await toLine(rendered, 31);
	await opened(page, 'sketch.pdf', 'draft.tex', 'a.md');
	await expect(strip(page).getByRole('tab')).toHaveText(['draft.tex', 'a.md', 'sketch.pdf']);
	await expect(strip(page).getByRole('tab', { name: 'a.md' })).toHaveAttribute('aria-selected', 'true');
	await expect(tree(page).getByRole('button', { name: 'a.md', exact: true })).toHaveAttribute('aria-current', 'page');
	await expect.poll(() => near(rendered, 31)).toBeLessThan(3);
});

test('every tab closes by its ×, the main document’s too, or by the leader’s x; the file tree opens the document again, first; with none open the pane points to the tree', async ({ page }) => {
	await stand(page);
	await opened(page, 'sketch.pdf', 'a.md');
	await strip(page).getByRole('tab', { name: 'sketch.pdf' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('figures/sketch.pdf');
	await strip(page).getByRole('tab', { name: 'draft.tex' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('draft.tex, this quilt’s main document');
	await strip(page).getByRole('button', { name: 'Close draft.tex' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Close draft.tex; it opens again from the file tree. Ctrl-l x closes the tab shown.');
	// no × stands in the pane's head
	await expect(page.locator('header').getByRole('button', { name: /^Close/ })).toHaveCount(0);

	await strip(page).getByRole('button', { name: 'Close draft.tex' }).click();
	await expect(strip(page).getByRole('tab')).toHaveText(['sketch.pdf', 'a.md']);
	await expect(page.locator('.rendered')).toBeVisible();
	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('xclose this tab');
	await page.keyboard.press('x');
	await expect(strip(page).getByRole('tab')).toHaveText(['sketch.pdf']);
	await expect(page.locator('.reader.file .sheet')).toBeAttached();
	await strip(page).getByRole('button', { name: 'Close figures/sketch.pdf' }).click();

	await expect(strip(page).getByRole('tab')).toHaveCount(0);
	await expect(page.locator('header')).toHaveCount(0);
	await expect(page.getByText('Nothing is open. Choose a file in the file tree to open it here.')).toBeVisible();
	await expect(tree(page).locator('[aria-current]')).toHaveCount(0);
	await expect(page.locator('.reader.pages')).toBeHidden();

	await opened(page, 'a.md', 'draft.tex');
	await expect(strip(page).getByRole('tab')).toHaveText(['draft.tex', 'a.md']);
	await expect(page.locator('.reader.pages')).toBeVisible();
	await expect(strip(page).getByRole('tab', { name: 'draft.tex' })).toHaveAttribute('aria-selected', 'true');
});

test('the tabs, the one shown, and each one’s place and Rendered or Verbatim survive a reload', async ({ page }) => {
	await stand(page);
	await opened(page, 'sketch.pdf', 'b.org', 'a.md');
	const [rendered, verbatim] = [page.locator('.rendered'), page.locator('.source')];
	await expect(rendered).toContainText('Paragraph 60 of notes/a.md');
	await toLine(rendered, 51);
	await page.keyboard.press('Control+l');
	await page.keyboard.press('v');
	await expect.poll(() => near(verbatim, 51)).toBeLessThan(3);
	await strip(page).getByRole('tab', { name: 'b.org' }).click();
	await expect(rendered).toContainText('Paragraph 60 of notes/b.org');
	await toLine(rendered, 21);
	await strip(page).getByRole('button', { name: 'Close draft.tex' }).click();
	await expect(strip(page).getByRole('tab', { name: 'b.org' })).toHaveAttribute('aria-selected', 'true');

	await page.reload();
	await expect(strip(page).getByRole('tab')).toHaveText(['sketch.pdf', 'b.org', 'a.md']);
	await expect(strip(page).getByRole('tab', { name: 'b.org' })).toHaveAttribute('aria-selected', 'true');
	await expect(rendered).toContainText('Paragraph 60 of notes/b.org');
	await expect.poll(() => near(rendered, 21)).toBeLessThan(3);
	await strip(page).getByRole('tab', { name: 'a.md' }).click();
	await expect(verbatim).toContainText('line 122 of the file');
	await expect.poll(() => near(verbatim, 51)).toBeLessThan(3);

	// none open is kept too
	for (const name of ['figures/sketch.pdf', 'notes/b.org', 'notes/a.md']) await strip(page).getByRole('button', { name: `Close ${name}` }).click();
	await page.reload();
	await expect(page.getByText('Nothing is open.')).toBeVisible();
	await expect(strip(page).getByRole('tab')).toHaveCount(0);
});

type Told = { view: string; opened: string | null; verbatim: boolean; empty?: boolean; top: { page: number } | null };

test('`loom here` is told the tab shown, and that none is open', async ({ page }) => {
	const told: Told[] = [];
	await page.route('**/api/here', (route) => {
		told.push(route.request().postDataJSON() as Told);
		return route.fulfill({ status: 204, body: '' });
	});
	await stand(page);
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: null, verbatim: false, empty: false, top: { page: 1 } });
	await opened(page, 'a.md', 'sketch.pdf');
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: 'figures/sketch.pdf', empty: false, top: null });
	await strip(page).getByRole('tab', { name: 'a.md' }).click();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('v');
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: 'notes/a.md', verbatim: true, empty: false });
	await strip(page).getByRole('tab', { name: 'draft.tex' }).click();
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: null, verbatim: false, empty: false, top: { page: 1 } });
	for (const name of ['draft.tex', 'notes/a.md', 'figures/sketch.pdf']) await strip(page).getByRole('button', { name: `Close ${name}` }).click();
	await expect.poll(() => told.at(-1)).toMatchObject({ view: 'docs', opened: null, verbatim: false, empty: true, top: null });
});

test('a quilt with no document has no document tab, and one named later, as Settings names it, opens in its tab; `loom here` is told none is open, then the document', async ({ page }) => {
	const told: Told[] = [];
	await page.route('**/api/here', (route) => {
		told.push(route.request().postDataJSON() as Told);
		return route.fulfill({ status: 204, body: '' });
	});
	await page.route('**/api/page?*', (route) => route.fulfill({ json: { html: html('a note'), why: null, message: '', refused: [] } }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	const server = await serve(page, { 1: pdf(six('paper')) }, {}, new Set(), { ...listing, document: null, files: listing.files.map((f) => (f.opens === 'document' ? { ...f, opens: 'source' } : f)) });
	server.next({ document: null, pdf: null, last: null });
	let sent: unknown = null;
	await page.route('**/api/quilt', (route) => {
		if (route.request().method() === 'POST') sent = route.request().postDataJSON();
		return route.fulfill({ json: { ...QUILT, document: null } });
	});
	await page.goto('/');
	await expect(page.getByText('2 files in this quilt begin a document. Which is its main one?')).toBeVisible();
	await expect(strip(page).getByRole('tab')).toHaveCount(0);
	await expect(page.locator('header')).toHaveCount(0);
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: null, empty: true, top: null });
	await opened(page, 'a.md');
	await expect(strip(page).getByRole('tab')).toHaveText(['a.md']);
	await page.reload();
	await expect(strip(page).getByRole('tab')).toHaveText(['a.md']);
	await strip(page).getByRole('button', { name: 'Close notes/a.md' }).click();
	await page.getByRole('button', { name: 'draft.tex', exact: true }).last().click();
	await expect.poll(() => sent).toEqual({ tex: { main: 'draft.tex' } });
	server.next({ document: 'draft.tex', pdf: 1 });
	await expect(strip(page).getByRole('tab')).toHaveText(['draft.tex']);
	await expect(strip(page).getByRole('tab')).toHaveAttribute('aria-selected', 'true');
	await expect(page.locator('.reader.pages .sheet')).toBeAttached();
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: null, empty: false, top: { page: 1 } });
});

test('a note read again unchanged while it is first typeset still opens at its place', async ({ page }) => {
	const server = await stand(page);
	const formula = { html: `${html('a')}<p data-line="200"><span class="m-math">\\(x^2\\)</span></p>`, why: null, message: '', refused: [] };
	let read = 0;
	await page.route('**/api/page?*', (route) => (read++, route.fulfill({ json: formula })));
	await opened(page, 'a.md');
	const rendered = page.locator('.rendered');
	await expect(rendered.locator('mjx-container')).toBeAttached();
	await toLine(rendered, 61);
	// typesetting waits for the quilt's macros, which come only once the page has been read again
	let macros = () => {};
	const held = new Promise<void>((done) => (macros = done));
	await page.route('**/api/macros', async (route) => (await held, route.fulfill({ json: {} })));
	read = 0;
	await page.reload();
	await expect.poll(() => read).toBeGreaterThan(0);
	await expect(rendered).toContainText('Paragraph 60');
	const was = read;
	server.next({ pages: 2 });
	await expect.poll(() => read).toBeGreaterThan(was);
	macros();
	await expect(rendered.locator('mjx-container')).toBeAttached();
	await expect.poll(() => near(rendered, 61)).toBeLessThan(3);
});
