import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The Library against a stand-in for `loom serve` (`stand-in.ts`): its own tabs, the list of works leftmost; the list as a reference manager has it, filtered from the column, searched and sorted; a work in a tab of its own, read in Docs' reader, its digest marks off until View ▾ turns them on; a mark opening the result's page beside its place, which asks whether loom's copy matches the paper only of a node an agent transcribed, follows a use in place and confirms in place; and the digest menu, whose acts complete where they were asked. No control but the view names changes view.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const SMITH = { id: 'q-0001-ref', key: 'Smi24', title: 'Widgets and their {B}ounds', authors: 'Smith, Jane', year: '2024', arxiv: '', pdf: `sha256:${'a'.repeat(64)}`, tex: true, results: 2, stubs: 0, proofs: 0, digested: '2026-12-04T10:00:00+00:00' };
const OKAFOR = { id: 'q-0010-ref', key: 'Oka22', title: 'Gadget towers', authors: 'Okafor, Ngozi and Ravel, B. and Halberd, C.', year: '2022', arxiv: '2209.01234', pdf: null, tex: false, results: 2, stubs: 2, proofs: 0, digested: null };
const KOVAC = { id: 'q-0020-ref', key: 'Kov12', title: 'Graded quivers', authors: 'Kova{\\v{c}}, Ana', year: '2012', arxiv: '', pdf: null, tex: false, results: 0, stubs: 0, proofs: 0, digested: null };
/** A work Smith 2024's own bibliography named when it was digested, titled by the reference as that paper printed it. */
const BF = { ...KOVAC, id: 'q-0030-ref', key: 'bf', title: 'K. Behrend, B. Fantechi, The intrinsic normal cone. Invent. Math. \\textbf{127} (1997)', authors: '', year: '', cited_by_work: true };
const brief = (id: string, head: string, number: string, work = SMITH.id, stub = false) => ({ id, head, stub, work, number });
const DEF = { ...brief('q-0002', 'Definition 1.1 of Smi24', '1.1'), taxon: 'definition', title: 'Widget', label: 'def:w', pages: '1', proofs: [], matches: 'extracted', lean: 'unconfirmed', start: { page: 1, x: 72, y: 600 }, stop: { page: 1, x: 300, y: 570 } };
const LEMMA = { ...brief('q-0003', 'Lemma 1.2 of Smi24', '1.2'), taxon: 'lemma', title: '', label: 'lem:b', pages: '2', proofs: [], matches: 'unconfirmed', lean: 'unconfirmed', start: { page: 2, x: 72, y: 600 }, stop: { page: 2, x: 300, y: 560 } };

/** The stand-in's library: what each read answers and what each POST did, a confirmation of the lemma and a digest of Okafor 2022 changing what it answers after. */
async function shelve(page: Page) {
	const posted: { path: string; body: unknown }[] = [];
	const state = { confirmed: false, digested: false };
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/library', (route: Route) =>
		route.fulfill({ json: { works: [SMITH, state.digested ? { ...OKAFOR, tex: true, stubs: 0 } : OKAFOR, KOVAC, BF], cited: [SMITH.id, OKAFOR.id], fetch: true, tasks: [], problems: [] } })
	);
	await page.route('**/api/library/work?*', (route: Route) => {
		const id = new URL(route.request().url()).searchParams.get('id');
		if (id === SMITH.id) return route.fulfill({ json: { ...SMITH, entry: '@article{Smi24}', nodes: [DEF, { ...LEMMA, matches: state.confirmed ? 'confirmed' : 'unconfirmed' }], block, waiting: {} } });
		return route.fulfill({ json: { ...OKAFOR, entry: '', nodes: [], block: null, waiting: {} } });
	});
	await page.route('**/api/library/pdf?*', (route: Route) => route.fulfill({ body: pdf(['Definition 1.1 Widget', 'Lemma 1.2 bounded']), contentType: 'application/pdf' }));
	await page.route('**/api/library/node?*', (route: Route) => {
		const id = new URL(route.request().url()).searchParams.get('id');
		const said = (state: string) => ({ state, id: state === 'confirmed' ? 'nc-aaaaaaaa' : null, changed: [], time: state === 'confirmed' ? '2026-12-05T09:00:00+00:00' : null, lean: [] });
		const common = { kind: 'statement', hash: 'sha256:0', macros: { id: 'q-0001-macros', body: '\\newcommand{\\Wid}{\\mathcal{W}}' } };
		if (id === DEF.id) return route.fulfill({ json: { ...brief(DEF.id, DEF.head, '1.1'), ...common, header: { taxon: 'definition', number: '1.1', title: 'Widget', source: SMITH.id, pages: '1' }, body: 'A \\emph{widget} is a compact set $W \\subset \\Wid$.\n\\[\\xymatrix{W \\ar[r] & V}\\]\n', made: 'extracted', neighbours: { uses: [], 'used by': [brief(LEMMA.id, LEMMA.head, '1.2')], proofs: [] }, confirmations: { matches: said('extracted'), lean: said('unconfirmed') } } });
		return route.fulfill({ json: { ...brief(LEMMA.id, LEMMA.head, '1.2'), ...common, header: { taxon: 'lemma', number: '1.2', source: SMITH.id, pages: '2' }, body: 'Every widget (Definition~\\ref{q-0002}) is bounded.\n', made: 'transcribed', neighbours: { uses: [brief(DEF.id, DEF.head, '1.1')], 'used by': [], proofs: [] }, confirmations: { matches: said(state.confirmed ? 'confirmed' : 'unconfirmed'), lean: said('unconfirmed') } } });
	});
	await page.route('**/api/library/*', async (route: Route) => {
		if (route.request().method() !== 'POST') return route.fallback();
		const path = new URL(route.request().url()).pathname;
		posted.push({ path, body: route.request().postDataJSON() });
		if (path.endsWith('/confirm')) return (state.confirmed = true), route.fulfill({ status: 201, json: { id: 'nc-aaaaaaaa' } });
		if (path.endsWith('/digest')) return (state.digested = true), route.fulfill({ json: { written: ['q-0011', 'q-0012', 'q-0010-macros'], waiting: { 'Theorem 4.1': 'it uses a pointer loom cannot read' } } });
		if (path.endsWith('/ask')) return route.fulfill({ status: 409, json: { error: 'asked', message: 'an agent is asked this already' } });
		return route.fulfill({ status: 404, json: { error: 'no-such-path' } });
	});
	return { posted, state };
}

const views = (page: Page) => page.getByRole('navigation', { name: 'Views' });
const current = (page: Page) => views(page).locator('[aria-current="page"]').textContent();
const library = (page: Page) => page.getByRole('region', { name: 'Library' });
const titles = (page: Page) => library(page).locator('tbody td.title').allTextContents();

async function open(page: Page, width: number) {
	await page.setViewportSize({ width, height: 900 });
	await serve(page, { 1: pdf(['one', 'two']) });
	const stand = await shelve(page);
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	if (width < 1000) await page.getByRole('button', { name: 'Show the column' }).click();
	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	await expect(library(page).locator('tbody tr')).toHaveCount(3);
	return stand;
}

for (const width of [1440, 720]) {
	test(`at ${width} wide the works are listed as a reference manager lists them, filtered, searched and sorted, and one opens in a tab of its own with its marks off`, async ({ page }) => {
		await open(page, width);
		const tabs = library(page).getByRole('tablist');
		await expect(tabs.getByRole('tab').first()).toHaveText('Works');
		expect(await titles(page)).toEqual(['Gadget towers', 'Graded quivers', 'Widgets and their Bounds']);
		await expect(library(page).locator('tbody tr').first()).toContainText('Okafor et al.');
		await expect(library(page).locator('tbody tr').nth(1)).toContainText('Kovač');

		const column = page.getByRole('region', { name: 'Works' });
		await column.getByRole('button', { name: /Cited in your document/ }).click();
		expect(await titles(page)).toEqual(['Gadget towers', 'Widgets and their Bounds']);
		await column.getByRole('button', { name: /No PDF or source/ }).hover();
		await expect(page.getByRole('tooltip')).toContainText('only the entry');
		// what a digested work's bibliography named stands apart from the person's own
		await column.getByRole('button', { name: 'Cited by works you digested 1' }).click();
		expect(await titles(page)).toEqual(['K. Behrend, B. Fantechi, The intrinsic normal cone. Invent. Math. 127 (1997)']);
		await column.getByRole('button', { name: /Your works/ }).click();
		await library(page).getByRole('searchbox').fill('smith');
		expect(await titles(page)).toEqual(['Widgets and their Bounds']);
		await library(page).getByRole('searchbox').fill('');
		await library(page).getByRole('button', { name: 'Title' }).click();
		expect(await titles(page)).toEqual(['Widgets and their Bounds', 'Graded quivers', 'Gadget towers']);
		// a narrow pane leaves out the year and how far each is digested, keeping the title wide
		await expect(library(page).getByRole('button', { name: 'Year' })).toBeVisible({ visible: width > 1000 });
		await library(page).getByRole('button', { name: 'Authors' }).click();
		expect(await titles(page)).toEqual(['Graded quivers', 'Gadget towers', 'Widgets and their Bounds']);

		await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
		await expect(tabs.getByRole('tab', { name: 'Smith 2024' })).toHaveAttribute('aria-selected', 'true');
		const work = library(page).locator('.tabbed:not(.away)');
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		await expect(work.locator('.digest')).toHaveCount(0);
		// the column holds the work and its results, each with its mark
		const results = page.getByRole('region', { name: 'Widgets and their Bounds' });
		await expect(results).toContainText('Smith · 2024 · PDF and TeX source');
		await expect(results.locator('.results button')).toHaveText(['1.1definition · Widget', '1.2lemma']);
		await expect(results.locator('.status-mark')).toHaveClass([/matches/, /compare/]);
		expect(await current(page)).toBe('Library');
		await tabs.getByRole('button', { name: 'Close Smith 2024' }).click();
		await expect(tabs.getByRole('tab')).toHaveCount(1);
		await expect(tabs.getByRole('tab', { name: 'Works' })).toHaveAttribute('aria-selected', 'true');
	});
}

test('the digest marks, turned on from View ▾, open a result’s page beside its place, which asks to compare only a transcription and follows a use in place', async ({ page }) => {
	const { posted } = await open(page, 1440);
	await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
	const work = library(page).locator('.tabbed:not(.away)');
	await expect(work.locator('.sheet .page')).toHaveCount(2);
	await work.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Show digest marks' }).click();
	const marks = work.locator('.digest');
	await expect(marks).toHaveCount(2);
	await expect(marks).toHaveText(['1.1', '1.2']);
	await expect(marks.locator('.status-mark')).toHaveClass([/matches/, /compare/]);
	// a mark stands in the margin left of the statement, level with its head
	const pageBox = (await work.locator('.page[data-page="1"]').boundingBox())!;
	const markBox = (await marks.first().boundingBox())!;
	expect(markBox.x + markBox.width).toBeLessThan(pageBox.x + 72 * (pageBox.width / 612));
	await marks.first().hover();
	await expect(page.getByRole('tooltip')).toContainText('Definition 1.1: matches the paper. Click to open its page.');

	await marks.first().click();
	const card = work.locator('.node-card');
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Definition 1.1 Widget');
	await expect(card).toContainText('Smith 2024 · page 1 · extracted exactly from its TeX source');
	await expect(card).not.toContainText('Does loom’s copy match the paper?');
	// rendered with its paper's own macros, a diagram the browser cannot draw said in words, and nowhere over the statement it is about
	await expect(card.locator('.statement mjx-container')).toHaveCount(1);
	await expect(card.locator('.statement mjx-container [data-mjx-error]')).toHaveCount(0);
	await expect(card.locator('.statement .diagram')).toHaveText('[a diagram: the page shows it drawn, and Plain its source]');
	const cardBox = (await card.boundingBox())!;
	expect(cardBox.y).toBeGreaterThan(markBox.y);
	await card.getByRole('button', { name: 'Plain' }).click();
	await expect(card.locator('pre.statement')).toContainText('\\Wid');

	// a use opens in place, in this card, with the way back
	await card.getByRole('button', { name: 'Lemma 1.2' }).click();
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Lemma 1.2');
	await expect(card).toContainText('transcribed by an agent from its pages');
	await card.getByRole('button', { name: 'Rendered' }).click();
	await expect(card.locator('.statement')).toContainText('Every widget (Definition 1.1) is bounded.');
	expect((await card.boundingBox())!.y).toBeCloseTo(cardBox.y, 0);
	await card.getByRole('button', { name: 'Yes, it matches' }).click();
	await expect(card).toContainText('You confirmed it matches the paper on 2026-12-05.');
	expect(posted).toEqual([{ path: '/api/library/confirm', body: { node: LEMMA.id, kind: 'matches' } }]);
	await card.getByRole('button', { name: /Back to Definition 1.1/ }).click();
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Definition 1.1 Widget');
	await page.keyboard.press('Escape');
	await expect(card).toHaveCount(0);
	// a result chosen in the column is brought into view with its page open, its mark beside it with the marks off
	await work.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Hide digest marks' }).click();
	await expect(marks).toHaveCount(0);
	await page.getByRole('region', { name: 'Widgets and their Bounds' }).locator('.results button').nth(1).click();
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Lemma 1.2');
	await expect(marks).toHaveText(['1.2']);
	expect(await current(page)).toBe('Library');
});

test('the digest menu says who does the work, greys what cannot be done with its reason, and each act completes where it was asked', async ({ page }) => {
	const { posted } = await open(page, 1440);
	const row = library(page).locator('tbody tr').filter({ hasText: 'Gadget towers' });
	await row.getByRole('button', { name: 'digest…' }).click();
	const menu = page.getByRole('menu', { name: 'digest…' });
	await expect(menu.getByRole('menuitem')).toHaveText(['what my document uses (2)', 'the whole work', 'fetch its TeX source from arXiv', 'ask an agent to digest it', 'ask an agent to read the 2 results not read']);
	await expect(menu).toContainText('Loom first fetches its TeX source from arXiv (arXiv 2209.01234), then reads each result exactly.');
	await menu.getByRole('menuitem', { name: 'what my document uses (2)' }).click();
	await expect(row.getByRole('status')).toHaveText('Read 2 results exactly from its TeX source. Not read: Theorem 4.1.');
	expect(posted).toEqual([{ path: '/api/library/digest', body: { work: OKAFOR.id, scope: 'used' } }]);
	await expect(row).toContainText('2 results');
	expect(await current(page)).toBe('Library');

	const kovac = library(page).locator('tbody tr').filter({ hasText: 'Graded quivers' });
	await kovac.getByRole('button', { name: 'digest…' }).click();
	await expect(menu.getByRole('menuitem', { name: 'the whole work' })).toHaveAttribute('aria-disabled', 'true');
	await menu.getByRole('menuitem', { name: 'the whole work' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('only an agent can digest it');
	await menu.getByRole('menuitem', { name: 'the whole work' }).click({ force: true });
	await expect(menu).toBeVisible();
	await menu.getByRole('menuitem', { name: 'ask an agent to digest it' }).click();
	await expect(kovac.getByRole('status')).toHaveText('An agent is asked this already.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/ask', body: { kind: 'digest', work: KOVAC.id } });

	// by the window's foot the menu opens above its row, whole
	await page.setViewportSize({ width: 1440, height: 330 });
	const last = library(page).locator('tbody tr').filter({ hasText: 'Widgets' });
	await last.getByRole('button', { name: 'digest…' }).click({ force: true });
	const box = (await menu.boundingBox())!;
	expect(box.y + box.height).toBeLessThanOrEqual((await last.boundingBox())!.y + 1);
});

test('a library task waits in Review under Waiting for an agent, naming its work as the Library does, and Drop takes it back there', async ({ page }) => {
	await serve(page, { 1: pdf(['one']) });
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], confirmations: [], problems: [] } }));
	const task = { kind: 'task', id: 't-aaaaaaaa', state: 'open', asks: 'stubs', work: { id: OKAFOR.id, key: 'Oka22', title: 'Gadget {T}owers', author: OKAFOR.authors, year: '2022' }, by: 'person', time: '2026-12-05T09:00:00+00:00', head: '', text: '', span: null, file: '', lines: null, at: null, place: -1 };
	let items = [task];
	const dropped: unknown[] = [];
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdf: 1, items, decided: [] } }));
	await page.route('**/api/drop', (route: Route) => (dropped.push(route.request().postDataJSON()), (items = []), route.fulfill({ json: {} })));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await views(page).getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Waiting for an agent/ }).click();
	const row = page.locator('.item[data-id="t-aaaaaaaa"]');
	await expect(row).toContainText('Left for an agent: read its cited results');
	await expect(row).toContainText('Okafor et al. 2022');
	await expect(row).toContainText('Gadget Towers');
	await expect(page.getByRole('region', { name: 'Review' })).toContainText('Waiting for an agent: 1 work to read.');
	await row.getByRole('button', { name: 'Drop' }).click();
	expect(dropped).toEqual([{ id: 't-aaaaaaaa' }]);
	await expect(row).toContainText('Taken back from the agent.');
	await expect(row).toContainText('Okafor et al. 2022');
	expect(await current(page)).toBe('Review');
});
