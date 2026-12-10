import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, serve } from './stand-in';

// The person's folder of PDFs against a stand-in for `loom serve` (`stand-in.ts`): the Library's column says what to do where no folder is named; Settings › Library names one, written before Look now scans it, and says how far the scan is and what it found; Review lists each PDF found with what matched, saying where its file matches another work too, and Copy and Not this each post their act and say what was done; a second scan from the Library's column says nothing changed.

const SMITH = { id: 'q-0001-ref', key: 'Smi24', title: 'Widgets and their {B}ounds', author: 'Smith, Jane', year: '2024' };
const OKAFOR = { id: 'q-0002-ref', key: 'Oka22', title: 'Gadget towers', author: 'Okafor, Ngozi', year: '2022' };
const NOWHERE = { head: '', text: '', span: null, file: '', lines: null, at: null, place: -1, state: 'proposed' };
const A = `sha256:${'a'.repeat(64)}`;
const B = `sha256:${'b'.repeat(64)}`;
/** What the scan proposes: Smith 2024 by its arXiv number, from a file that also bears Okafor 2022's DOI, and Okafor 2022 by that DOI. */
const FOUND = [
	{ kind: 'pdf', id: `pdf:${SMITH.id}:aaaa`, work: SMITH, pdf: A, found: '~/Papers/storage/AB12CD34/smith.pdf', how: 'arxiv', what: '2401.01234', also: [OKAFOR], rivals: 0, ...NOWHERE },
	{ kind: 'pdf', id: `pdf:${OKAFOR.id}:aaaa`, work: OKAFOR, pdf: A, found: '~/Papers/storage/AB12CD34/smith.pdf', how: 'doi', what: '10.1000/abc.5', also: [SMITH], rivals: 0, ...NOWHERE },
	{ kind: 'pdf', id: `pdf:${OKAFOR.id}:bbbb`, work: OKAFOR, pdf: B, found: '~/Papers/storage/EF56GH78/towers.pdf', how: 'title', what: 'Gadget towers', also: [], rivals: 1, ...NOWHERE }
];
const said = (read: number) => ({ folder: '~/Papers/storage', files: 3, read, pdfs: 3, proposed: 3, missing: 1 });

async function stand(page: Page) {
	const server = await serve(page, { 1: pdf(['one', 'two']) });
	const order: string[] = [];
	page.on('request', (r) => r.method() === 'POST' && order.push(new URL(r.url()).pathname));
	const sent: Record<string, unknown>[] = [];
	let items: object[] = [];
	let records = 1;
	let job = { running: false, seen: 0, total: 0, said: null as object | null };
	let scans = 0;
	let polls = 0;
	await page.route('**/api/macros', (route: Route) => route.fulfill({ json: {} }));
	await page.route('**/api/waiting', (route: Route) => route.fulfill({ json: { pdf: 1, items, decided: [] } }));
	await page.route('**/api/library', (route: Route) => route.fulfill({ json: { works: [], cited: [], fetch: true, tasks: [], problems: [] } }));
	await page.route('**/api/library/scan', (route: Route) => {
		if (route.request().method() === 'POST') {
			polls = 0;
			job = server.settings().library.folder ? { running: true, seen: 0, total: 3, said: null } : { running: false, seen: 0, total: 0, said: { error: 'no-folder', message: 'name a folder' } };
			return route.fulfill({ status: 202, json: job });
		}
		if (job.running && ++polls > 2) {
			job = { running: false, seen: 3, total: 3, said: said(scans++ ? 0 : 3) };
			items = FOUND;
			(server.next as (change: object) => void)({ records: ++records });
		} else if (job.running) job = { ...job, seen: polls };
		return route.fulfill({ json: job });
	});
	await page.route('**/api/library/{copy,aside}', (route: Route) => {
		sent.push({ path: new URL(route.request().url()).pathname, ...(route.request().postDataJSON() as object) });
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

test('a folder named in Settings is scanned in the background, each PDF found waits in Review with what matched, and Copy and Not this do what they say', async ({ page }) => {
	const { server, order, sent } = await stand(page);
	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	const column = page.getByRole('region', { name: 'Works' });
	await column.getByRole('button', { name: 'Find PDFs in your folder' }).click();
	await expect(column.getByRole('status')).toHaveText('No folder of PDFs is named yet: name one in Settings › Library.');

	await page.getByRole('button', { name: 'Settings' }).click();
	await window(page).getByRole('navigation').getByRole('button', { name: 'Library' }).click();
	await window(page).getByRole('textbox', { name: 'Your folder of PDFs' }).fill('~/Papers/storage');
	await window(page).getByRole('button', { name: 'Look now' }).click();
	const status = window(page).getByRole('status', { name: 'Your folder of PDFs' });
	await expect(status).toHaveText('Looked at 3 files in ~/Papers/storage; all are PDFs. 3 matches wait in Review, under Waiting for you. 1 work still lacks a PDF.');
	// the folder is written before the scan reads it
	expect(order.filter((p) => p === '/api/settings' || p === '/api/library/scan').slice(-2)).toEqual(['/api/settings', '/api/library/scan']);
	expect(server.settings().library).toEqual({ fetch: true, folder: '~/Papers/storage' });
	await page.keyboard.press('Escape');

	await views(page).getByRole('button', { name: 'Review', exact: true }).click();
	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('.whole')).toHaveText('Waiting for you: 3 PDFs to copy.');
	const first = row(page, FOUND[0].id);
	await expect(first.locator('.kind')).toHaveText('PDF found · by its arXiv number · its file matches another work too');
	await expect(first.locator('.head')).toHaveText('Smith 2024');
	await expect(first.locator('.gist')).toContainText('Widgets and their Bounds Found at ~/Papers/storage/AB12CD34/smith.pdf.');
	await expect(row(page, FOUND[2].id).locator('.kind')).toHaveText('PDF found · by its title and first author · 2 files match this work');
	await first.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(first.locator('.body')).toContainText('Its first page or its metadata names arXiv 2401.01234, as the work’s entry does.');
	await expect(first.locator('.body')).toContainText('The same file matches Okafor 2022 as well');

	await first.getByRole('button', { name: 'Copy', exact: true }).click();
	await expect(first.locator('.acts')).toHaveText('Copied into the library.');
	await row(page, FOUND[2].id).getByRole('button', { name: 'Not this', exact: true }).click();
	await expect(row(page, FOUND[2].id).locator('.acts')).toHaveText('Set aside.');
	expect(sent).toEqual([
		{ path: '/api/library/copy', work: SMITH.id, pdf: A },
		{ path: '/api/library/aside', work: OKAFOR.id, pdf: B }
	]);

	await views(page).getByRole('button', { name: 'Library', exact: true }).click();
	await column.getByRole('button', { name: 'Find PDFs in your folder' }).click();
	await expect(column.getByRole('status')).toHaveText('Looked at 3 files in ~/Papers/storage, none changed since the last look; all are PDFs. 3 matches wait in Review, under Waiting for you. 1 work still lacks a PDF.');
});
