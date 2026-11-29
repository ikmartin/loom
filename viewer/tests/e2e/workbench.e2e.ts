// The workbench in the viewer: landmarks as documents of their own, reached from Review › History rather than the column, a corpus named by its project, a corpus with nothing being worked on, and a doubly-defined id. The fixes a diagnostic offers are in problems.e2e.ts, and the badge that says a text is one a landmark recorded is in context.e2e.ts.
import { expect, test } from '@playwright/test';
import { manifest, serve } from '../manifest';

// a poll still in a handler that fetches the served fragment reads its body before the context that holds it closes, and none starts after
test.afterEach(({ page }) => page.unrouteAll({ behavior: 'wait' }));

test('the column lists the working drafts and no landmarks, which Review › History links', async ({ page }) => {
	// a list rather than a dropdown: a dropdown shows one name at a time and cannot say which draft is conflicted; a landmark is reached through its draft's history
	await page.goto('/');
	await expect(page.getByTestId('docs-tree')).toBeVisible();
	await expect(page.getByTestId('column')).not.toContainText('Landmarks');
	await expect(page.getByTestId('column').locator('a[href^="/canon/"]')).toHaveCount(0);
	await page.goto('/review/record');
	await page.getByTestId('history-open').click();
	await expect(page).toHaveURL(/\/canon\/widgets-v3$/);
});

test('a landmark is a document, with no identity and nothing to review', async ({ page }) => {
	await page.goto('/canon/widgets-v1');
	await expect(page.locator('main').getByRole('heading', { level: 1 }).first()).toContainText('Widgets');
	// it is a version of its draft, so its tab says which draft and which version
	await expect(page.getByTestId('item-tab')).toContainText('main.tex · widgets-v1');
	const fragment = page.locator('.fragment');
	await expect(fragment.locator('.env').first()).toBeVisible();
	await expect(fragment.locator('.env[data-key], .env[data-id]')).toHaveCount(0); // no theorem in a landmark is a node
	await expect(page.locator('aside.margin')).toHaveCount(0);
	await expect(page.getByTestId('margin')).toHaveCount(0);
	await expect(page.getByTestId('local-graph-open')).toHaveCount(0);
	// its own references stay inside the page; one that pointed at nothing when the landmark was written still points at nothing
	const hrefs = await fragment
		.locator('a.ref:not(.ref-dangling)')
		.evaluateAll((els) => els.map((e) => e.getAttribute('href')));
	expect(hrefs.length).toBeGreaterThan(0);
	for (const href of hrefs) expect(href).toMatch(/^#/);
});

test('the corpus is named by the project, not by its directory', async ({ page }) => {
	await page.goto('/');
	await expect(page).toHaveTitle('The synthetic quilt');
	await expect(page.getByTestId('quilt-name')).toHaveText('The synthetic quilt');
});

test('a doubly defined id has no text, and says where both definitions are', async ({ page }) => {
	// defined in two documents, which LaTeX accepts: loom's model, so the node says it and Problems does not
	const dup = (manifest.diagnostics as { code: string; class: string; keys: string[] }[]).find((d) => d.code === 'duplicate-id')!;
	expect(dup.class).toBe('model');
	await page.goto('/node/' + dup.keys[0]);
	const conflicted = page.getByTestId('conflicted');
	await expect(conflicted).toContainText('Defined twice, in');
	await expect(conflicted.locator('code')).toHaveCount(2);
	await expect(conflicted.getByRole('link', { name: 'problems' })).toHaveCount(0);
	await expect(page.locator('.fragment')).toHaveCount(0);
	await page.goto('/review/problems?code=duplicate-id');
	await expect(page.getByTestId('problem')).toHaveCount(0);
	// read twice by one document's compile, it is the person's LaTeX, which Review's Problems lists; the node, in Docs, says it in words and links nowhere outside Docs
	await serve(page, (m) => void m.diagnostics.forEach((d: { code: string; class: string; severity: string }) => d.code === 'duplicate-id' && Object.assign(d, { class: 'latex', severity: 'error' })));
	await page.goto('/node/' + dup.keys[0]);
	await expect(page.getByTestId('conflicted')).toContainText('It has no text until one definition remains.');
	await expect(page.getByTestId('conflicted').locator('a')).toHaveCount(0);
	await page.goto('/review/problems?code=duplicate-id');
	await expect(page.getByTestId('problem-group').getByTestId('problem').first()).toContainText('is defined by');
});

test('without working documents, document views point at landmarks and the graph keeps the corpus', async ({ page }) => {
	await serve(page, (m) => {
		m.masters = [];
		m.corpus.home = null;
		// a problem in the person's own LaTeX, which the empty page names nowhere
		m.diagnostics.forEach((d: { code: string; class: string; severity: string }) => d.code === 'duplicate-id' && Object.assign(d, { class: 'latex', severity: 'error' }));
	});
	for (const path of ['/review', '/master/drafting/main']) {
		await page.goto(path);
		await expect(page.getByTestId('no-drafts')).toBeVisible();
		await expect(page.getByTestId('no-drafts')).toContainText('Nothing is being worked on');
	}
	// in Docs, its one link is the newest landmark, which Docs opens; nothing on it leads to Review, the Library or the Web
	const links = await page.getByTestId('no-drafts').locator('a').evaluateAll((as) => as.map((a) => new URL((a as HTMLAnchorElement).href).pathname));
	expect(links).toEqual(['/canon/widgets-v3']);
	await page.getByTestId('no-drafts').locator('a').click();
	await expect(page).toHaveURL(/widgets-v3/);
	expect(new URL(page.url()).pathname).not.toMatch(/^\/(review|library|web)/);
	// with no front door, `/` and Docs open the newest landmark, which stands in for the document
	await page.goto('/');
	await expect(page).toHaveURL(/\/canon\/widgets-v3$/);
	await expect(page.getByTestId('primary-docs')).toHaveAttribute('href', '/canon/widgets-v3');
	await page.goto('/graph');
	await expect(page.getByTestId('gnode-sy-0003')).toBeVisible();
	await expect(page.getByTestId('no-drafts')).toHaveCount(0);
	await expect(page.getByLabel('Scope', { exact: true }).locator('option')).toHaveText(['Whole quilt']);
});

test('a landmark\'s formulas typeset with its own macros: no formula falls back to its source', async ({ page }) => {
	// a landmark's fragment names its macro set, which the viewer defines in one formula of its own before typesetting the fragment; a definition MathJax cannot read would fail that formula and leave the set undefined
	await page.goto('/canon/widgets-v1');
	const math = page.locator('.fragment .math');
	await expect(math.first().locator('mjx-container')).toBeAttached();
	await expect(page.locator('.fragment mjx-container [data-mml-node="merror"]')).toHaveCount(0);
	await expect(page.locator('.fragment')).not.toContainText('\\providecommand');
	await expect(page.locator('.fragment')).not.toContainText('\\renewcommand');
	expect(await math.evaluateAll((els) => els.filter((e) => !e.querySelector('mjx-container')).length), 'every formula typeset').toBe(0);
});

test("a landmark whose first formula is an environment keeps its macros out of the text", async ({ page }) => {
	// the converter writes an `align` as a bare `\begin{align*}`, with no `\[` for definitions to sit inside; written ahead of it, the macro set read as a paragraph of `\renewcommand`
	await page.route('**/fragments/canon/widgets-v1.html*', async (route) => {
		const response = await route.fetch();
		const body = (await response.text()).replace('\\[\\tag{1}\\sigma^2 = \\mathrm{id},\\]', '\\begin{align*}\\sigma^2 &amp;= \\mathrm{id},\\end{align*}');
		expect(body).toContain('\\begin{align*}');
		await route.fulfill({ response, body });
	});
	// the default set defines `\Fix` too, so the landmark's own reads differently to show which one applied
	await serve(page, (m) => {
		for (const d of m.macros.sets['canon:widgets-v1']) if (d.name === 'Fix') d.body = '\\operatorname{Fixed}';
	});
	await page.goto('/canon/widgets-v1');
	const math = page.locator('.fragment .math');
	await expect(math.first().locator('mjx-container')).toBeAttached();
	await expect(page.locator('.fragment')).not.toContainText('\\renewcommand');
	await expect(page.locator('.fragment')).toContainText('Fixed(σ)');
	await expect(page.locator('.fragment mjx-container [data-mml-node="merror"]')).toHaveCount(0);
	expect(await math.evaluateAll((els) => els.filter((e) => !e.querySelector('mjx-container')).length), 'every formula typeset').toBe(0);
});
