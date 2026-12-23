import { writeFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { SERVED } from '../../playwright.config';
import { pdf } from './stand-in';

// Works added by hand, against the real `loom serve` (`served.py`) on a quilt with no document: from the empty list and the list's head, each thing pasted, chosen or dropped is a row that writes nothing until Add; a row the library holds says which work and offers it the PDF; one that is the same work as an earlier row says so and is added only as another; an entry is corrected as BibTeX; and a work added by hand is copied out and removed, asked first. A file dropped where nothing takes it, in any view, leaves the page as it was. Then a work's details corrected, the wrong title a PDF gave among them: its fields and its BibTeX one thing, its key following, a look-up that fills the form, another copy named, nothing typed lost unasked, and Undo. What arXiv and doi.org say is answered here; the server's own requests go nowhere.

const ENTRY = '@misc{okaforGadgetBTowers2024,\n  author = {Okafor, Ngozi},\n  title = {Gadget <b>towers</b>},\n  year = {2024},\n  eprint = {2401.01234},\n  archiveprefix = {arXiv},\n}\n';
const panel = (page: Page) => page.getByRole('dialog', { name: 'Add works' });
const field = (page: Page) => panel(page).getByRole('textbox', { name: 'arXiv numbers, DOIs, links to either, or BibTeX entries' });
const rows = (page: Page) => panel(page).locator('li');
const works = (page: Page) => page.locator('.works tbody tr');
const said = (page: Page) => page.locator('.said[role="status"]');
const open = (page: Page) => page.locator('.works').getByRole('button', { name: 'add works…' }).click();

async function drop(page: Page, onto: string, name: string, body: string, ...more: [string, string][]): Promise<void> {
	const files = await page.evaluateHandle((all) => {
		const t = new DataTransfer();
		for (const [name, body] of all) t.items.add(new File([body], name));
		return t;
	}, [[name, body], ...more] as [string, string][]);
	for (const type of ['dragover', 'drop']) await page.dispatchEvent(onto, type, { dataTransfer: files });
}

/** The Library on screen, its panel open where `adds`. */
async function library(page: Page, adds = true): Promise<void> {
	await page.goto(`http://127.0.0.1:${SERVED}/`);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library', exact: true }).click();
	if (adds) await open(page);
}

test('works are added by number, by entry, by a .bib and by a PDF, nothing before Add and nothing twice', async ({ page, context }) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write']);
	const writes: string[] = [];
	page.on('request', (r) => r.method() === 'POST' && /library\/(add|drop|remove)/.test(r.url()) && writes.push(new URL(r.url()).pathname));
	let asked: { kind: string; values: string[] } | null = null;
	await page.route('**/api/library/lookup', (route) => {
		asked = route.request().postDataJSON();
		const row = { state: 'found', entry: ENTRY, from: 'arxiv', key: 'okaforGadgetBTowers2024', title: 'Gadget <b>towers</b>', authors: 'Okafor, Ngozi', year: '2024', untitled: false, held: null, free: 'okaforGadgetBTowers2024' };
		return route.fulfill({ json: { rows: asked!.values.map((v) => (v === '2401.01234' ? row : { state: 'off' })) } });
	});
	await page.goto(`http://127.0.0.1:${SERVED}/`);
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library', exact: true }).click();
	await page.locator('.works').getByRole('button', { name: 'add works…' }).click();

	// a number, its details as text and never markup; and one whose look-up is off, to fill in
	await field(page).fill('2401.01234 2402.00001 nonsense');
	await field(page).press('Enter');
	await expect(rows(page)).toHaveCount(2);
	expect(asked).toEqual({ kind: 'arxiv', values: ['2401.01234', '2402.00001'] });
	await expect(rows(page).first()).toContainText('Gadget <b>towers</b>');
	await expect(rows(page).first()).toContainText('Okafor · 2024 · key okaforGadgetBTowers2024 · from arXiv');
	const blank = rows(page).nth(1);
	await expect(blank).toContainText('Asking arXiv is off in Settings › Library. Fill in its title and the rest below.');
	await expect(blank.getByRole('button', { name: 'Add 2402.00001' })).toBeDisabled();
	expect(writes).toEqual([]);
	await rows(page).first().getByRole('button', { name: /^Add/ }).click();
	await expect(rows(page)).toHaveCount(1);
	await expect(panel(page).getByRole('status')).toHaveText('Added Okafor 2024 to the library.');
	const entry = rows(page).first().getByRole('textbox');
	const text = await entry.inputValue();
	await entry.fill('not an entry');
	await entry.blur();
	await expect(rows(page).first()).toContainText('This is not one BibTeX entry loom can read.');
	await rows(page).first().getByRole('textbox').fill(text.replace('title = {}', 'title = {Quivers}').replace('author = {}', 'author = {Kovac, Ana}'));
	await rows(page).first().getByRole('button', { name: /^Add/ }).click();
	// the last row added closes the panel, its message in the column
	await expect(panel(page)).toHaveCount(0);
	await expect(said(page)).toContainText('Added Kovac to the library.');
	await expect(works(page)).toHaveCount(2);

	// a .bib of fifty entries dropped on the list, all at once, and dropped again adds nothing
	const fifty = Array.from({ length: 50 }, (_, n) => `@article{Sm${n}, title = {Widgets of order ${n}}, author = {Smith, Jane}, year = {1970}}`).join('\n');
	await drop(page, '.works', 'refs.bib', fifty);
	await expect(rows(page)).toHaveCount(50);
	await panel(page).getByRole('button', { name: 'Add all 50' }).click();
	await expect(said(page)).toContainText('Added 50 works to the library.');
	await expect(works(page)).toHaveCount(52);
	await drop(page, '.works', 'refs.bib', fifty);
	await expect(rows(page).filter({ hasText: 'In the library already, as Smith 1970' })).toHaveCount(50);
	await expect(panel(page).getByRole('button', { name: /^Add/ })).toHaveCount(0);
	await panel(page).getByRole('button', { name: 'Close' }).click();

	// a PDF of a work held without one is offered to it; a file of another kind is named
	await open(page);
	const file = (name: string, buffer: Buffer) => ({ name, mimeType: '', buffer });
	await panel(page).getByLabel('choose files…').last().setInputFiles([file('towers.pdf', pdf(['arXiv:2401.01234v1 [math.AG] 3 Jan 2024'])), file('photo.png', Buffer.from('x'))]);
	await expect(rows(page).nth(1)).toContainText('photo.png is neither a PDF nor a .bib file.');
	await rows(page).first().getByRole('button', { name: 'give it this PDF' }).click();
	await expect(rows(page)).toHaveCount(1);
	await expect(works(page).filter({ hasText: 'Gadget' }).locator('.holds')).toHaveText('PDF');
	await page.keyboard.press('Escape'); // a row is left, so Escape keeps it
	await panel(page).getByRole('button', { name: 'Leave out photo.png' }).click();
	await page.keyboard.press('Escape');
	await expect(panel(page)).toHaveCount(0);

	// its entry is copied, and it is removed once the person says so
	const row = works(page).filter({ hasText: 'Gadget' });
	const act = async (name: string) => (await row.hover(), await row.getByRole('button', { name: 'digest…' }).click(), await page.getByRole('menuitem', { name }).click());
	await act('copy its BibTeX entry');
	await expect(said(page)).toContainText('Copied the BibTeX entry of Okafor 2024.');
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(ENTRY);
	const remove = row.getByRole('button', { name: /^Delete / });
	await remove.click();
	const question = page.getByRole('dialog', { name: 'Delete from the library?' });
	await expect(question).toContainText('Gadget <b>towers</b>');
	await expect(question).toContainText('okaforGadgetBTowers2024');
	await expect(question).toContainText('PDF');
	await expect(question).toContainText('This cannot be undone.');
	await expect(question.getByRole('button', { name: 'Cancel' })).toBeFocused();
	await page.keyboard.press('Escape');
	await expect(remove).toBeFocused();
	await remove.press('Enter');
	await question.getByRole('button', { name: 'Cancel' }).click();
	expect(writes.filter((w) => w.endsWith('remove'))).toEqual([]);
	await remove.click();
	await question.getByRole('button', { name: 'Delete' }).click();
	await expect(said(page)).toContainText('Removed Okafor 2024 from the library.');
	await expect(works(page)).toHaveCount(51);
});

test('a file dropped where nothing takes it never takes the page’s place, and in the Library the whole column takes it as the list does', async ({ page }, info) => {
	// dragged by the browser's own input, so that a drop nothing refuses opens the file, as a person's does
	const path = info.outputPath('refs.bib');
	writeFileSync(path, '@misc{drop26, author = {Ravel, Beth}, title = {Dropped widgets}, year = {2026}}');
	const cdp = await page.context().newCDPSession(page);
	const drag = async (x: number, y: number) => {
		const data = { items: [], files: [path], dragOperationsMask: 1 };
		for (const type of ['dragEnter', 'dragOver', 'drop'] as const) await cdp.send('Input.dispatchDragEvent', { type, x, y, data });
	};
	const on = async (what: ReturnType<Page['locator']>) => {
		const box = (await what.boundingBox())!;
		await drag(box.x + box.width / 2, box.y + box.height / 2);
	};
	const home = `http://127.0.0.1:${SERVED}/`;
	await page.goto(home);
	const view = (name: string) => page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name, exact: true });
	const column = page.locator('aside.column');
	await column.waitFor();
	const foot = async () => {
		const box = (await column.boundingBox())!;
		await drag(box.x + box.width / 2, box.y + box.height - 6);
	};
	const left: string[] = [];
	page.on('framenavigated', (f) => f.url() !== home && left.push(f.url()));
	page.context().on('page', (p) => left.push(p.url()));
	for (const name of ['Docs', 'Web', 'Review']) {
		await view(name).click();
		await expect(view(name)).toHaveAttribute('aria-current', 'page');
		await drag(900, 500); // the view itself
		await on(view(name));
		await foot();
	}
	await view('Library').click();
	await page.locator('.works').waitFor();
	await drag(900, 500);
	await expect(rows(page)).toHaveCount(1);
	await on(view('Library')); // the column's head, its part and its foot
	await expect(rows(page)).toHaveCount(2);
	await on(page.getByRole('region', { name: 'Works' }).getByRole('button', { name: /With a PDF/ }));
	await expect(rows(page)).toHaveCount(3);
	await foot();
	await expect(rows(page)).toHaveCount(4);

	// under Settings nothing takes one, and what is half written stands
	await field(page).fill('2401.0');
	await page.getByRole('button', { name: 'Settings' }).click();
	await drag(720, 450);
	await drag(5, 450);
	await page.getByRole('dialog', { name: 'Settings' }).getByRole('button', { name: /close/i }).click();
	await expect(field(page)).toHaveValue('2401.0');
	await expect(rows(page)).toHaveCount(4);

	// beside an open work
	await rows(page).first().getByRole('button', { name: /^Add/ }).click();
	await expect(rows(page)).toHaveCount(3);
	await panel(page).getByRole('button', { name: 'Close' }).click();
	await works(page).filter({ hasText: 'Dropped widgets' }).click();
	await on(page.getByRole('region', { name: 'Dropped widgets' }));
	await expect(rows(page)).toHaveText([/In the library already, as Ravel 2026/]);
	expect(left).toEqual([]);
});

test('what loom cannot read stays in its row to correct, what it was never sent goes back in the field, and Enter within an open entry makes a line', async ({ page }) => {
	await library(page);
	const broken = '@misc{mend1,\n  title = {Mended {first},\n  year = {2001},\n}';
	await field(page).fill(`${broken}\n@misc{mend2, title = {Second}}`);
	await field(page).press('Enter'); // the caret is after the last entry, but the first one's brace is open
	await expect(rows(page)).toHaveCount(0);
	await expect(field(page)).toHaveValue(`${broken}\n@misc{mend2, title = {Second}}\n`);
	await panel(page).getByRole('button', { name: 'read', exact: true }).click();
	await expect(rows(page)).toHaveCount(2);
	const text = rows(page).first().getByRole('textbox');
	await expect(text).toHaveValue(broken);
	await text.fill(broken.replace('{first}', 'first}'));
	await text.blur();
	await expect(rows(page).first()).toContainText('Mended first');
	await expect(rows(page).nth(1)).toContainText('Second');

	await page.route('**/api/library/read', (route) => route.abort());
	await field(page).fill('2401.09876');
	await field(page).press('Enter');
	await expect(rows(page).nth(2)).toContainText('loom serve did not read it.');
	await expect(field(page)).toHaveValue('2401.09876');
});

test('a service that gave no answer is asked again from its row, whose entry is open to fill in', async ({ page }) => {
	let answers = false;
	const row = { state: 'found', entry: '@misc{again1,\n  title = {Asked twice},\n}\n', from: 'arxiv', key: 'again1', title: 'Asked twice', authors: '', year: '', untitled: false, held: null, free: 'again1' };
	await page.route('**/api/library/lookup', (route) => route.fulfill({ json: { rows: [answers ? row : { state: 'unanswered' }] } }));
	await library(page);
	await field(page).fill('2401.04444');
	await field(page).press('Enter');
	await expect(rows(page)).toContainText(['arXiv gave no answer loom could read. Fill in its title and the rest below.']);
	await expect(rows(page).getByRole('textbox')).toHaveValue(/eprint = \{2401.04444\}/);
	answers = true;
	await rows(page).getByRole('button', { name: 'try again' }).click();
	await expect(rows(page)).toContainText(['Asked twice']);
	await expect(rows(page).getByRole('button', { name: 'try again' })).toHaveCount(0);
	// a PDF that says nothing of itself is open to fill in too
	await panel(page).getByLabel('choose files…').last().setInputFiles({ name: 'scan.pdf', mimeType: '', buffer: Buffer.from('%PDF-1.4 nothing') });
	await expect(rows(page).nth(1)).toContainText('Fill in its title and the rest below.');
	await expect(rows(page).nth(1).getByRole('textbox')).toHaveValue(/title = \{\}/);
});

test('Escape closes only what is topmost and loses nothing typed, and closing stops the reading', async ({ page }) => {
	await library(page);
	await page.getByRole('button', { name: 'Settings' }).click();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog', { name: 'Settings' })).toHaveCount(0);
	await expect(panel(page)).toBeVisible();
	await field(page).fill('half');
	await field(page).press('Escape');
	await expect(field(page)).toHaveValue('half');
	await field(page).fill('');
	await field(page).press('Escape');
	await expect(panel(page)).toHaveCount(0);

	let read = 0;
	let go = () => {};
	const held = new Promise<void>((done) => (go = done));
	await page.route('**/api/library/read', async (route) => ((read += 1), await held, route.continue()));
	const bib = (n: number): [string, string] => [`${n}.bib`, `@misc{stop${n}, title = {Stopped ${n}}}`];
	await drop(page, '.works', ...bib(1), bib(2), bib(3));
	await expect.poll(() => read).toBe(1);
	await panel(page).getByRole('button', { name: 'Close' }).click();
	const answered = page.waitForResponse('**/api/library/read');
	go();
	await (await answered).finished();
	await open(page); // a round trip of the page, after which a reading that went on would have asked again
	await expect(panel(page).getByRole('status')).toContainText('Nothing is kept until you add it.');
	await expect(rows(page)).toHaveCount(0);
	expect(read).toBe(1);
});

test('one PDF dropped on a work is its own, undone to none; several go to the panel; and a work added shows though a search hid it', async ({ page }) => {
	await library(page);
	await field(page).fill('@misc{row1, title = {Rowed widgets}, author = {Halberd, Cyril}, year = {2025}}');
	await field(page).press('Enter');
	await panel(page).getByRole('button', { name: 'Close' }).click();
	await page.locator('.works').getByRole('searchbox').fill('nothing is named this');
	await page.getByRole('region', { name: 'Works' }).getByRole('button', { name: /With a PDF/ }).click();
	await open(page);
	await field(page).fill('@misc{row1, title = {Rowed widgets}, author = {Halberd, Cyril}, year = {2025}}');
	await field(page).press('Enter');
	await rows(page).getByRole('button', { name: /^Add/ }).click();
	const row = works(page).filter({ hasText: 'Rowed widgets' });
	await expect(row).toBeVisible();
	await expect(page.locator('.works').getByRole('searchbox')).toHaveValue('');

	const at = `.works tbody tr:has-text("Rowed widgets")`;
	await drop(page, at, 'a.pdf', '%PDF-1.4 a', ['b.pdf', '%PDF-1.4 b']);
	await expect(rows(page)).toHaveCount(2);
	await expect(row.locator('.holds')).toHaveText('');
	await panel(page).getByRole('button', { name: 'Close' }).click();
	await drop(page, at, 'c.bib', '@misc{row2, title = {On a row}}');
	await expect(rows(page)).toContainText(['On a row']);
	await panel(page).getByRole('button', { name: 'Close' }).click();
	await drop(page, at, 'a.pdf', '%PDF-1.4 a');
	await expect(said(page)).toContainText('Kept a.pdf as the PDF of Halberd 2025.');
	await expect(row.locator('.holds')).toHaveText('PDF');
	await said(page).getByRole('button', { name: 'Undo' }).click();
	await expect(said(page)).toContainText('Halberd 2025 has no PDF again.');
	await expect(row.locator('.holds')).toHaveText('');
});

test('the removal question names each document that goes, and the list says which work gave up its key', async ({ page }) => {
	await page.route('**/api/library', async (route) => {
		const res = await route.fetch();
		const body = await res.json();
		body.works.push({ ...body.works[0], id: 'q-ZZZZ-ref', key: 'gonea', title: 'Going', authors: 'Ravel, Beth', year: '2020', pdf: 'sha256:0', tex: true, cited_by_work: false, removable: true });
		body.rekeyed = [{ id: 'q-ZZZZ-ref', was: 'gone', key: 'gonea' }];
		await route.fulfill({ json: body });
	});
	await library(page);
	await field(page).fill('@misc{any1, title = {Any}}');
	await field(page).press('Enter');
	await rows(page).getByRole('button', { name: /^Add/ }).click();
	await expect(page.locator('.works')).toContainText('A bibliography has another work under the key gone, so “Going”, which you added, is now gonea.');
	const row = works(page).filter({ hasText: 'Going' });
	await row.hover();
	await row.getByRole('button', { name: 'digest…' }).click();
	await page.getByRole('menuitem', { name: 'remove it from the library…' }).click();
	await expect(page.getByRole('dialog', { name: 'Delete from the library?' })).toContainText('PDF and TeX source');
	await page.unrouteAll({ behavior: 'ignoreErrors' }); // the list may be asked for again as the test ends
});

test('a batch of PDFs with one twice names the copy’s original at once, adds each work once, and says afterwards what the library then holds', async ({ page }) => {
	await library(page);
	const before = await works(page).count();
	const paper = (n: number, name = `paper ${n}.pdf`): [string, string] => [name, pdf([`Batched lattices ${'abcde'[n - 1]}`]).toString('latin1')];
	await drop(page, '.works', ...paper(1), paper(2), paper(3), paper(4), paper(5), paper(2, 'download.pdf'));
	await expect(rows(page)).toHaveCount(6);
	const copy = rows(page).filter({ hasText: 'download.pdf' });
	await expect(copy).toContainText('The same PDF as “paper 2.pdf” above.');
	await expect(copy.getByRole('button', { name: /^Add/ })).toHaveCount(0);
	await expect(copy.getByRole('button', { name: 'add as another work' })).toBeEnabled();
	const all = panel(page).getByRole('button', { name: /^Add all/ });
	await expect(all).toHaveText('Add all 5');

	// the first left out, its copy is new; and the first dropped again, into the open panel, is then the copy
	await panel(page).getByRole('button', { name: 'Leave out' }).nth(1).click();
	await expect(copy.getByRole('button', { name: /^Add/ })).toBeEnabled();
	await expect(copy).not.toContainText('The same');
	await drop(page, '.works', ...paper(2));
	await expect(rows(page).last()).toContainText('The same PDF as “download.pdf” above.');
	await expect(all).toHaveText('Add all 5');

	await all.click();
	await expect(panel(page).getByRole('status')).toHaveText('Added 5 works to the library.');
	await expect(rows(page)).toHaveCount(1);
	await expect(rows(page)).toContainText([/In the library already, as .*, with this very PDF\./]);
	await expect(rows(page).getByRole('button', { name: 'give it this PDF' })).toHaveCount(0);
	await expect(works(page)).toHaveCount(before + 5);
	await expect(works(page).filter({ hasText: 'Batched lattices' }).filter({ hasText: 'PDF' })).toHaveCount(5);
});

test('a row whose details a look-up or a .bib gives is told from the rows before it by identifier, title and key, and is new again once they differ', async ({ page }) => {
	let go = () => {};
	const held = new Promise<void>((done) => (go = done));
	const entry = '@article{found1,\n  author = {Ravel, Beth},\n  title = {Sieved widgets},\n  doi = {10.1007/sieve},\n  eprint = {2405.00001},\n  archiveprefix = {arXiv},\n}\n';
	await page.route('**/api/library/lookup', async (route) => {
		await held;
		await route.fulfill({ json: { rows: [{ state: 'found', entry, from: 'arxiv', key: 'found1', title: 'Sieved widgets', authors: 'Ravel, Beth', year: '', untitled: false, held: null, free: 'found1' }] } });
	});
	await library(page);
	const before = await works(page).count();
	await field(page).fill('@article{sieve, author = {Ravel, B.}, title = {Widgets, sieved}, doi = {10.1007/SIEVE}}');
	await field(page).press('Enter');
	await expect(rows(page)).toHaveCount(1);
	await panel(page).getByLabel('choose files…').last().setInputFiles({ name: 'sieve.pdf', mimeType: '', buffer: pdf(['arXiv:2405.00001v1 [math.AG] 3 May 2024']) });
	const [first, second, third] = [0, 1, 2].map((n) => rows(page).nth(n));
	await expect(second).toContainText('Looking it up at arXiv…');
	go();
	await expect(second).toContainText('The same work as “Widgets, sieved” above: the same DOI.');
	await drop(page, '.works', 'more.bib', '@misc{third, author = {Beth Ravel}, title = {{S}ieved Widgets}}\n@misc{sieve, title = {Another altogether}}');
	await expect(third).toContainText('The same work as “sieve.pdf” above: the same title and first author.');
	await expect(rows(page).nth(3)).toContainText('The same work as “Widgets, sieved” above: the same key.');
	await expect(panel(page).getByRole('button', { name: /^Add all/ })).toHaveCount(0);

	// the first corrected, the second is its own work, and the third still the second's
	await first.getByRole('button', { name: 'BibTeX' }).click();
	const text = first.getByRole('textbox');
	await text.fill((await text.inputValue()).replace('10.1007/SIEVE', '10.1007/other'));
	await text.blur();
	await expect(second.getByRole('button', { name: /^Add/ })).toBeEnabled();
	await expect(third).toContainText('The same work as “sieve.pdf” above');
	await expect(panel(page).getByRole('button', { name: /^Add all/ })).toHaveText('Add all 2');

	// and a copy is added as a work of its own where the person says it is one
	await third.getByRole('button', { name: 'add as another work' }).click();
	await expect(rows(page)).toHaveCount(3);
	await expect(second).toContainText('In the library already, as Ravel: the same title and first author.');
	await expect(works(page)).toHaveCount(before + 1);
});

const form = (page: Page) => page.getByRole('form', { name: 'Edit details' });
const detail = (page: Page, name: string) => form(page).getByRole('textbox', { name, exact: true });
const button = (page: Page, name: string) => form(page).getByRole('button', { name, exact: true });
const row = (page: Page, title: string) => page.locator('.works tbody tr').filter({ hasText: title });

/** The Library, with a work added of each entry, or of each PDF by its first line. */
async function having(page: Page, ...entries: string[]): Promise<void> {
	await library(page);
	const files = entries.map((w, n) => (w.startsWith('@') ? { name: `${n}.bib`, mimeType: '', buffer: Buffer.from(w) } : { name: `${n}.pdf`, mimeType: '', buffer: pdf([w]) }));
	await panel(page).getByLabel('choose files…').last().setInputFiles(files);
	await expect(rows(page)).toHaveCount(entries.length);
	await panel(page).getByRole('button', { name: entries.length > 1 ? 'Add all' : /^Add / }).click();
	await expect(panel(page)).toHaveCount(0);
}

async function edit(page: Page, title: string): Promise<void> {
	await row(page, title).getByRole('button', { name: /^Edit details for / }).click();
	await expect(form(page)).toBeVisible();
}

test('a wrong title from a PDF is corrected from its row, its key following, and Undo puts it back', async ({ page }) => {
	await having(page, 'of Gadgetry');
	const writes: string[] = [];
	page.on('request', (r) => /library\/(un)?correct/.test(r.url()) && writes.push(new URL(r.url()).pathname));
	await edit(page, 'of Gadgetry');
	await expect(detail(page, 'Title')).toBeFocused();
	await expect(button(page, 'Save')).toBeDisabled();
	await detail(page, 'Title').fill('Towers of {G}adgets');
	await detail(page, 'Authors').fill('Okafor, Ngozi\nAna Kova{\\v{c}}');
	await detail(page, 'Year').fill('1985');
	await expect(detail(page, 'BibTeX')).toHaveValue('@misc{okaforTowersGadgets1985,\n  title = {Towers of {G}adgets},\n  author = {Okafor, Ngozi and Ana Kova{\\v{c}}},\n  year = {1985},\n}\n');
	await expect(detail(page, 'Key')).toHaveValue('okaforTowersGadgets1985');
	expect(writes).toEqual([]);
	await detail(page, 'Year').press('Enter');
	await expect(form(page)).toHaveCount(0);
	await expect(said(page)).toContainText('Saved the details of Okafor and Kovač 1985.');
	await expect(row(page, 'Towers of Gadgets')).toContainText('Okafor and Kovač');
	await expect(row(page, 'Towers of Gadgets').locator('.holds')).toHaveText('PDF');
	await page.locator('.works').getByRole('searchbox').fill('of gadgets');
	await expect(works(page)).toHaveText([/Towers of Gadgets/]);
	await page.locator('.works').getByRole('searchbox').fill('');
	await said(page).getByRole('button', { name: 'Undo' }).click();
	await expect(said(page)).toContainText('Put back the details of Gadgetry had.');
	await expect(row(page, 'of Gadgetry')).toBeVisible();
	await expect(row(page, 'Towers of Gadgets')).toHaveCount(0);
});

test('from a work’s tab its BibTeX and its fields are one thing, and the tab and the column show the change', async ({ page }) => {
	await having(page, 'Pocket edition');
	await row(page, 'Pocket edition').click();
	await page.locator('.tabbed:not(.away)').getByRole('button', { name: 'digest…' }).click();
	await page.getByRole('menuitem', { name: 'edit details…' }).click();
	await detail(page, 'Key').fill('Mine');
	await expect(detail(page, 'BibTeX')).toHaveValue(/^@misc\{Mine,/);
	const text = '@book{Mine,\n  title = {Widgets, complete},\n  publisher = {{W}idget Press},\n  editor = {Halberd, Cyril},\n  year = 1999,\n}\n';
	await detail(page, 'BibTeX').fill(text);
	await expect(detail(page, 'Title')).toHaveValue('Widgets, complete');
	await expect(detail(page, 'Editors')).toHaveValue('Halberd, Cyril');
	await detail(page, 'DOI').fill('https://doi.org/10.1007/whole');
	await detail(page, 'DOI').blur();
	await expect(detail(page, 'DOI')).toHaveValue('10.1007/whole');
	await expect(detail(page, 'BibTeX')).toHaveValue(text.replace('1999,\n', '1999,\n  doi = {10.1007/whole},\n'));
	await button(page, 'Save').click();
	await expect(page.getByRole('tab', { name: 'Halberd 1999' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Widgets, complete' })).toContainText('Halberd · 1999 · PDF');
	await said(page).getByRole('button', { name: 'Undo' }).click();
	await expect(page.getByRole('tab', { name: 'Pocket edition' })).toBeVisible();
});

test('a look-up fills the form and keeps what it does not say, another copy is named, and nothing is written before Save', async ({ page }) => {
	const entry = '@article{found,\n  author = {Vance, Ida},\n  title = {Looms of order two},\n  year = {2019},\n  eprint = {1901.00007},\n  archiveprefix = {arXiv},\n}\n';
	let asked: unknown = null;
	let go = () => {};
	const held = new Promise<void>((done) => (go = done));
	await page.route('**/api/library/lookup', async (route) => ((asked = route.request().postDataJSON()), (asked as { kind: string }).kind === 'arxiv' && (await held), route.fulfill({ json: { rows: [(asked as { kind: string }).kind === 'doi' ? { state: 'off' } : { state: 'found', entry }] } })));
	await having(page, 'of Looms', '@misc{vance, title = {Looms of order two}, author = {Vance, I.}, year = {2018}}');
	await edit(page, 'of Looms');
	await expect(button(page, 'look up this arXiv')).toBeDisabled();
	await detail(page, 'DOI').fill('10.1007/looms');
	await button(page, 'look up this DOI').click();
	await expect(form(page).getByRole('status')).toHaveText('Asking doi.org is off in Settings › Library.');
	await detail(page, 'arXiv').fill('1901.');
	await expect(form(page).getByRole('status')).toHaveText('That is no arXiv number.');
	await expect(button(page, 'Save')).toBeDisabled();
	await expect(detail(page, 'BibTeX')).toHaveValue(/doi = \{10.1007\/looms\}/);
	// what is typed while arXiv is asked stands, in the fields and the BibTeX alike
	await detail(page, 'arXiv').fill('1901.00007');
	await detail(page, 'arXiv').press('Enter');
	await expect(form(page).getByRole('status')).toHaveText('Looking it up at arXiv…');
	await detail(page, 'Year').fill('2020');
	await expect(detail(page, 'BibTeX')).toHaveValue(/year = \{2020\}/);
	go();
	await expect(detail(page, 'Title')).toHaveValue('Looms of order two');
	expect(asked).toEqual({ kind: 'arxiv', values: ['1901.00007'] });
	await expect(detail(page, 'BibTeX')).toHaveValue(/^@article\{vanceLoomsOrderTwo2020,[^]*doi = \{10.1007\/looms\}/);
	await expect(form(page).getByRole('status')).toHaveText('Filled in from arXiv. Nothing is kept until you save. The library has this work already, as Vance 2018: the same title and first author. Saving keeps both.');
	await expect(row(page, 'of Looms')).toBeVisible();
	await detail(page, 'Key').fill('VANCE');
	await expect(form(page).getByRole('status')).toHaveText('Vance 2018 has that key.');
	await detail(page, 'Key').fill('');
	await detail(page, 'Key').blur();
	await expect(detail(page, 'Key')).toHaveValue('vanceLoomsOrderTwo2020');
	await button(page, 'Save').click();
	await expect(row(page, 'Looms of order two')).toHaveCount(2);
});

test('Cancel and Escape ask before what was typed goes, as another work’s form does, and what cannot be saved says why', async ({ page }) => {
	await having(page, 'Escaped one', 'Escaped two');
	await edit(page, 'Escaped one');
	await page.keyboard.press('Escape');
	await expect(form(page)).toHaveCount(0);
	await expect(row(page, 'Escaped one').getByRole('button', { name: /^Edit details for / })).toBeFocused();
	await edit(page, 'Escaped one');
	await detail(page, 'Title').fill('');
	await expect(form(page).getByRole('status')).toHaveText('It needs a title.');
	await detail(page, 'Title').fill('Half a ti');
	await detail(page, 'Title').press('Enter');
	await expect(detail(page, 'Authors')).toBeFocused();
	await detail(page, 'Authors').fill('Ida Vance, Beth Ravel, Cyril Halberd');
	await expect(form(page).getByRole('status')).toHaveText('One name a line, as Last, First.');
	for (const leave of [() => page.keyboard.press('Escape'), () => button(page, 'Cancel').click()]) {
		await leave();
		await expect(form(page).getByRole('alert')).toHaveText('Leave without saving your changes?');
		await button(page, 'Keep editing').click();
		await expect(detail(page, 'Title')).toHaveValue('Half a ti');
	}
	await detail(page, 'BibTeX').fill('@misc{x, title = {open');
	await expect(form(page).getByRole('status')).toHaveText('The BibTeX is not one entry loom can read.');
	await expect(button(page, 'Save')).toBeDisabled();
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Docs', exact: true }).click();
	await page.keyboard.press('Escape');
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Library', exact: true }).click();
	await expect(detail(page, 'BibTeX')).toHaveValue('@misc{x, title = {open');
	await page.keyboard.press('Escape');
	await button(page, 'Discard them').click();
	await expect(form(page)).toHaveCount(0);
	await expect(row(page, 'Escaped one')).toBeVisible();

	await edit(page, 'Escaped one');
	await detail(page, 'Title').fill('Changed');
	await page.evaluate(() => document.querySelector<HTMLElement>('.works')!.scrollTo(0, 0));
	await page.locator('.works tbody tr').filter({ hasText: 'Escaped two' }).getByRole('button', { name: 'digest…' }).dispatchEvent('click');
	await page.getByRole('menuitem', { name: 'edit details…' }).click();
	await button(page, 'Discard them').click();
	await expect(detail(page, 'Title')).toHaveValue('Escaped two');
});

test('the Works row keeps a search through editing, cancellation and deletion, with no tab opened', async ({ page }) => {
	await having(page, '@misc{trailA, title={Field sample A}}', '@misc{trailB, title={Field sample B}}');
	const search = page.getByRole('searchbox');
	await search.fill('Field sample');
	const tabs = page.getByRole('tablist', { name: 'Works and the works open' }).getByRole('tab');
	await edit(page, 'Field sample A');
	await detail(page, 'Title').fill('Field sample corrected');
	await button(page, 'Save').click();
	const changed = row(page, 'Field sample corrected');
	await expect(changed).toBeVisible();
	const remove = changed.getByRole('button', { name: /^Delete / });
	await remove.click();
	await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click();
	await expect(search).toHaveValue('Field sample');
	await expect(remove).toBeFocused();
	await remove.click();
	await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
	await expect(changed).toHaveCount(0);
	await expect(search).toHaveValue('Field sample');
	await expect(works(page)).toHaveCount(1);
	await expect(works(page)).toContainText('Field sample B');
	await expect(tabs).toHaveCount(1);
	await library(page, false);
	await expect(row(page, 'Field sample B')).toBeVisible();
	await expect(row(page, 'Field sample corrected')).toHaveCount(0);
});
