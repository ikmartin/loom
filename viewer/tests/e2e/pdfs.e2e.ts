import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve, waits } from './stand-in';

// The person's folder of PDFs against a stand-in for `loom serve` (`stand-in.ts`): the Library's column offers Find PDFs only once a folder is named; Settings › Library names one, written before Find PDFs scans it, says what the scan found and lets that go as the field changes; Review reads its list again as the scan ends, lists each PDF found by its path inside the folder and the file's own title, pages and arXiv version, with what matched, and Copy and Not this each post their act and say what was done; Not this stands under Decided and Undo there takes it back; a second scan from the Library's column says nothing changed.

const SMITH = { id: 'q-0001-ref', key: 'Smi24', title: 'Widgets and their {B}ounds', author: 'Smith, Jane', year: '2024' };
const OKAFOR = { id: 'q-0002-ref', key: 'Oka22', title: 'Gadget towers', author: 'Okafor, Ngozi', year: '2022' };
const NOWHERE = { head: '', text: '', span: null, file: '', lines: null, at: null, place: -1, state: 'proposed' };
const A = `sha256:${'a'.repeat(64)}`;
const B = `sha256:${'b'.repeat(64)}`;
/** What the scan proposes: Smith 2024 by its arXiv number, from a file that also bears Okafor 2022's DOI, and Okafor 2022 by its title from a second file. */
const FOUND = [
	{ kind: 'pdf', id: `pdf:${SMITH.id}:aaaa`, work: SMITH, pdf: A, found: 'AB12CD34/smith.pdf', heading: 'Widgets and their bounds', pages: 14, version: 'v2', how: 'arxiv', what: '2401.01234', also: [OKAFOR], rivals: 0, ...NOWHERE },
	{ kind: 'pdf', id: `pdf:${OKAFOR.id}:aaaa`, work: OKAFOR, pdf: A, found: 'AB12CD34/smith.pdf', heading: 'Widgets and their bounds', pages: 14, version: 'v2', how: 'doi', what: '10.1000/abc.5', also: [SMITH], rivals: 1, ...NOWHERE },
	{ kind: 'pdf', id: `pdf:${OKAFOR.id}:bbbb`, work: OKAFOR, pdf: B, found: 'EF56GH78/towers.pdf', heading: 'Gadget towers', pages: 31, version: '', how: 'title', what: 'Gadget towers', also: [], rivals: 1, ...NOWHERE }
];
const said = (read: number) => ({ folder: '~/Papers/storage', files: 3, read, pdfs: 3, proposed: 3, missing: 1 });

async function stand(page: Page) {
	const server = await serve(page, { 1: pdf(['one', 'two']) });
	const order: string[] = [];
	page.on('request', (r) => r.method() === 'POST' && order.push(new URL(r.url()).pathname));
	const sent: Record<string, unknown>[] = [];
	let items: object[] = [];
	const decided: object[] = [];
	let job = { running: false, phase: '', seen: 0, total: 0, said: null as object | null };
	let scans = 0;
	let polls = 0;
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: waits(items, decided) }));
	await page.route('**/api/library', (route: Route) => route.fulfill({ json: { works: [], cited: [], fetch: true, tasks: [], problems: [] } }));
	await page.route('**/api/library/scan', (route: Route) => {
		if (route.request().method() === 'POST') {
			polls = 0;
			job = { running: true, phase: 'reading', seen: 0, total: 3, said: null };
			return route.fulfill({ status: 202, json: job });
		}
		// the scan writes nothing to the quilt: its proposals are there once it ends, with no change of the logs' versions
		if (job.running && ++polls > 2) {
			job = { running: false, phase: 'matching', seen: 3, total: 3, said: said(scans++ ? 0 : 3) };
			items = FOUND;
		} else if (job.running) job = { ...job, phase: polls > 1 ? 'matching' : 'reading', seen: polls };
		return route.fulfill({ json: job });
	});
	await page.route('**/api/library/{copy,aside}', (route: Route) => {
		const asked = route.request().postDataJSON() as { work: string; pdf: string; back?: boolean };
		sent.push({ path: new URL(route.request().url()).pathname, ...asked });
		if (route.request().url().endsWith('/aside') && !asked.back) decided.unshift({ ...FOUND[2], state: 'aside', done: 'aside', decided: '2026-12-10T10:00:00+00:00', found: undefined, how: undefined });
		if (asked.back) decided.splice(0);
		return route.fulfill({ json: {} });
	});
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	return { server, order, sent };
}

const views = (page: Page) => page.getByRole('navigation', { name: 'Views' });
const window = (page: Page) => page.getByRole('dialog', { name: 'Settings' });
const row = (page: Page, id: string) => page.locator(`.item[data-id="${id}"]`);

test('a folder named in Settings is scanned in the background, each PDF found waits in Review as its file names itself, Copy and Not this do what they say, and Decided takes Not this back', async ({ page }) => {
	const { server, order, sent } = await stand(page);
	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	const column = page.getByRole('region', { name: 'Works' });
	await expect(column.getByRole('button', { name: 'Your works' })).toBeVisible();
	await expect(column.getByRole('button', { name: 'Find PDFs' })).toHaveCount(0);

	await page.getByRole('button', { name: 'Settings' }).click();
	await window(page).getByRole('navigation').getByRole('button', { name: 'Library' }).click();
	const field = window(page).getByRole('textbox', { name: 'Your folder of PDFs' });
	await field.fill('~/Papers/storage');
	await window(page).getByRole('button', { name: 'Find PDFs' }).click();
	const status = window(page).getByRole('status', { name: 'Your folder of PDFs' });
	await expect(status).toHaveText('Looked at 3 files in ~/Papers/storage; all are PDFs. 3 matches wait in Review, under Waiting for you. 1 other work lacks a PDF and none was found for it.');
	// the folder is written before the scan reads it
	expect(order.filter((p) => p === '/api/settings' || p === '/api/library/scan').slice(-2)).toEqual(['/api/settings', '/api/library/scan']);
	expect(server.settings().library).toEqual({ fetch: true, doi: true, folder: '~/Papers/storage', widget_internet: false });
	// a message about one folder goes as the field changes
	await field.press('End');
	await field.press('Backspace');
	await expect(status).toHaveText('');
	await field.fill('~/Papers/storage');
	await page.keyboard.press('Escape');

	await views(page).getByRole('button', { name: 'Review', exact: true }).click();
	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 3 PDFs to copy.');
	const first = row(page, FOUND[0].id);
	await expect(first.locator('.kind')).toHaveText('PDF found · by its arXiv number · its file matches another work too');
	await expect(first.locator('.head')).toHaveText('Smith 2024');
	await expect(first.locator('.gist')).toContainText('Widgets and their Bounds Found at AB12CD34/smith.pdf: “Widgets and their bounds”, 14 pages, arXiv v2.');
	// two files for one work read apart
	await expect(row(page, FOUND[1].id).locator('.gist')).toContainText('Found at AB12CD34/smith.pdf: “Widgets and their bounds”, 14 pages, arXiv v2.');
	await expect(row(page, FOUND[2].id).locator('.gist')).toContainText('Found at EF56GH78/towers.pdf: “Gadget towers”, 31 pages.');
	await expect(row(page, FOUND[2].id).locator('.kind')).toHaveText('PDF found · by its title and first author · 2 files match this work');
	await first.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(first.locator('.body')).toContainText('Its first page or its metadata names arXiv 2401.01234, as the work’s entry does.');
	await expect(first.locator('.body')).toContainText('The same file matches Okafor 2022 as well');

	await first.getByRole('button', { name: 'Copy', exact: true }).click();
	await expect(first.locator('.acts')).toHaveText('Copied into the library.');
	await row(page, FOUND[2].id).getByRole('button', { name: 'Not this', exact: true }).click();
	await expect(row(page, FOUND[2].id).locator('.acts .said')).toHaveText('Set aside.');
	await expect(row(page, FOUND[2].id).getByRole('button', { name: 'Undo', exact: true })).toBeVisible();

	// Not this stands under Decided, and Undo there takes it back
	await page.getByRole('region', { name: 'Waiting for you' }).getByRole('button', { name: /Decided/ }).click();
	const gone = row(page, FOUND[2].id);
	await expect(gone.locator('.kind')).toHaveText('PDF set aside');
	await expect(gone.locator('.head')).toHaveText('Okafor 2022');
	await gone.getByRole('button', { name: 'Undo', exact: true }).click();
	await expect(gone.locator('.acts')).toHaveText('Taken back.');
	expect(sent).toEqual([
		{ path: '/api/library/copy', work: SMITH.id, pdf: A },
		{ path: '/api/library/aside', work: OKAFOR.id, pdf: B },
		{ path: '/api/library/aside', work: OKAFOR.id, pdf: B, back: true }
	]);

	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	await column.getByRole('button', { name: 'Find PDFs' }).click();
	await expect(column.getByRole('status')).toHaveText('Looked at 3 files in ~/Papers/storage, none changed since the last look; all are PDFs. 3 matches wait in Review, under Waiting for you. 1 other work lacks a PDF and none was found for it.');
});
