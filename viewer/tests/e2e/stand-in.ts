import type { Page, Route } from '@playwright/test';

// A stand-in for `loom serve`: each request for a newer state is answered when the test says, and each PDF is a small one written here, a few letter pages with a line of text on each. The person's settings are kept as the real one keeps them in their file, across the page's reloads, each POST laid over them.

/** A PDF of letter pages, each with its line of text in Helvetica, and on a page `drawn` names, its drawing operators after the text (`drawn[i]`, page i from 0). */
export function pdf(lines: string[], drawn: Record<number, string> = {}): Buffer {
	const objects = ['<< /Type /Catalog /Pages 2 0 R >>'];
	objects.push(`<< /Type /Pages /Kids [${lines.map((_, i) => `${4 + 2 * i} 0 R`).join(' ')}] /Count ${lines.length} >>`);
	objects.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
	lines.forEach((line, i) => {
		const text = `BT /F1 40 Tf 72 ${600 - 40 * i} Td (${line}) Tj ET${drawn[i] ? ` ${drawn[i]}` : ''}`;
		objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents ${5 + 2 * i} 0 R >>`);
		objects.push(`<< /Length ${text.length} >>\nstream\n${text}\nendstream`);
	});
	let out = '%PDF-1.4\n';
	const at = objects.map((o, i) => {
		const here = out.length;
		out += `${i + 1} 0 obj\n${o}\nendobj\n`;
		return here;
	});
	const xref = out.length;
	out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${at.map((n) => `${String(n).padStart(10, '0')} 00000 n \n`).join('')}`;
	out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
	return Buffer.from(out, 'latin1');
}

export type Last = { ok: boolean; seconds: number; message: string; file: string | null; line: number | null };
export const OK: Last = { ok: true, seconds: 2, message: '', file: null, line: null };

/** What `/api/files` answers unless a test says otherwise: the document alone. */
export const ONLY_THE_DOCUMENT = { quilt: 'paper', files: [{ path: 'draft.tex', opens: 'document' }] };

/** The person's settings as `loom serve` starts with them, where their file holds none. */
export const SETTINGS = {
	author: { name: '' },
	appearance: { theme: 'auto', typeface: 'serif', size: 'medium', width: 'medium', dark_pages: false },
	files: { hide_aux: true, hide_agent_config: false },
	reader: { leader: 'Ctrl-l', marks: true, zoom: 'fit', review_copy: 'in place' },
	library: { fetch: true, doi: true, folder: '', widget_internet: false },
	notes: { command: '' }
} as Record<string, Record<string, unknown>>;

/** The quilt's settings as `loom serve` gives them for a quilt whose `quilt.toml` holds none. */
export const QUILT = {
	where: 'quilt.toml',
	settings: { tex: { engine: 'pdflatex' }, notes: { folder: 'notes' }, viewer: { open_on: '' }, widgets: { sites: [] as string[], read: [] as string[] }, agents: { deny: [] as string[], scope: [] as string[], orientation: 'every' }, files: { ignore: [] as string[] } } as Record<string, Record<string, unknown>>,
	problems: [],
	programs: {},
	always: ['quilt.toml', '.loom/'],
	lags: '',
	placed: true,
	unreached: [] as string[],
	roles: [] as object[]
};

/** What the viewer keeps of its tabs. */
type Kept = { panes: { tabs: { path: string; line?: number }[]; shown: number }[]; at: number; split: number };

/** The quilt's one document as the stand-in starts with it. */
const DRAFT = { compiling: false, pdf: 1 as number | null, review: 1, gone: null as string | null, last: OK as Last | null };

/** A stand-in server whose state the test moves on with `next`, its first document's, as `files` lists them, by the fields of how a document stands, others' by `docs`; `told` is what each request for a state said is open; the tabs kept are held across the page's reloads, starting from `tabs`, one pane's or `{ panes }` (null for a quilt never opened); each PDF version is served as `pdfs` holds it, and its report as `reports` does (none where it holds none), a version in `refused` answering 409 once; `/api/files` answers `files`, of which those named `.bin` are not text; `/api/settings` the person's settings, which `settings` gives as written; `/api/quilt` the quilt's, which `quilt` gives. */
export async function serve(page: Page, pdfs: Record<number, Buffer>, reports: Record<number, object> = {}, refused = new Set<number>(), files: object = ONLY_THE_DOCUMENT, tabs: unknown = null) {
	const main = (files as { files: { path: string; opens: string | null }[] }).files.find((f) => f.opens === 'document')?.path;
	let state = { version: 1, quilt: 'a-quilt', run: 'first', restartable: false, history: false, release: '', account: undefined as { name: string; owner: boolean } | undefined, docs: (main ? { [main]: { ...DRAFT } } : {}) as Record<string, typeof DRAFT>, files: 1, pages: 1, settings: 1, records: 1, library: 1 };
	const told: { open: string[]; shown: string[]; beside?: string[] }[] = [];
	if (tabs && !('panes' in (tabs as object))) tabs = { panes: [tabs] };
	await page.route('**/api/tabs', async (route: Route) => {
		if (route.request().method() === 'POST') tabs = (route.request().postDataJSON() as { tabs: unknown }).tabs;
		await route.fulfill(route.request().method() === 'POST' ? { status: 204 } : { json: tabs && { ...tabs, lands: !!(files as { open_on?: object | null }).open_on } });
	});
	const mine = structuredClone(SETTINGS);
	await page.route('**/api/settings', async (route: Route) => {
		if (route.request().method() === 'POST') for (const [table, keys] of Object.entries(route.request().postDataJSON() as typeof mine)) Object.assign(mine[table], keys);
		await route.fulfill({ json: { where: '~/.config/loom/config.toml', settings: mine, problems: [] } });
	});
	let waiting: (() => void)[] = [];
	await page.route('**/api/state*', async (route: Route) => {
		const query = new URL(route.request().url()).searchParams;
		const since = query.get('since');
		if (query.has('viewer')) told.push({ open: query.getAll('open'), shown: query.getAll('shown'), ...(query.has('beside') ? { beside: query.getAll('beside') } : {}) });
		if (since !== null && Number(since) >= state.version) await new Promise<void>((done) => waiting.push(done));
		// one the page let go, to say what it has open now, has nobody to answer
		await route.fulfill({ json: state }).catch(() => {});
	});
	await page.route('**/api/pdf*', (route: Route) => {
		const v = Number(new URL(route.request().url()).searchParams.get('v'));
		return route.fulfill({ body: pdfs[v], contentType: 'application/pdf' });
	});
	await page.route('**/api/report*', (route: Route) => {
		const v = Number(new URL(route.request().url()).searchParams.get('v'));
		if (refused.delete(v)) return route.fulfill({ status: 409, body: 'a newer PDF replaced it' });
		return route.fulfill({ json: reports[v] ?? { block: null, results: [] } });
	});
	await page.route('**/api/files', (route: Route) => route.fulfill({ json: files }));
	await page.route('**/api/unshown?*', (route: Route) => route.fulfill({ json: (files as { files: { path: string }[] }).files.map((f) => f.path).filter((f) => f.endsWith('.bin')) }));
	const quilt = structuredClone(QUILT);
	await page.route('**/api/quilt', async (route: Route) => {
		if (route.request().method() === 'POST') for (const [table, keys] of Object.entries(route.request().postDataJSON() as typeof quilt.settings)) Object.assign(quilt.settings[table], keys);
		await route.fulfill({ json: quilt });
	});
	return {
		told,
		/** The tabs kept of the first pane, and every pane. */
		tabs: () => structuredClone((tabs as Kept | null)?.panes[0] ?? null),
		panes: () => structuredClone(tabs) as Kept | null,
		quilt: () => structuredClone(quilt.settings),
		settings: () => structuredClone(mine),
		/** Change the settings as another tab or an editor would, unknown to the page until the state says so. */
		write: (table: string, key: string, value: unknown) => void (mine[table][key] = value),
		next(change: Partial<typeof state> & Partial<typeof DRAFT>) {
			const { compiling, pdf, review, gone, last, docs, ...rest } = change;
			const own = Object.fromEntries(Object.entries({ compiling, pdf, review, gone, last }).filter(([, v]) => v !== undefined));
			const all = { ...state.docs, ...docs };
			if (main && Object.keys(own).length) all[main] = { ...all[main], ...own };
			state = { ...state, ...rest, docs: all, version: state.version + 1 };
			const held = waiting;
			waiting = [];
			for (const done of held) done();
		}
	};
}

/** Choose `act` from the menu of the button at the selected words, as a click on each does. */
export async function choose(page: Page, act: string): Promise<void> {
	await page.getByRole('button', { name: 'Act on the selected words' }).click();
	await page.getByRole('menu').getByRole('menuitem', { name: act, exact: true }).click();
}

/** What `/api/waiting` answers: `items` and those `decided`, each of `draft.tex` but the library's and one that names its own document, read against version `v` of its PDF, which prints `printed`. */
export function waits(items: object[], decided: object[] = [], v = 1, printed: object = {}): object {
	const own = (i: object) => ({ document: 'work' in i ? '' : 'draft.tex', ...i });
	return { pdfs: { 'draft.tex': { v, printed } }, items: items.map(own), decided: decided.map(own) };
}
