import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The quilt's settings, against a stand-in for `loom serve` (`stand-in.ts`): Settings' Quilt group after the Loom group, each page saying it is kept in `quilt.toml`, its main document and engine sent at once; and the file tree's AI mark, struck through on what agents may not write and shown elsewhere only under the pointer, a click on it sent to `/api/deny` and its answer drawn without anything moving, each mark saying in its hover card what a click does.

const listing = {
	quilt: 'quant',
	document: 'draft.tex',
	files: [
		{ path: 'draft.tex', opens: 'document' },
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'notes/b.md', opens: 'markup' },
		{ path: 'quilt.toml', opens: null }
	],
	denied: { 'quilt.toml': { by: 'quilt.toml', always: true, own: false } }
};

async function stand(page: Page, width: number) {
	await page.setViewportSize({ width, height: 900 });
	const server = await serve(page, { 1: pdf(['one']) }, {}, new Set(), listing);
	const toggled: object[] = [];
	await page.route('**/api/deny', async (route: Route) => {
		toggled.push(route.request().postDataJSON() as object);
		const marks: Record<string, object> = { ...listing.denied, notes: { by: '/notes/', always: false, own: true }, 'notes/a.md': { by: '/notes/', always: false, own: false }, 'notes/b.md': { by: '/notes/', always: false, own: false } };
		await route.fulfill({ json: { ...server.quilt(), settings: { tex: { main: '', engine: 'pdflatex' }, agents: { deny: ['/notes/'] } }, denied: toggled.length % 2 ? marks : listing.denied } });
	});
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	if (width < 1000) await page.getByRole('button', { name: 'Show the column' }).click();
	return { server, toggled };
}

const window = (page: Page) => page.getByRole('dialog', { name: 'Settings' });
const section = (page: Page, name: string) => window(page).getByRole('navigation').getByRole('button', { name });

for (const width of [1440, 720]) {
	test(`at ${width} wide Settings' Quilt group chooses the main document and the engine, each kept in quilt.toml and sent at once`, async ({ page }) => {
		const { server } = await stand(page, width);
		await page.getByRole('button', { name: 'Settings' }).first().click();
		await section(page, 'Documents').click();
		await expect(window(page)).toContainText('Kept in this quilt’s quilt.toml, shared and committed with it');
		const main = window(page).getByRole('combobox', { name: 'Main document' });
		await main.selectOption('paper/other.tex');
		await expect.poll(() => server.quilt().tex.main).toBe('paper/other.tex');
		await window(page).getByRole('radio', { name: 'LuaLaTeX' }).click();
		await expect.poll(() => server.quilt().tex.engine).toBe('lualatex');
		await expect(window(page).getByRole('radio', { name: 'LuaLaTeX' })).toHaveAttribute('aria-checked', 'true');
		await section(page, 'Agents').click();
		await expect(window(page).getByText('.loom/', { exact: true })).toBeVisible();
		await window(page).getByRole('textbox', { name: 'A pattern agents may not write' }).fill('*.bib');
		await window(page).getByRole('button', { name: 'Add' }).click();
		await expect.poll(() => server.quilt().agents.deny).toEqual(['*.bib']);
		await window(page).getByRole('button', { name: 'Let agents write *.bib again' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Let agents write here again.');
	});

	test(`at ${width} wide a click on a folder's AI mark keeps agents out of it, struck through, and nothing moves`, async ({ page }) => {
		const { toggled } = await stand(page, width);
		const mark = (path: string) => page.locator(`.ai[data-path="${path}"]`);
		await expect(mark('quilt.toml')).toHaveAttribute('aria-pressed', 'true');
		await expect(mark('quilt.toml')).toHaveCSS('opacity', '1');
		await expect(mark('notes')).toHaveCSS('opacity', '0');
		await page.getByRole('button', { name: '▸ notes' }).hover();
		await expect(mark('notes')).toHaveCSS('opacity', '1');
		await mark('notes').hover();
		await expect(page.getByRole('tooltip')).toContainText('Agents may write anything in notes. Click to keep them out.');
		const before = await mark('notes').boundingBox();
		expect(before!.width).toBe(28);
		await mark('notes').click();
		await expect(mark('notes')).toHaveAttribute('aria-pressed', 'true');
		expect(toggled).toEqual([{ path: 'notes', folder: true }]);
		expect(await mark('notes').boundingBox()).toEqual(before);
		await page.getByRole('button', { name: '▸ notes' }).click();
		await mark('notes/a.md').hover();
		await expect(page.getByRole('tooltip')).toContainText('/notes/ keeps them out, as Settings › Agents lists it');
		await mark('notes/a.md').click({ force: true });
		expect(toggled).toHaveLength(1);
		await mark('quilt.toml').hover();
		await expect(page.getByRole('tooltip')).toContainText('No agent writes quilt.toml');
	});
}
