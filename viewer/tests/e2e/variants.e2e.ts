import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, QUILT, serve } from './stand-in';

// Variants and Delete, against a stand-in for `loom serve` (`stand-in.ts`): Settings › Variants shows each variant with its name drawn in its look and writes each change at once; one added there is offered by the filing box with its line for agents, and the one chosen is sent with what is filed; a mark is drawn in its variant's look and its card is headed by the variant's name; and a comment's card deletes it beside Resolve, Undo bringing it back.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];
const DEFAULTS = [
	{ id: 'comment', name: 'Comment', kind: 'comment', colour: 'yellow', style: 'highlight', thickness: 2, when: 'A remark, a question or a finding.' },
	{ id: 'revision', name: 'Revision', kind: 'comment', colour: 'purple', style: 'underline', thickness: 2, when: 'Words to rewrite, where you do not give the new text.' },
	{ id: 'suggestion', name: 'Suggestion', kind: 'suggestion', colour: 'orange', style: 'underline', thickness: 2, when: 'Exact old text and its new text.' }
];
type Variant = (typeof DEFAULTS)[number];

/** The stand-in's variants, each list POSTed, the records (one agent's comment carrying Revision), and the POSTs of the records, by path. */
async function stand(page: Page) {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	let variants: Variant[] = structuredClone(DEFAULTS);
	const posted: Variant[][] = [];
	await page.route('**/api/quilt', async (route: Route) => {
		if (route.request().method() === 'POST') {
			const asked = (route.request().postDataJSON() as { variants: Variant[] }).variants;
			posted.push(asked);
			variants = asked.map((v) => ({ ...v, id: v.id || v.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') }));
		}
		await route.fulfill({ json: { ...QUILT, settings: { ...QUILT.settings, variants } } });
	});
	const comment = { id: 'm-aaaaaaaa', by: 'agent', variant: 'revision', time: '2026-12-05T10:00:00+00:00', body: 'Reword this.', state: 'placed', result: 1, span: [0, 4], now: 'Let X', quote: 'Let X', boxes: [words] };
	const sent: Record<string, Record<string, unknown>[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: comment.state === 'placed' ? [comment] : [], suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{selection,comments,delete,reopen}', async (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		(sent[path] ??= []).push(route.request().postDataJSON() as Record<string, unknown>);
		if (path === '/api/selection') return route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 5], quote: 'Let X', display: false } });
		if (path === '/api/comments') return route.fulfill({ status: 201, json: { id: 'm-bbbbbbbb' } });
		comment.state = path === '/api/delete' ? 'deleted' : 'placed';
		return route.fulfill({ json: {} });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	return { posted, sent };
}

test('Settings › Variants shows each variant in its look, writes each change at once, and a variant added there is offered when filing and sent with what is filed', async ({ page }) => {
	const { posted, sent } = await stand(page);
	await page.getByRole('button', { name: 'Settings' }).click();
	const window = page.getByRole('dialog', { name: 'Settings' });
	await window.getByRole('navigation').getByRole('button', { name: 'Variants' }).click();
	await expect(window).toContainText('Kept in this quilt’s quilt.toml');
	const comments = window.getByRole('group', { name: 'Comments' });
	await expect(comments.locator('.look-sample')).toHaveText(['Comment', 'Revision']);
	await expect(window.getByRole('group', { name: 'Suggestions' }).locator('.look-sample')).toHaveText(['Suggestion']);
	await expect(comments.locator('.look-sample').nth(1)).toHaveClass(/look-underline/);

	// a colour is written at once, the sample showing it
	const revision = comments.locator('[data-variant="revision"]');
	await revision.getByRole('radio', { name: 'Blue' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Blue');
	const at = (await revision.getByRole('radio', { name: 'Blue' }).boundingBox())!;
	await revision.getByRole('radio', { name: 'Blue' }).click();
	expect(posted.at(-1)?.find((v) => v.id === 'revision')?.colour).toBe('blue');
	await expect(revision.getByRole('radio', { name: 'Blue' })).toHaveAttribute('aria-checked', 'true');
	expect(await revision.getByRole('radio', { name: 'Blue' }).boundingBox()).toEqual(at); // nothing moved under the pointer
	expect(at.width).toBeGreaterThanOrEqual(28);
	// a thickness means nothing to a highlight, so its control is dimmed there
	await expect(comments.locator('[data-variant="comment"]').getByRole('radiogroup', { name: 'Thickness' })).toHaveAttribute('aria-disabled', 'true');

	// added, a variant takes the cursor in its name, and is written once named, its id made from that name
	const before = posted.length;
	await comments.getByRole('button', { name: 'Add a variant' }).click();
	await expect(comments.locator('[data-variant=""]').getByRole('textbox', { name: 'Name' })).toBeFocused();
	await comments.locator('[data-variant=""]').getByRole('radio', { name: 'Green' }).click();
	expect(posted.length).toBe(before); // nothing is written while it has no name
	await comments.locator('[data-variant=""]').getByRole('textbox', { name: 'Name' }).click();
	await page.keyboard.type('Question');
	await page.keyboard.press('Enter');
	await expect.poll(() => posted.length).toBe(before + 1);
	expect(posted.at(-1)?.at(-1)).toMatchObject({ id: '', name: 'Question', kind: 'comment', colour: 'green' });
	await expect(comments.locator('[data-variant="question"] .look-sample')).toHaveText('Question');
	await page.keyboard.press('Escape');
	await expect(window).toBeHidden();

	// the filing box offers the kind's variants, the first chosen, each with its line for agents; the one chosen is sent
	await expect(page.locator('.page[data-page="1"] .textLayer span').first()).toBeAttached();
	await page.evaluate(() => {
		const span = [...document.querySelectorAll('.page[data-page="1"] .textLayer span')].find((s) => s.textContent?.includes('Let'))!;
		const range = document.createRange();
		range.setStart(span.firstChild!, 0);
		range.setEnd(span.firstChild!, 5);
		getSelection()!.removeAllRanges();
		getSelection()!.addRange(range);
		span.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
	});
	const box = page.getByRole('dialog', { name: 'comment or suggestion on the selection' });
	const picker = box.getByRole('radiogroup', { name: 'variant' });
	await expect(picker.getByRole('radio')).toHaveText(['Comment', 'Revision', 'Question']);
	await expect(picker.getByRole('radio', { name: 'Comment' })).toHaveAttribute('aria-checked', 'true');
	await picker.getByRole('radio', { name: 'Revision' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Words to rewrite, where you do not give the new text.');
	await picker.getByRole('radio', { name: 'Revision' }).click();
	await box.getByRole('textbox', { name: 'your comment' }).fill('Reword it.');
	await box.getByRole('button', { name: 'File' }).click();
	expect(sent['/api/comments']).toEqual([{ v: 1, result: 1, proof: null, paragraph: null, variant: 'revision', quote: 'Let X', span: [0, 5], body: 'Reword it.' }]);
});

test('a comment is drawn in its variant’s look and its card, headed by the variant’s name, deletes it beside Resolve, Undo bringing it back', async ({ page }) => {
	const { sent } = await stand(page);
	const mark = page.locator('.page[data-page="1"] .mark.comment');
	await expect(mark).toHaveClass(/look-underline/);
	expect(await mark.evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(116, 67, 204, 0.85)'); // Revision's purple line
	const at = (await mark.boundingBox())!;
	await page.mouse.click(at.x + 20, at.y + at.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	await expect(card.locator('header .look-sample')).toHaveText('Revision');
	await expect(card.locator('header')).toContainText('Revision · agent · 2026-12-05');
	await expect(card.locator('.actions button')).toHaveText(['Delete', 'Resolve']);
	await card.getByRole('button', { name: 'Delete' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Review’s Decided brings it back for seven days');
	await card.getByRole('button', { name: 'Delete' }).click();
	expect(sent['/api/delete']).toEqual([{ id: 'm-aaaaaaaa' }]);
	await expect(card).toContainText('Deleted.');
	await expect(mark).toHaveCount(0);
	await card.getByRole('button', { name: 'Undo' }).click();
	expect(sent['/api/reopen']).toEqual([{ id: 'm-aaaaaaaa' }]);
	await expect(card.getByRole('button', { name: 'Delete' })).toBeVisible();
	await expect(mark).toHaveCount(1);
});
