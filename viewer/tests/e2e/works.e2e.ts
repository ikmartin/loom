import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The library's works read in Docs, against a stand-in for `loom serve` (`stand-in.ts`): Library in Docs' column, there only where the library holds a work, opens them over Docs, searched by title, author or key and worked by the keyboard or the pointer; one chosen opens its PDF in a tab of Docs, kept at its place over a reload, with none of the Library's digest controls; one with no PDF says so and takes one; one removed says so; and nothing leaves Docs.

const work = (id: string, title: string, authors: string, year: string, has = false) => ({ id, key: id, title, authors, year, cited_by_work: false, arxiv: '', pdf: has ? `sha256:${id.padEnd(64, '0')}` : null, tex: has, results: has ? 3 : 0, stubs: 0, cited_unread: 0, proofs: 0, digested: null, whole: false });
const SMITH = work('q1', 'Widgets and their {B}ounds', 'Smith, Jane', '2024', true);
const KOVAC = work('q2', 'Graded quivers', 'Kova{\\v{c}}, Ana', '2012');
const OKAFOR = work('q3', 'Gadget towers', 'Okafor, Ngozi and Ravel, B. and Halberd, C.', '2022', true);
const REMOTE = { ...work('q4', 'Named only by a digested work', 'Far, A.', '1999'), cited_by_work: true };
const LISTING = { quilt: 'paper', files: [{ path: 'draft.tex', opens: 'document' }, { path: 'papers/kovac.pdf', opens: 'pdf' }] };

async function stand(page: Page, works = [SMITH, KOVAC, OKAFOR, REMOTE]) {
	const shelf = { works, read: 0 };
	const posted: unknown[] = [];
	const told: { opened: string | null }[] = [];
	await page.route('**/api/here', (route) => (told.push(route.request().postDataJSON() as { opened: string | null }), route.fulfill({ status: 204 })));
	await page.route('**/api/library', (route) => (shelf.read++, route.fulfill({ json: { works: shelf.works, cited: [], fetch: true, tasks: [], problems: [] } })));
	await page.route('**/api/library/work?*', (route) => route.fulfill({ json: { ...shelf.works.find((w) => route.request().url().endsWith(w.id)), entry: '', nodes: [], block: null, waiting: {} } }));
	await page.route('**/api/library/pdf?*', (route) => route.fulfill({ body: pdf(['a work 1', 'a work 2', 'a work 3']), contentType: 'application/pdf' }));
	const keep = (id: string) => void (shelf.works = shelf.works.map((w) => (w.id === id ? { ...w, pdf: `sha256:${'c'.repeat(64)}` } : w)));
	await page.route('**/api/library/attach', (route: Route) => (posted.push(route.request().postDataJSON()), keep('q2'), route.fulfill({ json: { hash: '', was: null } })));
	await page.route('**/api/library/drop?*', (route: Route) => route.fulfill({ status: 409, json: { error: 'not-pdf', message: 'this file is no PDF' } }));
	const server = await serve(page, { 1: pdf(['one', 'two', 'three']), 2: pdf(['one', 'two', 'three']) }, {}, new Set(), LISTING);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	return { server, shelf, posted, told };
}

const button = (page: Page) => page.locator('.column .part').getByRole('button', { name: 'Library', exact: true });
const list = (page: Page) => page.getByRole('dialog', { name: 'Works of the library' });
const search = (page: Page) => list(page).getByRole('combobox', { name: 'Find a work by title, author or key' });
const rows = (page: Page) => list(page).getByRole('option');
const chosen = (page: Page) => list(page).getByRole('option', { selected: true });
const tabs = (page: Page) => page.getByRole('tablist', { name: 'Open files' }).getByRole('tab');
const inDocs = (page: Page) => expect(page.getByRole('navigation', { name: 'Views' }).locator('[aria-current="page"]')).toHaveText('Docs');

test('Library in Docs’ column lists the works over Docs, searched and chosen by the keyboard, and Escape or a click outside leaves Docs as it was', async ({ page }) => {
	await stand(page);
	const paper = page.locator('.reader.pages');
	await paper.evaluate((el) => (el.scrollTop = 700));
	// at rest it is not drawn as the view chosen
	await expect(button(page)).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
	await button(page).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Open a work of your library in a tab here, to read beside your files.');
	await button(page).click();
	// the Library's own list, by title: a work only a digested work cites is not in it
	await expect(rows(page)).toHaveText(['Gadget towersOkafor et al.2022PDF', 'Graded quiversKovač2012no PDF', 'Widgets and their BoundsSmith2024PDF']);
	await expect(search(page)).toBeFocused();
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await expect(chosen(page)).toContainText('Widgets');
	await page.keyboard.press('ArrowUp');
	await expect(chosen(page)).toContainText('Graded quivers');
	await search(page).fill('kovac');
	await expect(rows(page)).toHaveCount(1);
	await search(page).fill('towers');
	await expect(chosen(page)).toContainText('Gadget towers');
	await search(page).fill('nothing so named');
	await expect(list(page)).toContainText('No work matches.');
	await page.keyboard.press('Enter');
	await expect(list(page)).toBeVisible();

	await page.keyboard.press('Escape');
	await expect(list(page)).toHaveCount(0);
	await expect(button(page)).toBeFocused();
	await expect(page.getByRole('tooltip')).toHaveCount(0);

	// a click outside does nothing else: the tab under it is not closed, nor a file of the tree left unopened
	await page.keyboard.press('Enter');
	await expect(search(page)).toHaveValue('');
	const close = (await page.getByRole('button', { name: 'Close draft.tex' }).boundingBox())!;
	await page.mouse.click(close.x + 5, close.y + 5);
	await expect(list(page)).toHaveCount(0);
	await expect(tabs(page)).toHaveText(['draft.tex']);
	expect(await paper.evaluate((el) => el.scrollTop)).toBe(700);
	await button(page).click();
	await button(page).click();
	await expect(list(page)).toHaveCount(0);
	await button(page).click();
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: /^Files/ }).click();
	await expect(list(page)).toHaveCount(0);
	// ⌘K's box takes its place, and another view closes it
	await button(page).click();
	await page.keyboard.press('Meta+k');
	await expect(page.getByRole('dialog', { name: 'go to a result' })).toBeVisible();
	await expect(list(page)).toHaveCount(0);
	await page.keyboard.press('Escape');
	await inDocs(page);
});

test('a work opens its PDF in a tab of Docs, once, without the digest’s controls, kept at its place over a reload, and says so once the library holds it no longer', async ({ page }) => {
	const { server, shelf, told } = await stand(page);
	await button(page).click();
	await search(page).fill('smith');
	await page.keyboard.press('Enter');
	await expect(tabs(page)).toHaveText(['draft.tex', 'Smith 2024']);
	await expect(list(page)).toHaveCount(0);
	const file = page.locator('.reader.file');
	const bar = page.locator('.one:not(.off)').getByRole('toolbar', { name: 'reader' });
	await expect(file.locator('.sheet .page')).toHaveCount(3);
	await expect(page.locator('.docs').getByRole('button', { name: /digest|^View/ })).toHaveCount(0);
	await expect.poll(() => told.at(-1)?.opened).toBe('Smith 2024 (q1 in the library)');
	await tabs(page).nth(1).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Widgets and their Bounds. Smith 2024');
	await page.getByRole('button', { name: 'Close Smith 2024' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('it opens again from Library, above the files');
	await file.evaluate((el) => (el.scrollTop = el.scrollHeight));
	await expect(bar.getByRole('textbox', { name: 'Page' })).toHaveValue('3');

	// chosen again, it is the same tab, at its place, as after another tab
	await tabs(page).first().click();
	await button(page).click();
	await rows(page).filter({ hasText: 'Widgets' }).click();
	await expect(tabs(page)).toHaveCount(2);
	await expect(bar.getByRole('textbox', { name: 'Page' })).toHaveValue('3');
	await inDocs(page);

	type Tab = { at?: { page: number } };
	await expect.poll(() => (server.tabs()?.tabs[1] as Tab | undefined)?.at?.page).toBe(3);
	await page.reload();
	await expect(tabs(page)).toHaveText(['draft.tex', 'Smith 2024']);
	await expect(bar.getByRole('textbox', { name: 'Page' })).toHaveValue('3');

	// what the library's log says is followed: the work gone, then every work, and the button with them
	shelf.works = [KOVAC];
	server.next({ library: 2 });
	await expect(page.getByText('Smith 2024 is no longer in the library.')).toBeVisible();
	await expect(file.locator('.page')).toHaveCount(0);
	await expect(button(page)).toBeVisible();
	shelf.works = [];
	server.next({ library: 3 });
	await expect(button(page)).toHaveCount(0);
	await expect(tabs(page)).toHaveText(['draft.tex', 'Smith 2024']);
	await inDocs(page);
});

test('a work with no PDF says so in its tab and how to give it one, refuses what is none, and shows the one given it', async ({ page }) => {
	const { posted } = await stand(page);
	await button(page).click();
	await rows(page).filter({ hasText: 'Graded quivers' }).click();
	const tab = page.locator('.one:not(.off)');
	await expect(tab).toContainText('Loom holds no PDF of this work.');
	await expect(tab).toContainText('Drop its PDF here from the Finder, or give it one of the quilt’s PDFs:');
	await expect(tab).not.toContainText(/digest/i);
	const dataTransfer = await page.evaluateHandle(() => {
		const d = new DataTransfer();
		d.items.add(new File(['words'], 'notes.txt'));
		return d;
	});
	await tab.locator('.none').dispatchEvent('drop', { dataTransfer });
	await expect(tab.getByRole('status')).toHaveText('That file is no PDF.');
	await tab.getByRole('button', { name: 'papers/kovac.pdf' }).click();
	await expect(tab.locator('.reader.file .page')).toHaveCount(3);
	expect(posted).toEqual([{ work: 'q2', path: 'papers/kovac.pdf', replace: false }]);
	await expect(tabs(page)).toHaveText(['draft.tex', 'Kovač 2012']);
	await inDocs(page);
});

test('no Library stands in Docs’ column until the library holds a work', async ({ page }) => {
	const { server, shelf } = await stand(page, [REMOTE]);
	await expect(page.getByRole('region', { name: 'Files' })).toBeVisible();
	await expect.poll(() => shelf.read).toBe(1);
	await expect(button(page)).toHaveCount(0);
	// neither a compile nor a comment has the works read again; a change to the library does, and so does opening the list
	server.next({ compiling: true, records: 2 });
	await expect(page.getByText('compiling', { exact: true })).toBeVisible();
	expect(shelf.read).toBe(1);
	shelf.works = [REMOTE, KOVAC];
	server.next({ compiling: false, library: 2 });
	await expect(button(page)).toBeVisible();
	expect(shelf.read).toBe(2);
	shelf.works = [REMOTE, KOVAC, SMITH];
	await button(page).click();
	await expect(rows(page)).toHaveCount(2);
	expect(shelf.read).toBe(3);
	// as the Library view hears of it too, once it has been shown
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library' }).click();
	await expect.poll(() => shelf.read).toBe(4);
	server.next({ compiling: true, records: 3 });
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Docs' }).click();
	await expect(page.getByText('compiling', { exact: true })).toBeVisible();
	expect(shelf.read).toBe(4);
	server.next({ library: 3 });
	await expect.poll(() => shelf.read).toBe(5);
	// and of a compile, after which a document may cite other works
	server.next({ compiling: false, pdf: 2 });
	await expect.poll(() => shelf.read).toBe(6);
});

test('the tree does not move as the works come, Library drawn at once as this browser last knew the quilt’s library, and gone once it holds none', async ({ page }) => {
	const { shelf } = await stand(page);
	await expect(button(page)).toBeVisible();
	const head = page.getByRole('region', { name: 'Files' });
	const top = async () => (await head.boundingBox())!.y;
	const was = await top();

	// the works held back after a reload: the button and the tree already stand where they will
	let give = () => {};
	let held = new Promise<void>((done) => (give = done));
	await page.route('**/api/library', async (route) => (await held, route.fallback()));
	await page.reload();
	await expect(head).toBeVisible();
	expect(await top()).toBe(was);
	await button(page).click();
	await expect(list(page)).toContainText('reading the library');
	await expect(list(page)).not.toContainText('No work matches.');
	give();
	await expect(rows(page)).toHaveCount(3);
	expect(await top()).toBe(was);

	// emptied, the next reload starts without it
	shelf.works = [];
	await page.reload();
	await expect(button(page)).toHaveCount(0);
	const bare = await top();
	expect(bare).toBeLessThan(was);
	held = new Promise<void>((done) => (give = done));
	await page.reload();
	await expect(head).toBeVisible();
	expect(await top()).toBe(bare);
	await expect(button(page)).toHaveCount(0);
	give();
});

test('the list keeps the keyboard: Tab leaves it nowhere, Escape closes it wherever the focus is, and Enter opens a work in view however the list was scrolled', async ({ page }) => {
	const many = Array.from({ length: 60 }, (_, i) => work(`n${i}`, `Paper ${String(i).padStart(2, '0')}`, 'Okafor, Ngozi', '2020', true));
	await stand(page, many);
	await button(page).click();
	await expect(rows(page)).toHaveCount(60);
	await page.keyboard.press('Tab');
	await expect(search(page)).toBeFocused();
	await page.keyboard.press('Shift+Tab');
	await expect(search(page)).toBeFocused();

	// the focus lost to the page: typing comes back to the search, and Escape closes the list
	const lose = () => search(page).evaluate((el) => (el as HTMLInputElement).blur());
	await lose();
	await page.keyboard.type('n7');
	await expect(search(page)).toHaveValue('n7');
	await expect(chosen(page)).toContainText('Paper 07');
	await search(page).fill('');
	await lose();
	await page.keyboard.press('Escape');
	await expect(list(page)).toHaveCount(0);

	await button(page).click();
	const inView = () =>
		chosen(page).evaluate((el) => {
			const [row, box] = [el.getBoundingClientRect(), el.parentElement!.getBoundingClientRect()];
			return row.top >= box.top - 1 && row.bottom <= box.bottom + 1;
		});
	// the keyboard goes to each row in turn, past the foot of what is shown
	for (let i = 0; i < 30; i++) await page.keyboard.press('ArrowDown');
	await expect(chosen(page)).toContainText('Paper 30');
	expect(await inView()).toBe(true);
	await list(page).getByRole('listbox').hover();
	await page.mouse.wheel(0, 4000);
	await expect(chosen(page)).not.toContainText('Paper 30');
	await expect.poll(inView).toBe(true);
	await page.mouse.wheel(0, -4000);
	await expect.poll(() => list(page).getByRole('listbox').evaluate((el) => el.scrollTop)).toBe(0);
	await expect.poll(inView).toBe(true);
	const name = (await chosen(page).locator('.title').textContent())!;
	await page.keyboard.press('Enter');
	await tabs(page).nth(1).hover();
	await expect(page.getByRole('tooltip')).toHaveText(`${name}. Okafor 2020`);

	// Settings opened from the leader closes it too
	await button(page).click();
	await page.keyboard.press('Control+l');
	await page.keyboard.press('s');
	await expect(page.getByRole('dialog', { name: 'Settings' })).toBeVisible();
	await expect(list(page)).toHaveCount(0);
});

test('with nothing open, the pane names Library beside the file tree where the library holds a work', async ({ page }) => {
	await stand(page);
	await page.getByRole('button', { name: 'Close draft.tex' }).click();
	await expect(page.getByText('Nothing is open. Choose a file in the file tree to open it here. Library, above Files, opens a work of your library.')).toBeVisible();
});
