import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The frame against a stand-in for `loom serve` (`stand-in.ts`): the four views, changed only by their names or the leader; the leader's list; and Docs' file tree, whose PDFs open in the reader and whose notebooks and spreadsheets open in their own application, on a click.

const pages = pdf(['one', 'two', 'three', 'four']);

/** A quilt whose document sits in `paper/`, with a figure, data, notes and a style file beside it. */
function quilt() {
	return {
		quilt: 'relloc',
		document: 'paper/draft.tex',
		files: [
			{ path: 'paper/draft.tex', opens: 'document' },
			{ path: 'paper/intro.tex', opens: 'document' },
			{ path: 'paper/macros.sty', opens: null },
			{ path: 'figures/sketch.pdf', opens: 'pdf' },
			{ path: 'figures/plan.pdf', opens: 'pdf' },
			{ path: 'data/table.xlsx', opens: 'app' },
			{ path: 'data/run.ipynb', opens: 'app' },
			{ path: 'notes/ideas.md', opens: null }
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
	for (const key of ['Escape', 'x', 'Control+l']) {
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
	await expect(tree.getByRole('button', { name: 'macros.sty' })).toHaveCount(0);
	await expect(tree).toContainText('macros.sty');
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
	await expect(tree.getByRole('button', { name: 'table.xlsx' })).toHaveAttribute('title', 'Opens in its own application');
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
