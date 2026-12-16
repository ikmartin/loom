import type { Page } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The file a quilt opens on, against a stand-in for `loom serve` (`stand-in.ts`): shown in front as a browser tab first comes to the quilt, or comes back once loom was started again, beside the tabs kept, which stay as they were; a reload and an address naming a place keep to where the person was; one no tab shows is said once on the page and in Settings, where the field that names it completes from the files a tab can show.

const files = [
	{ path: 'draft.tex', opens: 'document' },
	{ path: 'home.html', opens: 'widget' },
	{ path: 'notes/a.md', opens: 'markup' },
	{ path: 'notes/b.md', opens: 'markup' },
	{ path: 'plan.pdf', opens: 'pdf' },
	{ path: 'quilt.toml', opens: 'text' },
	{ path: 'table.csv', opens: 'app' }
];
const KEPT = { tabs: [{ path: 'notes/a.md', line: 3 }, { path: 'plan.pdf' }], shown: 1 };

async function stand(page: Page, open_on: { path: string; why: string | null } | null, at = '/') {
	const listing = { quilt: 'paper', files, open_on };
	await page.route('**/api/file?*', (route) => route.fulfill({ body: pdf(['plan']), contentType: 'application/pdf' }));
	await page.route('**/api/page?*', (route) => route.fulfill({ json: { html: '<p data-line="1">Words.</p>', why: null, message: '', refused: [] } }));
	await page.route('**/api/macros', (route) => route.fulfill({ json: {} }));
	const server = await serve(page, { 1: pdf(['one']) }, {}, new Set(), listing, KEPT);
	await page.goto(at);
	await expect(tabs(page).first()).toBeVisible();
	return { server, listing };
}

const tabs = (page: Page) => page.getByRole('tab');
const front = (page: Page) => page.getByRole('tab', { selected: true });
const notice = (page: Page) => page.locator('.unopened');

for (const path of ['home.html', 'notes/b.md', 'draft.tex']) {
	test(`a quilt set to ${path} opens on it, its two other tabs kept, and a reload stays put until loom is started again`, async ({ page }) => {
		const name = path.split('/').pop()!;
		const { server } = await stand(page, { path, why: null });
		await expect(front(page)).toHaveText(name);
		await expect(tabs(page)).toHaveText(['a.md', 'plan.pdf', name]);
		expect(server.tabs()!.tabs[0]).toMatchObject(KEPT.tabs[0]);
		await tabs(page).nth(1).click();
		await expect.poll(() => server.tabs()!.shown).toBe(1);
		await page.reload();
		await page.waitForTimeout(500); // the files are listed by then
		await expect(front(page)).toHaveText('plan.pdf');
		// loom started again leaves an open page where it is, and the page opened again after that is afresh
		server.next({ run: 'second', files: 2 });
		await page.waitForTimeout(300);
		await expect(front(page)).toHaveText('plan.pdf');
		await page.reload();
		await expect(front(page)).toHaveText('plan.pdf');
		await page.goto('about:blank');
		server.next({ run: 'third' });
		await page.goto('/');
		await expect(front(page)).toHaveText(name);
		await expect(tabs(page)).toHaveCount(3);
	});
}

test('with none set, or at an address that names a place, a quilt opens on the tab last in front', async ({ page, context }) => {
	await stand(page, null);
	await expect(front(page)).toHaveText('plan.pdf');
	const other = await context.newPage();
	await stand(other, { path: 'home.html', why: null }, '/#notes/a.md');
	await expect(front(other)).toHaveText('plan.pdf');
	await expect(tabs(other)).toHaveCount(2);
});

test('a file no tab shows opens nothing, and the page says which and why once, at its foot', async ({ page }) => {
	await stand(page, { path: 'gone.html', why: 'missing' });
	await expect(front(page)).toHaveText('plan.pdf');
	await expect(tabs(page)).toHaveCount(2);
	await expect(notice(page)).toContainText('gone.html is not in this quilt');
	const [line, pane] = [(await notice(page).boundingBox())!, (await page.locator('.readers').boundingBox())!];
	expect(line.y + line.height).toBeCloseTo(pane.y + pane.height, 0);
	await page.reload();
	await expect(front(page)).toHaveText('plan.pdf');
	await expect(notice(page)).toBeHidden();
});

test('Settings names the file, completing from those a tab can show, says why one opens nothing, and is cleared by emptying it', async ({ page }) => {
	const { server, listing } = await stand(page, null);
	await page.getByRole('button', { name: 'Settings' }).click();
	const window = page.getByRole('dialog', { name: 'Settings' });
	await window.getByRole('navigation').getByRole('button', { name: 'Documents' }).click();
	const field = window.getByRole('combobox', { name: 'Open on' });
	const why = window.getByRole('status', { name: 'Open on' });
	await expect(field).toHaveValue('');
	expect(await field.evaluate((el) => [...(el as HTMLInputElement).list!.options].map((o) => o.value))).toEqual(['draft.tex', 'home.html', 'notes/a.md', 'notes/b.md', 'plan.pdf', 'quilt.toml']);
	const row = await field.boundingBox();
	for (const [path, reason, said] of [['gone.html', 'missing', 'is not in this quilt'], ['../x.html', 'outside', 'is not inside this quilt'], ['.x.html', 'hidden', 'is left out of Docs’ file tree'], ['table.csv', 'kind', 'is of a kind no tab shows']]) {
		await field.fill(path);
		await field.press('Enter');
		await expect.poll(() => server.quilt().viewer.open_on).toBe(path);
		listing.open_on = { path, why: reason };
		server.next({ settings: Math.random() });
		await expect(why).toHaveText(new RegExp(`^${path.replaceAll('.', '\\.')} ${said}`));
		expect(await field.boundingBox()).toEqual(row);
	}
	await field.fill('');
	await field.press('Enter');
	await expect.poll(() => server.quilt().viewer.open_on).toBe('');
	await expect(why).toHaveText('');
	// what is set while the page is open moves no tab
	await expect(tabs(page)).toHaveCount(2);
	await expect(notice(page)).toBeHidden();
});
