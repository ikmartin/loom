import { expect, test, type Page } from '@playwright/test';
import { SERVED } from '../../playwright.config';

// The viewer as the real `loom serve` heads it (`served.py`), not a stand-in: its content policy runs no inline script, event handler or javascript: URL, which the same page runs once the policy is bypassed; under it the viewer still typesets a note and draws a PDF, refusing nothing; and no other page frames it.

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
