// Review, the quilt's management: its column lists the sections, each with what waits for the author there, and each section is a page of its own. Each test is named for the rule it holds.
import { expect, test } from '@playwright/test';
import { manifest, REFEREE, serve } from '../manifest';

test('Review\'s column lists its sections, each counting what waits there, the current one marked', async ({ page }) => {
	await page.goto('/review');
	const list = page.getByTestId('review-sections');
	await expect(list.getByRole('link')).toHaveText([/^Proposed edits/, /^Agent documents/, /^Problems/, /^History/]);
	await expect(page.getByTestId('section-changes')).toHaveAttribute('aria-current', 'page');
	// what changed since it was accepted, or was taken in, and every pending change; a block never accepted is listed there, not counted
	const unresolved = (manifest.unresolved ?? []).filter((r: { cause: string }) => r.cause !== 'never-accepted').length;
	const pending = (manifest.changes ?? []).filter((c: { id?: unknown }) => typeof c.id === 'string').length;
	await expect(page.getByTestId('section-count-changes')).toHaveText(String(unresolved + pending));
	// an agent's copy; a suggested edit is a pending change, counted in Proposed edits
	await expect(page.getByTestId('section-count-proposed')).toHaveText('1');
	// an open session waits for no one: it is said on hover, never counted
	await expect(page.getByTestId('section-record')).toHaveAttribute('title', /1 open session/);
	// the errors and warnings in the person's own LaTeX: loom's model and its own difficulties are an agent's
	const problems = manifest.diagnostics.filter((d: { severity: string; owner?: string; class?: string }) => (d.class ?? 'latex') === 'latex' && (d.owner ?? 'person') === 'person' && (d.severity === 'error' || d.severity === 'warning')).length;
	await expect(page.getByTestId('section-count-problems')).toHaveText(String(problems));
	// every landmark leads to a live draft, so History waits for nothing
	await expect(page.getByTestId('section-count-record')).toHaveCount(0);
	// each says what it is for
	await expect(page.getByTestId('section-changes')).toContainText('mathematics to accept, changes to keep');
	await expect(page.getByTestId('section-record')).toContainText('versions, sessions, everything done');
	await expect(page.getByTestId('section-proposed')).toHaveAttribute('title', /1 proposal to decide/);
	// each section is its own page, and the column marks it
	for (const id of ['proposed', 'problems', 'record']) {
		await page.getByTestId(`section-${id}`).click();
		await expect(page).toHaveURL(new RegExp(`/review/${id}$`));
		await expect(page.getByTestId(`section-${id}`)).toHaveAttribute('aria-current', 'page');
	}
});

test('History\'s Sessions lists every session with when it was last active, and counts no annotation, each opening its transcript', async ({ page }) => {
	await page.goto('/review/record/sessions');
	// what a session and its transcript are, in words, with no command
	await expect(page.getByTestId('sessions-lede')).toContainText('A session is a stretch of work an agent did in this quilt');
	await expect(page.getByTestId('sessions-lede')).toContainText('Its transcript is what the agent wrote down there for you');
	await expect(page.getByTestId('sessions-lede')).not.toContainText(/loom session|--/);
	const table = page.getByTestId('sessions-table');
	await expect(table.locator('thead')).not.toContainText('Awaiting an answer');
	await expect(table.locator('thead')).toContainText('Last active');
	for (const s of manifest.sessions) await expect(table.getByTestId(`session-row-${s.id}`)).toContainText(s.state);
	// last active is the newest thing done in it, which opening it never moves
	const referee = manifest.sessions.find((s: { id: string }) => s.id === REFEREE)!;
	await expect(table.getByTestId(`session-last-${REFEREE}`)).toHaveAttribute('title', referee.last);
	await table.getByRole('link').first().click();
	await expect(page).toHaveURL(/\/session\//);
	// a static host serves no writes, so no verb is offered; and nothing chooses a session or says one is chosen
	await page.goto('/review/record/sessions');
	await expect(page.locator('[data-testid^="sessions-close-"]')).toHaveCount(0);
	await expect(page.getByTestId('sessions-table')).toBeVisible();
	await expect(page.locator('body')).not.toContainText(/writing in|write here|session chosen/i);
});

test('at 760 with the column open, a session whose name wraps opens wherever its name is clicked', async ({ page }) => {
	await page.setViewportSize({ width: 760, height: 800 });
	await serve(page, (m) => {
		m.sessions.find((s: { id: string }) => s.id === REFEREE).title = 'referee the second reading of the rank theorem and of everything its proof reaches';
	});
	await page.goto('/review/record/sessions');
	const fold = page.getByTestId('panel-fold');
	if ((await fold.getAttribute('aria-expanded')) === 'false') await fold.click();
	await expect(fold).toHaveAttribute('aria-expanded', 'true');
	const name = page.getByTestId(`session-row-${REFEREE}`).getByRole('link');
	// wrapped onto several lines, the name is one box, so the middle of it is the name too
	const box = (await name.boundingBox())!;
	expect(box.height).toBeGreaterThan(30);
	expect(await name.evaluate((a) => a.getClientRects().length)).toBe(1);
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page).toHaveURL(new RegExp(`/session/${REFEREE}`));
});

test('History shows a document’s versions oldest first and Now, every act recorded on its own tab, and flags a version no live draft leads to', async ({ page }) => {
	await serve(page, (m) => {
		const oldest = m.canon[0];
		delete oldest.in;
		const step = m.history.steps.find((s: { landmark?: string }) => s.landmark === oldest.path);
		delete step.in;
	});
	await page.goto('/review/record');
	await expect(page.getByTestId('history-tick')).toHaveText([/widgets-v2/, /widgets-v3/]);
	await expect(page.getByTestId('history-now')).toHaveText('Now');
	// the newest is chosen, and opens as a document of its own or beside the live text
	await expect(page.getByTestId('history-selected').locator('h2')).toHaveText('widgets-v3');
	await expect(page.getByTestId('history-open')).toHaveAttribute('href', '/canon/widgets-v3');
	await expect(page.getByTestId('history-compare')).toHaveAttribute('href', /\/canon\/widgets-v3\?beside=.*master.*&compare=1/);
	await page.getByTestId('history-tick').first().click();
	await expect(page.getByTestId('history-selected').locator('h2')).toHaveText('widgets-v2');
	const oldest = manifest.history.steps.find((s: { landmark?: string }) => s.landmark === manifest.canon[0].path);
	await expect(page.getByTestId(`history-orphan-${oldest.step}`)).toHaveText('no draft leads here');
	// and the column counts it
	await expect(page.getByTestId('section-count-record')).toHaveText('1');
	// every act, in words, newest first, on a tab of its own
	await page.getByTestId('record-tab-acts').click();
	await expect(page).toHaveURL(/\/review\/record\/acts$/);
	await expect(page.getByTestId('section-record')).toHaveAttribute('aria-current', 'page');
	const acts = page.getByTestId('history-act');
	await expect(acts).toHaveCount(manifest.history.acts.length);
	await expect(acts.first()).toHaveAttribute('data-action', manifest.history.acts.at(-1).action);
});

test('Proposed edits keeps its help dot small, beside its heading', async ({ page }) => {
	await page.goto('/review');
	const dot = page.getByTestId('help-review');
	await expect(dot).toBeVisible();
	const box = (await dot.boundingBox())!;
	expect(box.width).toBeLessThanOrEqual(16);
	expect(box.height).toBeLessThanOrEqual(16);
});

test("a section's count stands beside its name, on the name's line, not under its description", async ({ page }) => {
	await page.goto('/review');
	const name = (await page.getByTestId('section-changes').locator('.section-name').boundingBox())!;
	const count = (await page.getByTestId('section-count-changes').boundingBox())!;
	expect(count.x).toBeGreaterThanOrEqual(name.x + name.width);
	expect(count.y).toBeLessThan(name.y + 16);
});
