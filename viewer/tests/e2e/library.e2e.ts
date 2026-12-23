import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// The Library against a stand-in for `loom serve` (`stand-in.ts`): its own tabs, the list of works leftmost and kept open across a reload; the list as a reference manager has it, with what loom holds of each, filtered from the column, searched and sorted, its rows holding still until sorted again, a work only a digested work cites left out of it until given a PDF and opened from a result's Uses; a work in a tab of its own, read in Docs' reader, its digest marks off until View ▾ turns them on; a mark opening the result's page beside its place and inside the window, which asks whether loom's copy matches the paper only of a node an agent transcribed, follows a use in place, says where the document cites it and confirms in place; the digest menu, whose acts complete in place and leave one message in the column; and a work given its PDF by a drop from the Finder or from the quilt's own. No control but the view names changes view.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const SMITH = { removable: false, removal_reason: 'cited', id: 'q-0001-ref', key: 'Smi24', title: 'Widgets and their {B}ounds', authors: 'Smith, Jane', year: '2024', arxiv: '', pdf: `sha256:${'a'.repeat(64)}`, tex: true, results: 3, stubs: 0, cited_unread: 0, proofs: 0, digested: '2026-12-04T10:00:00+00:00' };
const OKAFOR = { id: 'q-0010-ref', key: 'Oka22', title: 'Gadget towers', authors: 'Okafor, Ngozi and Ravel, B. and Halberd, C.', year: '2022', arxiv: '2209.01234', pdf: null, tex: false, results: 2, stubs: 2, cited_unread: 2, proofs: 0, digested: null };
const KOVAC = { id: 'q-0020-ref', key: 'Kov12', title: 'Graded quivers', authors: 'Kova{\\v{c}}, Ana', year: '2012', arxiv: '', pdf: null, tex: false, results: 0, stubs: 0, cited_unread: 0, proofs: 0, digested: null };
/** A work Smith 2024's own bibliography named when it was digested, titled by the reference as that paper printed it, which its Theorem 1.3 cites. */
const BF = { ...KOVAC, id: 'q-0030-ref', key: 'bf', title: 'K. Behrend, B. Fantechi, The intrinsic normal cone. Invent. Math. \\textbf{127} (1997)', authors: '', year: '', cited_by_work: true };
const brief = (id: string, head: string, number: string, work = SMITH.id, stub = false) => ({ id, head, stub, work, number });
const DEF = { ...brief('q-0002', 'Definition 1.1 of Smi24', '1.1'), taxon: 'definition', title: 'Widget', label: 'def:w', pages: '1', proofs: [], matches: 'extracted', lean: 'unconfirmed', start: { page: 1, x: 72, y: 600 }, stop: { page: 1, x: 300, y: 570 } };
const LEMMA = { ...brief('q-0003', 'Lemma 1.2 of Smi24', '1.2'), taxon: 'lemma', title: '', label: 'lem:b', pages: '2', proofs: [], matches: 'unconfirmed', lean: 'unconfirmed', start: { page: 2, x: 72, y: 600 }, stop: { page: 2, x: 300, y: 560 } };
/** A result longer than the window: from the head of page 1 to the foot of page 2. */
const LONG = { ...brief('q-0004', 'Theorem 1.3 of Smi24', '1.3'), taxon: 'theorem', title: '', label: 'thm:l', pages: '1-2', proofs: [], matches: 'extracted', lean: 'unconfirmed', start: { page: 1, x: 72, y: 700 }, stop: { page: 2, x: 300, y: 90 } };
/** Okafor 2022's results: two cited and not read before a digest, four read after it. */
const OK = (n: string, head: string, stub: boolean) => ({ ...brief(n, `${head} of Oka22`, head.split(' ')[1], OKAFOR.id, stub), taxon: head.split(' ')[0].toLowerCase(), title: '', label: '', pages: '', proofs: [], matches: stub ? undefined : 'extracted' });
const OK_BEFORE = [OK('q-0011', 'Lemma 2.1', true), OK('q-0012', 'Theorem 2.3', true)];
const OK_AFTER = [OK('q-0011', 'Lemma 2.1', false), OK('q-0012', 'Theorem 2.3', false), OK('q-0013', 'Definition 1.1', false), OK('q-0014', 'Lemma 1.2', false)];
/** The quilt's files: its document and one PDF of its own, which a work can be given. */
const LISTING = { quilt: 'paper', files: [{ path: 'draft.tex', opens: 'document' }, { path: 'papers/kovac.pdf', opens: 'pdf' }] };

/** The stand-in's library: what each read answers and what each POST did, a confirmation of the lemma and a digest of Okafor 2022 changing what it answers after. */
async function shelve(page: Page) {
	const posted: { path: string; body: unknown }[] = [];
	const state = { confirmed: false, digested: false, okaforPdf: false, bfPdf: false };
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/library', (route: Route) =>
		route.fulfill({ json: { works: [SMITH, { ...OKAFOR, ...(state.digested ? { tex: true, results: 4, stubs: 0, cited_unread: 0 } : {}), pdf: state.okaforPdf ? `sha256:${'c'.repeat(64)}` : null }, KOVAC, { ...BF, pdf: state.bfPdf ? `sha256:${'d'.repeat(64)}` : null }], cited: [SMITH.id, OKAFOR.id], fetch: true, tasks: [], problems: [] } })
	);
	await page.route('**/api/library/work?*', (route: Route) => {
		const id = new URL(route.request().url()).searchParams.get('id');
		if (id === SMITH.id) return route.fulfill({ json: { ...SMITH, entry: '@article{Smi24}', nodes: [DEF, { ...LEMMA, matches: state.confirmed ? 'confirmed' : 'unconfirmed' }, LONG], block, waiting: {} } });
		if (id === KOVAC.id) return route.fulfill({ json: { ...KOVAC, entry: '', nodes: [], block: null, waiting: {} } });
		if (id === BF.id) return route.fulfill({ json: { ...BF, pdf: state.bfPdf ? `sha256:${'d'.repeat(64)}` : null, entry: '', nodes: [], block: null, waiting: {} } });
		return route.fulfill({ json: { ...OKAFOR, pdf: state.okaforPdf ? `sha256:${'c'.repeat(64)}` : null, entry: '', nodes: state.digested ? OK_AFTER : OK_BEFORE, block: null, waiting: {} } });
	});
	await page.route('**/api/library/pdf?*', (route: Route) => route.fulfill({ body: pdf(['Definition 1.1 Widget', 'Lemma 1.2 bounded']), contentType: 'application/pdf' }));
	await page.route('**/api/library/node?*', (route: Route) => {
		const id = new URL(route.request().url()).searchParams.get('id');
		const said = (state: string) => ({ state, id: state === 'confirmed' ? 'nc-aaaaaaaa' : null, changed: [], time: state === 'confirmed' ? '2026-12-05T09:00:00+00:00' : null, lean: [] });
		const common = { kind: 'statement', hash: 'sha256:0', macros: { id: 'q-0001-macros', body: '\\newcommand{\\Wid}{\\mathcal{W}}' } };
		if (id === DEF.id) return route.fulfill({ json: { ...brief(DEF.id, DEF.head, '1.1'), ...common, header: { taxon: 'definition', number: '1.1', title: 'Widget', source: SMITH.id, pages: '1' }, body: 'A \\emph{widget} is a compact set $W \\subset \\Wid$.\n\\[\\xymatrix{W \\ar[r] & V}\\]\n', made: 'extracted', neighbours: { uses: [], 'used by': [brief(LEMMA.id, LEMMA.head, '1.2')], proofs: [] }, confirmations: { matches: said('extracted'), lean: said('unconfirmed') } } });
		if (id === 'q-0011') return route.fulfill({ json: { ...brief('q-0011', 'Lemma 2.1 of Oka22', '2.1', OKAFOR.id, !state.digested), ...common, header: { taxon: 'lemma', number: '2.1', source: OKAFOR.id }, body: '', made: 'stub', neighbours: { uses: [], 'used by': [], proofs: [] }, confirmations: {} } });
		if (id === LONG.id) return route.fulfill({ json: { ...brief(LONG.id, LONG.head, '1.3'), ...common, header: { taxon: 'theorem', number: '1.3', source: SMITH.id, pages: '1-2' }, body: 'Every widget is bounded.\n', made: 'extracted', neighbours: { uses: [], 'used by': [], proofs: [] }, confirmations: { matches: said('extracted'), lean: said('unconfirmed') } } });
		return route.fulfill({ json: { ...brief(LEMMA.id, LEMMA.head, '1.2'), ...common, header: { taxon: 'lemma', number: '1.2', source: SMITH.id, pages: '2' }, body: 'Every widget (Definition~\\ref{q-0002}) is bounded.\\\\ So is its closure,\\ indeed.\n', made: 'transcribed', neighbours: { uses: [brief(DEF.id, DEF.head, '1.1')], 'used by': [], proofs: [] }, confirmations: { matches: said(state.confirmed ? 'confirmed' : 'unconfirmed'), lean: said('unconfirmed') } } });
	});
	await page.route('**/api/library/rests', (route: Route) => route.fulfill({ json: { rests: [{ ...brief(LEMMA.id, LEMMA.head, '1.2'), file: 'main.tex', line: 42, within: { result: 'Theorem 3.4', note: '(Obstruction theory for $X$)', proof: true } }] } }));
	await page.route('**/api/library/*', async (route: Route) => {
		if (route.request().method() !== 'POST') return route.fallback();
		const url = new URL(route.request().url());
		const path = url.pathname;
		if (path.endsWith('/drop')) {
			const bytes = route.request().postDataBuffer()?.toString('latin1') ?? '';
			posted.push({ path, body: { work: url.searchParams.get('work'), bytes, ...(url.searchParams.get('replace') ? { replace: true } : {}) } });
			// Smith 2024's marks stand on the PDF its source compiled: another one waits for Replace
			if (url.searchParams.get('work') === SMITH.id && !url.searchParams.get('replace')) return route.fulfill({ status: 409, json: { error: 'unplaces', message: 'its marks stand on it' } });
			if (bytes.startsWith('%PDF-')) return route.fulfill({ json: { hash: `sha256:${'b'.repeat(64)}`, was: url.searchParams.get('work') === SMITH.id ? SMITH.pdf : null } });
			return route.fulfill({ status: 409, json: { error: 'not-pdf', message: 'this file is no PDF' } });
		}
		posted.push({ path, body: route.request().postDataJSON() });
		if (path.endsWith('/attach')) return (state.okaforPdf ||= (route.request().postDataJSON() as { work: string }).work === OKAFOR.id), (state.bfPdf ||= (route.request().postDataJSON() as { work: string }).work === BF.id), route.fulfill({ json: { hash: `sha256:${'c'.repeat(64)}`, was: null } });
		if (path.endsWith('/restore')) return route.fulfill({ json: { hash: SMITH.pdf, was: `sha256:${'b'.repeat(64)}` } });
		if (path.endsWith('/confirm')) return (state.confirmed = true), route.fulfill({ status: 201, json: { id: 'nc-aaaaaaaa' } });
		if (path.endsWith('/digest')) return (state.digested = true), route.fulfill({ json: { written: ['q-0011', 'q-0012', 'q-0013', 'q-0010-macros'], waiting: { 'Theorem 4.1': 'it uses a pointer loom cannot read' } } });
		if (path.endsWith('/ask')) return route.fulfill({ status: 409, json: { error: 'asked', message: 'an agent is asked this already' } });
		return route.fulfill({ status: 404, json: { error: 'no-such-path' } });
	});
	return { posted, state };
}

const views = (page: Page) => page.getByRole('navigation', { name: 'Views' });
const current = (page: Page) => views(page).locator('[aria-current="page"]').textContent();
const library = (page: Page) => page.getByRole('region', { name: 'Library' });
const titles = (page: Page) => library(page).locator('tbody td.title').allTextContents();
const said = (page: Page) => page.locator('.said[role="status"]');

async function open(page: Page, width: number) {
	await page.setViewportSize({ width, height: 900 });
	await serve(page, { 1: pdf(['one', 'two']) }, {}, new Set(), LISTING);
	const stand = await shelve(page);
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	if (width < 1000) await page.getByRole('button', { name: 'Show the column' }).click();
	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	await expect(library(page).locator('tbody tr')).toHaveCount(3);
	return stand;
}

/** Drag a file named `name` holding `text` from outside the browser, as from the Finder, and drop it on `target`. */
async function dropFile(page: Page, target: ReturnType<Page['locator']>, name: string, text: string) {
	const dataTransfer = await page.evaluateHandle(([n, t]) => {
		const d = new DataTransfer();
		d.items.add(new File([t], n, { type: 'application/pdf' }));
		return d;
	}, [name, text]);
	await target.dispatchEvent('dragover', { dataTransfer });
	await target.dispatchEvent('drop', { dataTransfer });
}

for (const width of [1440, 720]) {
	test(`at ${width} wide the works are listed as a reference manager lists them, filtered, searched and sorted, and one opens in a tab of its own with its marks off, kept open across a reload`, async ({ page }) => {
		await open(page, width);
		const tabs = library(page).getByRole('tablist');
		await expect(tabs.getByRole('tab').first()).toHaveText('Works');
		expect(await titles(page)).toEqual(['Gadget towers', 'Graded quivers', 'Widgets and their Bounds']);
		// what loom holds of each is a quiet column of its own, as Zotero shows attachments, and the authors where the pane is wide enough
		if (width > 1000) await expect(library(page).locator('tbody tr').last()).toContainText('PDF · TeX');
		if (width > 1000) await expect(library(page).locator('tbody tr').first()).toContainText('Okafor et al.');
		// the list is never wider than its pane, and each header stands on one line
		expect(await library(page).locator('.works').evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
		expect(await library(page).locator('th button:visible').evaluateAll((bs) => bs.every((b) => b.getBoundingClientRect().height < 22))).toBe(true);

		const column = page.getByRole('region', { name: 'Works' });
		await expect(column.getByRole('button')).toHaveText(['Your works3', 'Cited in this quilt2', 'With a PDF or source1']);
		// add works… stands beside the search, on its line and within the pane, and nowhere else
		const add = page.getByRole('button', { name: 'add works…' });
		await expect(add).toHaveCount(1);
		const [field, button] = [(await library(page).getByRole('searchbox').boundingBox())!, (await add.boundingBox())!];
		expect(button.y).toBe(field.y);
		expect(button.height).toBe(field.height);
		expect(button.x).toBeGreaterThan(field.x + field.width);
		await column.getByRole('button', { name: /Cited in this quilt/ }).click();
		expect(await titles(page)).toEqual(['Gadget towers', 'Widgets and their Bounds']);
		await column.getByRole('button', { name: /With a PDF or source/ }).hover();
		await expect(page.getByRole('tooltip')).toContainText('loom keeps a PDF or a TeX source of');
		await column.getByRole('button', { name: /With a PDF or source/ }).click();
		expect(await titles(page)).toEqual(['Widgets and their Bounds']);
		await column.getByRole('button', { name: /Your works/ }).click();
		await library(page).getByRole('searchbox').fill('smith');
		expect(await titles(page)).toEqual(['Widgets and their Bounds']);
		await library(page).getByRole('searchbox').fill('');
		await library(page).getByRole('button', { name: 'Title' }).click();
		expect(await titles(page)).toEqual(['Widgets and their Bounds', 'Graded quivers', 'Gadget towers']);
		// a narrow pane leaves out the year, keeping the title and how far each is digested
		await expect(library(page).getByRole('button', { name: 'Year' })).toBeVisible({ visible: width > 1000 });
		await library(page).getByRole('button', { name: 'Digested' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('knows of and has not read yet');
		await library(page).getByRole('button', { name: 'Digested' }).click();
		expect(await titles(page)).toEqual(['Graded quivers', 'Gadget towers', 'Widgets and their Bounds']);

		await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
		await expect(tabs.getByRole('tab', { name: 'Smith 2024' })).toHaveAttribute('aria-selected', 'true');
		const work = library(page).locator('.tabbed:not(.away)');
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		await expect(work.locator('.digest')).toHaveCount(0);
		await work.locator('.reader').evaluate((el) => (el.scrollTop = el.scrollHeight));
		await expect(work.getByRole('textbox', { name: 'Page' })).toHaveValue('2');
		await page.waitForTimeout(600);
		// the column holds the work and its results, each with its mark
		const results = page.getByRole('region', { name: 'Widgets and their Bounds' });
		await expect(results).toContainText('Smith · 2024 · PDF and TeX source');
		await expect(results.locator('.results button')).toHaveText(['1.1definition · Widget', '1.2lemma', '1.3theorem']);
		await expect(results.locator('.status-mark')).toHaveClass([/matches/, /compare/, /matches/]);
		expect(await current(page)).toBe('Library');

		// a reload finds the same work open in its tab
		await page.reload();
		await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
		await views(page).getByRole('button', { name: 'Library', exact: true }).click();
		await expect(tabs.getByRole('tab', { name: 'Smith 2024' })).toHaveAttribute('aria-selected', 'true');
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		// at the place it was read, and the list sorted as it was
		await expect(work.getByRole('textbox', { name: 'Page' })).toHaveValue('2');
		await library(page).getByRole('tab', { name: 'Works' }).click();
		expect(await titles(page)).toEqual(['Graded quivers', 'Gadget towers', 'Widgets and their Bounds']);
		await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
		await tabs.getByRole('button', { name: 'Close Smith 2024' }).click();
		await expect(tabs.getByRole('tab')).toHaveCount(1);
		await expect(tabs.getByRole('tab', { name: 'Works' })).toHaveAttribute('aria-selected', 'true');
	});
}

test('a work only a digested work cites is left out of the list, its counts and its search, opens in a tab of its own from a result’s Uses, and joins the list once given a PDF', async ({ page }) => {
	const { posted } = await open(page, 1440);
	const bf = 'K. Behrend, B. Fantechi, The intrinsic normal cone. Invent. Math. 127 (1997)';
	await page.route('**/api/library/node?*', (route: Route) => {
		if (new URL(route.request().url()).searchParams.get('id') !== LONG.id) return route.fallback();
		return route.fulfill({ json: { ...brief(LONG.id, LONG.head, '1.3'), kind: 'statement', hash: 'sha256:0', macros: null, header: { taxon: 'theorem', number: '1.3', source: SMITH.id, pages: '1-2' }, body: `Every widget is bounded \\cite{${BF.id}}.\n`, made: 'extracted', neighbours: { uses: [brief(BF.id, 'bf', '', BF.id)], 'used by': [], proofs: [] }, confirmations: {} } });
	});

	// not in the list under any filter, counted nowhere, and not found by its words
	const column = page.getByRole('region', { name: 'Works' });
	await expect(column.getByRole('button')).toHaveText(['Your works3', 'Cited in this quilt2', 'With a PDF or source1']);
	await expect(library(page).locator('tbody')).not.toContainText('Behrend');
	await library(page).getByRole('searchbox').fill('behrend');
	await expect(library(page).locator('tbody tr')).toHaveCount(0);
	await expect(library(page)).toContainText('No work matches.');
	await library(page).getByRole('searchbox').fill('');

	// Smith 2024's Theorem 1.3 uses it: its page names it, and opens it in a tab of its own
	await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
	await page.getByRole('region', { name: 'Widgets and their Bounds' }).locator('.results button').nth(2).click();
	const card = library(page).locator('.tabbed:not(.away) .node-card');
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Theorem 1.3');
	await card.getByRole('button', { name: bf }).click();
	const tabs = library(page).getByRole('tablist');
	await expect(tabs.getByRole('tab', { name: bf })).toHaveAttribute('aria-selected', 'true');
	await expect(page.getByRole('region', { name: bf })).toContainText('entry only');
	const work = library(page).locator('.tabbed:not(.away)');
	await expect(work).toContainText('Loom holds no PDF of this work.');
	await work.getByRole('button', { name: 'papers/kovac.pdf' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('A PDF dropped from the Finder on its tab does the same.');
	// its column and its tab's close say only what holds of a work the list leaves out, which the document cannot cite
	await expect(page.getByRole('region', { name: bf })).toContainText(/Loom holds none of its results yet\. Digest it\.$/);
	await tabs.getByRole('button', { name: `Close ${bf}` }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Close this work’s tab; it opens again from a result’s Uses.');
	expect(await current(page)).toBe('Library');

	// given a PDF, it is the person's: in the list and its counts
	await work.getByRole('button', { name: 'papers/kovac.pdf' }).click();
	expect(posted.at(-1)).toEqual({ path: '/api/library/attach', body: { work: BF.id, path: 'papers/kovac.pdf', replace: false } });
	await library(page).getByRole('tab', { name: 'Works' }).click();
	await expect(column.getByRole('button')).toHaveText(['Your works4', 'Cited in this quilt2', 'With a PDF or source2']);
	await expect(library(page).locator('tbody tr')).toHaveCount(4);
	await expect(library(page).locator('tbody')).toContainText('Behrend');
});

test('the digest marks, turned on from View ▾, open a result’s page beside its place, which asks to compare only a transcription, follows a use in place and says where the document cites it', async ({ page }) => {
	const { posted } = await open(page, 1440);
	await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
	const work = library(page).locator('.tabbed:not(.away)');
	await expect(work.locator('.sheet .page')).toHaveCount(2);
	await work.getByRole('button', { name: 'View', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Show digest marks' }).click();
	const marks = work.locator('.digest');
	await expect(marks).toHaveCount(3);
	await expect(marks).toHaveText(['1.1', '1.2', '1.3']);
	await expect(marks.locator('.status-mark')).toHaveClass([/matches/, /compare/, /matches/]);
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

	// a use opens in place, in this card, with the way back; its line break is a line break, and where the document cites it is text
	await card.getByRole('button', { name: 'Lemma 1.2' }).click();
	await expect(card.getByRole('heading', { level: 3 })).toHaveText('Lemma 1.2');
	await expect(card).toContainText('transcribed by an agent from its pages');
	await card.getByRole('button', { name: 'Rendered' }).click();
	await expect(card.locator('.statement')).toContainText('Every widget (Definition 1.1) is bounded.');
	await expect(card.locator('.statement br')).toHaveCount(1);
	await expect(card.locator('.statement')).not.toContainText('\\');
	await expect(card.locator('.statement')).toContainText('So is its closure, indeed.');
	await expect(card.locator('.cited')).toContainText('main.tex, line 42, in the proof of Theorem 3.4 (Obstruction theory for');
	await expect(card.locator('.cited')).not.toContainText('((');
	await expect(card.locator('.cited mjx-container')).toHaveCount(1);
	await expect(card.locator('.cited a, .cited button')).toHaveCount(0);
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

for (const width of [1440, 720]) {
	test(`at ${width} wide a card under a result longer than the window stays inside the window, scrolling where it must`, async ({ page }) => {
		await open(page, width);
		await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
		const work = library(page).locator('.tabbed:not(.away)');
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		await page.getByRole('region', { name: 'Widgets and their Bounds' }).locator('.results button').nth(2).click();
		const card = work.locator('.node-card');
		await expect(card.getByRole('heading', { level: 3 })).toHaveText('Theorem 1.3');
		await expect.poll(async () => (await card.boundingBox())!.y + (await card.boundingBox())!.height).toBeLessThanOrEqual(901);
		expect((await card.boundingBox())!.y).toBeGreaterThanOrEqual(0);
	});
}

test('the digest menu says who does the work, greys what cannot be done with its reason, and each act completes in place, said once in the column, the rows holding still', async ({ page }) => {
	const { posted } = await open(page, 1440);
	await library(page).getByRole('button', { name: 'Digested' }).click();
	const order = ['Graded quivers', 'Gadget towers', 'Widgets and their Bounds'];
	expect(await titles(page)).toEqual(order);
	const row = library(page).locator('tbody tr').filter({ hasText: 'Gadget towers' });
	await row.getByRole('button', { name: 'digest…' }).click();
	const menu = page.getByRole('menu', { name: 'digest…' });
	await expect(menu.getByRole('menuitem')).toHaveText(['what this quilt cites (2)', 'the whole work', 'fetch its TeX source from arXiv', 'ask an agent to digest it', 'ask an agent to read the 2 results not read', 'give it its PDF…', 'edit details…', 'copy its BibTeX entry']);
	await menu.getByRole('menuitem', { name: 'what this quilt cites (2)' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('what their statements point at');
	await expect(menu).toContainText('Loom first fetches its TeX source from arXiv (arXiv 2209.01234), then reads each result exactly.');
	// the menu's words stay inside its box
	expect(await menu.evaluate((el) => [...el.querySelectorAll('p, button')].every((x) => x.scrollWidth <= x.clientWidth + 1))).toBe(true);
	await menu.getByRole('menuitem', { name: 'what this quilt cites (2)' }).click();
	await expect(said(page)).toHaveText('Read 4 results from Okafor et al. 2022: the 2 results this quilt cites, and 2 their statements use. Not read: Theorem 4.1.');
	expect(posted).toEqual([{ path: '/api/library/digest', body: { work: OKAFOR.id, scope: 'cited', nodes: [] } }]);
	// nothing is left of what the document cites, so the item says so
	await row.getByRole('button', { name: 'digest…' }).click();
	await expect(menu.getByRole('menuitem', { name: 'what this quilt cites (0)' })).toHaveAttribute('aria-disabled', 'true');
	await page.keyboard.press('Escape');
	await expect(row).toContainText('4 results');
	await expect(row).not.toContainText('Read from');
	// the row stays where it stood until he sorts again, and the list is never wider than its pane
	expect(await titles(page)).toEqual(order);
	expect(await library(page).locator('.works').evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
	await library(page).getByRole('button', { name: 'Digested' }).click();
	expect(await titles(page)).toEqual(['Gadget towers', 'Widgets and their Bounds', 'Graded quivers']);
	expect(await current(page)).toBe('Library');

	const kovac = library(page).locator('tbody tr').filter({ hasText: 'Graded quivers' });
	await kovac.getByRole('button', { name: 'digest…' }).click();
	await expect(menu.getByRole('menuitem', { name: 'the whole work' })).toHaveAttribute('aria-disabled', 'true');
	await menu.getByRole('menuitem', { name: 'the whole work' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('only an agent can digest it');
	await menu.getByRole('menuitem', { name: 'the whole work' }).click({ force: true });
	await expect(menu).toBeVisible();
	await menu.getByRole('menuitem', { name: 'ask an agent to digest it' }).click();
	// the next act's message takes the last one's place
	await expect(said(page)).toHaveText('An agent is asked this already.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/ask', body: { kind: 'digest', work: KOVAC.id } });
	await kovac.getByRole('button', { name: 'digest…' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Digest Kovač 2012');
	await said(page).getByRole('button', { name: 'Clear this message' }).click();
	await expect(said(page)).toHaveCount(0);

	// by the window's foot the menu opens above its row, whole
	await page.setViewportSize({ width: 1440, height: 330 });
	const last = library(page).locator('tbody tr').filter({ hasText: 'Graded quivers' });
	await last.getByRole('button', { name: 'digest…' }).click({ force: true });
	const box = (await menu.boundingBox())!;
	expect(box.y + box.height).toBeLessThanOrEqual((await last.boundingBox())!.y + 1);
});

test('a work is given its PDF by a file dropped on its row or its tab from the Finder, or one of the quilt’s own, and any other file goes to the panel that adds works', async ({ page }) => {
	const { posted } = await open(page, 1440);
	const kovac = library(page).locator('tbody tr').filter({ hasText: 'Graded quivers' });
	await dropFile(page, kovac, 'zk.pdf', '%PDF-1.5\nzk\n');
	await expect(said(page)).toContainText('Kept zk.pdf as the PDF of Kovač 2012.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/drop', body: { work: KOVAC.id, bytes: '%PDF-1.5\nzk\n' } });
	await dropFile(page, kovac, 'notes.txt', 'not a paper');
	const panel = page.getByRole('dialog', { name: 'Add works' });
	await expect(panel).toContainText('notes.txt is neither a PDF nor a .bib file.');
	await panel.getByRole('button', { name: 'Close' }).click();

	// a work with no PDF says how to give it one, in its tab, and takes one of the quilt's
	await library(page).getByRole('button', { name: 'Open Kovač 2012 in a tab of its own' }).click();
	const work = library(page).locator('.tabbed:not(.away)');
	await expect(work).toContainText('Drop its PDF here from the Finder, or give it one of the quilt’s PDFs:');
	await work.getByRole('button', { name: 'papers/kovac.pdf' }).click();
	expect(posted.at(-1)).toEqual({ path: '/api/library/attach', body: { work: KOVAC.id, path: 'papers/kovac.pdf', replace: false } });
	await expect(said(page)).toContainText('Kept kovac.pdf as the PDF of Kovač 2012.');
	await dropFile(page, library(page).getByRole('tablist').locator('.tab').filter({ hasText: 'Kovač 2012' }), 'k2.pdf', '%PDF-1.7\n');
	await expect(said(page)).toContainText('Kept k2.pdf as the PDF of Kovač 2012.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/drop', body: { work: KOVAC.id, bytes: '%PDF-1.7\n' } });

	// and from its row's menu
	await library(page).getByRole('tab', { name: 'Works' }).click();
	await kovac.getByRole('button', { name: 'digest…' }).click();
	await page.getByRole('menu', { name: 'digest…' }).getByRole('menuitem', { name: 'give it its PDF…' }).click();
	await page.getByRole('menu', { name: 'digest…' }).getByRole('menuitem', { name: 'papers/kovac.pdf' }).click();
	expect(posted.at(-1)).toEqual({ path: '/api/library/attach', body: { work: KOVAC.id, path: 'papers/kovac.pdf', replace: false } });
	expect(await current(page)).toBe('Library');
});

test('a result not read is read alone from its page, said by name, and a work whose marks stand on its PDF keeps it unless Replace is said, which Undo takes back', async ({ page }) => {
	const { posted } = await open(page, 1440);
	await library(page).getByRole('button', { name: 'Open Okafor et al. 2022 in a tab of its own' }).click();
	await page.getByRole('region', { name: 'Gadget towers' }).locator('.results button').first().click();
	const card = library(page).locator('.tabbed:not(.away) .node-card');
	await expect(card).toContainText('Not read yet: loom knows it only from a citation.');
	await card.getByRole('button', { name: 'read this result' }).click();
	expect(posted.at(-1)).toEqual({ path: '/api/library/digest', body: { work: OKAFOR.id, scope: 'chosen', nodes: ['q-0011'] } });
	await expect(said(page)).toHaveText('Read Lemma 2.1 from Okafor et al. 2022, with 3 results its statement uses. Not read: Theorem 4.1.');

	// a PDF dropped on Smith 2024, whose marks stand on the PDF its source compiled, waits for Replace; Keep keeps what it has
	await library(page).getByRole('tab', { name: 'Works' }).click();
	const smith = library(page).locator('tbody tr').filter({ hasText: 'Widgets' });
	await dropFile(page, smith, 'journal.pdf', '%PDF-1.4\n');
	await expect(said(page)).toContainText('journal.pdf would replace the PDF of Smith 2024 that its TeX source compiled, and its digest marks');
	await said(page).getByRole('button', { name: 'Keep' }).click();
	await expect(said(page)).toHaveCount(0);
	await dropFile(page, smith, 'journal.pdf', '%PDF-1.4\n');
	await said(page).getByRole('button', { name: 'Replace' }).click();
	await expect(said(page)).toContainText('Kept journal.pdf as the PDF of Smith 2024.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/drop', body: { work: SMITH.id, bytes: '%PDF-1.4\n', replace: true } });
	await said(page).getByRole('button', { name: 'Undo' }).click();
	await expect(said(page)).toHaveText('Put back the PDF Smith 2024 had.');
	expect(posted.at(-1)).toEqual({ path: '/api/library/restore', body: { work: SMITH.id, pdf: SMITH.pdf } });
});

for (const width of [1440, 720]) {
	test(`at ${width} wide the notice that a PDF carries no marks stands in a band apart from the pages, and a card never covers its result`, async ({ page }) => {
		await open(page, width);
		// Okafor 2022 given a PDF of the quilt's, on which loom places nothing
		await library(page).getByRole('button', { name: 'Open Okafor et al. 2022 in a tab of its own' }).click();
		const work = library(page).locator('.tabbed:not(.away)');
		await work.getByRole('button', { name: 'papers/kovac.pdf' }).click();
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		await work.getByRole('button', { name: 'View', exact: true }).click();
		await page.getByRole('menuitem', { name: 'Show digest marks' }).click();
		const band = work.locator('.band');
		await expect(band).toContainText('Loom marks results only on the PDF');
		await page.getByRole('region', { name: 'Gadget towers' }).locator('.results button').first().click();
		const card = work.locator('.node-card');
		await expect(card.getByRole('button', { name: 'Close' })).toBeVisible();
		expect((await card.boundingBox())!.y).toBeGreaterThanOrEqual((await band.boundingBox())!.y + (await band.boundingBox())!.height);

		// Smith 2024: a short result near the window's foot takes its card above it; the long one is scrolled to, its card below its end
		await library(page).getByRole('button', { name: 'Close Okafor et al. 2022' }).click();
		await library(page).getByRole('tab', { name: 'Works' }).click();
		await library(page).getByRole('button', { name: 'Open Smith 2024 in a tab of its own' }).click();
		await expect(work.locator('.sheet .page')).toHaveCount(2);
		// the marks stay on, as the person left them
		const lemma = work.locator('.digest').nth(1);
		await work.locator('.reader').evaluate((el, y) => (el.scrollTop += y - el.getBoundingClientRect().bottom + 40), (await lemma.boundingBox())!.y);
		await lemma.click();
		const lines = work.locator('.cards > .line.compare').first();
		await expect(card.getByRole('heading', { level: 3 })).toHaveText('Lemma 1.2');
		const apart = async () => {
			const [c, l] = [(await card.boundingBox())!, (await lines.boundingBox())!];
			return (c.y + c.height <= l.y + 1 || c.y >= l.y + l.height - 1) && c.y >= 0 && c.y + c.height <= 901;
		};
		await expect.poll(apart).toBe(true);
		await page.keyboard.press('Escape');
		await page.getByRole('region', { name: 'Widgets and their Bounds' }).locator('.results button').nth(2).click();
		await expect(card.getByRole('heading', { level: 3 })).toHaveText('Theorem 1.3');
		const end = async () => Math.max(...(await work.locator('.cards > .line').evaluateAll((ls) => ls.map((l) => l.getBoundingClientRect().bottom))));
		await expect.poll(async () => (await card.boundingBox())!.y >= (await end()) - 1).toBe(true);
		const box = (await card.boundingBox())!;
		expect(box.y + box.height).toBeLessThanOrEqual(901);
	});
}

test('a work’s tab closed, not the one shown, leaves the Library’s strip where a wheel left it', async ({ page }) => {
	await open(page, 1440);
	const strip = library(page).getByRole('tablist');
	await page.addStyleTag({ content: '.library .tabs { width: 200px }' });
	for (const i of [0, 1, 2]) {
		await strip.getByRole('tab').first().click();
		await library(page).getByRole('button', { name: /^Open .* in a tab of its own$/ }).nth(i).click();
		await expect(strip.getByRole('tab')).toHaveCount(i + 2);
	}
	await expect.poll(() => strip.evaluate((el) => el.scrollLeft)).toBeGreaterThan(60);
	await strip.hover();
	await page.mouse.wheel(0, -5000);
	await expect.poll(() => strip.evaluate((el) => el.scrollLeft)).toBe(0);
	await strip.getByRole('button', { name: /^Close/ }).first().click();
	await expect(strip.getByRole('tab')).toHaveCount(3);
	await page.waitForTimeout(100);
	expect(await strip.evaluate((el) => [el.scrollLeft, el.scrollWidth > el.clientWidth])).toEqual([0, true]);
});

test('a library task waits in Review under Waiting for an agent, naming its work as the Library does, and Drop takes it back there', async ({ page }) => {
	await serve(page, { 1: pdf(['one']) });
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], confirmations: [], problems: [] } }));
	const task = { kind: 'task', id: 't-aaaaaaaa', state: 'open', asks: 'stubs', work: { id: OKAFOR.id, key: 'Oka22', title: 'Gadget {T}owers', author: OKAFOR.authors, year: '2022' }, by: 'person', time: '2026-12-05T09:00:00+00:00', head: '', text: '', span: null, file: '', lines: null, at: null, place: -1 };
	let items = [task];
	const dropped: unknown[] = [];
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits(items, []) }));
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

test('a protected work explains Delete on focus and on click without opening a tab or posting', async ({ page }) => {
	const { posted } = await open(page, 720);
	const row = library(page).locator('tbody tr').filter({ hasText: 'Widgets and their Bounds' });
	const remove = row.getByRole('button', { name: 'Delete Widgets and their Bounds from the library' });
	await remove.focus();
	await expect(page.getByRole('tooltip')).toContainText('A document in this quilt cites this work');
	await remove.click();
	const dialog = page.getByRole('dialog', { name: /Why can’t I delete/ });
	await expect(dialog).toContainText('A document in this quilt cites this work');
	await expect(dialog.getByRole('button')).toHaveText(['Close']);
	await dialog.getByRole('button').click();
	await expect(remove).toBeFocused();
	await expect(library(page).getByRole('tab')).toHaveCount(1);
	expect(posted).toEqual([]);
});
