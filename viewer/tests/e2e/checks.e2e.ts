import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The person's check of a result, against a stand-in for `loom serve` (`stand-in.ts`) that keeps the checks the viewer records: a result's name in the margin, never reaching past the page, opens its check over the page below the statement, where Check records one; the name says quietly how it stands, current, stale after an edit, or blocked by a gap, and the card says what changed or where the gap is.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: ['cycle'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const theorem = { ...lemma, id: 2, env: 'theorem', printed: 'Theorem 2', number: '2', labels: [], lines: [10, 14], start: { page: 1, x: 72, y: 500 }, stop: { page: 1, x: 300, y: 420 } };
const report = { block, results: [lemma, theorem] };
const TIME = '2026-12-02T10:00:00+00:00';

type Checked = { result: number; state: string; id: string | null; time: string | null; changed: string[]; gaps: { file: string; line: number; text: string }[] };

/** The stand-in's checks, which the test changes as an edit would, and the POSTs to `/api/checks`. */
async function checking(page: Page) {
	const kept: { checks: Checked[]; sent: Record<string, unknown>[] } = { checks: [], sent: [] };
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], checks: kept.checks, problems: [] } }));
	await page.route('**/api/checks', (route: Route) => {
		kept.sent.push(route.request().postDataJSON() as Record<string, unknown>);
		kept.checks = [{ result: 1, state: 'current', id: 'c-aaaaaaaa', time: TIME, changed: [], gaps: [] }];
		return route.fulfill({ status: 201, json: { id: 'c-aaaaaaaa' } });
	});
	return kept;
}

test('a result is checked from its name in the margin, and its check reads stale after an edit and blocked by a gap', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']), 2: pdf(['Let X be a stack', 'three']) }, { 1: report, 2: report });
	const kept = await checking(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	// at rest: the name alone, and no column beside the page
	const name = page.locator('.outline[data-result="1"] .name');
	await expect(name).toHaveText('Lemma 1');
	await expect(page.locator('.card')).toHaveCount(0);

	await name.click();
	const card = page.getByRole('group', { name: 'your check' });
	await expect(card).toContainText('Lemma 1');
	await expect(card).toContainText('You have not checked this.');
	// the card stands over the page below the statement, which keeps its width; the name stays inside the page
	const below = () =>
		page.evaluate(() => {
			const outline = document.querySelector('.outline[data-result="1"]')!.getBoundingClientRect();
			const sheet = document.querySelector('.page[data-page="1"]')!.getBoundingClientRect();
			const card = document.querySelector('[aria-label="your check"]')!.getBoundingClientRect();
			const name = document.querySelector('.outline[data-result="1"] .name')!.getBoundingClientRect();
			return card.top >= outline.bottom && card.left < sheet.right && name.right <= sheet.right;
		});
	await expect.poll(below).toBe(true);
	const button = card.getByRole('button', { name: 'Check' });
	expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(22);
	await button.click();
	await expect(card).toContainText('You checked this on 2026-12-02. Nothing in it, its proof or what it uses has changed since.');
	expect(kept.sent).toEqual([{ v: 1, result: 1 }]);
	await expect(card.getByRole('button', { name: 'Check again' })).toBeVisible();
	await expect(name).toHaveText('Lemma 1 · checked');

	// an edit to a result it uses: a new PDF, on which the check reads stale and says what changed
	kept.checks = [{ ...kept.checks[0], state: 'stale', changed: ['Theorem 2, which it uses, changed'] }];
	server.next({ pdf: 2, pages: 2 });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	await expect(name).toHaveText('Lemma 1 · check stale');
	await expect(card).not.toBeAttached();
	await name.click();
	await expect(card).toContainText('You checked this on 2026-12-02. Since then:');
	await expect(card.locator('li')).toHaveText(['Theorem 2, which it uses, changed']);
	await expect(card.getByRole('button', { name: 'Check again' })).toBeVisible();

	// a \todo saved in the theorem, which does not compile: no new PDF, and the theorem reads blocked, with no Check
	kept.checks = [...kept.checks, { result: 2, state: 'blocked', id: null, time: null, changed: [], gaps: [{ file: 'draft.tex', line: 12, text: '' }] }];
	server.next({ pages: 3, last: { ok: false, seconds: 1, message: 'Undefined control sequence.', file: 'draft.tex', line: 12 } });
	const other = page.locator('.outline[data-result="2"] .name');
	await expect(other).toHaveText('Theorem 2 · gap');
	await other.click();
	await expect(card).toContainText('A gap stands in it, so it cannot be checked:');
	await expect(card.locator('li')).toHaveText(['\\todo at draft.tex line 12']);
	await expect(card.getByRole('button', { name: /Check/ })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(card).not.toBeAttached();
	await expect(page.locator('body')).not.toContainText(/verif/i);
	expect(errors).toEqual([]);
});

test("a result whose \\lean names its Lean shows how that Lean stands, quietly, under the person's check", async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: report });
	const said = ['Lean accepted Small.two, resting on no axiom (incremental check of 2026-12-02, not current: lean/ changed since)', 'no Lean check has read Small.gone; loom lean check Small.gone reads it'];
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [], checks: [], lean: [{ result: 1, said }], problems: [] } }));
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');

	await page.locator('.outline[data-result="1"] .name').click();
	const card = page.getByRole('group', { name: 'your check' });
	await expect(card).toContainText('You have not checked this.');
	const lean = card.getByRole('region', { name: 'Lean' });
	await expect(lean.locator('li')).toHaveText(said);
	// under the person's check and its button, measured in one step since the card is placed anew once it has its height
	const below = () =>
		page.evaluate(() => {
			const card = document.querySelector('[aria-label="your check"]')!;
			return card.querySelector('.lean')!.getBoundingClientRect().top >= card.querySelector('button.primary')!.getBoundingClientRect().bottom;
		});
	await expect.poll(below).toBe(true);

	await page.keyboard.press('Escape');
	await page.locator('.outline[data-result="2"] .name').click();
	await expect(card).toBeVisible();
	await expect(card.getByRole('region', { name: 'Lean' })).toHaveCount(0);
});
