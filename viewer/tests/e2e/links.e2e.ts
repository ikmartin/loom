import { readFileSync } from 'node:fs';
import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { serve } from './stand-in';

// A PDF's links in the reader, against a stand-in for `loom serve` (`stand-in.ts`), on `links/links.pdf`, which hyperref made (`links/make.sh`): a contents entry scrolls a later page's heading to the view's place, a back-reference an earlier page's definition, a reference a lemma lower on the same page, each with `back to p. N` there until a scroll away, which returns to the place left; a web link opens a new tab with no opener; a `run:` link opens a file of the quilt in a tab, read from the document's folder else the quilt's top, and one outside the quilt only says so; each link's address shows on hover and on the keyboard's focus, and Enter follows it; every link area stands once on its page over its words after a zoom, a scroll away and back and a recompile that moves them (`shifted.pdf`); a drag across a link selects and follows nothing, and a link under a comment follows on a click while the comment's card shows on hover. A PDF of the quilt follows its links too.

const LINKS = readFileSync(new URL('./links/links.pdf', import.meta.url));
const SHIFTED = readFileSync(new URL('./links/shifted.pdf', import.meta.url));
const FILES = {
	quilt: 'paper',
	files: [
		{ path: 'doc/links.tex', opens: 'document' },
		{ path: 'doc/refs.md', opens: 'markup' },
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'doc/links.pdf', opens: 'pdf' }
	]
};
/** The links each page of `links.pdf` holds: the contents' three entries; the reference to Section 2; on page 3 the back-reference, the lemma's, the web address (broken over two lines), the two files of the quilt, the file outside it (broken over two lines) and an explicit destination. */
const COUNTS = { 1: 3, 2: 1, 3: 9 };
const block = { paper: 792, left: 133, width: 345, top: 72, height: 648 };
const comment = { by: 'agent', time: '2026-12-19T10:00:00+00:00', body: 'Is this the right one?', state: 'placed', span: [0, 3], now: '1.1', id: 'm-aaaaaaaa', result: null, quote: '1.1', boxes: [[3, 200, 630, 224, 645]] };

async function open(page: Page, records = { comments: [] as object[], suggestions: [], problems: [] }, tabs: object = { tabs: [{ path: 'doc/links.tex', document: true }], shown: 0 }) {
	const server = await serve(page, { 1: LINKS, 2: SHIFTED }, { 1: { block, results: [] }, 2: { block, results: [] } }, new Set(), FILES, tabs);
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: records }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html: '<p data-line="1">A note on widgets.</p>', why: null, message: '', refused: [] } }));
	await page.route('**/api/file?*', (route: Route) => route.fulfill({ body: LINKS, contentType: 'application/pdf' }));
	await page.setViewportSize({ width: 1100, height: 800 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .pdf-links')).toHaveCount(1);
	return server;
}

const reader = (page: Page) => page.locator('.reader.pages');

/** Bring page `n` of the document into view, its top at the view's top. */
async function toPage(page: Page, n: number, from = '.reader.pages') {
	await page.locator(from).evaluate((s, n) => (s.scrollTop = (s.querySelector<HTMLElement>(`.page[data-page="${n}"]`)?.offsetTop ?? 0) - 4), n);
	await expect(page.locator(`${from} .page[data-page="${n}"] .pdf-links`)).toHaveCount(1);
}

/** The middle of the link `selector` finds, in the window's pixels. */
async function middle(page: Page, selector: string): Promise<{ x: number; y: number }> {
	const box = (await page.locator(selector).first().boundingBox())!;
	return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** Click the link `selector` finds, or move the pointer onto it, by its middle, as the person would: links take no pointer events of their own. */
const clickOn = async (page: Page, selector: string) => void (await page.mouse.click(...Object.values(await middle(page, selector)) as [number, number]));
const moveOn = async (page: Page, selector: string) => void (await page.mouse.move(...Object.values(await middle(page, selector)) as [number, number]));

/** How far below the view's top the first span of page `n`'s text that `words` matches stands, in pixels. */
const below = (page: Page, n: number, words: RegExp, from = '.reader.pages') =>
	page.locator(from).evaluate(
		(s, [n, source]) => {
			const span = [...s.querySelectorAll(`.page[data-page="${n}"] .textLayer span`)].find((x) => new RegExp(source as string).test(x.textContent?.trim() ?? ''));
			return span ? span.getBoundingClientRect().top - s.getBoundingClientRect().top : NaN;
		},
		[n, words.source] as const
	);

/** The words each link of `links.pdf` stands on, by its page and where it leads. */
const WORDS: Record<string, string> = {
	'1:2': 'Widgets',
	'1:3': 'Turning',
	'1:4': 'Afterwards',
	'2:3': '2',
	'3:2': '1.1',
	'3:3': '2.1',
	'3:1': 'contents',
	'3:https://example.org/widgets': 'example',
	'3:notes/a.md': 'note',
	'3:refs.md': 'references',
	'3:../outside.txt': 'outside'
};

/** Each link drawn on the pages: its page, where it leads, its box in fractions of its page, and whether its box holds the middle of the words `WORDS` says it stands on, as the text layer places them. */
const drawn = (page: Page) =>
	reader(page).evaluate((s, words) =>
		[...s.querySelectorAll<HTMLElement>('.page .pdf-link')].map((el) => {
			const p = el.closest<HTMLElement>('.page')!;
			const [r, q] = [el.getBoundingClientRect(), p.getBoundingClientRect()];
			const to = el.dataset.page ?? el.dataset.url ?? el.dataset.file ?? '';
			const word = words[`${p.dataset.page}:${to}`] ?? '';
			const on = [...p.querySelectorAll('.textLayer span')].some((x) => {
				const text = x.firstChild;
				if (!word || !(text instanceof Text)) return false;
				for (let i = text.data.indexOf(word); i >= 0; i = text.data.indexOf(word, i + 1)) {
					const range = document.createRange();
					range.setStart(text, i);
					range.setEnd(text, i + word.length);
					const w = range.getBoundingClientRect();
					const [x0, y0] = [(w.left + w.right) / 2, (w.top + w.bottom) / 2];
					if (x0 >= r.left - 2 && x0 <= r.right + 2 && y0 >= r.top - 2 && y0 <= r.bottom + 2) return true;
				}
				return false;
			});
			return { page: Number(p.dataset.page), to, top: (r.top - q.top) / q.height, left: (r.left - q.left) / q.width, on };
		}), WORDS
	);

/** The links of each page, held once each, and over its words each link that leads somewhere (a link broken over two lines in one of its parts). */
async function heldOnce(page: Page) {
	const all: Awaited<ReturnType<typeof drawn>> = [];
	for (const n of [1, 2, 3]) {
		await toPage(page, n);
		await expect(reader(page).locator(`.page[data-page="${n}"] .pdf-link`)).toHaveCount(COUNTS[n as 1 | 2 | 3]);
		await expect(reader(page).locator(`.page[data-page="${n}"] .pdf-links`)).toHaveCount(1);
		all.push(...(await drawn(page)).filter((l) => l.page === n));
	}
	const held = new Map<string, boolean>();
	for (const l of all) held.set(`${l.page}:${l.to}`, (held.get(`${l.page}:${l.to}`) ?? false) || l.on);
	expect(Object.fromEntries(held)).toEqual(Object.fromEntries(Object.keys(WORDS).map((k) => [k, true])));
	return all;
}

test('a contents entry, a back-reference and a reference lower on the same page each scroll their place to the reading line, and back returns to the place left', async ({ page }) => {
	await open(page);
	await expect(reader(page).locator('.page[data-page="1"] .pdf-link')).toHaveCount(3);
	const from = await reader(page).evaluate((s) => s.scrollTop);
	// the contents' second entry, Section 2, on page 3
	await clickOn(page, '.reader.pages .page[data-page="1"] .pdf-link >> nth=1');
	await expect.poll(() => below(page, 3, /^(2\s*)?Turning/)).toBeGreaterThan(20);
	expect(await below(page, 3, /^(2\s*)?Turning/)).toBeLessThan(60);
	const back = reader(page).getByRole('button', { name: 'back to p. 1' });
	await expect(back).toBeVisible();
	await back.click();
	await expect(back).toHaveCount(0);
	await expect.poll(() => reader(page).evaluate((s) => s.scrollTop)).toBeLessThan(from + 3);
	// Definition 1.1, back on page 2, from page 3
	await toPage(page, 3);
	await clickOn(page, '.reader.pages .page[data-page="3"] .pdf-link[data-page="2"]');
	await expect.poll(() => below(page, 2, /^Definition/)).toBeGreaterThan(20);
	expect(await below(page, 2, /^Definition/)).toBeLessThan(60);
	await expect(reader(page).getByRole('button', { name: 'back to p. 3' })).toBeVisible();
	// a scroll away lets the control go
	await reader(page).evaluate((s) => (s.scrollTop += 200));
	await expect(reader(page).getByRole('button', { name: /^back to/ })).toHaveCount(0);
	// the lemma lower on page 3, from page 3
	await toPage(page, 3);
	const lemma = '.reader.pages .page[data-page="3"] .pdf-link[data-page="3"]';
	await clickOn(page, lemma);
	await expect.poll(() => below(page, 3, /^Lemma/)).toBeGreaterThan(20);
	expect(await below(page, 3, /^Lemma/)).toBeLessThan(60);
	await expect(reader(page).getByRole('button', { name: 'back to p. 3' })).toBeVisible();
	await page.screenshot({ path: test.info().outputPath('back.png') });
});

test('a web link opens a new tab with no opener; a run: link opens a file of the quilt from the document’s folder or the quilt’s top; one outside the quilt only says so', async ({ page, context }) => {
	await context.route('https://example.org/**', (route) => route.fulfill({ body: '<p>widgets</p>', contentType: 'text/html' }));
	await open(page);
	await toPage(page, 3);
	const opened = context.waitForEvent('page');
	await clickOn(page, '.reader.pages .page[data-page="3"] .pdf-link[data-url]');
	const tab = await opened;
	await tab.waitForLoadState();
	expect(tab.url()).toBe('https://example.org/widgets');
	expect(await tab.evaluate(() => window.opener)).toBeNull();
	await tab.close();
	const strip = page.getByRole('tablist', { name: 'Open files' });
	// from the quilt's top: notes/a.md is no file of doc/
	await moveOn(page, '.reader.pages .pdf-link[data-file="notes/a.md"]');
	await expect(reader(page).locator('.pdf-link-tip')).toHaveText('notes/a.md');
	await clickOn(page, '.reader.pages .pdf-link[data-file="notes/a.md"]');
	await expect(strip.getByRole('tab', { name: 'a.md' })).toBeVisible();
	await strip.getByRole('tab', { name: 'links.tex' }).click();
	await toPage(page, 3);
	// from the document's folder: refs.md is doc/refs.md
	await moveOn(page, '.reader.pages .pdf-link[data-file="refs.md"]');
	await expect(reader(page).locator('.pdf-link-tip')).toHaveText('doc/refs.md');
	await clickOn(page, '.reader.pages .pdf-link[data-file="refs.md"]');
	await expect(strip.getByRole('tab', { name: 'refs.md' })).toBeVisible();
	await strip.getByRole('tab', { name: 'links.tex' }).click();
	await toPage(page, 3);
	// outside the quilt: said, and opened nowhere
	const outside = '.reader.pages .pdf-link[data-file="../outside.txt"]';
	await moveOn(page, outside);
	await expect(reader(page).locator('.pdf-link-tip')).toHaveText('../outside.txt · not a file of this quilt, so it opens nowhere');
	await clickOn(page, outside);
	await expect(strip.getByRole('tab')).toHaveCount(3);
});

test('each link area stands once over its words after a zoom, a scroll away and back, and a recompile that moves them', async ({ page }) => {
	const server = await open(page);
	const first = await heldOnce(page);
	// one relayout, done once the wider sheet is in
	await page.getByRole('toolbar', { name: 'reader' }).getByRole('button', { name: /^Zoom in/ }).click();
	await expect.poll(() => reader(page).evaluate((s) => s.scrollWidth > s.clientWidth)).toBe(true);
	const zoomed = await heldOnce(page);
	expect(zoomed.map((l) => [l.top, l.left].map((x) => x.toFixed(3)))).toEqual(first.map((l) => [l.top, l.left].map((x) => x.toFixed(3))));
	// page 1 far out of view, its drawing and links let go, then back
	await toPage(page, 3);
	await reader(page).evaluate((s) => (s.scrollTop = s.scrollHeight));
	await expect(reader(page).locator('.page[data-page="1"] .pdf-links')).toHaveCount(0);
	await heldOnce(page);
	// a save that moves every link down its page
	server.next({ pdf: 2 });
	await expect(reader(page).locator('.sheet[data-pdf="2"]')).toHaveCount(1);
	const moved = await heldOnce(page);
	const back = (all: typeof first) => all.find((l) => l.page === 3 && l.to === '2')!.top;
	expect(back(moved)).toBeGreaterThan(back(first) + 0.01);
	await page.getByRole('toolbar', { name: 'reader' }).getByRole('button', { name: /^Fit the pages/ }).click();
	await expect.poll(() => reader(page).evaluate((s) => s.scrollWidth > s.clientWidth)).toBe(false);
	await heldOnce(page);
});

test('a link’s address shows on hover and focus, Enter follows it, a drag across one selects, and one under a comment follows on a click while the comment’s card shows on hover', async ({ page }) => {
	await page.route('**/api/selection', (route: Route) => route.fulfill({ status: 409, json: { error: 'stale-pdf' } }));
	await open(page, { comments: [comment], suggestions: [], problems: [] });
	await toPage(page, 3);
	await expect(reader(page).locator('.page[data-page="3"] .mark.comment')).toHaveCount(1);
	const ref = '.reader.pages .page[data-page="3"] .pdf-link[data-page="2"]';
	const at = await middle(page, ref);
	await page.mouse.move(at.x - 30, at.y);
	await page.mouse.move(at.x, at.y);
	await expect(reader(page).locator('.pdf-link-tip')).toHaveText('p. 2');
	await expect(reader(page)).toHaveClass(/on-link/);
	await expect(page.locator('.card')).toContainText('Is this the right one?');
	await page.screenshot({ path: test.info().outputPath('hover.png') });
	const top = await reader(page).evaluate((s) => s.scrollTop);
	// a drag from before the link across it selects its words and follows nothing
	await page.mouse.move(at.x - 60, at.y);
	await page.mouse.down();
	await page.mouse.move(at.x + 4, at.y, { steps: 6 });
	await page.mouse.up();
	expect(await page.evaluate(() => getSelection()?.toString() ?? '')).toContain('1');
	expect(await reader(page).evaluate((s) => s.scrollTop)).toBe(top);
	await expect(reader(page).getByRole('button', { name: /^back to/ })).toHaveCount(0);
	// a click follows it, the comment's card not held
	expect(await below(page, 2, /^Definition/)).toBeLessThan(-100);
	await page.mouse.click(at.x, at.y);
	await expect.poll(() => below(page, 2, /^Definition/)).toBeGreaterThan(20);
	await expect.poll(() => below(page, 2, /^Definition/)).toBeLessThan(60);
	await expect(reader(page).getByRole('button', { name: 'back to p. 3' })).toBeVisible();
	await page.mouse.move(5, 5);
	await expect(page.locator('.card')).toHaveCount(0);
	// the keyboard: a link takes the focus, says its address and is followed by Enter
	await toPage(page, 1);
	const entry = reader(page).locator('.page[data-page="1"] .pdf-link').first();
	await entry.focus();
	await expect(entry).toBeFocused();
	await expect(entry).toHaveAttribute('role', 'link');
	await expect(reader(page).locator('.pdf-link-tip')).toHaveText('p. 2');
	await page.keyboard.press('Enter');
	await expect.poll(() => below(page, 2, /^(1\s*)?Widgets/)).toBeLessThan(60);
	expect(await below(page, 2, /^(1\s*)?Widgets/)).toBeGreaterThan(-5);
	await expect(reader(page).getByRole('button', { name: 'back to p. 1' })).toBeVisible();
	// a click sooner than a mark's card would show leaves no card to show after the jump
	await page.mouse.move(5, 5);
	await toPage(page, 3);
	const quick = await middle(page, ref);
	await page.mouse.move(quick.x, quick.y);
	await page.mouse.click(quick.x, quick.y);
	await expect.poll(() => below(page, 2, /^Definition/)).toBeGreaterThan(20);
	await page.waitForTimeout(400);
	await expect(page.locator('.card')).toHaveCount(0);
});

test('a PDF of the quilt follows its links as a document does', async ({ page }) => {
	await open(page, undefined, { tabs: [{ path: 'doc/links.pdf' }], shown: 0 });
	const file = '.reader.file';
	await expect(page.locator(`${file} .page[data-page="1"] .pdf-link`)).toHaveCount(3);
	await clickOn(page, `${file} .page[data-page="1"] .pdf-link >> nth=1`);
	await expect(page.locator(file).getByRole('button', { name: 'back to p. 1' })).toBeVisible();
	const top = await page.locator(file).evaluate((s) => {
		const p = s.querySelector<HTMLElement>('.page[data-page="3"]')!;
		return s.scrollTop - p.offsetTop;
	});
	expect(top).toBeGreaterThan(0);
});
