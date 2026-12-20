import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, QUILT, serve } from './stand-in';

// The quilt's settings, against a stand-in for `loom serve` (`stand-in.ts`): Settings' Quilt group after the Loom group, each page saying it is kept in `quilt.toml`, its engine sent at once, and each document with an engine of its own named, nothing on its pages moving under the pointer; and the file tree's AI mark, struck through on what agents may not write, faint and half struck on a folder holding some of that, and shown elsewhere only under the pointer, a click on it sent to `/api/deny` and its answer drawn without anything moving, its card shown again in its new words, each mark saying in its hover card what a click does.

const listing = {
	quilt: 'quant',
	files: [
		{ path: 'draft.tex', opens: 'document' },
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'notes/b.md', opens: 'markup' },
		{ path: 'quilt.toml', opens: 'text' }
	],
	denied: {
		'quilt.toml': { by: 'quilt.toml', always: true, own: false },
		'notes/b.md': { by: '/notes/b.md', always: false, own: true },
		notes: { by: '', always: false, own: true, partial: ['b.md'] }
	}
};

async function stand(page: Page, width: number, quilt: Partial<typeof QUILT> = {}) {
	await page.setViewportSize({ width, height: 900 });
	const server = await serve(page, { 1: pdf(['one']) }, {}, new Set(), listing);
	const toggled: object[] = [];
	await page.route('**/api/deny', async (route: Route) => {
		toggled.push(route.request().postDataJSON() as object);
		const marks: Record<string, object> = { 'quilt.toml': listing.denied['quilt.toml'], notes: { by: '/notes/', always: false, own: true }, 'notes/a.md': { by: '/notes/', always: false, own: false }, 'notes/b.md': { by: '/notes/', always: false, own: false } };
		await route.fulfill({ json: { ...server.quilt(), settings: { tex: { engine: 'pdflatex' }, agents: { deny: ['/notes/'] } }, denied: toggled.length % 2 ? marks : listing.denied } });
	});
	// loom serve refuses a pattern that leaves the quilt, in the person's words; the stand-in keeps the rest
	await page.route('**/api/quilt', async (route: Route) => {
		const asked = route.request().method() === 'POST' ? (route.request().postDataJSON() as { agents?: { deny?: string[] } }) : {};
		if (asked.agents?.deny?.some((p) => p.startsWith('../'))) return route.fulfill({ status: 409, json: { error: 'refused', message: '../outside names no place in this quilt' } });
		if (route.request().method() === 'GET') return route.fulfill({ json: { ...QUILT, settings: server.quilt(), ...quilt } });
		return route.fallback();
	});
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	if (width < 1000) await page.getByRole('button', { name: 'Show the column' }).click();
	return { server, toggled };
}

const window = (page: Page) => page.getByRole('dialog', { name: 'Settings' });
const section = (page: Page, name: string) => window(page).getByRole('navigation').getByRole('button', { name });
const boxes = (page: Page) => window(page).getByRole('radio').evaluateAll((els) => els.map((el) => el.getBoundingClientRect().toJSON() as object));

for (const width of [1440, 720]) {
	test(`at ${width} wide Settings' Quilt group chooses the engine, kept in quilt.toml and sent at once, and nothing moves under the pointer`, async ({ page }) => {
		const { server } = await stand(page, width);
		await page.getByRole('button', { name: 'Settings' }).first().click();
		await section(page, 'Documents').click();
		await expect(window(page)).toContainText('Kept in this quilt’s quilt.toml, shared and committed with it');
		await expect(window(page).getByRole('combobox')).toHaveAccessibleName('Open on'); // and no main document's
		const before = await boxes(page);
		await window(page).getByRole('radio', { name: 'LuaLaTeX' }).click();
		await expect.poll(() => server.quilt().tex.engine).toBe('lualatex');
		await expect(window(page).getByRole('radio', { name: 'LuaLaTeX' })).toHaveAttribute('aria-checked', 'true');
		expect(await boxes(page)).toEqual(before);

		await section(page, 'Agents').click();
		await expect(window(page).getByText('.loom/', { exact: true })).toBeVisible();
		const deny = window(page).getByRole('group', { name: 'Where agents may not write' });
		const field = deny.getByRole('textbox', { name: 'A pattern agents may not write' });
		const add = deny.getByRole('button', { name: 'Add' });
		await field.fill('../outside');
		await add.scrollIntoViewIfNeeded(); // below the Clients and orientation cards, so a click would scroll it first
		const at = await add.boundingBox();
		await add.click();
		await expect(deny.locator('.why')).toHaveText('../outside names no place in this quilt');
		await expect(field).toHaveValue('../outside');
		expect(await add.boundingBox()).toEqual(at);
		await expect(window(page)).not.toContainText('agents.deny');
		await field.fill('*.bib');
		await expect(deny.locator('.why')).toHaveText('');
		await add.click();
		await expect.poll(() => server.quilt().agents.deny).toEqual(['*.bib']);
		await expect(field).toHaveValue('');
		expect(await add.boundingBox()).toEqual(at);
		await window(page).getByRole('button', { name: 'Let agents write *.bib again' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Let agents write here again.');
	});

	test(`at ${width} wide Settings › Agents adds and removes a pattern where loom's rules bind, kept in quilt.toml, the whole quilt where none is left`, async ({ page }) => {
		const { server } = await stand(page, width);
		await page.getByRole('button', { name: 'Settings' }).first().click();
		await section(page, 'Agents').click();
		const scope = window(page).getByRole('group', { name: 'Where loom’s rules bind' });
		await expect(scope.getByText('The whole quilt.')).toBeVisible();
		const field = scope.getByRole('textbox', { name: 'A pattern loom’s rules bind' });
		await field.fill('research/');
		await field.press('Enter');
		await expect.poll(() => server.quilt().agents.scope).toEqual(['research/']);
		await expect(field).toHaveValue('');
		await expect(scope.getByText('The whole quilt.')).toBeHidden();
		await expect.poll(() => server.quilt().agents.deny).toEqual([]); // the scope keeps agents from nothing
		await window(page).getByRole('button', { name: 'Stop binding loom’s rules to research/' }).click();
		await expect.poll(() => server.quilt().agents.scope).toEqual([]);
		await expect(scope.getByText('The whole quilt.')).toBeVisible();
	});

	test(`at ${width} wide each document that names its own engine is named beside the quilt's engine, which still chooses for the others`, async ({ page }) => {
		const { server } = await stand(page, width, { programs: { 'v1.tex': 'lualatex', 'v2.tex': 'xelatex' } });
		await page.getByRole('button', { name: 'Settings' }).first().click();
		await section(page, 'Documents').click();
		await expect(window(page)).toContainText('A document’s own % !TEX program line wins over it. v1.tex names LuaLaTeX. v2.tex names XeLaTeX.');
		await expect(window(page).getByRole('radio', { name: 'pdfLaTeX' })).toHaveAttribute('aria-checked', 'true');
		await window(page).getByRole('radio', { name: 'XeLaTeX' }).click();
		await expect.poll(() => server.quilt().tex.engine).toBe('xelatex');
	});

	test(`at ${width} wide a folder holding a denied file is marked faintly and says so, and a click keeps agents out of it whole, its card shown again in its new words`, async ({ page }) => {
		const { toggled } = await stand(page, width);
		const mark = (path: string) => page.locator(`.ai[data-path="${path}"]`);
		await expect(mark('quilt.toml')).toHaveAttribute('aria-pressed', 'true');
		await expect(mark('quilt.toml')).toHaveCSS('opacity', '1');
		await expect(mark('notes')).toHaveAttribute('aria-pressed', 'mixed');
		await expect(mark('notes')).toHaveCSS('opacity', '1');
		await expect(mark('draft.tex')).toHaveCSS('opacity', '0');
		await page.getByRole('button', { name: 'draft.tex', exact: true }).hover();
		await expect(mark('draft.tex')).toHaveCSS('opacity', '1');
		await mark('notes').hover();
		await expect(page.getByRole('tooltip')).toContainText('Agents may write in notes, except b.md. Click to keep them out of all of it.');
		const before = await mark('notes').boundingBox();
		expect(before!.width).toBe(28);
		await mark('notes').click();
		await expect(mark('notes')).toHaveAttribute('aria-pressed', 'true');
		expect(toggled).toEqual([{ path: 'notes', folder: true }]);
		expect(await mark('notes').boundingBox()).toEqual(before);
		// the card shows again under the pointer, in the mark's new words
		await expect(page.getByRole('tooltip')).toContainText('Agents may not write anything in notes. Click to let them.');
		await page.getByRole('button', { name: '▸ notes' }).click();
		await mark('notes/a.md').hover();
		await expect(page.getByRole('tooltip')).toContainText('/notes/ keeps them out, as Settings › Agents lists it');
		await mark('notes/a.md').click({ force: true });
		expect(toggled).toHaveLength(1);
		await mark('quilt.toml').hover();
		await expect(page.getByRole('tooltip')).toContainText('No agent writes quilt.toml');
	});
}
