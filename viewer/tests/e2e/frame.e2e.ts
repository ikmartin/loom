import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The frame against a stand-in for `loom serve` (`stand-in.ts`): the four views, changed only by their names or the leader; the leader's list; and Docs' file tree, whose PDFs open in the reader and whose notebooks and spreadsheets open in their own application, on a click.

const pages = pdf(['one', 'two', 'three', 'four']);

/** A quilt whose document sits in `paper/`, with a figure, data, notes and a style file beside it. */
function quilt() {
	return {
		quilt: 'relloc',
		files: [
			{ path: 'paper/draft.tex', opens: 'document' },
			{ path: 'paper/intro.tex', opens: 'part', read_by: ['paper/draft.tex'] },
			{ path: 'paper/macros.sty', opens: 'text' },
			{ path: 'figures/sketch.pdf', opens: 'pdf' },
			{ path: 'figures/plan.pdf', opens: 'pdf' },
			{ path: 'data/table.xlsx', opens: 'app' },
			{ path: 'data/run.ipynb', opens: 'app' },
			{ path: 'notes/ideas.md', opens: 'markup' }
		]
	};
}

const views = (page: Page) => page.getByRole('navigation', { name: 'Views' });
const view = (page: Page, name: string) => views(page).getByRole('button', { name, exact: true });

/** Which view is on screen, by the name marked current. */
async function current(page: Page): Promise<string | null> {
	return views(page).locator('[aria-current="page"]').textContent();
}

test('only the views’ names change view; Docs keeps its place under another, Review shows its queues, and each other view says what it will hold', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await serve(page, { 1: pages }, {}, new Set(), quilt());
	await page.route('**/api/open', (route) => route.fulfill({ status: 204 }));
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	expect(await current(page)).toBe('Docs');

	const reader = page.locator('.reader.pages');
	await reader.evaluate((el) => (el.scrollTop = 900));
	await view(page, 'Library').hover();
	await expect(page.getByRole('tooltip')).toContainText('Your works, as a reference manager lists them');
	await view(page, 'Library').click();
	expect(await current(page)).toBe('Library');
	await expect(page.getByRole('region', { name: 'Library' }).getByRole('tab', { name: 'Works' })).toBeVisible();
	await expect(reader).toBeHidden();
	await view(page, 'Review').click();
	await expect(page.getByRole('region', { name: 'Review' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Waiting for you' })).toContainText('Everything');
	await view(page, 'Web').click();
	await expect(page.getByRole('region', { name: 'Web' })).toContainText('what it uses and what uses it');
	await view(page, 'Docs').click();
	await expect(reader).toBeVisible();
	expect(await reader.evaluate((el) => el.scrollTop)).toBe(900);

	// every other control of the frame, in each view, leaves the view as it was
	for (const name of ['Docs', 'Library', 'Web', 'Review']) {
		await view(page, name).click();
		const controls = page.locator('button:visible').filter({ hasNot: views(page) });
		for (let i = 0; i < (await controls.count()); i++) {
			const control = controls.nth(i);
			if ((await control.evaluate((el) => !!el.closest('nav'))) || !(await control.isVisible()) || (await control.isDisabled())) continue;
			await control.click();
			await page.keyboard.press('Escape');
			expect(await current(page)).toBe(name);
		}
		if (await page.getByRole('button', { name: 'Show the column' }).isVisible()) await page.getByRole('button', { name: 'Show the column' }).click();
	}
	expect(errors).toEqual([]);
});

test('the leader lists the commands after it, runs the one whose key follows, and can be changed in Settings', async ({ page }) => {
	await serve(page, { 1: pages }, {}, new Set(), quilt());
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	const list = page.getByRole('dialog', { name: 'commands after the leader' });

	await page.keyboard.press('Control+l');
	await expect(list).toContainText('Ctrl-l');
	for (const line of ['kgo to a result', 'thide the column', 'ssettings', 'dDocshere', 'lLibrary', 'wWeb', 'rReview']) await expect(list).toContainText(line);
	await page.keyboard.press('l');
	await expect(list).not.toBeAttached();
	expect(await current(page)).toBe('Library');

	// out of Docs there is no result to go to, and the column is the column
	await page.keyboard.press('Control+l');
	await expect(list).toContainText('hide the column');
	await expect(list).not.toContainText('go to a result');
	await page.keyboard.press('r');
	expect(await current(page)).toBe('Review');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('d');
	expect(await current(page)).toBe('Docs');

	await page.keyboard.press('Control+l');
	await page.keyboard.press('t');
	await expect(page.getByRole('button', { name: 'Show the column' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Files' })).not.toBeAttached();
	await page.keyboard.press('Control+l');
	await expect(list).toContainText('show the column');
	await page.keyboard.press('t');
	await expect(page.getByRole('region', { name: 'Files' })).toBeVisible();

	await page.keyboard.press('Control+l');
	await page.keyboard.press('k');
	await expect(page.getByRole('dialog', { name: 'go to a result' })).toBeVisible();
	await page.keyboard.press('Escape');

	// Escape, a key that names nothing, and the leader again each end it doing nothing
	for (const key of ['Escape', 'q', 'Control+l']) {
		await page.keyboard.press('Control+l');
		await expect(list).toBeVisible();
		await page.keyboard.press(key);
		await expect(list).not.toBeAttached();
		expect(await current(page)).toBe('Docs');
	}

	await page.getByRole('button', { name: 'Settings' }).click();
	const settings = page.getByRole('dialog', { name: 'Settings' });
	await settings.getByRole('button', { name: 'Reader' }).click();
	const chord = settings.getByRole('button', { name: 'Leader key' });
	await expect(chord).toHaveText('Ctrl-l');
	await chord.click();
	await page.keyboard.press('j');
	await expect(settings).toContainText('A leader holds Ctrl, Alt or ⌘');
	await page.keyboard.press('Meta+k');
	await expect(settings).toContainText('⌘K goes to a result');
	await page.keyboard.press('Alt+j');
	await expect(chord).toHaveText('Alt-j');
	await page.keyboard.press('Escape');
	await expect(settings).not.toBeAttached();

	await page.keyboard.press('Control+l');
	await page.waitForTimeout(400);
	await expect(list).not.toBeAttached();
	await page.reload();
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	await page.keyboard.press('Alt+j');
	await expect(list).toContainText('Alt-j');
	await page.keyboard.press('w');
	expect(await current(page)).toBe('Web');

	await page.getByRole('button', { name: 'Settings' }).click();
	await page.getByRole('dialog', { name: 'Settings' }).getByRole('button', { name: 'Reader' }).click();
	await page.getByRole('button', { name: 'Back to Ctrl-l' }).click();
	await page.keyboard.press('Escape');
	await page.keyboard.press('Control+l');
	await expect(list).toBeVisible();
});

test('Open in opens the file on screen outside loom, a PDF in its own application and a source file in the editor, and says why where loom refuses', async ({ page }) => {
	await serve(page, { 1: pages }, {}, new Set(), quilt());
	await page.route('**/api/file?*', (route) => route.fulfill({ body: pdf(['figure 1']), contentType: 'application/pdf' }));
	const opened: string[] = [];
	await page.route('**/api/open', async (route) => {
		const { path } = route.request().postDataJSON() as { path: string };
		opened.push(path);
		return path === 'notes/ideas.md' ? route.fulfill({ status: 409, json: { error: 'no-editor' } }) : route.fulfill({ status: 204 });
	});
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	const tree = page.getByRole('region', { name: 'Files' });

	// the document is a text file: its source opens in the editor
	await page.getByRole('button', { name: /^Open in editor/ }).click();
	await expect.poll(() => opened).toEqual(['paper/draft.tex']);

	// a PDF opens in its own application
	await tree.getByRole('button', { name: '▸ figures' }).click();
	await tree.getByRole('button', { name: 'sketch.pdf' }).click();
	await expect(page.locator('.reader.file .sheet')).toBeAttached();
	await page.getByRole('button', { name: /^Open in app/ }).click();
	await expect.poll(() => opened).toEqual(['paper/draft.tex', 'figures/sketch.pdf']);

	// a refusal is said beside the button and goes with the file
	await tree.getByRole('button', { name: '▸ notes' }).click();
	await tree.getByRole('button', { name: 'ideas.md' }).click();
	await page.getByRole('button', { name: /^Open in editor/ }).click();
	await expect(page.getByRole('status').filter({ hasText: 'No editor is set' })).toBeVisible();
	await tree.getByRole('button', { name: 'sketch.pdf' }).click();
	await expect(page.getByRole('status').filter({ hasText: 'No editor is set' })).toHaveCount(0);
});

test('the file tree lists the quilt, opens a PDF in the reader and a spreadsheet in its own application on a click, and keeps its folds', async ({ page }) => {
	const listing = quilt();
	const server = await serve(page, { 1: pages }, {}, new Set(), listing);
	await page.route('**/api/file?*', (route) => route.fulfill({ body: pdf(['figure 1', 'figure 2', 'figure 3']), contentType: 'application/pdf' }));
	const opened: string[] = [];
	await page.route('**/api/open', async (route) => {
		const { path } = route.request().postDataJSON() as { path: string };
		opened.push(path);
		if (path === 'data/run.ipynb') return route.fulfill({ status: 409, json: { error: 'not-openable' } });
		return route.fulfill({ status: 204 });
	});
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	const tree = page.getByRole('region', { name: 'Files' });

	// the folder holding the document starts open, the others folded; the document is current
	await expect(tree.getByRole('button', { name: '▾ paper' })).toHaveAttribute('aria-expanded', 'true');
	await expect(tree.getByRole('button', { name: '▸ data' })).toHaveAttribute('aria-expanded', 'false');
	await expect(tree.getByRole('button', { name: 'draft.tex' })).toHaveAttribute('aria-current', 'page');
	await expect(tree.getByRole('button', { name: 'macros.sty' })).toBeVisible();
	await expect(tree.getByRole('button', { name: 'table.xlsx' })).toHaveCount(0);

	await tree.getByRole('button', { name: '▸ figures' }).click();
	await tree.getByRole('button', { name: 'sketch.pdf' }).click();
	await expect(page.locator('.reader.file .sheet')).toBeAttached();
	await expect(page.locator('.reader.pages')).toBeHidden();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'sketch.pdf' })).toHaveAttribute('aria-selected', 'true');
	await expect(tree.getByRole('button', { name: 'sketch.pdf' })).toHaveAttribute('aria-current', 'page');
	// another PDF opens at its first page, not at the place the last was left
	const file = page.locator('.reader.file');
	await file.evaluate((el) => (el.scrollTop = 1200));
	await tree.getByRole('button', { name: 'plan.pdf' }).click();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'plan.pdf' })).toHaveAttribute('aria-selected', 'true');
	await expect(file.locator('.sheet')).toBeAttached();
	expect(await file.evaluate((el) => el.scrollTop)).toBe(0);
	// closing a tab shows the one before it where it was the last
	await page.getByRole('button', { name: 'Close figures/plan.pdf' }).click();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'sketch.pdf' })).toHaveAttribute('aria-selected', 'true');
	await tree.getByRole('button', { name: 'intro.tex' }).click();
	await expect(page.locator('.reader.pages')).toBeVisible();
	await expect(page.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'draft.tex' })).toHaveAttribute('aria-selected', 'true');

	await tree.getByRole('button', { name: '▸ data' }).click();
	expect(opened).toEqual([]);
	await tree.getByRole('button', { name: 'table.xlsx' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('table.xlsx opens in its own application');
	await tree.getByRole('button', { name: 'table.xlsx' }).click();
	await expect.poll(() => opened).toEqual(['data/table.xlsx']);
	await expect(page.locator('.reader.pages')).toBeVisible();
	await tree.getByRole('button', { name: 'run.ipynb' }).click();
	await expect(tree.getByRole('status')).toContainText('run.ipynb did not open: loom opens only documents');

	// a file added to the quilt shows once the server says the list changed
	listing.files.push({ path: 'data/more.csv', opens: 'app' });
	server.next({ files: 2 });
	await expect(tree.getByRole('button', { name: 'more.csv' })).toBeVisible();

	await page.reload();
	await expect(tree.getByRole('button', { name: '▾ data' })).toBeVisible();
	await expect(tree.getByRole('button', { name: '▾ figures' })).toBeVisible();
	await expect(tree.getByRole('button', { name: '▸ notes' })).toBeVisible();
	expect(opened).toEqual(['data/table.xlsx', 'data/run.ipynb']);
});

test('Files folds the tree, by a click or the keyboard, counting the files; the pointer or the focus draws the tree down to its first row’s top edge, and a reload keeps it folded', async ({ page }) => {
	await serve(page, { 1: pages }, {}, new Set(), quilt());
	await page.emulateMedia({ reducedMotion: 'no-preference' });
	await page.goto('/');
	const tree = page.getByRole('region', { name: 'Files' });
	const head = tree.getByRole('button', { name: /^Files/ });
	const drawer = tree.locator('.drawer');
	const height = () => drawer.evaluate((el) => el.getBoundingClientRect().height);
	await expect(head).toHaveAttribute('aria-expanded', 'true');
	await expect(head).toHaveText('Files');
	// the first row stands where it stood under a plain heading, under its rule and 4 pixels
	const first = await tree.evaluate((el) => el.querySelector('.row')!.getBoundingClientRect().top - el.getBoundingClientRect().top);
	expect(first).toBeCloseTo(26.8, 0);
	const tall = (await head.boundingBox())!.height;
	// the keyboard's ring stands whole within the column's part, which cuts what leaves it
	const ring = () =>
		tree.evaluate((el) => {
			const [box, part, style] = [el.querySelector('h2 button')!.getBoundingClientRect(), el.getBoundingClientRect(), getComputedStyle(el.querySelector('h2 button')!)];
			const out = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
			return { style: style.outlineStyle, whole: box.top - out >= part.top && box.left - out >= part.left && box.right + out <= part.right };
		});

	await head.hover();
	await expect(page.getByRole('tooltip')).toHaveText('Fold the quilt’s files away. Kept as you leave it.');
	await head.click();
	await expect(head).toHaveAttribute('aria-expanded', 'false');
	await expect(head).toHaveText('Files8');
	expect((await head.boundingBox())!.height).toBe(tall);
	await expect(tree.getByRole('button')).toHaveCount(1);
	await page.mouse.move(900, 500);
	await expect.poll(height).toBe(4);
	await head.hover();
	await expect.poll(height).toBe(16);
	// the pointer goes on from the heading into the drawer, whose click opens the tree too
	const box = (await drawer.boundingBox())!;
	await page.mouse.move(box.x + 40, box.y + 10);
	await page.waitForTimeout(300);
	expect(await height()).toBe(16);
	await page.mouse.click(box.x + 40, box.y + 10);
	await expect(tree.getByRole('button', { name: 'draft.tex' })).toBeVisible();

	await page.mouse.move(900, 500);
	await head.focus();
	await page.keyboard.press('Enter');
	await expect(head).toHaveAttribute('aria-expanded', 'false');
	await expect.poll(height).toBe(16);
	expect(await ring()).toEqual({ style: 'solid', whole: true });
	await page.reload();
	await expect(head).toHaveAttribute('aria-expanded', 'false');
	await expect(tree.getByRole('button')).toHaveCount(1);
	expect(await height()).toBe(4);
	expect(await drawer.evaluate((el) => getComputedStyle(el).transitionDuration)).toBe('0.18s');
	await page.emulateMedia({ reducedMotion: 'reduce' });
	expect(await drawer.evaluate((el) => getComputedStyle(el).transitionDuration)).toBe('0s');
	await head.focus();
	await page.keyboard.press('Space');
	await expect(tree.getByRole('button', { name: '▾ paper' })).toBeVisible();
	await page.reload();
	await expect(tree.getByRole('button', { name: '▾ paper' })).toBeVisible();
});

test('every row of the file tree is one line of 20 pixels, a name too long for the column cut and given whole by its hover card, its AI mark as tall as the row', async ({ page }) => {
	const long = '02-generating-functions-and-what-they-count.md';
	const files = [
		{ path: `lessons/a-folder-whose-name-is-longer-than-the-column/${long}`, opens: 'markup' },
		{ path: 'lessons/01-trees.md', opens: 'markup' },
		{ path: `lessons/${long}`, opens: 'markup' },
		{ path: 'lessons/a-long-name-that-opens-nowhere-in-the-viewer.bin', opens: 'text' },
		{ path: 'lessons/the-numbers-behind-the-second-lesson-table.xlsx', opens: 'app' }
	];
	await serve(page, { 1: pages }, {}, new Set(), { ...quilt(), files: [...quilt().files, ...files] });
	await page.goto('/');
	const tree = page.getByRole('region', { name: 'Files' });
	await tree.getByRole('button', { name: '▸ lessons' }).click();
	await tree.getByRole('button', { name: '▸ a-folder' }).click();
	const rows = await tree.locator('.row').evaluateAll((els) => els.map((el) => el.getBoundingClientRect().toJSON() as DOMRect));
	expect(rows.length).toBeGreaterThan(8);
	expect(rows.map((r) => r.height)).toEqual(rows.map(() => 20));
	// each row stands right under the one before
	expect(rows.slice(1).map((r, i) => r.top - rows[i].bottom)).toEqual(rows.slice(1).map(() => 0));
	expect(await tree.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);

	const none = 'a-long-name-that-opens-nowhere-in-the-viewer.bin';
	for (const [name, said] of [[long, long], [none, `Loom can’t show ${none}: it isn’t text.`]]) {
		await tree.locator('.file', { hasText: name }).last().hover();
		await expect(page.getByRole('tooltip')).toHaveText(said);
	}
	await expect(tree.getByRole('button', { name: none })).toHaveCount(0);
	await tree.getByRole('button', { name: '▾ a-folder' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('a-folder-whose-name-is-longer-than-the-column');
	// a name that fits shows none
	await tree.getByRole('button', { name: '01-trees.md' }).hover();
	await expect(page.getByRole('tooltip')).toHaveCount(0);
	const mark = tree.locator('.ai[data-path="lessons/01-trees.md"]');
	expect(await mark.boundingBox()).toMatchObject({ width: 28, height: 20 });
	await mark.hover();
	await expect(page.getByRole('tooltip')).toContainText('Agents may write 01-trees.md.');
});

test('the tree’s folds are the quilt’s own, not another’s of the same name', async ({ page }) => {
	const server = await serve(page, { 1: pages }, {}, new Set(), quilt());
	await page.goto('/');
	const tree = page.getByRole('region', { name: 'Files' });
	const head = tree.getByRole('button', { name: /^Files/ });
	await tree.getByRole('button', { name: '▸ data' }).click();
	await head.click();
	await expect(head).toHaveAttribute('aria-expanded', 'false');
	// another quilt served on the same port, its folder named the same
	server.next({ quilt: 'another-quilt' });
	await expect(head).toHaveAttribute('aria-expanded', 'true');
	await expect(tree.getByRole('button', { name: '▸ data' })).toBeVisible();
	await page.reload();
	await expect(tree.getByRole('button', { name: '▸ data' })).toBeVisible();
	server.next({ quilt: 'a-quilt' });
	await expect(head).toHaveAttribute('aria-expanded', 'false');
	await head.click();
	await expect(tree.getByRole('button', { name: '▾ data' })).toBeVisible();
});

test('a folder with nothing to open stands in the tree as any folder does, saying it is empty, or that nothing in it is shown and why', async ({ page }) => {
	const long = 'a-folder-whose-name-is-longer-than-the-column';
	const folders = [{ path: 'ideas', empty: true }, { path: 'recordings', empty: false }, { path: long, empty: true }];
	await serve(page, { 1: pages }, {}, new Set(), { ...quilt(), folders });
	await page.goto('/');
	const tree = page.getByRole('region', { name: 'Files' });
	const row = (name: string) => tree.locator('.row', { hasText: name });
	await expect(row('ideas').locator('.none')).toHaveText('(empty)');
	await expect(row('recordings').locator('.none')).toHaveText('(nothing shown)');
	await expect(row('ideas').locator('.none')).toHaveCSS('font-style', 'italic');
	const ink = (name: string) => row(name).locator('.fold').evaluate((el) => getComputedStyle(el).color);
	expect(await ink('ideas')).toBe(await ink('figures'));
	const rows = await tree.locator('.row').evaluateAll((els) => els.map((el) => el.getBoundingClientRect().height));
	expect(rows).toEqual(rows.map(() => 20));
	// a name too long is cut, and what is said beside it is not
	const cut = row(long);
	expect(await cut.locator('.name').evaluate((el) => el.scrollWidth > el.clientWidth)).toBe(true);
	expect(await cut.locator('.none').evaluate((el) => el.getBoundingClientRect().right <= el.closest('.row')!.querySelector('.ai')!.getBoundingClientRect().left)).toBe(true);
	await cut.locator('.fold').hover();
	await expect(page.getByRole('tooltip')).toHaveText(long);
	await row('recordings').locator('.fold').hover();
	await expect(page.getByRole('tooltip')).toContainText('recordings is not empty.');
	await row('ideas').locator('.fold').hover();
	await expect(page.getByRole('tooltip')).toHaveCount(0);
	await row('ideas').locator('.ai').hover();
	await expect(page.getByRole('tooltip')).toContainText('Agents may write anything in ideas.');
});
