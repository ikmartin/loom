import type { Locator, Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// Markdown and Org files in Docs against a stand-in for `loom serve` (`stand-in.ts`): a note opens as its page, the view menu and the leader's v switch it and the document between Rendered and Verbatim at the same place, a link opens its file, and a note that cannot render shows its source saying why.

const listing = {
	quilt: 'quant',
	files: [
		{ path: 'paper/draft.tex', opens: 'document' },
		{ path: 'paper/intro.tex', opens: 'part', read_by: ['paper/draft.tex'] },
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'notes/b.org', opens: 'markup' },
		{ path: 'old/sketch.tex', opens: 'source' }
	]
};

/** Sixty paragraphs, each two lines of the file, the first a heading with a link and a formula. */
const html =
	'<h1 data-line="1" data-anchor="a">A</h1><p data-line="2">See <a href="notes/b.org#two" data-path="notes/b.org" data-fragment="two">b</a>, <span class="m-refused" data-why="outside">away</span> and <span class="m-math">\\(x^2\\)</span>.</p>' +
	Array.from({ length: 60 }, (_, i) => `<p data-line="${2 * i + 3}">Paragraph ${i + 1}. ${'Some words of it. '.repeat(30)}</p>`).join('');
const source = Array.from({ length: 122 }, (_, i) => `line ${i + 1} of the file`).join('\n') + '\n';

async function stand(page: Page, b: object = { html: '<h2 data-anchor="two" data-line="1">Two</h2><p data-line="2">B.</p>', why: null, message: '', refused: [] }) {
	const server = await serve(page, { 1: pdf(['one', 'two', 'three', 'four']) }, {}, new Set(), listing);
	await page.route('**/api/page?*', (route) => {
		const path = new URL(route.request().url()).searchParams.get('path');
		return route.fulfill({ json: path === 'notes/a.md' ? { html, why: null, message: '', refused: ['~/notes/setup.org'] } : b });
	});
	await page.route('**/api/source?*', (route) => route.fulfill({ body: source, contentType: 'text/plain' }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	return server;
}

/** How far below the top of `scroller` the block marked `line` begins, in pixels. */
function below(scroller: Locator, line: number): Promise<number> {
	return scroller.evaluate((el, n) => {
		const block = el.querySelector(`[data-line="${n}"]`)!;
		return block.getBoundingClientRect().top - el.getBoundingClientRect().top;
	}, line);
}

const tree = (page: Page) => page.getByRole('region', { name: 'Files' });

test('a note opens as its page, and the leader’s v and the view menu switch it to its source and back at the same place', async ({ page }) => {
	await stand(page);
	await tree(page).getByRole('button', { name: '▸ notes' }).click();
	await tree(page).getByRole('button', { name: 'a.md' }).click();
	const rendered = page.locator('.rendered');
	await expect(rendered).toContainText('Paragraph 60');
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'a.md' })).toHaveAttribute('aria-selected', 'true');
	await expect(page.getByRole('note')).toContainText('loom reads nothing outside the quilt, so this page leaves out ~/notes/setup.org.');
	await expect(rendered.locator('mjx-container')).toBeAttached();
	await expect(rendered.locator('[data-why="outside"]')).toHaveAttribute('title', 'Outside the quilt: loom opens nothing there.');

	// paragraph 30, lines 61 and 62 of the file, at the view's place
	await rendered.evaluate((el) => (el.scrollTop += el.querySelector('[data-line="61"]')!.getBoundingClientRect().top - el.getBoundingClientRect().top - 24));
	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('vshow the source');
	await page.keyboard.press('v');
	const verbatim = page.locator('.source');
	await expect(verbatim).toContainText('line 122 of the file');
	await expect(rendered).toBeHidden();
	expect(Math.abs((await below(verbatim, 61)) - 24)).toBeLessThan(3);

	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('vshow the rendered page');
	await page.keyboard.press('v');
	await expect(rendered).toBeVisible();
	expect(Math.abs((await below(rendered, 61)) - 24)).toBeLessThan(3);

	await page.getByRole('button', { name: 'View', exact: true }).click();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toHaveAttribute('aria-checked', 'true');
	await page.getByRole('menuitemradio', { name: 'Verbatim' }).click();
	await expect(verbatim).toContainText('line 122 of the file');
	await expect.poll(async () => Math.abs((await below(verbatim, 61)) - 24)).toBeLessThan(3);
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitemradio', { name: 'Rendered' }).click();
	await expect(rendered).toBeVisible();
});

test('a link opens its note at its anchor, a note that cannot render shows its source saying why, and a save draws the page again', async ({ page }) => {
	const server = await stand(page, { html: null, why: 'no-emacs', message: '', refused: [] });
	await tree(page).getByRole('button', { name: '▸ notes' }).click();
	await tree(page).getByRole('button', { name: 'a.md' }).click();
	await page.locator('.rendered').getByRole('link', { name: 'b' }).click();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'b.org' })).toHaveAttribute('aria-selected', 'true');
	await expect(tree(page).getByRole('button', { name: 'b.org' })).toHaveAttribute('aria-current', 'page');
	await expect(page.getByRole('note')).toContainText('Emacs is not installed, so this Org file is shown as its source.');
	await expect(page.locator('.source')).toContainText('line 1 of the file');
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toBeDisabled();
	await expect(page.getByRole('menuitemradio', { name: 'Verbatim' })).toHaveAttribute('aria-checked', 'true');
	await page.keyboard.press('Escape');
	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).not.toContainText('show the');
	await page.keyboard.press('Escape');

	await page.unroute('**/api/page?*');
	let asked = 0;
	await page.route('**/api/page?*', (route) => {
		asked++;
		return route.fulfill({ json: { html: `<p data-line="1">Version ${asked}</p>`, why: null, message: '', refused: [] } });
	});
	await page.getByRole('button', { name: 'Close notes/b.org' }).click();
	await tree(page).getByRole('button', { name: 'a.md' }).click();
	await expect(page.locator('.rendered')).toContainText('Version 1');
	server.next({ pages: 2 });
	await expect(page.locator('.rendered')).toContainText('Version 2');
});

test('the document switches between its PDF and the source SyncTeX names, at the same place both ways', async ({ page }) => {
	await stand(page);
	const asked: string[] = [];
	await page.route('**/api/place?*', (route) => {
		const q = new URL(route.request().url()).searchParams;
		asked.push(q.toString());
		if (q.has('page')) return route.fulfill({ json: { file: 'paper/intro.tex', line: 40 } });
		return route.fulfill({ json: { page: 3, y: 500 } });
	});
	const pdfView = page.locator('.reader.pages');
	await pdfView.evaluate((el) => (el.scrollTop = 900));
	await page.keyboard.press('Control+l');
	await page.keyboard.press('v');
	const verbatim = page.locator('.source');
	await expect(verbatim).toContainText('line 122 of the file');
	await expect(page.locator('header')).toContainText('paper/intro.tex');
	await expect(tree(page).getByRole('button', { name: 'intro.tex' })).toHaveAttribute('aria-current', 'page');
	expect(Math.abs((await below(verbatim, 40)) - 24)).toBeLessThan(3);
	expect(asked[0]).toMatch(/&page=\d&y=/);

	await page.keyboard.press('Control+l');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('vshow the PDF');
	await page.keyboard.press('v');
	await expect(pdfView).toBeVisible();
	expect(asked[1]).toBe('document=paper%2Fdraft.tex&file=paper%2Fintro.tex&line=40');
	const expected = await pdfView.evaluate((el) => {
		const third = el.querySelector<HTMLElement>('[data-page="3"]')!;
		return third.offsetTop + ((792 - 500) * third.offsetHeight) / 792 - 24;
	});
	await expect.poll(async () => Math.abs((await pdfView.evaluate((el) => el.scrollTop)) - expected)).toBeLessThan(2);

	// a .tex file the document does not read shows only its source
	await tree(page).getByRole('button', { name: '▸ old' }).click();
	await tree(page).getByRole('button', { name: 'sketch.tex' }).click();
	await expect(verbatim).toBeVisible();
	await page.getByRole('button', { name: 'View', exact: true }).click();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toBeDisabled();
});

type Told = { opened: string | null; verbatim: boolean; passage: { file: string; text: string; lines: [number, number | null] } | null };

/** Select from the `a`th character of the block marked `from` to the `b`th of the one marked `to`, in `scroller`, a line's number left out. */
function select(scroller: Locator, from: number, a: number, to: number, b: number): Promise<void> {
	return scroller.evaluate(
		(el, [from, a, to, b]) => {
			const text = (n: number) => {
				const skip = (t: Node) => (t.parentElement!.closest('.n') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT);
				return document.createTreeWalker(el.querySelector(`[data-line="${n}"]`)!, NodeFilter.SHOW_TEXT, { acceptNode: skip }).nextNode()!;
			};
			const range = document.createRange();
			range.setStart(text(from), a);
			range.setEnd(text(to), b);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
		},
		[from, a, to, b]
	);
}

test('words selected on a note’s page, and on its source, are told to the server with the file and the lines they stand on', async ({ page }) => {
	const told: Told[] = [];
	await page.route('**/api/here', (route) => {
		told.push(route.request().postDataJSON() as Told);
		return route.fulfill({ status: 204, body: '' });
	});
	await stand(page);
	await tree(page).getByRole('button', { name: '▸ notes' }).click();
	await tree(page).getByRole('button', { name: 'a.md' }).click();
	const rendered = page.locator('.rendered');
	await expect(rendered).toContainText('Paragraph 60');
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: 'notes/a.md', verbatim: false, passage: null });

	// from paragraph 1 into paragraph 2: from the line the first begins on to the line before the block after the second
	await select(rendered, 3, 0, 5, 12);
	await expect.poll(() => told.at(-1)?.passage).toMatchObject({ file: 'notes/a.md', lines: [3, 6] });
	expect(told.at(-1)!.passage!.text).toMatch(/^Paragraph 1\. Some words[\s\S]*Paragraph 2\.$/);
	// a formula among the words gives its TeX; words ending where a block begins stand on the block before
	await select(rendered, 2, 0, 3, 0);
	await expect.poll(() => told.at(-1)?.passage).toMatchObject({ text: 'See b, away and $x^2$.', lines: [2, 2] });
	// a triple click selects its paragraph alone
	await rendered.locator('[data-line="9"]').click({ clickCount: 3 });
	await expect.poll(() => told.at(-1)?.passage?.lines).toEqual([9, 10]);
	await page.evaluate(() => getSelection()!.removeAllRanges());
	await expect.poll(() => told.at(-1)?.passage).toBeNull();

	await page.keyboard.press('Control+l');
	await page.keyboard.press('v');
	const verbatim = page.locator('.source');
	await expect(verbatim).toContainText('line 122 of the file');
	await select(verbatim, 61, 5, 62, 4);
	await expect.poll(() => told.at(-1)).toMatchObject({ opened: 'notes/a.md', verbatim: true, passage: { file: 'notes/a.md', lines: [61, 62] } });
	expect(told.at(-1)!.passage!.text).toMatch(/^61 of the file\s+line$/);
});
