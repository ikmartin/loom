import { expect, test, type Page } from '@playwright/test';
import { SERVED } from '../../playwright.config';

// The viewer as the real `loom serve` heads it (`served.py`), not a stand-in: its content policy runs no inline script, event handler or javascript: URL, which the same page runs once the policy is bypassed; under it the viewer still typesets a note and draws a PDF, refusing nothing; no other page frames it; and a setting made in Settings is written into the person's file, on served.py's scratch HOME, and holds.

const served = `http://127.0.0.1:${SERVED}`;

type Probed = Window & { ran?: string[] };

/** Each message from now on in which the browser's console says the content policy refused something. */
function refusals(page: Page): string[] {
	const said: string[] = [];
	page.on('console', (message) => {
		if (/Content Security Policy/i.test(message.text())) said.push(message.text());
	});
	return said;
}

/** Load the probe page and click its handler and its link; what ran is read from `ran`, once the link's navigation, which comes after the click, is over. */
async function probe(page: Page): Promise<() => Promise<string[] | undefined>> {
	await page.goto(`${served}/probe.html`);
	await page.locator('#handler').click();
	await page.locator('#link').click();
	return () => page.evaluate(() => (window as Probed).ran);
}

test('a page holding an inline script, an onclick and a javascript: link runs none of them under the viewer’s headers', async ({ page }) => {
	const refused = refusals(page);
	const answer = page.waitForResponse(`${served}/probe.html`);
	const ran = await probe(page);
	expect((await answer).headers()['content-security-policy']).toMatch(/script-src 'self' 'sha256-[^']+';/);
	await expect.poll(() => refused.length).toBe(3);
	expect(refused[0]).toContain('Executing inline script violates');
	expect(refused[1]).toContain('Executing inline event handler violates');
	expect(refused[2]).toContain('Running the JavaScript URL violates');
	expect(await ran()).toBeUndefined();
});

test('the same page runs all three once the policy is bypassed, so the policy is what held', async ({ browser }) => {
	const context = await browser.newContext({ bypassCSP: true });
	const ran = await probe(await context.newPage());
	await expect.poll(ran).toEqual(['inline script', 'onclick', 'javascript: link']);
	await context.close();
});

test('under its headers the viewer typesets a note’s formula and draws a PDF, its worker headed too, and the policy refuses nothing', async ({ page }) => {
	const refused = refusals(page);
	const worker = page.waitForResponse(/pdf\.worker/);
	// tall enough that both pages of plan.pdf stand within a view's height of the view under Docs' tabs, so both are drawn
	await page.setViewportSize({ width: 1280, height: 800 });
	const answer = await page.goto(`${served}/`);
	const policy = answer?.headers()['content-security-policy'];
	expect(policy).toContain("frame-ancestors 'none'");
	const tree = page.getByRole('region', { name: 'Files' });
	await tree.getByRole('button', { name: '▸ notes' }).click();
	await tree.getByRole('button', { name: 'a.md' }).click();
	await expect(page.locator('.rendered mjx-container svg')).toBeAttached();
	await tree.getByRole('button', { name: 'plan.pdf' }).click();
	await expect(page.locator('.reader.file .sheet canvas')).toHaveCount(2);
	expect((await worker).headers()['content-security-policy']).toBe(policy);
	expect(refused).toEqual([]);
});

test('no other page frames the viewer', async ({ page }) => {
	const refused = refusals(page);
	await page.setContent(`<iframe src="${served}/"></iframe>`);
	await expect.poll(() => refused.join('\n')).toContain("frame-ancestors 'none'");
	expect(page.frames()[1]?.url()).not.toContain(served);
});

test('a setting made in Settings is written by loom serve into the person’s file and holds after a reload', async ({ page }) => {
	const refused = refusals(page);
	const kept = () => page.evaluate(() => fetch('/api/settings').then((r) => r.json()).then((s) => [s.settings.author.name, s.settings.appearance.theme]));
	await page.goto(`${served}/`);
	await page.getByRole('button', { name: 'Settings' }).click();
	const window = page.getByRole('dialog', { name: 'Settings' });
	await window.getByRole('textbox', { name: 'Your name' }).fill('Ada Lovelace');
	await window.getByRole('textbox', { name: 'Your name' }).press('Enter');
	await window.getByRole('navigation').getByRole('button', { name: 'Appearance' }).click();
	await window.getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: 'Dark' }).click();
	await expect.poll(kept).toEqual(['Ada Lovelace', 'dark']);
	await page.reload();
	await expect.poll(() => page.evaluate(() => document.documentElement.dataset.theme)).toBe('dark');
	// the page comes in the person's theme, before any script runs
	expect(await page.evaluate(() => fetch('/').then((r) => r.text()))).toMatch(/<html data-theme="dark"/);
	// as served.py started, for the tests after this one
	await page.evaluate(() => fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"author": {"name": ""}, "appearance": {"theme": "auto"}}' }));
	await expect.poll(kept).toEqual(['', 'auto']);
	expect(refused).toEqual([]);
});

test('only Research can be framed by its configured host, with its own tabs and a ready message', async ({ page }) => {
	const tabs: string[] = [];
	page.on('request', (r) => {
		if (r.url() === served + '/api/tabs') tabs.push(r.method());
	});
	// Use the preview server's actual origin as the host, without starting another viewer.
	await page.goto('/_app/version.json');
	await page.setContent(`
		<script>onmessage = e => {
			if (e.origin === '${served}' && e.source === frames[0]) document.title = JSON.stringify(e.data)
		}</script>
		<iframe width="900" height="600" src="${served}/?research=1&document=notes%2Fa.md"></iframe>`);
	const research = page.frameLocator('iframe');
	await expect(research.locator('.rendered mjx-container svg')).toBeAttached();
	await expect(research.getByRole('tab')).toHaveCount(1);
	await expect(research.locator('.column.folded')).toBeVisible();
	await expect(page).toHaveTitle(JSON.stringify({ type: 'loom.ready', version: 1, opened: true }));
	await page.locator('iframe').evaluate((el, url) => el.setAttribute('src', url), served + '/?research=1&document=missing.tex');
	await expect(page).toHaveTitle(JSON.stringify({ type: 'loom.ready', version: 1, opened: false }));
	await expect(research.getByRole('alert')).toContainText('missing.tex');
	expect(tabs).toEqual([]);
	const refused = refusals(page);
	await page.locator('iframe').evaluate((el, url) => el.setAttribute('src', url), served + '/');
	await expect.poll(() => refused.join('\n')).toContain("frame-ancestors 'none'");
});

test('a different parent cannot frame even the Research address', async ({ page }) => {
	const refused = refusals(page);
	await page.setContent(`<iframe src="${served}/?research=1&document=plan.pdf"></iframe>`);
	await expect.poll(() => refused.join('\n')).toContain('frame-ancestors http://127.0.0.1:');
	expect(page.frames()[1]?.url()).not.toContain(served);
});
