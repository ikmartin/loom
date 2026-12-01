// Reading mode as items in two panes: what a pane opens on, its tabs and its views, the divider between the panes, focus, the arrangement the URL keeps, and what gives way in a narrow window. Grouped by the principle each rule serves, and each test named for the rule it holds.
import { expect, test, type Page } from '@playwright/test';
import { beside, openHere, pane, prefs, scrollPane, settings, viewMenu } from '../workspace';
import { serveWork } from '../works';
import { manifest, PDF, serve } from '../manifest';

/** Advertise a write API that annotates, so a document's and a node's bar carries the tools. */
async function writes(page: Page) {
	await page.route('**/_api', (route) => route.fulfill({ json: { write_api: 1, capabilities: ['annotate'], token: 't' } }));
}

/** The fixture's project PDF, and a second one this file serves beside it, by their addresses in the viewer. */
const FIG = '/file/drafting/figures/fig.pdf';
const OTHER = '/file/notes/other.pdf';

/** Serve the fixture with a second project PDF, and both PDFs' bytes, so each is an item with pages. */
async function withPdfs(page: Page) {
	await serve(page, (m) => m.files.push({ path: 'notes/other.pdf', kind: 'pdf', bytes: PDF.length, denied: null }));
	await page.route(/\/_files\/(drafting\/figures\/fig|notes\/other)\.pdf$/, (route) => route.fulfill({ body: PDF, contentType: 'application/pdf' }));
}

const tabs = (page: Page, index: number) => pane(page, index).getByTestId('item-tab');
const controls = (page: Page, index: number) => pane(page, index).getByTestId('item-controls');

test.describe('V1 · open on the thing itself', () => {
	test('a document opens on the paper', async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main');
		const fragment = pane(page, 0).locator('.fragment').first();
		await expect(fragment).toBeVisible();
		const at = await page.evaluate(() => {
			const top = document.querySelector('[data-pane="0"] [data-testid="item-controls"]')!.getBoundingClientRect().bottom;
			const first = document.querySelector('[data-pane] .fragment')!.getBoundingClientRect().top;
			const column = document.querySelector('[data-pane] .gutters > .column')!.getBoundingClientRect();
			const visible = Math.max(0, Math.min(column.bottom, innerHeight) - Math.max(column.top, 0));
			return { lead: first - top, share: (column.width * visible) / (innerWidth * innerHeight) };
		});
		expect(at.lead).toBeLessThanOrEqual(100); // the first line, not chrome, begins the content area
		expect(at.share).toBeGreaterThanOrEqual(0.45); // and the prose column is most of the first screen
	});

	test('a work opens on the paper', async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await serveWork(page, 'sy-0099-ref');
		await page.goto('/library/sy-0099-ref');
		const paper = pane(page, 0).getByTestId('pdf-doc');
		await expect(paper).toBeVisible();
		const box = (await paper.boundingBox())!;
		expect((box.width * box.height) / (1440 * 900)).toBeGreaterThanOrEqual(0.7);
	});

	test("a pane head carries its tabs and nothing else, and its toolbar leads with its item's views", async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/session/s-2026-09-16-p9z37z'));
		for (const [i, views] of [
			[0, false],
			[1, true]
		] as const) {
			const head = page.getByTestId(`pane-head-${i}`);
			await expect(head).toBeVisible();
			expect(await head.evaluate((h) => [...h.children].map((c) => c.getAttribute('role')))).toEqual(['tablist']);
			const kinds = await head.getByRole('tablist').evaluate((t) => [...t.children].map((c) => (c as HTMLElement).dataset.testid));
			expect(kinds).toEqual(kinds.map(() => 'item-tab'));
			// the row that reads, the toolbar's first
			const first = await controls(page, i).evaluate((t) => t.firstElementChild?.firstElementChild?.getAttribute('aria-label') ?? '');
			if (views) expect(first).toMatch(/^views of /);
			else expect(first).not.toMatch(/^views of /);
		}
	});

	test('every pane draws its own toolbar, for every kind, and no rail spans the panes', async ({ page }) => {
		await withPdfs(page);
		for (const at of ['/master/drafting/main' + beside('/node/sy-0003'), FIG + beside('/context/sy-0003'), '/canon/widgets-v1' + beside('/session/s-2026-09-16-p9z37z')]) {
			await page.goto(at);
			await expect(pane(page, 1)).toBeVisible();
			await expect(pane(page, 0)).toHaveClass(/focused/);
			await expect(page.getByTestId('reading-rail')).toHaveCount(0);
			for (const i of [0, 1]) await expect(controls(page, i), at).toBeVisible();
			// the unfocused pane's is quieter, as its tabs are
			await expect(pane(page, 1)).toHaveClass(/dim/);
			await expect(pane(page, 0)).not.toHaveClass(/dim/);
		}
	});
});

test.describe('V2 · say it once, in the place that governs it', () => {
	test('a document is opened once', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/context/sy-0003'));
		await expect(pane(page, 1).getByTestId('context')).toBeVisible();
		// the context names the document the node is in; following it reveals the open one rather than a second tab
		await pane(page, 1).getByRole('link', { name: 'main.tex' }).first().click();
		await expect(tabs(page, 0)).toHaveCount(1);
		await expect(tabs(page, 1)).toHaveCount(1);
		await expect(pane(page, 0)).toHaveClass(/focused/);
		// and so does choosing it in the panel
		await page.getByTestId('docs-tree').getByRole('link', { name: 'main.tex' }).click();
		await expect(tabs(page, 0)).toHaveCount(1);
	});

	test("a pane's controls are drawn once in it, and act on it alone", async ({ page }) => {
		await withPdfs(page);
		await page.goto(FIG + beside(OTHER));
		await expect(pane(page, 0).getByTestId('pdf-doc')).toBeVisible();
		await expect(pane(page, 1).getByTestId('pdf-doc')).toBeVisible();
		for (const i of [0, 1]) await expect(pane(page, i).getByRole('textbox', { name: /^Zoom/ })).toHaveCount(1);
		await expect(pane(page, 0).getByRole('textbox', { name: /^Zoom/ })).toHaveAccessibleName(/fig\.pdf/);
		await expect(pane(page, 1).getByRole('textbox', { name: /^Zoom/ })).toHaveAccessibleName(/other\.pdf/);
	});
});

test.describe('V3 · claim only what is known', () => {
	test('a lone tab offers no controls', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await expect(tabs(page, 0)).toHaveCount(1);
		await expect(page.getByTestId('tab-move')).toHaveCount(0);
		await expect(page.getByTestId('tab-close')).toHaveCount(0);
	});

});

test.describe('V4 · name the question', () => {
	test("compare is asked of a draft's history, not of the two panes", async ({ page }) => {
		await withPdfs(page);
		await page.goto(FIG + beside('/master/drafting/main'));
		await expect(controls(page, 0)).toBeVisible();
		// no control compares whatever two panes hold; a draft's history says what it compares with
		await expect(page.getByTestId('pane-compare')).toHaveCount(0);
		await expect(controls(page, 0).getByTestId('toolbar-history')).toHaveCount(0);
		await expect(controls(page, 1).getByTestId('toolbar-history')).toHaveAccessibleName('history menu for main.tex');
	});

	test('every control names its target', async ({ page }) => {
		await withPdfs(page);
		await writes(page);
		for (const [at, name] of [
			['/master/drafting/main', 'main.tex'],
			['/node/sy-0003', 'Theorem'],
			[FIG, 'fig.pdf']
		]) {
			await page.goto(at);
			await expect(controls(page, 0)).toHaveAttribute('aria-label', `controls for ${name === 'Theorem' ? 'Theorem 2.1' : name}`);
			// the menu's lines are the toolbar's too, the pane's own line among them
			await viewMenu(page);
			for (const group of [controls(page, 0), page.getByTestId('toolbar-menu')]) {
				await expect(group.locator('button, a').first()).toBeVisible();
				const names = await group.locator('button, a, input, [role^="menuitem"]').evaluateAll((els) => els.map((e) => e.getAttribute('aria-label') ?? ''));
				for (const n of names) expect(n, n).toContain(name);
			}
		}
	});

	test('a control names the destination, not the state', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await viewMenu(page);
		await expect(page.getByTestId('toggle-settled')).toHaveText(/^show settled annotations/);
	});
});

test.describe('V5 · following a connection must not cost the thing you followed it from', () => {
	test('a link opens beside and leaves its source rendered', async ({ page }) => {
		// a node's reference to another, which no open document holds
		await page.goto('/node/sy-0002');
		await page.waitForSelector('[data-pane="0"] .fragment mjx-container');
		await pane(page, 0).locator('a.ref[data-target="sy-0001"]').first().click();
		await expect(pane(page, 1)).toBeVisible();
		await expect.poll(() => new URL(page.url()).searchParams.get('beside')).toBe('/node/sy-0001');
		await expect(pane(page, 0).locator('.fragment').first()).toBeVisible();
		await expect(tabs(page, 0)).toHaveCount(1);
	});

	test('a panel click does not split', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await expect(pane(page, 1)).toHaveCount(0);
		await expect(tabs(page, 0)).toHaveCount(2);
	});

	test('the preview is not clipped', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		await page.waitForSelector('[data-pane="0"] .fragment mjx-container');
		await pane(page, 0).locator('a.ref[data-target="sy-0001"]').first().hover();
		const card = page.getByTestId('link-preview');
		await expect(card).toBeVisible();
		// it stands against the window, in no pane, so no pane's edge or divider can cut it
		expect(await card.evaluate((c) => ({ inPane: c.closest('[data-pane]')?.getAttribute('data-pane') ?? null, position: getComputedStyle(c).position }))).toEqual({ inPane: null, position: 'fixed' });
	});

	test('open here and a click differ only in pane', async ({ page }) => {
		await page.goto('/node/sy-0002');
		await page.waitForSelector('[data-pane="0"] .fragment mjx-container');
		const link = pane(page, 0).locator('a.ref[data-target="sy-0001"]').first();
		await link.hover();
		await page.getByTestId('preview-open-here').click();
		await expect(pane(page, 1)).toHaveCount(0);
		await expect(tabs(page, 0)).toHaveCount(2);
		const here = new URL(page.url()).pathname;
		expect(here).toBe('/node/sy-0001');

		await page.goto('/node/sy-0002');
		await page.waitForSelector('[data-pane="0"] .fragment mjx-container');
		await pane(page, 0).locator('a.ref[data-target="sy-0001"]').first().click();
		await expect(pane(page, 1)).toBeVisible();
		await expect.poll(() => new URL(page.url()).searchParams.get('beside')).toBe(here);
	});

	test('focus follows interaction', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		await expect(pane(page, 1).locator('.fragment').first()).toBeVisible();
		// a wheel over the node's pane focuses it: its toolbar is the brighter
		await pane(page, 1).hover();
		await page.mouse.wheel(0, 200);
		await expect(pane(page, 1)).toHaveClass(/focused/);
		await expect(pane(page, 0)).toHaveClass(/dim/);
		await expect(controls(page, 1)).toHaveAttribute('aria-label', 'controls for Theorem 2.1');
		await viewMenu(page);
		await expect(page.getByTestId('open-context')).toBeVisible();
		await page.keyboard.press('Escape');
		// and a wheel over the document: on the document
		await pane(page, 0).hover();
		await page.mouse.wheel(0, 200);
		await expect(pane(page, 0)).toHaveClass(/focused/);
	});

	test('the focused pane is marked by its shadow, with no line on its head', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		await expect(pane(page, 0)).toHaveClass(/focused/);
		await expect(pane(page, 0).getByTestId('pane-head-0')).toHaveCSS('box-shadow', 'none');
		await expect(pane(page, 0)).not.toHaveCSS('box-shadow', 'none');
	});
});

test.describe('the arrangement', () => {
	test('the URL reproduces the arrangement', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		await expect(tabs(page, 1)).toHaveCount(1);
		await page.reload();
		await expect(tabs(page, 0)).toHaveText([/main\.tex/]);
		await expect(pane(page, 1).locator('.fragment').first()).toBeVisible();
		await expect(pane(page, 0)).toHaveClass(/focused/);
	});

	test('⇄ splits a tab off into a second pane, named for it, and focus follows it', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await expect(tabs(page, 0)).toHaveCount(2);
		const split = tabs(page, 0).nth(1).getByTestId('tab-move');
		await expect(split).toHaveAttribute('title', 'Split: open in a second pane beside');
		await expect(split).toHaveAccessibleName('Split: open talk.tex in a second pane beside');
		await split.click();
		await expect(tabs(page, 0)).toHaveCount(1);
		await expect(tabs(page, 1)).toHaveText([/talk\.tex/]);
		await expect(pane(page, 1)).toHaveClass(/focused/);
	});

	test('⇄ with two panes moves the tab into the other pane, named for what it does, and a pane left empty folds the two into one', async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main' + beside('/master/drafting/talk'));
		await expect(tabs(page, 1)).toHaveText([/talk\.tex/]);
		const move = tabs(page, 1).first().getByTestId('tab-move');
		await expect(move).toHaveAttribute('title', 'Move to the other pane');
		await expect(move).toHaveAccessibleName('Move talk.tex to the other pane, the one showing main.tex');
		await move.click();
		await expect(pane(page, 1)).toHaveCount(0);
		await expect(tabs(page, 0)).toHaveText([/main\.tex/, /talk\.tex/]);
		await expect(tabs(page, 0).nth(1)).toHaveClass(/\bon\b/);
		// and split again: the tab stands alone in the new pane
		await tabs(page, 0).nth(1).getByTestId('tab-move').click();
		await expect(tabs(page, 0)).toHaveText([/main\.tex/]);
		await expect(tabs(page, 1)).toHaveText([/talk\.tex/]);
		await expect(pane(page, 1)).toHaveClass(/focused/);
	});

	test('at 1440 with two panes, each pane keeps its margin marks inside it and inside the window', async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main' + beside('/master/drafting/talk'));
		for (const i of [0, 1]) await expect(pane(page, i).locator('.fragment').first()).toBeVisible();
		for (const i of [0, 1]) await expectInside(page, i);
	});

	test('a scrolled tab is where it was left', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await expect(pane(page, 0).locator('.fragment').first()).toBeVisible();
		await scrollPane(page, 0, 'bottom');
		const body = pane(page, 0).locator('> .body');
		const at = await body.evaluate((b) => b.scrollTop);
		expect(at).toBeGreaterThan(0);
		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await tabs(page, 0).first().getByRole('tab').click();
		await expect.poll(() => body.evaluate((b) => b.scrollTop)).toBeGreaterThan(at / 2);
	});
});

/** Count what goes through MathJax from here on, as the document's text or a card's, and remember the document's first block. */
async function watchTypesetting(page: Page): Promise<void> {
	await page.evaluate(() => {
		const w = window as unknown as { MathJax: { typesetPromise: (els: Element[]) => Promise<void> }; typeset: string[]; first: Element | null; wrapped?: boolean };
		w.typeset = [];
		w.first = document.querySelector('[data-pane="0"] .fragment [data-src]');
		if (w.wrapped) return;
		w.wrapped = true;
		const real = w.MathJax.typesetPromise.bind(w.MathJax);
		w.MathJax.typesetPromise = (els) => {
			w.typeset.push(els.some((e) => e.closest('.fragment') && !e.closest('.ann-popup-host')) ? 'document' : 'card');
			return real(els);
		};
	});
}

// a document shown as its source (the beamer talk, whose page lost its frames' statements) has nothing to typeset
const allTypeset = (page: Page) => page.waitForFunction(() => !!document.querySelector('[data-pane="0"] .fragment mjx-container, [data-pane="0"] .fragment pre.source') && document.querySelectorAll('.fragment .math:not(:has(mjx-container))').length === 0);

test.describe('coming back to a document', () => {
	// leaving a document destroyed it, and coming back drew and typeset it from nothing: a second and more on a whole paper (plan 0.19.2)
	test('a tab switched away from and back to is taken back as it was, with nothing typeset again', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await allTypeset(page);
		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await expect(tabs(page, 0)).toHaveCount(2);
		await allTypeset(page);
		await tabs(page, 0).first().getByRole('tab').click();
		await allTypeset(page);
		await watchTypesetting(page);
		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await allTypeset(page);
		await page.evaluate(() => ((window as unknown as { typeset: string[] }).typeset = []));
		await tabs(page, 0).first().getByRole('tab').click();
		await expect.poll(() => page.evaluate(() => (window as unknown as { first: Element }).first.isConnected)).toBe(true);
		expect(await page.evaluate(() => (window as unknown as { typeset: string[] }).typeset)).not.toContain('document');
		await page.locator('.fragment mark.annotation[data-annotation~="a-2026-09-16-ecnav2"]').click();
		await expect(page.getByTestId('ann-popup')).toBeVisible();
	});

	// a long document laid out again on every switch back cost about 300 ms on a 150-page paper; kept laid out and hidden, it is shown in a frame
	test('a document switched away from stays in the page, hidden, and comes back where it was left, as the manifest now says', async ({ page }) => {
		let state = 'accepted';
		await page.route('**/build/manifest.json', async (route) => {
			const m = structuredClone(manifest);
			m.keys['sy-0001'].state = state;
			// laid out as loom writes it, so the manifest is read part by part
			await route.fulfill({ body: JSON.stringify(m, null, 1), contentType: 'application/json' });
		});
		await page.goto('/master/drafting/main');
		await allTypeset(page);
		const main = pane(page, 0).locator('[data-item-key="document:drafting/main.tex"]');
		const mstate = main.locator('[data-key="sy-0001"] > .node-margin .mstate');
		await expect(mstate).toHaveText('accepted');
		// a place in the middle, which the end of a page still laying itself out would move
		const body = pane(page, 0).locator('> .body');
		await body.evaluate((b) => (b.scrollTop = b.scrollHeight / 3));
		await page.waitForTimeout(400);
		const at = await body.evaluate((b) => b.scrollTop);
		expect(at).toBeGreaterThan(0);
		await page.evaluate(() => ((window as unknown as { first: Element | null }).first = document.querySelector('[data-pane="0"] .fragment [data-src]')));

		await page.getByTestId('docs-tree').getByRole('link', { name: 'talk.tex' }).click();
		await expect(tabs(page, 0)).toHaveCount(2);
		await expect(main).toHaveClass(/away/);
		await expect(main).toBeHidden();
		expect(await page.evaluate(() => (window as unknown as { first: Element }).first.isConnected)).toBe(true);
		// a publication while it is hidden
		state = 'stale';
		await page.waitForResponse((r) => r.url().includes('/build/manifest.json'));
		await page.waitForResponse((r) => r.url().includes('/build/manifest.json'));

		await tabs(page, 0).first().getByRole('tab').click();
		await expect(main).not.toHaveClass(/away/);
		await expect(mstate).toHaveText('stale');
		await expect.poll(async () => Math.abs((await body.evaluate((b) => b.scrollTop)) - at)).toBeLessThan(4);
		// the same elements, never drawn again
		expect(await page.evaluate(() => (window as unknown as { first: Element }).first === document.querySelector('[data-pane="0"] .fragment [data-src]'))).toBe(true);
		await expect(pane(page, 0).locator('[data-item-key="document:drafting/talk.tex"]')).toHaveClass(/away/);
	});

	test('reading come back to from the graph is taken back as it was, with nothing typeset again', async ({ page }) => {
		await page.goto('/master/drafting/main');
		await allTypeset(page);
		await watchTypesetting(page);
		// the whole graph is reached from the local graph's expanded view
		await page.getByTestId('local-graph-open').click();
		await page.getByTestId('local-graph-expand').click();
		await page.getByTestId('open-graph').click();
		await page.locator('svg g.node').first().waitFor();
		await page.getByTestId('primary-docs').click();
		await expect.poll(() => page.evaluate(() => (window as unknown as { first: Element }).first.isConnected)).toBe(true);
		await allTypeset(page);
		expect(await page.evaluate(() => (window as unknown as { typeset: string[] }).typeset)).not.toContain('document');
		await page.locator('.fragment mark.annotation[data-annotation~="a-2026-09-16-ecnav2"]').click();
		await expect(page.getByTestId('ann-popup')).toBeVisible();
	});
});

test.describe('tabs', () => {
	test('a context is marked by a glyph and named by its node, and says so where it is read as text', async ({ page }) => {
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const tab = pane(page, 1).getByTestId('item-tab').getByRole('tab');
		await expect(tab.locator('.marker svg')).toHaveCount(1);
		await expect(tab).toHaveAttribute('aria-label', /^context of /);
		await expect(tab).not.toContainText('context ·');
	});

	test('a name that does not fit ends in an ellipsis, never under the controls', async ({ page }) => {
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const label = pane(page, 0).getByTestId('item-tab').getByRole('tab');
		// the active tab of two shows its controls; the label stops short of them
		const pad = await label.evaluate((l) => parseFloat(getComputedStyle(l).paddingRight));
		expect(pad, 'the right padding of the label, px').toBeGreaterThanOrEqual(36);
		await expect(label).toHaveCSS('text-overflow', 'ellipsis');
	});
});

test.describe('the tab strip', () => {
	/** The widths of a pane's tabs, px. */
	const widths = (page: Page, index: number) => tabs(page, index).evaluateAll((els) => els.map((e) => e.getBoundingClientRect().width));

	/** Open a node in the focused pane, as a link outside the panes does. */
	const open = (page: Page, id: string) => openHere(page, `/node/${id}`);

	test("each pane's toolbar begins with its own item's views", async ({ page }) => {
		// a document beside a session: the session's pane carries Transcript · What it did though the document's pane is focused, and the document's carries none
		await page.goto('/master/drafting/main' + beside('/session/s-2026-09-16-p9z37z'));
		await expect(pane(page, 0)).toHaveClass(/focused/);
		await expect(pane(page, 0).getByRole('group', { name: /^views of / })).toHaveCount(0);
		const views = pane(page, 1).getByRole('group', { name: /^views of / });
		await expect(views.getByRole('button')).toHaveText(['Transcript', 'What it did']);
		const bar = (await controls(page, 1).boundingBox())!;
		const box = (await views.boundingBox())!;
		expect(Math.abs(box.x - bar.x), "the views start at the toolbar's left edge, px").toBeLessThanOrEqual(1);
		// the current view is underlined in the accent, the others are links
		const chat = pane(page, 1).getByTestId('tab-chat');
		await expect(chat).toHaveAttribute('aria-pressed', 'true');
		expect(await chat.evaluate((b) => getComputedStyle(b).boxShadow)).toContain('inset');
		await expect(pane(page, 1).getByTestId('tab-did')).toHaveCSS('box-shadow', 'none');
		// a click switches the view in its own pane, which takes focus, and the address follows
		await pane(page, 1).getByTestId('tab-did').click();
		await expect(pane(page, 1).getByTestId('tab-did')).toHaveAttribute('aria-pressed', 'true');
		await expect(pane(page, 1)).toHaveClass(/focused/);
		await expect.poll(() => new URL(page.url()).searchParams.get('beside')).toContain('view=did');

		// a PDF has one reading, and no views
		await withPdfs(page);
		await page.goto(FIG);
		await expect(pane(page, 0).getByRole('group', { name: /^views of / })).toHaveCount(0);
	});

	test('tabs are 180px whatever their names, narrow evenly, then scroll with the active tab in view', async ({ page }) => {
		// the right pane is two fifths of the workspace, about 450px, so ten tabs pass the floor
		await prefs(page, { divider: 0.6 });
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/node/sy-0001' + beside('/node/sy-0002'));
		await tabs(page, 1).first().getByRole('tab').click();
		await expect(pane(page, 1)).toHaveClass(/focused/);
		const row = pane(page, 1).getByRole('tablist');
		const floor = 45; // 1.5 times the strip's 30px

		// two tabs have room, and are 180px, their names of different lengths
		await open(page, 'sy-0003');
		await expect(tabs(page, 1)).toHaveCount(2);
		expect(await widths(page, 1)).toEqual([180, 180]);

		// four do not: each narrows by the same amount, and together they fill the strip
		for (const id of ['sy-0006', 'sy-0007']) await open(page, id);
		await expect(tabs(page, 1)).toHaveCount(4);
		const four = await widths(page, 1);
		expect(Math.max(...four) - Math.min(...four), 'the spread of the widths, px').toBeLessThanOrEqual(1);
		expect(four[0]).toBeLessThan(180);
		expect(four[0]).toBeGreaterThan(floor);
		const room = await row.evaluate((r) => ({ scroll: r.scrollWidth, client: r.clientWidth }));
		expect(room.scroll).toBeLessThanOrEqual(room.client);

		// twelve are at the floor, and the row scrolls with the newest, the active tab, in view
		for (const id of ['sy-0008', 'sy-0009', 'sy-000A', 'sy-000B', 'sy-000C', 'sy-000D', 'sy-000E', 'sy-999D']) await open(page, id);
		await expect(tabs(page, 1)).toHaveCount(12);
		for (const w of await widths(page, 1)) expect(w).toBeCloseTo(floor, 0);
		const inView = () =>
			row.evaluate((r) => {
				const on = r.querySelector('[aria-selected="true"]')!.parentElement!.getBoundingClientRect();
				const at = r.getBoundingClientRect();
				return { scrolls: r.scrollWidth > r.clientWidth, left: r.scrollLeft, inside: on.left >= at.left - 0.5 && on.right <= at.right + 0.5 };
			});
		const last = await inView();
		expect(last.scrolls).toBe(true);
		expect(last.left).toBeGreaterThan(0);
		expect(last.inside).toBe(true);
		// choosing a tab scrolled out of sight brings it back into view
		await open(page, 'sy-0002');
		await expect(tabs(page, 1).first().getByRole('tab')).toHaveAttribute('aria-selected', 'true');
		await expect.poll(async () => (await inView()).inside).toBe(true);
		expect((await inView()).left).toBe(0);

		// below 90px the active tab shows its controls only under the pointer
		const active = tabs(page, 1).first();
		await page.mouse.move(0, 0);
		await expect(active.getByTestId('tab-close')).toBeHidden();
		await active.hover();
		await expect(active.getByTestId('tab-close')).toBeVisible();
		// and its whole name is its title
		await expect(active.getByRole('tab')).toHaveAttribute('title', /Lemma/);
	});

	test("the Library's tabs are the same width as a pane's, Works and each work's alike, the title cut with an ellipsis and whole on hover", async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/library?fixture=round6');
		const works = page.getByTestId('library-tab-works');
		await expect(works).toBeVisible();
		await page.getByTestId('work-row').filter({ hasText: 'Widgets and their bounds' }).first().click();
		const work = page.getByTestId('library-tab');
		await expect(work).toHaveCount(1);
		for (const tab of [works, work]) expect((await tab.boundingBox())!.width).toBe(180);
		await expect(work).toHaveAttribute('title', 'Widgets and their bounds');
		const name = work.locator('.name');
		await expect(name).toHaveCSS('text-overflow', 'ellipsis');
		await expect(name).toHaveCSS('white-space', 'nowrap');
	});

	test('past the floor the tabs scroll, and the views beneath them keep their place', async ({ page }) => {
		await withPdfs(page);
		// the right pane as narrow as a PDF beside it lets it be, 420px, so ten tabs pass the floor
		await prefs(page, { divider: 0.8 });
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto(FIG + beside('/session/s-2026-09-16-p9z37z'));
		await tabs(page, 1).first().getByRole('tab').click();
		for (const id of ['sy-0003', 'sy-0006', 'sy-0007', 'sy-0008', 'sy-0009', 'sy-000A', 'sy-000B', 'sy-000C', 'sy-000D']) await open(page, id);
		// the session brought forward as a link does it, which reveals its tab; a click on a tab still scrolling never settles on the runner
		await openHere(page, '/session/s-2026-09-16-p9z37z');
		const views = pane(page, 1).getByRole('group', { name: /^views of / });
		await expect(views).toBeVisible();
		const tablist = pane(page, 1).getByRole('tablist');
		const box = (await views.boundingBox())!;
		const scrolled = await tablist.evaluate((r) => {
			r.scrollLeft = r.scrollWidth;
			return r.scrollLeft;
		});
		expect(scrolled).toBeGreaterThan(0);
		expect(await views.boundingBox()).toEqual(box);
	});
});

test.describe('the divider', () => {
	test('it is a 3px rule, beneath what a pane opens over the text', async ({ page }) => {
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const width = await page.getByTestId('divider').evaluate((d) => getComputedStyle(d, '::before').width);
		expect(width).toBe('3px');
		// a box floating over the text of either pane is drawn over the divider, not under it
		const z = await page.evaluate(() => [...document.querySelectorAll('[data-pane]')].map((p) => Number(getComputedStyle(p).zIndex)));
		const dz = await page.getByTestId('divider').evaluate((d) => Number(getComputedStyle(d).zIndex));
		expect(Math.min(...z), `panes at z ${z.join(', ')}, the divider at ${dz}`).toBeGreaterThan(dz);
	});

	test('a drag sizes the first pane alone, and the preference is stored at the drop', async ({ page }) => {
		// a custom property on the workspace was inherited by every element of both documents, so each move restyled them all (plan 0.19.1)
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const divider = page.getByTestId('divider');
		const frame = (await page.getByTestId('workspace').boundingBox())!;
		const handle = (await divider.boundingBox())!;
		const stored = () => page.evaluate(() => (JSON.parse(localStorage.getItem('viewer.prefs') ?? '{}') as { divider?: number }).divider);
		const before = await stored();
		await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
		await page.mouse.down();
		await page.mouse.move(frame.x + frame.width * 0.3, handle.y + handle.height / 2, { steps: 6 });
		await expect.poll(() => pane(page, 0).evaluate((p) => p.style.flex)).toMatch(/%/);
		expect(await page.getByTestId('workspace').evaluate((w) => w.style.getPropertyValue('--ratio'))).toBe('');
		expect(await stored()).toBe(before);
		await page.mouse.up();
		await expect.poll(stored).toBeLessThan(0.4);
	});

	test('while it moves each pane keeps its content at the width it had, laid out again once at the drop', async ({ page }) => {
		// laid out at every width, a long paper's frame cost 50-60 ms and the divider trailed the pointer at about 20 frames a second
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const divider = page.getByTestId('divider');
		const frame = (await page.getByTestId('workspace').boundingBox())!;
		const handle = (await divider.boundingBox())!;
		const widths = () => page.evaluate(() => [...document.querySelectorAll<HTMLElement>('[data-pane]')].map((p) => [p.getBoundingClientRect().width, p.querySelector('.body')!.getBoundingClientRect().width]));
		const [[, left], [, right]] = await widths();
		await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
		await page.mouse.down();
		await page.mouse.move(frame.x + frame.width * 0.3, handle.y + handle.height / 2, { steps: 6 });
		await expect.poll(async () => (await widths())[0][0]).toBeLessThan(left - 50);
		const [[, heldLeft], [, heldRight]] = await widths();
		expect(Math.abs(heldLeft - left)).toBeLessThan(1);
		expect(Math.abs(heldRight - right)).toBeLessThan(1);
		await page.mouse.up();
		await expect.poll(async () => (await widths()).every(([p, b]) => Math.abs(p - b) < 1)).toBe(true);
	});

	test('it drags, snaps at the middle, resets on double-click and nudges by key; below the breakpoint one pane shows', async ({ page }) => {
		await page.goto('/node/sy-0003' + beside('/context/sy-0003'));
		const divider = page.getByTestId('divider');
		await expect(divider).toBeVisible();
		const frame = (await page.getByTestId('workspace').boundingBox())!;
		// dragged to a third of the frame, the ratio follows the pointer
		const handle = (await divider.boundingBox())!;
		await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
		await page.mouse.down();
		await page.mouse.move(frame.x + frame.width * 0.33, handle.y + handle.height / 2, { steps: 6 });
		await page.mouse.up();
		await expect.poll(async () => Number(await divider.getAttribute('aria-valuenow'))).toBeLessThan(40);
		// near the middle it snaps to it, and nowhere else
		await page.mouse.move(frame.x + frame.width * 0.33, handle.y + handle.height / 2);
		await page.mouse.down();
		await page.mouse.move(frame.x + frame.width * 0.515, handle.y + handle.height / 2, { steps: 6 });
		await page.mouse.up();
		await expect(divider).toHaveAttribute('aria-valuenow', '50');
		// the keys nudge, Home recentres, a double-click resets
		await divider.focus();
		await page.keyboard.press('ArrowRight');
		await page.keyboard.press('ArrowRight');
		await expect(divider).toHaveAttribute('aria-valuenow', '54');
		await page.keyboard.press('Home');
		await expect(divider).toHaveAttribute('aria-valuenow', '50');
		await page.keyboard.press('ArrowLeft');
		await divider.dblclick();
		await expect(divider).toHaveAttribute('aria-valuenow', '50');
		// one line and nothing on it: no chevrons, no grip
		await expect(divider.locator('button')).toHaveCount(0);
		// and below the breakpoint one pane shows, under one strip holding both panes' tabs
		await page.setViewportSize({ width: 640, height: 800 });
		const strip = page.getByTestId('narrow-strip');
		await expect(strip).toBeVisible();
		await expect(strip.getByTestId('item-tab')).toHaveCount(2);
		await strip.getByTestId('pane-head-1').getByRole('tab').click();
		await expect(pane(page, 1)).toBeVisible();
		await expect(pane(page, 0)).toHaveCount(0);
	});
});

/** Hold that a pane's text column ends at least `--gap` short of the pane's edges and that every margin mark it draws stands inside the pane and the window. */
async function expectInside(page: Page, index: number): Promise<void> {
	await expect(pane(page, index).locator('.ann-gutter .mi').first()).toBeVisible();
	const at = await pane(page, index).evaluate((p) => {
		const body = p.querySelector('.body')!;
		const box = body.getBoundingClientRect();
		const right = Math.min(box.left + body.clientWidth, innerWidth);
		const column = p.querySelector('.gutters > .column')!.getBoundingClientRect();
		const marks = [...p.querySelectorAll('.ann-gutter .mi')].map((m) => m.getBoundingClientRect()).filter((r) => r.width);
		return { left: box.left, right, column: [column.left, column.right], marks: Math.max(...marks.map((r) => r.right)) };
	});
	expect(at.column[0]).toBeGreaterThanOrEqual(at.left + 12);
	expect(at.column[1]).toBeLessThanOrEqual(at.right - 12);
	expect(at.marks).toBeLessThanOrEqual(at.right);
}

test.describe('a narrow window', () => {
	test('the column goes first, folded to its strip of the four views, and the stored choice is not rewritten', async ({ page }) => {
		await withPdfs(page);
		await page.setViewportSize({ width: 1100, height: 800 });
		await page.goto(FIG);
		await expect(page.locator('.panel.away')).toHaveCount(1);
		expect((await page.getByTestId('column').boundingBox())!.width).toBeLessThanOrEqual(61);
		// what must stay in reach stays: unfold and the four views
		for (const v of ['docs', 'library', 'web', 'review']) await expect(page.getByTestId(`strip-${v}`)).toBeVisible();
		await expect(page.getByTestId('panel-fold')).toBeVisible();
		expect(await page.evaluate(() => JSON.parse(localStorage.getItem('viewer.prefs') ?? '{}').panel)).not.toBe(false);
	});

	test("a narrow pane's toolbar keeps its view whole, its bar giving way first", async ({ page }) => {
		await withPdfs(page);
		await page.setViewportSize({ width: 760, height: 800 });
		await page.goto(FIG);
		await expect(pane(page, 0).getByTestId('toolbar-view')).toBeInViewport({ ratio: 1 });
		await expect(page.getByTestId('zoom-at')).toBeVisible();
	});

	test('at 760, a document set wider than its pane narrows its text to the pane, its margin marks inside it, with the column open or folded', async ({ page }) => {
		await page.setViewportSize({ width: 760, height: 900 });
		// the web format's measure, 48rem, is wider than the pane the folded column leaves; the paper's, with the column open, is too
		await prefs(page, { format: 'b1' });
		await page.goto('/master/drafting/main');
		await expect(pane(page, 0).locator('.fragment').first()).toBeVisible();
		await expectInside(page, 0);
		await page.getByTestId('panel-fold').click();
		await expectInside(page, 0);
	});

	test("below the two-pane width one strip holds both panes' tabs, and the shown pane's toolbar leads with its views", async ({ page }) => {
		await page.setViewportSize({ width: 640, height: 800 });
		await page.goto('/master/drafting/main' + beside('/session/s-2026-09-16-p9z37z'));
		const strip = page.getByTestId('narrow-strip');
		await expect(strip).toBeVisible();
		await expect(strip.getByTestId('item-tab')).toHaveCount(2);
		await expect(strip.getByRole('group', { name: /^views of / })).toHaveCount(0);
		await strip.getByTestId('pane-head-1').getByRole('tab').click();
		const views = controls(page, 1).getByRole('group', { name: /^views of / });
		await expect(views.getByRole('button')).toHaveText(['Transcript', 'What it did']);
		const bar = (await controls(page, 1).boundingBox())!;
		expect(Math.abs((await views.boundingBox())!.x - bar.x)).toBeLessThanOrEqual(1);
	});
});

test.describe('the toolbar', () => {
	/** The top of the first line of text in a pane's body, px: its first text that is drawn, a title or a first line alike. */
	const firstLine = (page: Page, index: number) =>
		pane(page, index)
			.locator('> .body')
			.evaluate((body) => {
				const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
				for (let n = walk.nextNode(); n; n = walk.nextNode()) {
					if (!n.textContent?.trim()) continue;
					const range = document.createRange();
					range.selectNodeContents(n);
					const box = [...range.getClientRects()].find((r) => r.width > 0 && r.height > 0);
					if (box) return box.top;
				}
				return NaN;
			});

	test("it is a row in the pane's flow under its tabs, the width of the pane, one line on the sheet", async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		for (const i of [0, 1]) {
			const bar = controls(page, i);
			await expect(bar).toBeVisible();
			expect(await bar.evaluate((b) => b.closest('.body'))).toBeNull();
			// in the flow; positioned only so the line a control hangs under it is placed against it
			expect(await bar.evaluate((b) => getComputedStyle(b).position)).toBe('relative');
			const at = (await bar.boundingBox())!;
			const head = (await page.getByTestId(`pane-head-${i}`).boundingBox())!;
			const body = (await pane(page, i).locator('> .body').boundingBox())!;
			expect(at.height, 'one line, px').toBeLessThan(34);
			expect(Math.abs(at.y - (head.y + head.height)), 'under the tabs, px').toBeLessThanOrEqual(1);
			expect(body.y, 'the page starts below it').toBeGreaterThanOrEqual(at.y + at.height - 1);
			expect(Math.abs(at.width - head.width), 'the width of the pane, px').toBeLessThanOrEqual(1);
		}
	});

	test('the first line starts below the row in a half-width pane, and moving focus moves no text', async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/node/sy-0003' + beside('/master/drafting/main'));
		await expect(pane(page, 1).locator('.fragment').first()).toBeVisible();
		for (const i of [0, 1]) {
			const bar = (await controls(page, i).boundingBox())!;
			const line = await firstLine(page, i);
			expect(line - (bar.y + bar.height), `pane ${i}: from the row's foot to the first line, px`).toBeGreaterThanOrEqual(8);
			expect(line - (bar.y + bar.height), `pane ${i}: from the row's foot to the first line, px`).toBeLessThanOrEqual(40);
		}
		const before = [await firstLine(page, 0), await firstLine(page, 1)];
		await tabs(page, 1).first().getByRole('tab').click();
		await expect(pane(page, 1)).toHaveClass(/focused/);
		expect([await firstLine(page, 0), await firstLine(page, 1)]).toEqual(before);
	});

	test('Ask your agent, Annotate and its tools, the bar, then view with every other control in full words, the pane\'s own line last, all in one row; the divider only when something stands left of view', async ({ page }) => {
		await writes(page);
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main');
		const bar = controls(page, 0);
		await expect(bar.getByTestId('tool-annotate')).toBeVisible();
		// the stepper once the document has said what it holds: its annotations and its pending changes
		await expect(bar.getByTestId('step-prev')).toBeVisible();
		const order = await bar.locator('button').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.testid));
		expect(order).toEqual(['toolbar-ask', 'toggle-annotation-row', 'tool-annotate', 'tool-comment', 'format-toggle', 'annotate-undo', 'annotate-redo', 'changes-toggle', 'step-prev', 'step-next', 'open-comments', 'open-notes', 'text-smaller', 'text-larger', 'toolbar-history', 'toolbar-view']);
		await expect(bar.getByTestId('toolbar-row').getByTestId('tool-annotate')).toBeVisible();
		await expect(page.getByTestId('toolbar-view')).toHaveCSS('border-left-style', 'solid');
		await expect(page.getByTestId('toolbar-view')).toHaveAttribute('aria-label', 'view menu for main.tex');
		await viewMenu(page);
		const menu = page.getByTestId('toolbar-menu');
		await expect(menu).toHaveAttribute('role', 'menu');
		// each says what a click does, and neither has a key: a stray letter never hides what a reader is looking at
		await expect(menu.getByRole('menuitem')).toHaveText(['show settled annotations', 'view PDF', 'turn annotations off']);
		await expect(menu.getByTestId('toggle-settled')).not.toHaveAttribute('aria-keyshortcuts');
		await expect(menu.getByTestId('toggle-hide-notes')).not.toHaveAttribute('aria-keyshortcuts');
		// its compiled PDF opens from here, as a cited work's does from its own
		await expect(menu.getByTestId('view-pdf')).toHaveAccessibleName('view the PDF of main.tex');
		// a mode inside it is on: the dot on view says so, and the menu closed on the choice
		await expect(page.getByTestId('toolbar-view-on')).toHaveCount(0);
		await page.getByTestId('toggle-settled').click();
		await expect(menu).toHaveCount(0);
		await expect(page.getByTestId('toolbar-view-on')).toBeVisible();
		await viewMenu(page);
		await expect(page.getByTestId('toggle-settled')).toHaveText('hide settled annotations');
		// the keys move through the menu, and Escape hands focus back to view
		await expect(page.getByTestId('toggle-settled')).toBeFocused();
		await page.keyboard.press('ArrowDown');
		await expect(page.getByTestId('view-pdf')).toBeFocused();
		await page.keyboard.press('ArrowDown');
		await expect(page.getByTestId('toggle-hide-notes')).toBeFocused();
		await page.keyboard.press('Escape');
		await expect(menu).toHaveCount(0);
		await expect(page.getByTestId('toolbar-view')).toBeFocused();

		// nothing serving, and a draft with no history: no tools to write with, the lists still on the bar, and the divider before view
		await page.unrouteAll();
		await page.goto('/master/drafting/talk');
		await expect(page.getByTestId('toolbar-view')).toBeVisible();
		const reading = await controls(page, 0).locator('button').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.testid));
		expect(reading).not.toContain('tool-annotate');
		expect(reading).not.toContain('toggle-annotation-row');
		await expect(controls(page, 0).getByTestId('annotation-row')).toHaveCount(0);
		expect(reading.slice(-5)).toEqual(['open-comments', 'open-notes', 'text-smaller', 'text-larger', 'toolbar-view']);
		await expect(page.getByTestId('toolbar-view')).toHaveCSS('border-left-style', 'solid');
	});

	test('Annotate puts its tools away and shows them again in the same row, everywhere and on the next visit, and the tool in hand goes down with them', async ({ page }) => {
		await writes(page);
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main');
		const toggle = controls(page, 0).getByTestId('toggle-annotation-row');
		const tools = controls(page, 0).getByTestId('annotate-tools');
		await expect(tools).toBeVisible();
		await expect(toggle).toHaveAttribute('aria-expanded', 'true');
		// armed, its hint one line under the row; put away, the tool goes down with it
		await tools.getByTestId('tool-annotate').click();
		await expect(controls(page, 0).getByTestId('annotate-hint')).toContainText('Annotate is on');
		await toggle.click();
		await expect(tools).toHaveCount(0);
		await expect(toggle).toHaveAttribute('aria-expanded', 'false');
		await expect(page.getByTestId('annotate-hint')).toHaveCount(0);
		// kept in this browser, and shown again with nothing armed
		await page.reload();
		await expect(controls(page, 0).getByTestId('toggle-annotation-row')).toHaveAttribute('aria-expanded', 'false');
		await expect(controls(page, 0).getByTestId('annotate-tools')).toHaveCount(0);
		await controls(page, 0).getByTestId('toggle-annotation-row').click();
		await expect(controls(page, 0).getByTestId('tool-annotate')).toHaveAttribute('aria-pressed', 'false');
	});

	/** The tools that write on each kind with them, a document's first, then a PDF's drawing tools. */
	const TOOLS = ['tool-annotate', 'tool-comment', 'format-toggle', 'annotate-undo', 'annotate-redo'];
	const DRAW = ['tool-ink', 'tool-text', 'tool-rect', 'tool-oval', 'tool-arrow'];
	for (const width of [1440, 760]) {
		for (const [kind, url, ids] of [
			['a LaTeX document', '/master/drafting/main', TOOLS],
			['a Markdown file', '/file/notes/intro.md', TOOLS],
			['a PDF', FIG, [...TOOLS, ...DRAW]]
		] as const) {
			test(`at ${width}, Annotate on draws no second row on ${kind}: each tool and Undo are in the toolbar's one row, or in the menu its ˅ opens, and nothing runs past the row's end`, async ({ page }) => {
				await writes(page);
				await withPdfs(page);
				await page.setViewportSize({ width, height: 800 });
				await page.goto(url);
				const bar = controls(page, 0);
				const row = bar.getByTestId('toolbar-row');
				await expect(bar.getByTestId('toggle-annotation-row')).toHaveAttribute('aria-expanded', 'true');
				await expect(bar.getByTestId('open-comments')).toBeVisible();
				// one row: the controls are no taller than it, and nothing is drawn under it at rest
				await expect(bar.getByTestId('annotation-row')).toHaveCount(0);
				const r = (await row.boundingBox())!;
				expect((await bar.boundingBox())!.height, 'the toolbar, px').toBeLessThan(34);
				// nothing past the row's end, and nothing of the bar cut
				for (const b of await row.locator('button').all()) {
					if (!(await b.isVisible())) continue;
					const at = (await b.boundingBox())!;
					expect(at.x, `${await b.getAttribute('data-testid')} inside the row`).toBeGreaterThanOrEqual(r.x - 1);
					expect(at.x + at.width, `${await b.getAttribute('data-testid')} inside the row`).toBeLessThanOrEqual(r.x + r.width + 1);
					expect(at.y + at.height / 2, `${await b.getAttribute('data-testid')} on the row`).toBeGreaterThan(r.y);
					expect(at.y + at.height / 2, `${await b.getAttribute('data-testid')} on the row`).toBeLessThan(r.y + r.height);
				}
				const cut = await row.evaluate((el) => [...el.querySelectorAll<HTMLElement>('.end, .bar')].some((e) => e.scrollWidth > e.clientWidth + 1));
				expect(cut, 'something on the row cut').toBe(false);
				// each tool in the row, one press away, or in the menu the ˅ after them opens
				const inRow: string[] = [];
				for (const id of ids) if (await row.getByTestId(id).isVisible()) inRow.push(id);
				if (width === 1440) expect(inRow, 'every tool in the row at 1440').toEqual([...ids]);
				if (inRow.length < ids.length) {
					await row.getByTestId('annotate-more').click();
					const menu = page.getByTestId('annotate-menu');
					for (const id of ids.filter((i) => !inRow.includes(i))) await expect(menu.getByTestId(id), id).toBeVisible();
					// the format menu opens from inside it and leaves it open, and Escape shuts both
					if (!inRow.includes('format-toggle')) {
						await menu.getByTestId('format-toggle').click();
						await expect(page.getByTestId('format-menu')).toBeVisible();
						await expect(menu).toBeVisible();
					}
					await page.keyboard.press('Escape');
					await expect(page.getByTestId('format-menu')).toHaveCount(0);
					await expect(menu).toHaveCount(0);
				} else await expect(row.getByTestId('annotate-more')).toHaveCount(0);
			});
		}
	}

	test('a node keeps its context and its source under view', async ({ page }) => {
		await page.goto('/node/sy-0003');
		await viewMenu(page);
		await expect(page.getByTestId('toolbar-menu').locator('[role^="menuitem"]')).toHaveText(['show settled annotations', 'open its context beside', 'show verbatim code', 'turn annotations off']);
		await page.getByTestId('open-context').click();
		await expect(pane(page, 1).getByTestId('context')).toBeVisible();
	});

	test('a paper shows settled annotations from its toolbar', async ({ page }) => {
		await serveWork(page, 'sy-0099-ref');
		await page.goto('/library/sy-0099-ref');
		await expect(page.getByTestId('pdf-doc')).toBeVisible();
		await viewMenu(page);
		await expect(page.getByTestId('toolbar-menu').locator('[role^="menuitem"]')).toHaveText(['show settled annotations', 'open the PDF', 'turn annotations off']);
		await expect(page.getByTestId('open-pdf')).toHaveAttribute('href', /\/_api\/library\/pdf\/[0-9a-f]{64}$/);
		await page.getByTestId('toggle-settled').click();
		await expect(page.getByTestId('marked-doc')).toHaveClass(/show-settled/);
		await expect(page.getByTestId('toolbar-view-on')).toBeVisible();
	});

	test('a work where no library is served says so, and greys its page tools and its PDF', async ({ page }) => {
		await page.goto('/library/sy-0099-ref');
		await expect(pane(page, 0).getByTestId('work-unread')).toHaveText('This loom does not serve that yet.');
		await expect.poll(() => new URL(page.url()).search).toBe('');
		await expect(page.getByTestId('zoom-fit')).toBeDisabled();
		await viewMenu(page);
		await expect(page.getByTestId('open-pdf')).toHaveAttribute('title', 'No PDF of this work is open');
	});

	test("a work the library no longer holds says so, its tab naming it a deleted work and its toolbar holding view and the pane's own line alone", async ({ page }) => {
		await serveWork(page, 'sy-0098-ref');
		await page.goto('/library/sy-0099-ref');
		await expect(pane(page, 0).getByTestId('work-unread')).toHaveText('This work is no longer in the library.');
		// its tab says what it is, where the library no longer gives it a name
		await expect(pane(page, 0).getByTestId('item-tab').getByRole('tab')).toHaveText('a deleted work');
		const bar = pane(page, 0).getByTestId('item-controls');
		await expect(bar.getByTestId('zoom-fit')).toHaveCount(0);
		await expect(bar.getByRole('button')).toHaveText(['view']);
		await viewMenu(page);
		await expect(page.getByTestId('toolbar-menu').locator('[role^="menuitem"]')).toHaveText(['turn annotations off']);
	});

	test("a landmark, a context and a session draw a toolbar too: their views, and view with the pane's own line", async ({ page }) => {
		for (const at of ['/canon/widgets-v1', '/context/sy-0003', '/session/s-2026-09-16-p9z37z']) {
			await page.goto(at);
			await expect(controls(page, 0), at).toBeVisible();
			await viewMenu(page);
			await expect(page.getByTestId('toolbar-menu').locator('[role^="menuitem"]'), at).toHaveText(['turn annotations off']);
			await page.keyboard.press('Escape');
		}
		await expect(controls(page, 0).getByRole('group', { name: /^views of / }).getByRole('button')).toHaveText(['Transcript', 'What it did']);
	});

	test('turning annotations off hides every mark in its own pane only, from view and never by a letter', async ({ page }) => {
		await page.goto('/master/drafting/main' + beside('/node/sy-0003'));
		const mark = (i: number) => pane(page, i).locator('.fragment mark.annotation[data-annotation~="a-2026-09-16-ecnav2"]').first();
		for (const i of [0, 1]) await expect(mark(i)).not.toHaveClass(/hidden/);
		await viewMenu(page, 0);
		await page.getByTestId('toggle-hide-notes').click();
		await expect(mark(0)).toHaveClass(/hidden/);
		await expect(mark(1)).not.toHaveClass(/hidden/);
		await expect(controls(page, 0).getByTestId('toolbar-view-on')).toBeVisible();
		// `a` typed in the other pane hides nothing
		await pane(page, 1).locator('.fragment').first().press('a');
		await expect(mark(1)).not.toHaveClass(/hidden/);
		// the menu says what a click does now, and turns them on again
		await viewMenu(page, 0);
		await expect(page.getByTestId('toggle-hide-notes')).toHaveText('turn annotations on');
		await page.getByTestId('toggle-hide-notes').click();
		await expect(mark(0)).not.toHaveClass(/hidden/);
	});
});

test.describe('each open document sizes on its own', () => {
	/** A pane's zoom, as its box says it. */
	const zoom = (page: Page, index: number) => pane(page, index).getByTestId('zoom-at');
	/** The text size a pane's draft is drawn at, px. */
	const text = (page: Page, index: number) => pane(page, index).locator('.fragment').first().evaluate((el) => parseFloat(getComputedStyle(el).fontSize));

	test("zooming one PDF zooms no other, and its address keeps its zoom through a reload", async ({ page }) => {
		await withPdfs(page);
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto(FIG + beside(OTHER));
		await expect(zoom(page, 1)).toHaveValue(/%$/);
		const right = await zoom(page, 1).inputValue();
		await pane(page, 0).locator('canvas').first().waitFor();
		await zoom(page, 0).fill('180');
		await zoom(page, 0).press('Enter');
		await expect(zoom(page, 0)).toHaveValue('180%');
		await expect(zoom(page, 1)).toHaveValue(right);
		await expect.poll(() => new URL(page.url()).searchParams.get('size')).toBe('1.8');
		await page.reload();
		await expect(zoom(page, 0)).toHaveValue('180%');
	});

	test("an HTML draft's text is sized from its toolbar, apart from the draft beside it, and Settings' size moves no draft open but starts the next", async ({ page }) => {
		await page.setViewportSize({ width: 1440, height: 900 });
		await page.goto('/master/drafting/main' + beside('/master/drafting/talk'));
		await expect.poll(() => text(page, 1)).toBe(16);
		await pane(page, 0).locator('.fragment').first().click();
		const size = controls(page, 0).getByTestId('text-size');
		await expect(size.getByTestId('text-size-at')).toHaveValue('16 px');
		await size.getByTestId('text-larger').click();
		await expect(size.getByTestId('text-size-at')).toHaveValue('17 px');
		await expect.poll(() => text(page, 0)).toBe(17);
		expect(await text(page, 1)).toBe(16);
		await expect.poll(() => new URL(page.url()).searchParams.get('size')).toBe('17');
		// Settings' size is where a draft opened next starts, and resizes neither open draft
		await settings(page, 'appearance');
		await page.getByTestId('size-l').click();
		await page.keyboard.press('Escape');
		expect(await text(page, 0)).toBe(17);
		expect(await text(page, 1)).toBe(16);
		// a reload keeps the size the address carries; the draft beside it, which carries none, opens at the start Settings set
		await page.reload();
		await expect.poll(() => text(page, 0)).toBe(17);
		await expect.poll(() => text(page, 1)).toBe(19);
	});
});
