import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { choose, OK, pdf, serve } from './stand-in';

// A quilt of several documents, none of them its main one, against a stand-in for `loom serve` (`stand-in.ts`): each opens as its PDF in a tab of its own, with its own results, marks and compile; the server is told which are open and which is on screen; a `.tex` file two of them read opens in the one meant, or as its source; a note's link that several could mean asks which; a document gone says so in its tab; Review covers them all and narrows to one; and the tabs are the quilt's.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
/** A draft's report: the lemma both drafts hold under one label, printed as each prints it. */
const report = (name: string, printed: string) => ({
	block,
	results: [{ id: 1, env: 'lemma', printed, number: '1', note: '', labels: ['cycle'], file: name, lines: [4, 6], start: { page: 2, x: 72, y: 560 }, stop: { page: 2, x: 300, y: 500 } }],
	printed: { heads: { cycle: printed } }
});
const listing = {
	quilt: 'drafts',
	files: [
		{ path: 'notes/a.md', opens: 'markup' },
		{ path: 'shared.tex', opens: 'part', read_by: ['v1.tex', 'v2.tex'] },
		{ path: 'v1.tex', opens: 'document' },
		{ path: 'v2.tex', opens: 'document' }
	]
};
const sheets = (name: string) => pdf(Array.from({ length: 4 }, (_, i) => `${name} ${i + 1}`));
const stands = (v: number | null) => ({ compiling: false, pdf: v, review: 1, gone: null as string | null, last: v === null ? null : OK });

type Asked = { path: string; document: string | null };

/** The stand-in of two drafts, compiled, with a note linking to the lemma both hold; and the document each request about one named. */
async function stand(page: Page, tabs: unknown = null) {
	const asked: Asked[] = [];
	page.on('request', (r) => {
		const url = new URL(r.url());
		if (/\/api\/(pdf|report|records|place)$/.test(url.pathname)) asked.push({ path: url.pathname, document: url.searchParams.get('document') });
	});
	await page.route('**/api/page?*', (route: Route) => {
		const html = '<h1 data-line="1">A note</h1><p data-line="3">See <a href="loom:cycle" data-label="cycle" title="cycle">the lemma</a>.</p>';
		return route.fulfill({ json: { html, why: null, message: '', refused: [], labels: { cycle: [['v1.tex', 'Lemma 1'], ['v2.tex', 'Lemma 7']] } } });
	});
	await page.route('**/api/source?*', (route: Route) => route.fulfill({ body: 'the shared words\n', contentType: 'text/plain' }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/place?*', (route: Route) => route.fulfill({ json: { page: 3, y: 700 } }));
	await page.route('**/api/records?*', (route: Route) => route.fulfill({ json: { comments: [], suggestions: [], problems: [] } }));
	const pdfs = { 1: sheets('first'), 2: sheets('second'), 3: sheets('second again'), 4: sheets('first again') };
	const reports = { 1: report('v1.tex', 'Lemma 1'), 2: report('v2.tex', 'Lemma 7'), 3: report('v2.tex', 'Lemma 8'), 4: report('v1.tex', 'Lemma 1') };
	const server = await serve(page, pdfs, reports, new Set(), listing, tabs);
	server.next({ docs: { 'v1.tex': stands(1), 'v2.tex': stands(2) } });
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	if (!tabs) await expect(page.getByText('Nothing is open.')).toBeVisible();
	return { ...server, asked };
}

const tree = (page: Page) => page.getByRole('region', { name: 'Files' });
const file = (page: Page, name: string) => tree(page).getByRole('button', { name, exact: true });
const strip = (page: Page) => page.getByRole('tablist', { name: 'Open files' });
const tab = (page: Page, name: string) => strip(page).getByRole('tab', { name, exact: true });
const reader = (page: Page, name: string) => page.locator(`.one[data-tab="${name}"]`);
const note = async (page: Page) => {
	await tree(page).getByRole('button', { name: '▸ notes' }).click();
	await file(page, 'a.md').click();
	await expect(page.locator('.rendered')).toContainText('See the lemma');
};

test('two papers open in tabs of their own, each told to the server, keeping its place, and drawn anew on its own save alone', async ({ page }) => {
	const server = await stand(page);
	expect(server.asked).toEqual([]);
	await file(page, 'v1.tex').click();
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="1"]')).toBeAttached();
	await reader(page, 'v1.tex').locator('.reader.pages').evaluate((el) => (el.scrollTop = 1200));
	await file(page, 'v2.tex').click();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	await expect(tab(page, 'v2.tex')).toHaveAttribute('aria-selected', 'true');
	await expect.poll(() => server.told.at(-1)).toEqual({ open: ['v1.tex', 'v2.tex'], shown: ['v2.tex'] });
	await expect(reader(page, 'v1.tex')).toBeHidden();

	// a save of one, its compile and its PDF are its own
	server.next({ docs: { 'v2.tex': { ...stands(2), compiling: true } } });
	await expect(reader(page, 'v2.tex').locator('.status')).toHaveText('compiling');
	await tab(page, 'v1.tex').click();
	await expect(reader(page, 'v1.tex').locator('.status')).toHaveCount(0);
	server.next({ docs: { 'v2.tex': stands(3) } });
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="3"]')).toBeAttached();
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="1"]')).toBeAttached();
	expect(await reader(page, 'v1.tex').locator('.reader.pages').evaluate((el) => el.scrollTop)).toBe(1200);
	server.next({ docs: { 'v1.tex': stands(4) } });
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="4"]')).toBeAttached();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="3"]')).toBeAttached();

	// a failed compile of one says so under it alone
	server.next({ docs: { 'v1.tex': { ...stands(4), last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'v1.tex', line: 3 } } } });
	await expect(reader(page, 'v1.tex').getByRole('region', { name: 'compile error' })).toContainText('Undefined control sequence.');
	await expect(reader(page, 'v2.tex').getByRole('region', { name: 'compile error', includeHidden: true })).toHaveCount(0);

	// closed, it is said to be open no longer
	await strip(page).getByRole('button', { name: 'Close v1.tex' }).click();
	await expect.poll(() => server.told.at(-1)).toEqual({ open: ['v2.tex'], shown: ['v2.tex'] });
	expect(new Set(server.asked.map((a) => a.document))).toEqual(new Set(['v1.tex', 'v2.tex']));
});

test('⌘K goes to a result of the document on screen, which the box names where several are open', async ({ page }) => {
	await stand(page);
	await page.keyboard.press('ControlOrMeta+k');
	const box = page.getByRole('dialog', { name: 'go to a result' });
	await box.getByRole('textbox').fill('cycle');
	await expect(box).toContainText('Open a document to go to its results.');
	await page.keyboard.press('Escape');
	await file(page, 'v1.tex').click();
	await file(page, 'v2.tex').click();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	await page.keyboard.press('ControlOrMeta+k');
	await expect(box.getByRole('textbox')).toHaveAccessibleDescription('in v2.tex');
	await box.getByRole('textbox').fill('cycle');
	await expect(box.getByText('in v2.tex')).toBeVisible(); // typed over, it is named still
	await expect(box.getByRole('button')).toHaveText(/Lemma 7/);
	await page.keyboard.press('Enter');
	await expect(reader(page, 'v2.tex').locator('.outline[data-result="1"]').first()).toHaveClass(/found/);
	await expect(tab(page, 'v2.tex')).toHaveAttribute('aria-selected', 'true');
});

test('the buttons that ask which document typeset a heading’s formula, and one whose formula cannot be set, or holds a macro loom does not know, has the label', async ({ page }) => {
	await stand(page);
	const html = '<p>See the lemma, or <a href="loom:sec" data-label="sec" title="sec">the section</a>.</p>';
	const labels = { sec: [['v1.tex', 'Walks & 5% of \\(\\Gamma\\)'], ['v2.tex', 'Walks in \\(x^\\)'], ['v3.tex', 'Walks on \\(\\ours\\)']] };
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html, why: null, message: '', refused: [], labels } }));
	await note(page);
	await page.getByRole('link', { name: 'the section' }).click();
	const choices = page.getByRole('group', { name: 'which document' }).locator('.choose');
	await expect(choices.nth(0).locator('mjx-container svg').first()).toBeVisible();
	await expect(choices.nth(0)).toContainText('v1.tex: Walks & 5% of');
	await expect(choices.nth(0)).not.toContainText('\\(');
	await expect(choices.nth(1)).toHaveText('v2.tex: sec');
	await expect(choices.nth(2)).toHaveText('v3.tex: sec'); // a macro only the paper defines
});

/** Select the first page's first words in document `name`, as a drag would, and choose `act` of them. */
async function chooseOn(page: Page, name: string, act: string): Promise<void> {
	await expect(reader(page, name).locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	await reader(page, name).evaluate((el) => {
		const words = [...el.querySelectorAll('.page[data-page="1"] .textLayer span')].find((s) => s.firstChild?.nodeType === 3)!;
		getSelection()!.selectAllChildren(words);
		words.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
	});
	await choose(page, act);
}

test('what is half written on a document is there when its tab closes and opens again, and is filed on the words selected, whatever PDF has come since', async ({ page }) => {
	const sent: Record<string, unknown>[] = [];
	const chosen = { on: { label: 'cycle' } };
	await page.route('**/api/selection', (route: Route) => route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 5], quote: 'first', display: false, chosen } }));
	await page.route('**/api/comments', (route: Route) => {
		sent.push(route.request().postDataJSON() as Record<string, unknown>);
		return sent.length === 1 ? route.fulfill({ status: 409, json: { error: 'moved', message: 'changed' } }) : route.fulfill({ status: 201, json: { id: 'm-aaaaaaaa' } });
	});
	const server = await stand(page);
	const box = (name: string) => reader(page, name).getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
	await file(page, 'v1.tex').click();
	await chooseOn(page, 'v1.tex', 'Comment');
	await box('v1.tex').getByLabel('your comment').fill('Half a thought');
	await file(page, 'v2.tex').click();
	await chooseOn(page, 'v2.tex', 'Suggest');
	await box('v2.tex').getByLabel('the new text, as LaTeX').fill('third');
	for (const name of ['v2.tex', 'v1.tex']) await strip(page).getByRole('button', { name: `Close ${name}` }).click();
	await expect.poll(() => server.told.at(-1)).toEqual({ open: [], shown: [] }); // nothing compiles for it
	await expect(page.getByText('Nothing is open.')).toBeVisible();
	await expect(page.getByRole('dialog')).toHaveCount(0);

	server.next({ docs: { 'v1.tex': stands(4), 'v2.tex': stands(2) } }); // a save renumbered the first
	await file(page, 'v2.tex').click();
	await expect(box('v2.tex').getByLabel('the new text, as LaTeX')).toHaveValue('third');
	await file(page, 'v1.tex').click();
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="4"]')).toBeAttached();
	await expect(box('v1.tex').getByLabel('your comment')).toHaveValue('Half a thought');
	const save = box('v1.tex').getByRole('button', { name: 'File', exact: true });
	await save.click();
	await expect(box('v1.tex')).toContainText('A save since you selected these words changed them');
	await expect(box('v1.tex').getByLabel('your comment')).toHaveValue('Half a thought');
	await save.click();
	await expect(box('v1.tex')).toHaveCount(0);
	for (const body of sent) expect(body).toMatchObject({ document: 'v1.tex', v: 1, result: 1, span: [0, 5], chosen, body: 'Half a thought' });
	// with nothing being written, a tab closed is let go
	await strip(page).getByRole('button', { name: 'Close v1.tex' }).click();
	await expect(reader(page, 'v1.tex')).toHaveCount(0);
});

test('each document brought back on screen answers the leader as it did', async ({ page }) => {
	const server = await stand(page);
	for (const name of ['v1.tex', 'v2.tex']) {
		await file(page, name).click();
		await expect(reader(page, name).locator('.textLayer span').first()).toBeAttached();
	}
	for (const name of ['v1.tex', 'v2.tex', 'v1.tex']) {
		await tab(page, name).click();
		await page.keyboard.press('Control+l');
		await page.keyboard.press('v');
		await expect(reader(page, name).locator('.source')).toBeVisible();
		await page.keyboard.press('Control+l');
		await page.keyboard.press('v');
		await expect(reader(page, name).locator('.page').first()).toBeVisible();
	}
	expect(server.told.at(-1)?.shown).toEqual(['v1.tex']);
});

test('a .tex file two documents read opens at its place in the one on screen, and as its source where none is open', async ({ page }) => {
	const server = await stand(page);
	await file(page, 'shared.tex').click();
	await expect(strip(page).getByRole('tab')).toHaveText(['shared.tex']);
	await expect(page.locator('.source')).toContainText('the shared words');
	await strip(page).getByRole('button', { name: 'Close shared.tex' }).click();
	await file(page, 'v2.tex').click();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	await file(page, 'shared.tex').click();
	await expect(strip(page).getByRole('tab')).toHaveText(['v2.tex']);
	await expect.poll(() => reader(page, 'v2.tex').locator('.reader.pages').evaluate((el) => el.scrollTop)).toBeGreaterThan(1000);
	expect(server.asked.filter((a) => a.path === '/api/place').at(-1)?.document).toBe('v2.tex');
	await expect(file(page, 'shared.tex')).toHaveAttribute('aria-current', 'page');
});

test('a note’s link to a label two documents hold asks which where none is open, and goes to the one open where one is', async ({ page }) => {
	await stand(page);
	await note(page);
	const link = page.locator('.rendered a[data-label]');
	await link.hover();
	await expect(page.getByRole('tooltip')).toHaveText('2 documents have the label cycle: v1.tex, v2.tex. Open the one you mean, or click to choose.');
	await link.click();
	const which = page.getByRole('group', { name: 'which document' });
	await expect(which).toContainText('More than one document has the label cycle. Show it in:');
	await expect(strip(page).getByRole('tab')).toHaveText(['a.md']);
	await expect(which.getByRole('button', { name: 'v1.tex: Lemma 1' })).toBeFocused(); // so the keys choose too
	await which.getByRole('button', { name: 'v2.tex: Lemma 7' }).click();
	await expect(tab(page, 'v2.tex')).toHaveAttribute('aria-selected', 'true');
	await expect(reader(page, 'v2.tex').locator('.outline[data-result="1"]').first()).toHaveClass(/found/);

	await tab(page, 'a.md').click();
	await expect(which).toHaveCount(0);
	await page.mouse.move(5, 700);
	await link.hover();
	await expect(page.getByRole('tooltip')).toHaveText('Show cycle in v2.tex');
	await link.click();
	await expect(tab(page, 'v2.tex')).toHaveAttribute('aria-selected', 'true');
	await expect(strip(page).getByRole('tab')).toHaveText(['a.md', 'v2.tex']);
});

test('words selected in a note are offered what its own tab offers alone, and nothing by a document open behind it', async ({ page }) => {
	await stand(page);
	await file(page, 'v1.tex').click();
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="1"]')).toBeAttached();
	await note(page);
	await page.locator('.rendered p').evaluate((el) => getSelection()!.selectAllChildren(el));
	const offered = page.getByRole('button', { name: 'Act on the selected words', includeHidden: true });
	await expect(offered).toHaveCount(1);
	// longer than a selection takes to settle, in every reader that hears of it
	await page.waitForTimeout(500);
	await expect(offered).toHaveCount(1);
	await expect(reader(page, 'v1.tex').getByRole('button', { name: 'Act on the selected words', includeHidden: true })).toHaveCount(0);
});

test('a document deleted while it is open says so over its last good PDF, and the other goes on', async ({ page }) => {
	const server = await stand(page);
	await file(page, 'v1.tex').click();
	await file(page, 'v2.tex').click();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	server.next({ docs: { 'v2.tex': { ...stands(null), gone: 'missing' } } });
	await expect(reader(page, 'v2.tex').getByRole('note')).toHaveText('v2.tex is no longer in the quilt: it was deleted, moved or renamed. This is its last good PDF.');
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	await tab(page, 'v1.tex').click();
	await expect(reader(page, 'v1.tex').getByRole('note')).toHaveCount(0);
	server.next({ docs: { 'v1.tex': stands(4) } });
	await expect(reader(page, 'v1.tex').locator('.sheet[data-pdf="4"]')).toBeAttached();
	// back again, it is the document it was
	server.next({ docs: { 'v2.tex': stands(3) } });
	await tab(page, 'v2.tex').click();
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="3"]')).toBeAttached();
	await expect(reader(page, 'v2.tex').getByRole('note')).toHaveCount(0);
});

test('the tabs are the quilt’s: another served on the same address brings its own, and a reload finds each again', async ({ page }) => {
	const server = await stand(page, { tabs: [{ path: 'v2.tex', document: true }, { path: 'notes/a.md' }, { path: 'deleted.md' }], shown: 0 });
	await expect(strip(page).getByRole('tab')).toHaveText(['v2.tex', 'a.md']);
	await expect(reader(page, 'v2.tex').locator('.sheet[data-pdf="2"]')).toBeAttached();
	await file(page, 'v1.tex').click();
	await page.reload();
	await expect(strip(page).getByRole('tab')).toHaveText(['v2.tex', 'a.md', 'v1.tex']);
	await expect(tab(page, 'v1.tex')).toHaveAttribute('aria-selected', 'true');
	const first = server.tabs();

	// another quilt, never opened, of one paper: its paper opens
	let other: unknown = null;
	await page.route('**/api/tabs', async (route: Route) => {
		if (route.request().method() === 'GET') return route.fulfill({ json: other });
		const said = route.request().postDataJSON() as { quilt: string; tabs: unknown };
		// what the page still had to keep for the first quilt, which the server of another refuses
		if (said.quilt !== 'another') return route.fulfill({ status: 409 });
		other = said.tabs;
		return route.fulfill({ status: 204 });
	});
	await page.route('**/api/files', (route: Route) => route.fulfill({ json: { quilt: 'one paper', files: [{ path: 'v1.tex', opens: 'document' }, { path: 'notes/a.md', opens: 'markup' }] } }));
	server.next({ quilt: 'another' });
	await expect(strip(page).getByRole('tab')).toHaveText(['v1.tex']);
	await expect.poll(() => (other as { panes: { tabs: object[] }[] } | null)?.panes[0].tabs.length).toBe(1);
	expect(server.tabs()).toEqual(first);
});

test('Review lists every document’s items, each saying which it is from, and narrows to one', async ({ page }) => {
	const item = (document: string, id: string, n: number) => ({ document, kind: 'comment', id, state: 'placed', head: `Lemma ${n}`, text: 'Every cycle is even.', span: null, file: document, lines: [4, 6], by: 'agent', body: `Is this so in ${document}?`, quote: '', at: { page: 2, y: 560 } });
	const sent: object[] = [];
	await page.route('**/api/waiting', (route: Route) =>
		route.fulfill({
			json: {
				pdfs: { 'v1.tex': { v: 1, printed: {} }, 'v2.tex': { v: 2, printed: {} } },
				items: [item('v1.tex', 'm-aaaaaaaa', 1), item('v2.tex', 'm-bbbbbbbb', 7), item('v2.tex', 'm-cccccccc', 7), { ...item('v2.tex', 's-aaaaaaaa', 7), kind: 'suggestion', old: 'even', new: 'odd', span: [15, 19] }],
				decided: [],
				unplaced: { 'old/v0.tex': 3 },
				gone: { 'draft.tex': 2 }
			}
		})
	);
	await page.route('**/api/keep', (route: Route) => (sent.push(route.request().postDataJSON() as object), route.fulfill({ json: {} })));
	const server = await stand(page);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const review = page.getByRole('region', { name: 'Review' });
	const papers = page.getByRole('group', { name: 'Documents' });
	await expect(review.locator('.item .paper')).toHaveText(['v1.tex', 'v2.tex', 'v2.tex', 'v2.tex']);
	await expect(papers.getByRole('button')).toHaveText(['Every document', 'draft.tex0', 'v0.tex0', 'v1.tex1', 'v2.tex3']);
	await expect(review).toContainText('old/v0.tex (3) has comments or suggestions loom has not placed, as it has not compiled it here. Open it in Docs once to list them.');
	await expect(review).toContainText('draft.tex (2) is no document of this quilt now: renamed, moved or deleted.');
	await papers.getByRole('button', { name: /v2/ }).click();
	await expect(review.locator('.item')).toHaveCount(3);
	await expect(review).toContainText('Waiting for you: 1 suggestion and 2 comments.');
	await expect(review).toContainText('Showing only v2.tex.');
	await expect(review).not.toContainText('draft.tex (2)'); // which is another document’s
	await expect(page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Comments to answer/ })).toHaveText(/2$/);
	await review.locator('[data-id="s-aaaaaaaa"]').getByRole('button', { name: 'Keep', exact: true }).click();
	await expect.poll(() => sent).toEqual([{ document: 'v2.tex', id: 's-aaaaaaaa' }]);
	// its place shows over Review, never in another view, and nothing was opened or compiled for any of it
	await review.locator('[data-id="m-bbbbbbbb"]').getByRole('button', { name: 'Show what it stands on' }).click();
	await review.getByRole('button', { name: 'see it in v2.tex' }).click();
	await expect(page.getByRole('dialog', { name: 'see it in v2.tex' }).locator('.sheet')).toBeAttached();
	expect(server.asked.map((a) => a.document)).toEqual(['v2.tex']);
	expect(server.told.every((t) => !t.open.length)).toBe(true);
	await page.keyboard.press('Escape');
	await papers.getByRole('button', { name: 'Every document' }).click();
	await expect(review.locator('.item')).toHaveCount(4);
});

test('Review’s column, holding many documents in a short window, scrolls them and keeps what was decided at its foot, in view', async ({ page }) => {
	const item = (document: string, id: string) => ({ document, kind: 'comment', id, state: 'placed', head: 'Lemma 1', text: 'Every cycle is even.', span: null, file: document, lines: [4, 6], by: 'agent', body: 'Is this so?', quote: '', at: { page: 2, y: 560 } });
	const names = Array.from({ length: 30 }, (_, i) => `d${String(i).padStart(2, '0')}.tex`);
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdfs: {}, items: names.map((d, i) => item(d, `m-${String(i).padStart(8, 'a')}`)), decided: [], unplaced: {}, gone: {} } }));
	await page.setViewportSize({ width: 1100, height: 560 });
	await stand(page);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	await expect(page.getByRole('group', { name: 'Documents' }).getByRole('button')).toHaveCount(31);
	const decided = (await page.locator('.queues .foot').boundingBox())!;
	const column = (await page.locator('aside.column').boundingBox())!;
	expect(decided.y + decided.height).toBeLessThanOrEqual(column.y + column.height);
});

test('a quilt of one paper opens it, and says nothing of which document is meant', async ({ page }) => {
	const server = await serve(page, { 1: sheets('paper') }, {}, new Set(), { quilt: 'one', files: [{ path: 'notes/a.md', opens: 'markup' }, { path: 'paper.tex', opens: 'document' }] });
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdfs: { 'paper.tex': { v: 1, printed: {} } }, items: [{ document: 'paper.tex', kind: 'todo', id: 'paper.tex#paper.tex:4', state: '', head: 'Lemma 1', text: 'x', span: null, file: 'paper.tex', lines: [4, 6], todos: [] }], decided: [] } }));
	await page.goto('/');
	await expect(strip(page).getByRole('tab')).toHaveText(['paper.tex']);
	await expect(reader(page, 'paper.tex').locator('.sheet[data-pdf="1"]')).toBeAttached();
	await expect.poll(() => server.told.at(-1)).toEqual({ open: ['paper.tex'], shown: ['paper.tex'] });
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('button', { name: /To-dos in the source/ }).click();
	await expect(page.locator('.item')).toHaveCount(1);
	await expect(page.locator('.item .paper')).toHaveCount(0);
	await expect(page.getByRole('group', { name: 'Documents' })).toHaveCount(0);
	// closed, it stays closed
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Docs', exact: true }).click();
	await strip(page).getByRole('button', { name: 'Close paper.tex' }).click();
	await expect.poll(() => server.tabs()?.tabs).toEqual([]);
	await page.reload();
	await expect(page.getByText('Nothing is open.')).toBeVisible();
});
