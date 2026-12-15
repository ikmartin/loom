import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { choose, pdf, QUILT, serve } from './stand-in';

// Variants and Delete, against a stand-in for `loom serve` (`stand-in.ts`): Settings › Variants shows each variant with its name drawn in its look and writes each change at once, a variant removed holding its place with Undo and a duplicate name refused in plain words; one added there is offered by the filing box with its line for agents, the one chosen drawn pressed and sent with what is filed, and a kind with one variant offers no row to pick from; a mark is drawn in its variant's look and its card is headed by the variant's name; and a comment's card offers Resolve then Delete, its Undo standing where Delete was.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];
const DEFAULTS = [
	{ id: 'comment', name: 'Comment', kind: 'comment', colour: 'yellow', style: 'highlight', thickness: 2, when: 'A remark, a question or a finding.' },
	{ id: 'revision', name: 'Revision', kind: 'comment', colour: 'purple', style: 'underline', thickness: 2, when: 'Words to rewrite, where you do not give the new text.' },
	{ id: 'suggestion', name: 'Suggestion', kind: 'suggestion', colour: 'orange', style: 'underline', thickness: 2, when: 'Exact old text and its new text.' }
];
type Variant = (typeof DEFAULTS)[number];

/** The stand-in's variants, each list POSTed (a list naming two alike refused, as loom serve refuses it), the records (one agent's comment carrying Revision), and the POSTs of the records, by path. */
async function stand(page: Page, width = 1440) {
	await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	let variants: Variant[] = structuredClone(DEFAULTS);
	const posted: Variant[][] = [];
	await page.route('**/api/quilt', async (route: Route) => {
		if (route.request().method() === 'POST') {
			const asked = (route.request().postDataJSON() as { variants: Variant[] }).variants;
			const first = (v: Variant) => asked.find((w) => w.name.toLowerCase() === v.name.toLowerCase())!;
			const twin = asked.find((v) => first(v) !== v);
			if (twin) return route.fulfill({ status: 409, json: { error: 'refused', message: `Another variant is called ${first(twin).name} already; give this one another name` } });
			posted.push(asked);
			variants = asked.map((v) => ({ ...v, id: v.id || v.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') }));
		}
		await route.fulfill({ json: { ...QUILT, settings: { ...QUILT.settings, variants } } });
	});
	const comment = { id: 'm-aaaaaaaa', by: 'agent', variant: 'revision', time: '2026-12-05T10:00:00+00:00', body: 'Reword this.', state: 'placed', result: 1, span: [0, 4], now: 'Let X', quote: 'Let X', boxes: [words] };
	const sent: Record<string, Record<string, unknown>[]> = {};
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { comments: comment.state === 'placed' ? [comment] : [], suggestions: [], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/{selection,comments,suggestions,delete,reopen}', async (route: Route) => {
		const path = new URL(route.request().url()).pathname;
		(sent[path] ??= []).push(route.request().postDataJSON() as Record<string, unknown>);
		if (path === '/api/selection') return route.fulfill({ json: { result: 1, proof: null, paragraph: null, head: 'Lemma 1', span: [0, 5], quote: 'Let X', display: false } });
		if (path === '/api/comments' || path === '/api/suggestions') return route.fulfill({ status: 201, json: { id: 'm-bbbbbbbb' } });
		comment.state = path === '/api/delete' ? 'deleted' : 'placed';
		return route.fulfill({ json: {} });
	});
	await page.setViewportSize({ width, height: 900 });
	await page.goto('/');
	await expect(page.locator('.page[data-page="1"] .mark.comment')).toHaveCount(1);
	return { posted, sent };
}

/** Select the stand-in's first words, as a drag would, let go, and open the filing box on them as `act`. */
async function selectFirstWords(page: Page, act = 'Comment') {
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
	await choose(page, act);
	return page.getByRole('dialog', { name: 'comment, suggestion or note on the selection' });
}

const middle = (b: { x: number; y: number; width: number; height: number }) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 });

test('Settings › Variants shows each variant in its look and writes each change at once; a variant removed holds its place with Undo, a duplicate name is refused in plain words, and one added is offered when filing', async ({ page }) => {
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

	// removed, a variant's row holds its place, saying so, with Undo where its × was; Undo gives it back with its id, where it stood
	const next = (await revision.getByRole('button', { name: 'Remove Revision' }).boundingBox())!;
	const pointer = middle((await comments.getByRole('button', { name: 'Remove Comment' }).boundingBox())!);
	await page.mouse.click(pointer.x, pointer.y);
	await expect.poll(() => posted.at(-1)?.map((v) => v.id)).toEqual(['revision', 'suggestion']);
	await expect(comments.locator('.variant.gone')).toContainText('Removed');
	expect(await revision.getByRole('button', { name: 'Remove Revision' }).boundingBox()).toEqual(next);
	expect(await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest('button')?.textContent, pointer)).toBe('Undo');
	await page.mouse.move(pointer.x + 1, pointer.y);
	await expect(page.getByRole('tooltip')).toContainText('Give this variant back, where it stood');
	await comments.getByRole('button', { name: 'Undo' }).click();
	await expect.poll(() => posted.at(-1)?.map((v) => v.id)).toEqual(['comment', 'revision', 'suggestion']);
	await expect(comments.locator('.look-sample')).toHaveText(['Comment', 'Revision']);

	// added, a variant takes the cursor in its name and is written once named; a name another variant has is refused in plain words, the name typed kept
	const before = posted.length;
	await comments.getByRole('button', { name: 'Add a variant' }).click();
	const draft = comments.locator('[data-variant=""]').getByRole('textbox', { name: 'Name' });
	await expect(draft).toBeFocused();
	await comments.locator('[data-variant=""]').getByRole('radio', { name: 'Green' }).click();
	expect(posted.length).toBe(before); // nothing is written while it has no name
	await draft.click();
	await page.keyboard.type('revision');
	await page.keyboard.press('Enter');
	await expect(comments.locator('.why')).toHaveText('Another variant is called Revision already; give this one another name');
	await expect(draft).toHaveValue('revision');
	expect(posted.length).toBe(before);
	await draft.fill('Question');
	await draft.press('Enter');
	await expect.poll(() => posted.length).toBe(before + 1);
	expect(posted.at(-1)?.at(-1)).toMatchObject({ id: '', name: 'Question', kind: 'comment', colour: 'green' });
	await expect(comments.locator('[data-variant="question"] .look-sample')).toHaveText('Question');
	await expect(comments.locator('.why')).toHaveText('');

	// Question stands after Suggestion in the file; Revision removed still holds its row above Question's, not after it
	const question = (await comments.getByRole('button', { name: 'Remove Question' }).boundingBox())!;
	await comments.getByRole('button', { name: 'Remove Revision' }).click();
	await expect.poll(() => posted.at(-1)?.map((v) => v.id)).toEqual(['comment', 'suggestion', 'question']);
	expect(await comments.getByRole('button', { name: 'Remove Question' }).boundingBox()).toEqual(question);
	await expect(comments.locator('.variant .look-sample')).toHaveText(['Comment', 'Revision', 'Question']);
	await comments.getByRole('button', { name: 'Undo' }).click();
	await expect.poll(() => posted.at(-1)?.map((v) => v.id)).toEqual(['comment', 'revision', 'suggestion', 'question']);
	await page.keyboard.press('Escape');
	await expect(window).toBeHidden();

	// the filing box offers the kind's variants, the one chosen marked, each with its line for agents; the one chosen is sent
	const box = await selectFirstWords(page);
	const picker = box.getByRole('radiogroup', { name: 'variant' });
	await expect(picker.getByRole('radio')).toHaveText(['Comment', 'Revision', 'Question']);
	const looks = () => picker.getByRole('radio').evaluateAll((els) => els.map((el) => [el.getAttribute('aria-checked'), getComputedStyle(el).color, getComputedStyle(el).textDecorationLine]));
	const [chosen, other] = await looks();
	expect(chosen[0]).toBe('true');
	expect(chosen.slice(1)).not.toEqual(other.slice(1)); // the one chosen looks chosen
	await picker.getByRole('radio', { name: 'Revision' }).hover();
	await expect(page.getByRole('tooltip')).toHaveText('Words to rewrite, where you do not give the new text.');
	await picker.getByRole('radio', { name: 'Revision' }).click();
	expect((await looks())[1]).toEqual(chosen);
	await box.getByRole('textbox', { name: 'your comment' }).fill('Reword it.');
	await box.getByRole('button', { name: 'File' }).click();
	await expect.poll(() => sent['/api/comments']).toEqual([{ document: 'draft.tex', v: 1, result: 1, proof: null, paragraph: null, variant: 'revision', quote: 'Let X', span: [0, 5], body: 'Reword it.' }]);
	await expect(box).not.toBeAttached(); // filed, the box goes and the selection with it

	// suggestions have one variant: no row to pick from, and each is filed with that one
	const again = await selectFirstWords(page, 'Suggest');
	await expect(again.getByRole('radiogroup', { name: 'variant' })).toHaveCount(0);
	await again.getByRole('textbox', { name: 'the new text, as LaTeX' }).fill('Let Y');
	await again.getByRole('button', { name: 'File' }).click();
	await expect.poll(() => sent['/api/suggestions']).toEqual([{ document: 'draft.tex', v: 1, result: 1, proof: null, paragraph: null, variant: 'suggestion', old: 'Let X', new: 'Let Y', span: [0, 5], body: '' }]);
});

test('a comment is drawn in its variant’s look; its card, headed by the variant’s name, offers Resolve then Delete, and after Delete its Undo stands where Delete was', async ({ page }) => {
	const { sent } = await stand(page);
	const mark = page.locator('.page[data-page="1"] .mark.comment');
	await expect(mark).toHaveClass(/look-underline/);
	expect(await mark.evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(116, 67, 204, 0.85)'); // Revision's purple line
	const at = (await mark.boundingBox())!;
	await page.mouse.click(at.x + 20, at.y + at.height / 2);
	const card = page.getByRole('dialog', { name: 'comment' });
	await expect(card.locator('header .look-sample')).toHaveText('Revision');
	await expect(card.locator('header')).toContainText('Revision · agent · 2026-12-05');
	const resolve = (await card.getByRole('button', { name: 'Resolve' }).boundingBox())!;
	const del = (await card.getByRole('button', { name: 'Delete' }).boundingBox())!;
	expect(resolve.x).toBeLessThan(del.x); // Resolve, then Delete, as Review's rows have them
	await card.getByRole('button', { name: 'Delete' }).hover();
	await expect(page.getByRole('tooltip')).toContainText('Review’s Decided brings it back for seven days');
	await page.mouse.click(middle(del).x, middle(del).y);
	await expect.poll(() => sent['/api/delete']).toEqual([{ document: 'draft.tex', id: 'm-aaaaaaaa' }]);
	await expect(card).toContainText('Deleted.');
	await expect(mark).toHaveCount(0);
	expect(await card.getByRole('button', { name: 'Undo' }).boundingBox()).toEqual(del); // Undo where Delete was, under the pointer
	await page.mouse.move(middle(del).x + 1, middle(del).y);
	await expect(page.getByRole('tooltip')).toContainText('Bring the comment back, as it was before');
	await card.getByRole('button', { name: 'Undo' }).click();
	await expect.poll(() => sent['/api/reopen']).toEqual([{ document: 'draft.tex', id: 'm-aaaaaaaa' }]);
	await expect(card.getByRole('button', { name: 'Delete' })).toBeVisible();
	await expect(mark).toHaveCount(1);
});

test('at 720 wide the filing box draws the variant chosen as chosen', async ({ page }) => {
	await stand(page, 720);
	const box = await selectFirstWords(page);
	const radios = box.getByRole('radiogroup', { name: 'variant' }).getByRole('radio');
	await expect(radios).toHaveText(['Comment', 'Revision']);
	const [chosen, other] = await radios.evaluateAll((els) => els.map((el) => getComputedStyle(el).color));
	expect(chosen).not.toBe(other);
});
