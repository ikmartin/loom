import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// Works agents propose, in Review against a stand-in for `loom serve` (`stand-in.ts`): each waits under Works to add; its card, opened, looks the work up at arXiv once and shows the entry the add panel would keep, which PDF comes with it and every use; a look-up that fails says so and is tried again; Add sends what the card shows, and a PDF not kept says so and is tried again with the work kept; Same as offers the likely works first and filters the library's; Decline asks a reason; Later moves it below; Decided lists each outcome and Undo takes one back.

const SHOTS = process.env.LOOM_SHOTS ?? '';
const NOWHERE = { document: '', head: '', text: '', span: null, file: '', lines: null, at: null, place: -1 };
const USE = { time: '2026-12-19T10:00:00+00:00', by: 'agent', client: 'Claude Code', why: 'Lemma 3 bounds the widgets', checked: 'abstract', where: 'p. 5', at: 'main.tex:3', file: '' };
const OKA = { id: 'q-0001-ref', key: 'Oka21', title: 'Towers of gadgets', author: 'Okafor, Ngozi', year: '2021' };
const work = (id: string, head: string, more: object) => ({ kind: 'work', id, ...NOWHERE, head, state: 'waiting', gets: 'none', pdf_file: '', likely: [], held: '', again: '', usage: [USE], ...more });
const row = (title: string, authors: string, key: string) => ({ entry: `@misc{${key}, title={${title}}, author={${authors}}}`, from: 'bibtex', key, title, authors, year: '', untitled: false });
const PAPER = work('p-aaaa1111', 'arXiv:2401.01234', {
	row: { entry: '@misc{untitled,\n  eprint = {2401.01234},\n  archiveprefix = {arXiv},\n}\n', from: 'hand', key: 'untitled', title: '', authors: '', year: '', untitled: true },
	lookup: ['arxiv', '2401.01234'],
	gets: 'arxiv',
	usage: [USE, { ...USE, client: 'Codex', time: '2026-12-19T11:00:00+00:00', why: 'the same bound, for the notes', checked: '', where: '', at: 'notes/w.md:4' }]
});
const TOWERS = work('p-bbbb2222', 'Gadget towers', { row: row('Gadget towers', 'N. Okafor', 't'), likely: [OKA], held: OKA.id });
/** Added before this Review was opened, its PDF not kept. */
const OLD = work('p-eeee5555', 'Old widgets', { state: 'added', done: 'added', decided: '2026-12-18T09:00:00+00:00', reason: '', work: { ...OKA, id: 'q-0009-ref', key: 'Old18', title: 'Old widgets' }, unkept: true });
const RETRACTED = work('p-cccc3333', 'Retracted results', { row: row('Retracted results', 'Doe, J.', 'r') });
const SOMEDAY = work('p-dddd4444', 'Someday', { row: row('Someday', 'Roe, R.', 's') });
const FOUND = { state: 'found', entry: '@misc{vanderbergWidgetsTheirBounds2024,\n  author = {van der Berg, Jane and Kovač, Ana},\n  title = {Widgets and their bounds},\n  year = {2024},\n  eprint = {2401.01234},\n  archiveprefix = {arXiv},\n}\n', from: 'arxiv', key: 'vanderbergWidgetsTheirBounds2024', title: 'Widgets and their bounds', authors: 'van der Berg, Jane and Kovač, Ana', year: '2024', untitled: false };
const WORKS = [
	{ id: OKA.id, key: OKA.key, title: OKA.title, authors: OKA.author, year: OKA.year, cited_by_work: false, arxiv: '', pdf: null, tex: false, results: 0, stubs: 0, cited_unread: 0, proofs: 0, digested: null, whole: false, entry: '', removable: true },
	{ id: 'q-0002-ref', key: 'Smi20', title: 'Gadgets, again', authors: 'Smith, Jane', year: '2020', cited_by_work: false, arxiv: '', pdf: null, tex: false, results: 0, stubs: 0, cited_unread: 0, proofs: 0, digested: null, whole: false, entry: '', removable: true }
];

async function stand(page: Page, { answers = true } = {}) {
	await serve(page, { 1: pdf(['one']) });
	const sent: Record<string, unknown>[] = [];
	const items: Record<string, unknown>[] = [PAPER, TOWERS, RETRACTED, SOMEDAY];
	const decided: Record<string, unknown>[] = [OLD];
	const lookup = { answers };
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits(items, decided) }));
	await page.route('**/api/library', (route: Route) => route.fulfill({ json: { works: WORKS, cited: [], fetch: true, tasks: [], problems: [] } }));
	await page.route('**/api/library/lookup', (route: Route) => {
		sent.push({ path: 'lookup', ...route.request().postDataJSON() });
		return route.fulfill({ json: { rows: [lookup.answers ? FOUND : { state: 'unanswered' }] } });
	});
	await page.route('**/api/library/proposal/*', (route: Route) => {
		const path = new URL(route.request().url()).pathname.split('/').at(-1)!;
		const asked = route.request().postDataJSON() as { id: string; outcome?: string; work?: string; reason?: string };
		sent.push({ path, ...asked });
		const at = items.findIndex((i) => i.id === asked.id);
		const settle = (done: string, more: object) => decided.unshift({ ...items.splice(at, 1)[0], state: done, done, decided: '2026-12-19T12:00:00+00:00', reason: '', ...more });
		if (path === 'add') {
			settle('added', { work: { id: 'q-0003-ref', key: FOUND.key, title: FOUND.title, author: FOUND.authors, year: '2024' } });
			return route.fulfill({ json: { id: 'q-0003-ref', key: FOUND.key, pdf: null, unkept: { error: 'fetch-failed', message: 'arXiv gave no PDF of 2401.01234: HTTP Error 503' } } });
		}
		if (path === 'pdf') {
			const old = decided.find((i) => i.id === asked.id);
			if (old) old.unkept = false;
			return route.fulfill({ json: { pdf: `sha256:${'a'.repeat(64)}` } });
		}
		if (asked.outcome === 'same') settle('same', { work: OKA });
		if (asked.outcome === 'declined') settle('declined', { reason: asked.reason });
		if (asked.outcome === 'later') items.push({ ...items.splice(at, 1)[0], state: 'later' });
		const back = asked.outcome === 'reopened' ? decided.splice(decided.findIndex((i) => i.id === asked.id), 1)[0] : null;
		if (back) items.push({ ...back, state: 'waiting', done: undefined });
		return route.fulfill({ json: back ? { removed: back.done === 'added' } : {} });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
	return { sent, lookup };
}

const item = (page: Page, id: string) => page.locator(`.item[data-id="${id}"]`);
const shot = async (page: Page, name: string) => SHOTS && (await page.getByRole('region', { name: 'Review' }).screenshot({ path: `${SHOTS}/${name}.png` }));

test('a proposed work is looked up as its card opens, shows what the add panel would keep, its PDF and every use, and Add sends what it shows; a PDF not kept is tried again', async ({ page }) => {
	const { sent } = await stand(page);
	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 4 works to add.');
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Works to add/ }).click();
	const paper = item(page, PAPER.id);
	await expect(paper.locator('.kind')).toHaveText('Work proposed · 2 uses');
	await expect(paper.locator('.head')).toHaveText('arXiv:2401.01234');
	await expect(paper.locator('.gist')).toHaveText('agent (Codex), 2026-12-19: the same bound, for the notes');
	expect(sent).toEqual([]); // nothing is looked up before the card opens
	await paper.getByRole('button', { name: 'Show what it stands on' }).click();
	const body = paper.locator('.body');
	await expect(body.locator('.title')).toHaveText('Widgets and their bounds');
	await expect(body.locator('.meta')).toHaveText('van der Berg, Kovač · 2024 · key vanderbergWidgetsTheirBounds2024 · from arXiv');
	await expect(body).toContainText('Its PDF: arXiv’s, fetched on Add.');
	await expect(body.locator('.uses li')).toContainText(['agent (Claude Code), 2026-12-19: Lemma 3 bounds the widgets', 'agent (Codex), 2026-12-19: the same bound, for the notes']);
	await expect(body.locator('.uses li .said')).toHaveText(['read its abstract · at p. 5 · for main.tex:3', 'for notes/w.md:4']);
	await shot(page, 'waiting');
	await paper.getByRole('button', { name: 'Hide what it stands on' }).click();
	await paper.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(body.locator('.title')).toHaveText('Widgets and their bounds');
	expect(sent.filter((s) => s.path === 'lookup')).toEqual([{ path: 'lookup', kind: 'arxiv', values: ['2401.01234'] }]); // once

	await paper.getByRole('button', { name: 'Add', exact: true }).click();
	await expect(paper.locator('.acts .said')).toHaveText('Added to the library.');
	await expect(paper.getByRole('status').filter({ hasText: 'PDF' })).toHaveText('Added, but its PDF was not kept. arXiv gave no PDF of 2401.01234: HTTP Error 503. try again');
	expect(sent.at(-1)).toEqual({ path: 'add', id: PAPER.id, entry: FOUND.entry, from: 'arxiv' });
	await shot(page, 'pdf-not-kept');
	await paper.getByRole('button', { name: 'try again', exact: true }).click();
	await expect(paper.getByRole('status').filter({ hasText: 'PDF' })).toHaveCount(0);
	await expect(paper.locator('.acts .said')).toHaveText('Added to the library.');
	expect(sent.at(-1)).toEqual({ path: 'pdf', id: PAPER.id });

	// taken back under Decided, the work Add made leaves the library where nothing rests on it yet
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Decided/ }).click();
	await expect(paper.locator('.kind')).toHaveText('Proposed work · added');
	await expect(paper.locator('.head')).toHaveText('van der Berg and Kovač 2024');
	await paper.getByRole('button', { name: 'Undo', exact: true }).click();
	await expect(paper.locator('.acts')).toHaveText('Taken back; the work Add made left the library.');
	expect(sent.at(-1)).toEqual({ path: 'decide', id: PAPER.id, outcome: 'reopened' });
});

test('a look-up that fails says so on the card and is tried again; Add from a card never opened sends nothing and loom serve looks the work up', async ({ page }) => {
	const { sent, lookup } = await stand(page, { answers: false });
	const paper = item(page, PAPER.id);
	await paper.getByRole('button', { name: 'Show what it stands on' }).click();
	const body = paper.locator('.body');
	await expect(body.locator('.note')).toHaveText('arXiv gave no answer loom could read. Fill in its title and the rest below. try again');
	await expect(body.locator('.title')).toHaveText('no title yet');
	await expect(body.locator('.meta')).toHaveText('');
	await expect(body.getByRole('textbox', { name: /BibTeX of/ })).toHaveValue(/eprint = \{2401\.01234\}/);
	await shot(page, 'lookup-failed');
	lookup.answers = true;
	await body.getByRole('button', { name: 'try again' }).click();
	await expect(body.locator('.title')).toHaveText('Widgets and their bounds');
	await expect(body.locator('.note')).toHaveCount(0);

	await item(page, SOMEDAY.id).getByRole('button', { name: 'Add', exact: true }).click();
	expect(sent.at(-1)).toEqual({ path: 'add', id: SOMEDAY.id });
});

test('Same as offers the likely works first and filters the library, Decline asks a reason, Later moves one below, and Decided lists each outcome and takes one back', async ({ page }) => {
	const { sent } = await stand(page);
	const towers = item(page, TOWERS.id);
	await expect(towers.getByRole('button', { name: 'Add', exact: true })).toHaveCount(0); // the library holds it: Same as links it
	await towers.getByRole('button', { name: 'Same as…' }).click();
	const pick = towers.getByRole('group', { name: 'Which work of the library it is' });
	await expect(pick.locator('.choices li')).toHaveText(['Okafor 2021 Towers of gadgets']);
	await shot(page, 'same-as');
	await pick.getByRole('textbox').fill('smith');
	await expect(pick.locator('.choices li')).toHaveText(['Smith 2020 Gadgets, again']);
	await pick.getByRole('textbox').fill('');
	await pick.getByRole('button', { name: /Okafor 2021/ }).click();
	await expect(towers.locator('.acts .said')).toHaveText('Linked to the library’s work.');
	expect(sent.at(-1)).toEqual({ path: 'decide', id: TOWERS.id, outcome: 'same', work: OKA.id });

	const retracted = item(page, RETRACTED.id);
	await retracted.getByRole('button', { name: 'Decline…' }).click();
	const why = retracted.getByRole('textbox', { name: 'Why decline it?' });
	await expect(why).toBeFocused();
	await expect(retracted.getByRole('button', { name: 'Decline', exact: true })).toBeDisabled();
	await why.fill('retracted in 2025');
	await retracted.getByRole('button', { name: 'Decline', exact: true }).click();
	await expect(retracted.locator('.acts .said')).toHaveText('Declined.');
	expect(sent.at(-1)).toEqual({ path: 'decide', id: RETRACTED.id, outcome: 'declined', reason: 'retracted in 2025' });

	await item(page, SOMEDAY.id).getByRole('button', { name: 'Later', exact: true }).click();
	await expect(item(page, SOMEDAY.id).locator('.acts .said')).toHaveText('Moved below the rest.');
	await page.mouse.move(5, 5);
	await page.getByRole('region', { name: 'Review' }).hover({ position: { x: 5, y: 5 } });
	await expect(page.locator('.item').last()).toHaveAttribute('data-id', SOMEDAY.id);
	await expect(item(page, SOMEDAY.id).locator('.kind')).toHaveText('Work proposed · put off');
	await expect(item(page, SOMEDAY.id).getByRole('button', { name: 'Later', exact: true })).toHaveCount(0);

	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Decided/ }).click();
	await expect(item(page, TOWERS.id).locator('.kind')).toHaveText('Proposed work · the library’s already');
	await expect(item(page, TOWERS.id).locator('.head')).toHaveText('Okafor 2021');
	await expect(item(page, RETRACTED.id).locator('.kind')).toHaveText('Proposed work · declined');
	await expect(item(page, RETRACTED.id).locator('.body')).toHaveText('Declined: retracted in 2025');
	await shot(page, 'decided');
	// an Add whose PDF was not kept, before this Review was opened, is offered again
	const old = item(page, OLD.id);
	await expect(old.getByRole('status')).toHaveText('Added, but its PDF was not kept. try again');
	await old.getByRole('button', { name: 'try again' }).click();
	await expect(old.getByRole('status')).toHaveCount(0);
	await expect(old.locator('.acts .said')).toHaveText('Added to the library.');
	expect(sent.at(-1)).toEqual({ path: 'pdf', id: OLD.id });
	await item(page, RETRACTED.id).getByRole('button', { name: 'Undo', exact: true }).click();
	await expect(item(page, RETRACTED.id).locator('.acts')).toContainText('Taken back.');
	expect(sent.at(-1)).toEqual({ path: 'decide', id: RETRACTED.id, outcome: 'reopened' });
});
