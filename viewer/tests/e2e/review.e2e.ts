import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The review copy, against a stand-in for `loom serve` (`stand-in.ts`): the pane's head asks for it by a POST, it opens over the paper banded as not the paper, says which suggestion was left out and why, goes back to the paper in one click, and closes itself once the source or the suggestions change.

const block = { paper: 792, left: 72, width: 468, top: 72, height: 648 };
const lemma = { id: 1, env: 'lemma', printed: 'Lemma 1', number: '1', note: '', labels: [], file: 'draft.tex', lines: [4, 6], start: { page: 1, x: 72, y: 640 }, stop: { page: 1, x: 300, y: 560 } };
const words: [number, number, number, number, number] = [1, 72, 590, 300, 640];
const placed = { id: 's-aaaaaaaa', by: 'agent', time: '2026-12-02T10:00:00+00:00', body: '', state: 'placed', result: 1, span: [4, 15] as [number, number], now: 'a stack', boxes: [words], old: 'a stack', new: 'a stack \\(X\\)' };
const stale = { ...placed, id: 's-bbbbbbbb', state: 'stale', span: null, now: '', boxes: [], old: 'over', new: 'above' };

/** The stand-in's records, and its answer to each POST for the review copy, which it counts. */
async function reviewing(page: Page) {
	const asked: string[] = [];
	await page.route('**/api/records*', (route: Route) => route.fulfill({ json: { notes: [], suggestions: [placed, stale], problems: [] } }));
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/review', (route: Route) => {
		asked.push(route.request().method());
		const said = { basis: 1, red: [placed.id], unmarked: [], left: [{ id: stale.id, why: 'stale', message: 'its old text no longer stands once at its place' }] };
		return route.fulfill({ body: pdf(['Review copy here', 'its second page']), contentType: 'application/pdf', headers: { 'X-Loom-Review': JSON.stringify(said) } });
	});
	return asked;
}

test('the review copy is asked for, banded as not the paper, and one click goes back to the paper', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['Let X be a stack', 'two']) }, { 1: { block, results: [lemma] } });
	const asked = await reviewing(page);
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto('/');
	await expect(page.locator('.reader.pages .sheet[data-pdf="1"]')).toBeAttached();

	const ask = page.getByRole('button', { name: 'Review copy' });
	await ask.click();
	const band = page.getByRole('region', { name: /Review copy, not the paper/ });
	await expect(band).toBeVisible();
	expect(asked).toEqual(['POST']);
	await expect(page.locator('header .name')).toHaveText('Review copy of draft.tex');
	await expect(page.locator('.reader.file .page')).toHaveCount(2);
	await expect(page.locator('.reader.file')).toBeVisible();
	await expect(page.locator('.reader.pages')).toBeHidden();
	// the stale suggestion is named and said to be left out
	await expect(band.locator(`li[data-record="${stale.id}"]`)).toHaveText('Lemma 1: “over” → “above”: left out: its words have changed since, so it is stale');
	await expect(ask).toBeHidden();

	await band.getByRole('button', { name: 'Back to the paper' }).click();
	await expect(band).toBeHidden();
	await expect(page.locator('.reader.pages')).toBeVisible();
	await expect(page.locator('.reader.file')).toBeHidden();
	await expect(page.locator('header .name')).toHaveText('draft.tex');

	// asked again, it is closed once a save or a suggestion outdates it
	await ask.click();
	await expect(band).toBeVisible();
	expect(asked).toEqual(['POST', 'POST']);
	server.next({ review: 2 });
	await expect(band).toBeHidden();
	await expect(page.getByRole('note')).toHaveText(/The review copy was closed/);
	await expect(page.locator('.reader.pages')).toBeVisible();
	expect(errors).toEqual([]);
});
