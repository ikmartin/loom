// The conformance fixture's manifest, and the fakes the default suite builds on it: an edited copy served in its place, a session's Chat holding a message, and the bytes of a PDF to serve.

import type { Page } from '@playwright/test';
import { readFileSync } from 'node:fs';

/** The fixture's manifest as committed; a test that edits it edits a copy (`serve`). */
export const manifest: any = JSON.parse(readFileSync('tests/fixture/manifest.json', 'utf8'));

/** The fixture's open session, titled `referee`. */
export const REFEREE = 's-2026-09-16-p9z37z';

/** The fixture's closed session, titled `quick`. */
export const QUICK = 's-2026-09-15-fk1w66';

/** Serve the fixture with `edit` applied to a copy of its manifest. */
export async function serve(page: Page, edit: (m: typeof manifest) => void): Promise<void> {
	await page.route('**/build/manifest.json', async (route) => {
		const m = structuredClone(manifest);
		edit(m);
		await route.fulfill({ json: m });
	});
}

/** Serve the fixture with no pending changes, and `edit` applied: for a test about annotations or the page, which the changes' merged blocks would draw differently. The changes are tested with rows of their own (changes.e2e.ts, proposed-edits.e2e.ts). */
export async function serveKept(page: Page, edit: (m: typeof manifest) => void = () => {}): Promise<void> {
	await serve(page, (m) => {
		m.changes = [];
		edit(m);
	});
}

/** The referee session's Chat, holding one message whose body is `html`. The fixture's transcript fits on its first page, which is the page served. */
export async function saying(page: Page, html: string): Promise<void> {
	await page.route(`**/build/transcripts/${REFEREE}/1.json`, (route) =>
		route.fulfill({ json: { session: REFEREE, page: 1, events: [{ seq: 1, kind: 'message', who: 'Referee Agent', when: '2026-09-16T10:00:00Z', body: '…', body_html: html }] } })
	);
}

/** The smallest PDF a browser accepts: one letter-sized page, so a PDF item has something real to load and draw. */
export const PDF = `%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj
trailer<</Root 1 0 R>>
%%EOF`;
