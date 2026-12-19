import type { Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// A result an agent names by its label reads as the head the PDF prints, against a stand-in for `loom serve` (`stand-in.ts`): on a comment's card in Docs, whose link goes to the result, and in Review, whose link shows the PDF there over Review; a label the document does not hold, and a library id, as the head the library gives.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const prop = { id: 1, env: 'proposition', printed: 'Proposition 4.5', number: '4.5', note: '', labels: ['rl-001B'], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const printed = { refs: { 'rl-001B': '4.5' }, heads: { 'rl-001B': 'Proposition 4.5' }, cites: {}, at: { 'rl-001B': { page: 1, y: 640 } } };
const T = '2026-12-02T10:00:00+00:00';
const TEXT = 'Let X be a stack.';
const body = 'Composing Proposition 4.5 (rl-001B) and q-0042 gives (20); rl-0099 is elsewhere.';
const comment = { kind: 'comment', id: 'm-aaaaaaaa', state: 'placed', by: 'agent', time: T, span: [9, 16], quote: 'a stack', now: 'a stack', body, head: 'Proposition 4.5', text: TEXT, file: 'draft.tex', lines: [4, 6], at: { page: 1, y: 640 } };
const READS = 'Composing Proposition 4.5 and Man12 Lemma 2.1 gives (20); rl-0099 is elsewhere.';

test('a label in a comment reads as its head and links to its result, on its card and in Review', async ({ page }) => {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [prop], printed } });
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: [{ ...comment, result: 1, boxes: [[1, 72, 590, 300, 640]] }], suggestions: [], problems: [], nodes: { 'q-0042': 'Man12 Lemma 2.1' } } }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { ...waits([comment], [], 1, printed), nodes: { 'q-0042': 'Man12 Lemma 2.1' } } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');

	const mark = (await page.locator('.page[data-page="1"] .mark.comment').boundingBox())!;
	await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
	const card = page.getByRole('dialog', { name: 'comment', exact: true });
	await expect(card.locator('.tex').first()).toHaveText(READS);
	await expect(card.locator('a.named')).toHaveAttribute('title', 'rl-001B');
	await expect(card.locator('span.named')).toHaveAttribute('title', 'q-0042');
	await card.locator('a.named').click();
	await expect(page.locator('.outline[data-result="1"]')).toHaveClass(/found/);

	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	const row = page.locator('.item[data-id="m-aaaaaaaa"]');
	await expect(row.locator('.gist')).toHaveText(READS);
	await row.locator('.gist a.named').click();
	await expect(page.getByRole('dialog', { name: /draft\.tex/ })).toBeVisible();
});
