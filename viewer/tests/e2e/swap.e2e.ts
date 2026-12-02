import { expect, test, type Page, type Route } from '@playwright/test';

// The viewer against a stand-in for `loom serve`: each request for a newer state is answered when the test says, and each PDF is a small one written here, a few letter pages with a line of text on each.

/** A PDF of letter pages, each with its line of text in Helvetica. */
function pdf(lines: string[]): Buffer {
	const objects = ['<< /Type /Catalog /Pages 2 0 R >>'];
	objects.push(`<< /Type /Pages /Kids [${lines.map((_, i) => `${4 + 2 * i} 0 R`).join(' ')}] /Count ${lines.length} >>`);
	objects.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
	lines.forEach((line, i) => {
		const text = `BT /F1 40 Tf 72 ${600 - 40 * i} Td (${line}) Tj ET`;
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

type Last = { ok: boolean; seconds: number; message: string; file: string | null; line: number | null };
const OK: Last = { ok: true, seconds: 2, message: '', file: null, line: null };

/** A stand-in server whose state the test moves on with `next`; each PDF version is served as `pdfs` holds it. */
async function serve(page: Page, pdfs: Record<number, Buffer>) {
	let state = { version: 1, document: 'draft.tex', compiling: false, pdf: 1 as number | null, last: OK as Last | null };
	let waiting: (() => void)[] = [];
	await page.route('**/api/state*', async (route: Route) => {
		const since = new URL(route.request().url()).searchParams.get('since');
		if (since !== null && Number(since) >= state.version) await new Promise<void>((done) => waiting.push(done));
		await route.fulfill({ json: state });
	});
	await page.route('**/api/pdf*', (route: Route) => {
		const v = Number(new URL(route.request().url()).searchParams.get('v'));
		return route.fulfill({ body: pdfs[v], contentType: 'application/pdf' });
	});
	return {
		next(change: Partial<typeof state>) {
			state = { ...state, ...change, version: state.version + 1 };
			const told = waiting;
			waiting = [];
			for (const done of told) done();
		}
	};
}

/** The drawn pixels of the page the view shows at its middle. */
async function drawn(page: Page): Promise<string> {
	return page.evaluate(() => {
		const view = document.querySelector('.pages') as HTMLElement;
		const y = view.getBoundingClientRect().top + view.clientHeight / 2;
		const el = [...document.querySelectorAll('.page')].find((p) => {
			const r = p.getBoundingClientRect();
			return r.top <= y && r.bottom >= y;
		});
		return el?.querySelector('canvas')?.toDataURL() ?? '';
	});
}

test('a new PDF replaces the old at the same place, and a failed compile keeps it and shows TeX’s message', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	const server = await serve(page, { 1: pdf(['one 1', 'one 2', 'one 3']), 2: pdf(['two 1', 'two 2', 'two 3']) });
	await page.setViewportSize({ width: 900, height: 700 });
	await page.goto('/');
	await expect(page.locator('.sheet[data-pdf="1"]')).toBeAttached();
	await expect(page.locator('footer')).toContainText('draft.tex');
	const view = page.locator('.pages');
	const middleOfPage2 = await page.locator('.page[data-page="2"]').evaluate((el) => (el as HTMLElement).offsetTop + el.clientHeight / 2);
	await view.evaluate((el, y) => (el.scrollTop = y), middleOfPage2);
	await expect.poll(() => drawn(page)).not.toBe('');
	const before = { top: await view.evaluate((el) => el.scrollTop), pixels: await drawn(page) };

	server.next({ compiling: true });
	await expect(page.locator('footer')).toContainText('compiling');
	server.next({ compiling: false, pdf: 2, last: OK });
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	expect(await page.locator('.sheet').count()).toBe(1);
	expect(await view.evaluate((el) => el.scrollTop)).toBe(before.top);
	const after = await drawn(page);
	expect(after).not.toBe('');
	expect(after).not.toBe(before.pixels);
	await expect(page.locator('footer')).not.toContainText('compiling');

	const message = 'Undefined control sequence.\nl.12 \\foo';
	server.next({ last: { ok: false, seconds: 1, message, file: 'draft.tex', line: 12 } });
	const failed = page.getByRole('region', { name: 'compile error' });
	await expect(failed).toContainText('Undefined control sequence.');
	await expect(failed).toContainText('l.12 \\foo');
	await expect(failed).toContainText('draft.tex, line 12');
	await expect(page.locator('footer')).toContainText('did not compile; showing the last good PDF');
	await expect(page.locator('.sheet[data-pdf="2"]')).toBeAttached();
	expect(await drawn(page)).toBe(after);

	server.next({ last: OK });
	await expect(failed).not.toBeAttached();
	expect(errors).toEqual([]);
});

test('the view says when loom serve does not answer', async ({ page }) => {
	await page.route('**/api/state*', (route) => route.abort());
	await page.goto('/');
	await expect(page.locator('footer')).toContainText('not connected to loom serve');
});
