import { writeFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { SERVED } from '../../playwright.config';
import { pdf } from './stand-in';

// Works added by hand, against the real `loom serve` (`served.py`) on a quilt with no document: from the empty list and the column, each thing pasted, chosen or dropped is a row that writes nothing until Add; a row the library holds says which work and offers it the PDF; an entry is corrected as BibTeX; and a work added by hand is copied out and removed, asked first. A file dropped where nothing takes it, in any view, leaves the page as it was. What arXiv and doi.org say is answered here; the server's own requests go nowhere.

const ENTRY = '@misc{okaforGadgetBTowers2024,\n  author = {Okafor, Ngozi},\n  title = {Gadget <b>towers</b>},\n  year = {2024},\n  eprint = {2401.01234},\n  archiveprefix = {arXiv},\n}\n';
const panel = (page: Page) => page.getByRole('dialog', { name: 'Add works' });
const field = (page: Page) => panel(page).getByRole('textbox', { name: 'arXiv numbers, DOIs, links to either, or BibTeX entries' });
const rows = (page: Page) => panel(page).locator('li');
const works = (page: Page) => page.locator('.works tbody tr');
const said = (page: Page) => page.locator('.said[role="status"]');
const open = (page: Page) => page.getByRole('region', { name: 'Works' }).getByRole('button', { name: 'add works…' }).click();

async function drop(page: Page, onto: string, name: string, body: string): Promise<void> {
	const files = await page.evaluateHandle(([name, body]) => {
		const t = new DataTransfer();
		t.items.add(new File([body], name));
		return t;
	}, [name, body]);
	for (const type of ['dragover', 'drop']) await page.dispatchEvent(onto, type, { dataTransfer: files });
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
	await act('remove it from the library…');
	await expect(said(page)).toContainText('Remove Okafor 2024 from the library, with the PDF loom keeps of it? This cannot be undone.');
	expect(writes.filter((w) => w.endsWith('remove'))).toEqual([]);
	await said(page).getByRole('button', { name: 'Remove', exact: true }).click();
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
	const foot = page.getByText('connected to loom serve');
	await foot.waitFor();
	const left: string[] = [];
	page.on('framenavigated', (f) => f.url() !== home && left.push(f.url()));
	page.context().on('page', (p) => left.push(p.url()));
	for (const name of ['Docs', 'Web', 'Review']) {
		await view(name).click();
		await expect(view(name)).toHaveAttribute('aria-current', 'page');
		await drag(900, 500); // the view itself
		await on(view(name));
		await on(foot);
	}
	await view('Library').click();
	await page.locator('.works').waitFor();
	await drag(900, 500);
	await expect(rows(page)).toHaveCount(1);
	await on(view('Library')); // the column's head, its part and its foot
	await expect(rows(page)).toHaveCount(2);
	await on(page.getByRole('region', { name: 'Works' }).getByRole('button', { name: /With a PDF/ }));
	await expect(rows(page)).toHaveCount(3);
	await on(foot);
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
