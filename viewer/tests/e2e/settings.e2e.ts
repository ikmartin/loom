import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, SETTINGS } from './stand-in';

// Settings, the window the gear opens over the page, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the person's settings as their file would: its sections down the left, each page saying where it is kept, closed by Escape, a click outside or ×; each setting changing what it says at once, sent to be written and holding after a reload; the PDF's pages dark only under the dark theme; a change loom serve refuses said; and the settings following their file when another tab changes it.

const listing = {
	quilt: 'quant',
	files: [
		{ path: 'paper/draft.tex', opens: 'document' },
		{ path: 'notes/a.md', opens: 'markup' }
	]
};

async function stand(page: Page, width = 1440, reports: Record<number, object> = {}) {
	await page.setViewportSize({ width, height: 900 });
	const server = await serve(page, { 1: pdf(['one', 'two', 'three']) }, reports, new Set(), listing);
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html: '<h2 data-line="1">Words</h2><p data-line="2">A page of words.</p>', why: null, message: '', refused: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	return server;
}

const window = (page: Page) => page.getByRole('dialog', { name: 'Settings' });
const section = (page: Page, name: string) => window(page).getByRole('navigation').getByRole('button', { name });
const html = (page: Page, name: string) => page.evaluate((n) => document.documentElement.getAttribute(n), name);

for (const width of [1440, 720]) {
	test(`at ${width} wide the gear opens Settings over the page, its sections each saying where they are kept, and Escape, a click outside or × closes it`, async ({ page }) => {
		await stand(page, width);
		if (width < 1000) await page.getByRole('button', { name: 'Show the column' }).click();
		const gear = page.getByRole('button', { name: 'Settings' });
		await gear.click();
		await expect(window(page)).toBeVisible();
		const names = await window(page).getByRole('navigation').getByRole('button').allTextContents();
		expect(names.map((n) => n.trim())).toEqual(['Profile', 'Appearance', 'Files', 'Reader', 'Library', 'Web connections', 'Notes', 'Documents', 'Agents', 'Variants']);
		for (const name of names.slice(0, 7)) {
			await section(page, name.trim()).click();
			await expect(window(page).getByRole('heading', { level: 2, name: name.trim() })).toBeVisible();
			await expect(window(page)).toContainText('Kept for you on this computer in ~/.config/loom/config.toml, for every quilt.');
		}
		// every section name and control explains itself in a hover card
		await page.mouse.move(5, 5);
		await section(page, 'Files').hover();
		await expect(page.getByRole('tooltip')).toContainText('Which of the quilt’s files Docs lists, the editor Open in starts for a text file, and the folders loom leaves out of the quilt.');
		await section(page, 'Files').click();
		await window(page).getByRole('switch', { name: 'Hide aux LaTeX files' }).hover();
		await expect(page.getByRole('tooltip')).toContainText('Click to list them.');
		const box = (await window(page).boundingBox())!;
		expect(box.width).toBeLessThanOrEqual(width - 24);

		await page.keyboard.press('Escape');
		await expect(window(page)).toBeHidden();
		await gear.click();
		// it opens again on the section left open
		await expect(window(page).getByRole('heading', { level: 2, name: 'Files' })).toBeVisible();
		await page.mouse.click(4, 890);
		await expect(window(page)).toBeHidden();
		await gear.click();
		await window(page).getByRole('button', { name: 'Close settings' }).click();
		await expect(window(page)).toBeHidden();
		await expect(gear).toBeFocused();
	});
}

test('each setting changes what it says at once, is sent to be written, and holds after a reload', async ({ page }) => {
	const server = await stand(page);
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: '▸ notes' }).click();
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: 'a.md' }).click();
	const body = page.locator('.rendered .body');
	await expect(body).toContainText('A page of words.');
	const looks = () => body.evaluate((el) => ({ face: getComputedStyle(el).fontFamily, head: getComputedStyle(el.querySelector('h2')!).fontFamily, size: getComputedStyle(el).fontSize, width: getComputedStyle(el).maxWidth, paper: getComputedStyle(el.parentElement!).backgroundColor }));
	const before = await looks();
	expect(before.face).toContain('Palatino');
	expect(before.head).toBe(before.face);

	await page.getByRole('button', { name: 'Settings' }).click();
	const name = window(page).getByRole('textbox', { name: 'Your name' });
	await name.fill('Ada Lovelace');
	await name.press('Enter');
	await expect.poll(() => server.settings().author.name).toBe('Ada Lovelace');

	await section(page, 'Appearance').click();
	await window(page).getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: 'Dark' }).click();
	await window(page).getByRole('radiogroup', { name: 'Typeface' }).getByRole('radio', { name: 'Sans' }).click();
	await window(page).getByRole('radiogroup', { name: 'Size' }).getByRole('radio', { name: 'L' }).click();
	await window(page).getByRole('radiogroup', { name: 'Width' }).getByRole('radio', { name: 'Wide' }).click();
	expect(await html(page, 'data-theme')).toBe('dark');
	const after = await looks();
	expect(after.face).not.toContain('Palatino');
	expect(after.head).toBe(after.face);
	expect([after.size, after.width]).toEqual(['19px', 'none']);
	expect(after.paper).not.toBe(before.paper);
	await expect(window(page).getByRole('note', { name: 'How rendered text reads' })).toHaveCSS('font-size', '19px');

	await section(page, 'Files').click();
	await window(page).getByRole('switch', { name: 'Hide agent config files' }).check();
	await window(page).getByRole('switch', { name: 'Hide aux LaTeX files' }).uncheck();
	await expect.poll(() => server.settings().files).toEqual({ hide_aux: false, hide_agent_config: true });
	await expect.poll(() => server.settings().appearance).toEqual({ theme: 'dark', typeface: 'sans', size: 'large', width: 'wide', dark_pages: false });
	// fetching from arXiv is on until the person turns it off, and says it fetches nothing else
	await section(page, 'Library').click();
	await expect(window(page)).toContainText('It fetches nothing else.');
	await window(page).getByRole('switch', { name: 'Fetch from arXiv' }).uncheck();
	await expect.poll(() => server.settings().library).toEqual({ fetch: false, doi: true, folder: '', widget_internet: false });
	await page.keyboard.press('Escape');

	await page.reload();
	await expect(body).toContainText('A page of words.');
	expect([await html(page, 'data-theme'), await html(page, 'data-face'), await html(page, 'data-size'), await html(page, 'data-width')]).toEqual(['dark', 'sans', 'large', 'wide']);
	await page.getByRole('button', { name: 'Settings' }).click();
	await expect(window(page).getByRole('textbox', { name: 'Your name' })).toHaveValue('Ada Lovelace');
	await section(page, 'Files').click();
	await expect(window(page).getByRole('switch', { name: 'Hide aux LaTeX files' })).not.toBeChecked();
	await section(page, 'Library').click();
	await expect(window(page).getByRole('switch', { name: 'Fetch from arXiv' })).not.toBeChecked();
});

test('Web connections lists the sites this quilt’s pages may fetch from in its quilt.toml, adds a bare host as an https origin, refuses what loom cannot use under the field, and keeps the person’s switch for every https site apart', async ({ page }) => {
	const server = await stand(page);
	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Web connections').click();
	await expect(window(page)).toContainText('Kept for you on this computer');
	const field = window(page).getByRole('textbox', { name: 'A site to allow' });
	await expect(window(page)).toContainText('No site is listed');
	await field.fill(' Status.Example.ts.net/ ');
	await window(page).getByRole('button', { name: 'Allow' }).click();
	await expect.poll(() => server.quilt().widgets.sites).toEqual(['https://status.example.ts.net']);
	await expect(window(page).getByRole('button', { name: 'Stop allowing https://status.example.ts.net' })).toBeVisible();
	await expect(field).toHaveValue('');
	// the person's switch is theirs, in their own file, and does not touch the list
	await window(page).getByRole('switch', { name: 'Allow any https site' }).check();
	await expect.poll(() => server.settings().library).toMatchObject({ widget_internet: true });
	expect(server.quilt().widgets.sites).toEqual(['https://status.example.ts.net']);
	await window(page).getByRole('switch', { name: 'Allow any https site' }).uncheck();
	await window(page).getByRole('button', { name: 'Stop allowing https://status.example.ts.net' }).click();
	await expect.poll(() => server.quilt().widgets.sites).toEqual([]);
	await expect(window(page).getByRole('button', { name: 'Remove all' })).toBeDisabled();
	// the folders its pages may read, a list of patterns as the others are
	const read = window(page).getByRole('group', { name: 'Folders this quilt’s pages may read' });
	await expect(read.getByText('None: this quilt’s pages read only the files Docs lists.')).toBeVisible();
	await read.getByRole('textbox', { name: 'A pattern pages may read' }).fill('/data/pipeline/');
	await read.getByRole('button', { name: 'Add' }).click();
	await expect.poll(() => server.quilt().widgets).toEqual({ sites: [], read: ['/data/pipeline/'] });
	await read.getByRole('button', { name: 'Stop pages reading /data/pipeline/' }).click();
	await expect.poll(() => server.quilt().widgets.read).toEqual([]);
});

test('at 1440 wide Settings › Files adds and removes a folder loom leaves out, kept in the quilt’s quilt.toml beside the person’s own settings', async ({ page }) => {
	const server = await stand(page);
	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Files').click();
	await expect(window(page)).toContainText('kept in its quilt.toml under [files] ignore');
	const ignore = window(page).getByRole('group', { name: 'Folders loom leaves out' });
	await expect(ignore.getByText('Nothing beyond what git ignores.')).toBeVisible();
	const field = ignore.getByRole('textbox', { name: 'A pattern loom leaves out' });
	await field.fill('dev/');
	await ignore.getByRole('button', { name: 'Add' }).click();
	await expect.poll(() => server.quilt().files.ignore).toEqual(['dev/']);
	await expect(field).toHaveValue('');
	await expect.poll(() => server.settings().files).toMatchObject({ hide_aux: true, hide_agent_config: false }); // the person's own settings untouched
	await ignore.getByRole('button', { name: 'Take dev/ back into the quilt' }).click();
	await expect.poll(() => server.quilt().files.ignore).toEqual([]);
	await expect(ignore.getByText('Nothing beyond what git ignores.')).toBeVisible();
});

test('at 1440 wide a note’s lines run 46 rem at Narrow and 60 rem at Medium, as loom starts, and across the whole pane less its gutters at Wide', async ({ page }) => {
	await stand(page);
	await page.unroute('**/api/page?*');
	await page.route('**/api/page?*', (route: Route) => route.fulfill({ json: { html: `<p data-line="1">${'A line of words that runs on. '.repeat(80)}</p>`, why: null, message: '', refused: [] } }));
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: '▸ notes' }).click();
	await page.getByRole('region', { name: 'Files' }).getByRole('button', { name: 'a.md' }).click();
	const line = () => page.locator('.rendered p').evaluate((el) => el.getBoundingClientRect().width);
	const pane = () => page.locator('.rendered').evaluate((el) => el.clientWidth);
	await expect(page.locator('.rendered p')).toContainText('runs on');
	expect(await html(page, 'data-width')).toBe('medium');
	expect(await line()).toBe(60 * 13 - 64);
	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Appearance').click();
	const widths = window(page).getByRole('radiogroup', { name: 'Width' });
	await widths.getByRole('radio', { name: 'Narrow' }).click();
	await expect.poll(line).toBe(46 * 13 - 64);
	await widths.getByRole('radio', { name: 'Wide' }).click();
	await expect.poll(line).toBe((await pane()) - 64);
	expect(await pane()).toBeGreaterThan(1000);
});

/** A note and a suggestion marked on the stand-in's line of text, on page 1. */
const spot = { by: 'person', time: '2026-12-02T10:00:00+00:00', body: '', state: 'placed', result: null, span: [0, 4], now: 'one', boxes: [[1, 72, 590, 300, 640]] };
const marked = { comments: [{ ...spot, id: 'm-aaaaaaaa', quote: 'one' }], suggestions: [{ ...spot, id: 's-aaaaaaaa', old: 'one', new: 'won', boxes: [[1, 72, 560, 300, 590]] }], problems: [] };

test('the PDF’s pages turn dark only where the person asks and the dark theme shows, their marks lightened onto them rather than sunk, and the switch says it waits for Dark', async ({ page }) => {
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: marked }));
	await stand(page, 1440, { 1: { block: { paper: 792, left: 72, width: 468, top: 72, height: 648 }, results: [] } });
	const canvas = page.locator('.reader.pages .page canvas').first();
	const note = page.locator('.reader.pages .mark.comment').first();
	const suggestion = page.locator('.reader.pages .mark.suggestion').first();
	await expect(canvas).toBeAttached();
	await expect(note).toBeAttached();
	const look = (mark: typeof note) => mark.evaluate((el) => [getComputedStyle(el).mixBlendMode, getComputedStyle(el).backgroundColor, getComputedStyle(el).backgroundImage]);
	const light = { note: await look(note), suggestion: await look(suggestion) };
	expect([light.note[0], light.suggestion[0]]).toEqual(['multiply', 'multiply']);

	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Appearance').click();
	const darkPages = window(page).getByRole('switch', { name: 'Dark pages' });
	await window(page).getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: 'Light' }).click();
	await darkPages.check();
	expect(await html(page, 'data-pages')).toBeNull();
	await expect(canvas).toHaveCSS('filter', 'none');
	// under Light it is faint, and says it acts under Dark
	await expect(darkPages).toHaveCSS('opacity', '0.45');
	await expect(window(page)).toContainText('It acts under the dark theme, and the theme is light now.');
	await window(page).getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: 'Dark' }).click();
	await expect(darkPages).toHaveCSS('opacity', '1');
	await expect(window(page)).not.toContainText('the theme is light now');
	expect(await html(page, 'data-pages')).toBe('dark');
	await expect(canvas).toHaveCSS('filter', /invert/);
	// the marks are screened onto the dark page, so a wash lightens it under light ink and the suggestion's line stays bright
	const dark = { note: await look(note), suggestion: await look(suggestion) };
	expect([dark.note[0], dark.suggestion[0]]).toEqual(['screen', 'screen']);
	expect(dark.suggestion[2]).toContain('rgba(255, 128, 100, 0.95)');
	await darkPages.uncheck();
	await expect(canvas).toHaveCSS('filter', 'none');
	expect((await look(note))[0]).toBe('multiply');
});

for (const width of [1440, 720]) {
	test(`at ${width} wide the Reader's settings stand first, above the window's fold, and the leader's button holds still under the pointer`, async ({ page }) => {
		await stand(page, width);
		await page.getByRole('button', { name: 'Settings' }).click();
		await section(page, 'Reader').click();
		const fold = (await window(page).boundingBox())!;
		for (const name of ['Marks on the page', 'Zoom', 'Review copy']) {
			const box = (await window(page).getByRole('radiogroup', { name }).boundingBox())!;
			expect(box.y + box.height, name).toBeLessThan(fold.y + fold.height);
		}
		const chord = window(page).getByRole('button', { name: 'Leader key' });
		const keys = window(page).getByText('After the leader', { exact: true });
		const at = { chord: (await chord.boundingBox())!, keys: (await keys.boundingBox())! };
		await chord.click();
		await expect(chord).toHaveText('press the new leader…');
		await page.keyboard.press('j');
		await expect(window(page).getByRole('alert')).toHaveText('A leader holds Ctrl, Alt or ⌘, so it is never typed.');
		expect(await chord.boundingBox()).toEqual(at.chord);
		expect(await keys.boundingBox()).toEqual(at.keys);
		await page.keyboard.press('Control+j');
		await expect(chord).toHaveText('Ctrl-j');
		expect(await chord.boundingBox()).toEqual(at.chord);
		expect(await keys.boundingBox()).toEqual(at.keys);
		// the way back stands beside the button, never under the pointer left on it
		const back = (await window(page).getByRole('button', { name: 'Back to Ctrl-l' }).boundingBox())!;
		expect(back.x).toBeGreaterThan(at.chord.x + at.chord.width);
		await expect(page.getByRole('tooltip')).toHaveCount(0);
	});
}

test('what loom passed over in the file is said on the section it concerns alone', async ({ page }) => {
	const server = await stand(page);
	await page.route('**/api/settings', (route: Route) =>
		route.request().method() === 'GET'
			? route.fulfill({ json: { where: '~/.config/loom/config.toml', settings: SETTINGS, problems: [{ table: 'reader', said: 'reader.leader is a chord holding Ctrl, Alt or ⌘; ignored' }] } })
			: route.fallback()
	);
	server.next({ settings: 2 });
	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Reader').click();
	await expect(window(page).getByRole('note').filter({ hasText: 'passed over' })).toBeVisible();
	await section(page, 'Profile').click();
	await expect(window(page).getByRole('note').filter({ hasText: 'passed over' })).toHaveCount(0);
	await section(page, 'Appearance').click();
	await expect(window(page).getByRole('note').filter({ hasText: 'passed over' })).toHaveCount(0);
	await section(page, 'Reader').click();
	await expect(window(page).getByRole('note').filter({ hasText: 'passed over' })).toContainText('reader.leader is a chord');
});

test('a change loom serve does not write is said, and the setting shows what is kept', async ({ page }) => {
	await stand(page);
	await page.route('**/api/settings', (route: Route) => (route.request().method() === 'POST' ? route.fulfill({ status: 409, json: { error: 'refused', message: 'your config file does not read' } }) : route.fallback()));
	await page.getByRole('button', { name: 'Settings' }).click();
	await section(page, 'Appearance').click();
	const dark = window(page).getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: 'Dark' });
	await dark.click();
	await expect(window(page).getByRole('alert')).toHaveText('Not saved: your config file does not read');
	await expect(dark).toHaveAttribute('aria-checked', 'false');
	expect(await html(page, 'data-theme')).toBeNull();
});

test('the settings follow their file: a change from another tab shows once loom serve says the file changed', async ({ page }) => {
	const server = await stand(page);
	server.write('appearance', 'theme', 'dark');
	server.write('reader', 'leader', 'Alt-j');
	expect(await html(page, 'data-theme')).toBeNull();
	server.next({ settings: 2 });
	await expect.poll(() => html(page, 'data-theme')).toBe('dark');
	await page.keyboard.press('Alt+j');
	await expect(page.getByRole('dialog', { name: 'commands after the leader' })).toContainText('Alt-j');
});

test('a name typed and left by a click outside or Escape is saved, and closing the window over the field throws nothing, however often it opens', async ({ page }) => {
	const server = await stand(page);
	const gear = page.getByRole('button', { name: 'Settings' });
	const name = window(page).getByRole('textbox', { name: 'Your name' });
	await gear.click();
	await page.mouse.click(1350, 500);
	await expect(window(page)).toBeHidden();
	await gear.click();
	await name.fill('Ada O');
	// its hover card up, as focus brings it, while the field goes with the window
	await expect(page.getByRole('tooltip')).toContainText('Type your name');
	await page.mouse.click(1350, 500);
	await expect(window(page)).toBeHidden();
	await expect.poll(() => server.settings().author.name).toBe('Ada O');
	await gear.click();
	await name.fill('Ada Lovelace');
	await page.keyboard.press('Escape');
	await expect(window(page)).toBeHidden();
	await expect.poll(() => server.settings().author.name).toBe('Ada Lovelace');
});

test('Settings offers restart when served by the CLI, asks first, and reloads only after a new run answers', async ({ page }) => {
	const server = await stand(page);
	const posts: unknown[] = [];
	await page.route('**/api/restart', (route) => {
		posts.push(route.request().postDataJSON());
		return route.fulfill({ status: posts.length === 1 ? 409 : 202 });
	});
	await page.getByRole('button', { name: 'Settings' }).click();
	const restart = window(page).getByRole('button', { name: 'Restart server' });
	const confirm = window(page).getByRole('button', { name: 'Restart and reload' });
	await expect(restart).toHaveCount(0);
	server.next({ restartable: true });
	await restart.click();
	await window(page).getByRole('button', { name: 'Cancel', exact: true }).click();
	expect(posts).toEqual([]);
	await restart.click();
	server.next({ run: 'another' });
	await expect(confirm).toHaveCount(0);
	await restart.click();
	await confirm.click();
	await expect(window(page).getByRole('alert')).toContainText('busy');
	await restart.click();
	await confirm.click();
	await expect(window(page).getByRole('status')).toContainText('Restarting');
	expect(posts).toEqual([{ run: 'another' }, { run: 'another' }]);
	await page.keyboard.press('Escape');
	await expect(window(page)).toBeVisible();
	const loaded = page.waitForEvent('load');
	server.next({ run: 'second' });
	await loaded;
	await expect(window(page)).toBeHidden();
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
});

test('GitHub is opt-in and only the reviewed snapshot is sent after a separate click', async ({ page }) => {
	const server = await stand(page, 720);
	const posts: Record<string, string>[] = [];
	let pushed = false;
	await page.route('**/api/history', (route) => {
		const body = route.request().postDataJSON();
		posts.push(body);
		if (body.action === 'review') return route.fulfill({json: {source: 'abcdef123', token: 'one', files: [{path:'paper.tex', added:'1', removed:'0'}], diff:'+A result', ahead: 2}});
		if (body.action === 'push') {
			pushed = true;
			return route.fulfill({json:{commit:'123456789abc'}});
		}
		return route.fulfill({json:{project:'author/quilt', checkpoint: '1800000000', published: '1800000000', ahead:!pushed}});
	});
	await page.getByRole('button', { name: 'Show the column' }).click();
	await page.getByRole('button', { name: 'Settings' }).click();
	const dialog = window(page);
	await expect(section(page, 'GitHub')).toHaveCount(0);
	server.next({ history:true });
	await section(page, 'GitHub').click();
	await expect(dialog).toContainText('author/quilt');
	const push = dialog.getByRole('button',{name:'Push to GitHub'});
	await expect(push).toHaveCount(0);
	await dialog.getByRole('button',{name:'Review changes'}).click();
	await expect(dialog).toContainText('paper.tex');
	await dialog.getByText('View diff').click();
	await expect(dialog).toContainText('+A result');
	await dialog.getByRole('button',{name:'Cancel'}).click();
	expect(posts.some((b) => b.action === 'push')).toBe(false);
	await dialog.getByRole('button',{name:'Review changes'}).click();
	await dialog.getByLabel('Commit message').fill('New result');
	await push.click();
	await expect(dialog).toContainText('123456789');
	expect(posts.filter((b) => b.action === 'push')).toEqual([{action:'push',token:'one',message:'New result'}]);
	await expect(push).toHaveCount(0);
});

test('a coauthor has a fixed signature, personal reading preferences and no shared settings or server controls', async ({page}) => {
	const server=await stand(page);
	server.next({account:{name:'Ada',owner:false}});
	await page.getByRole('button',{name:'Settings'}).click();
	const dialog = window(page);
	await expect(dialog).toContainText('Ada');
	await expect(dialog).toContainText('Coauthor');
	await expect(dialog.getByRole('textbox')).toHaveCount(0);
	expect(await dialog.getByRole('navigation').getByRole('button').allTextContents()).toEqual(['Profile','Appearance','Reader']);
	await expect(dialog.getByRole('button',{name:'Restart server'})).toHaveCount(0);
	await section(page,'Reader').click();
	await expect(dialog.getByRole('heading',{name:'Reader'})).toBeVisible();
});

test('Only the owner can check, pause and confirm a desktop release or a rollback', async ({ page }) => {
	const server = await stand(page, 720);
	const calls: string[] = [];
	let current = 'aaaaaaaaa', previous = '', latest = current, automatic = true;
	await page.route('**/api/updates', async (route) => {
		const data = route.request().postDataJSON();
		calls.push(data.action);
		if (data.action === 'automatic') automatic = data.enabled;
		if (data.action === 'check') latest = 'bbbbbbbbb';
		if (data.action === 'update') {
			expect(data.installed).toBe(current);
			previous = current;
			current = latest;
		}
		if (data.action === 'rollback') {
			expect(data.installed).toBe(current);
			[current, previous] = [previous, current];
			automatic = false;
		}
		await route.fulfill({json: { installed: current, previous, latest, automatic, version: '0.2', busy: '', checked: 1800000000 }});
	});
	await page.getByRole('button', { name: 'Show the column' }).click();
	await page.getByRole('button', { name: 'Settings' }).click();
	const updates = section(page, 'Software updates');
	await expect(updates).toHaveCount(0);
	server.next({release:current});
	await updates.click();
	const box = window(page);
	const toggle = box.getByRole('checkbox', { name: 'Automatic updates' });
	await expect(toggle).toBeChecked();
	await toggle.click();
	await expect(toggle).not.toBeChecked();
	await toggle.click();
	await expect(toggle).toBeChecked();
	const action = (name:string) => box.getByRole('button', { name, exact: true });
	await expect(action('Update now')).toBeDisabled();
	await action('Check for updates').click();
	await action('Update now').click();
	expect(calls).not.toContain('update');
	await action('Install and restart').click();
	await expect(box).toContainText('0.2 · bbbbbbbbb');
	await action('Roll back').click();
	expect(calls).not.toContain('rollback');
	await action('Roll back and pause updates').click();
	await expect(toggle).not.toBeChecked();
	await expect(box).toContainText('0.2 · aaaaaaaaa');
	server.next({account:{name:'Two',owner:false}});
	await expect(updates).toHaveCount(0);
});
