// Notes as files (`docs/design/model.md`, "Notes"): New note in an item's toolbar, for the whole item, and Settings › Notes, whose folder is the quilt's and whose command is the person's own. The actions at a selection are in annotations.e2e.ts.
import { expect, test, type Page } from '@playwright/test';
import { settings } from '../workspace';
import { serveKept } from '../manifest';

/** A publisher serving `caps`, whose answers are recorded by endpoint; `notes-settings` keeps the command it is sent, as loom does, and `notes-choose` answers the next of `chosen`, a folder, a refusal or null for Cancel, as the person's pick in the system's dialog. */
async function publisher(page: Page, caps: string[], chosen: (string | { refused: string; status: number } | null)[] = []): Promise<Record<string, Record<string, unknown>[]>> {
	const sent: Record<string, Record<string, unknown>[]> = {};
	let command = 'emacsclient -n {request}';
	await page.route('**/_api', (r) => r.fulfill({ json: { write_api: 1, capabilities: caps, token: 't' } }));
	await page.route('**/_api/*', (r) => {
		const endpoint = new URL(r.request().url()).pathname.split('/').pop() ?? '';
		const body = r.request().postDataJSON() as Record<string, unknown>;
		(sent[endpoint] ??= []).push(body);
		if (endpoint === 'notes-settings') {
			if (typeof body.command === 'string') command = body.command;
			return r.fulfill({ json: { ok: true, result: 'notes settings', command, kept: '/Users/someone/.config/loom/notes.toml' } });
		}
		if (endpoint === 'notes-choose') {
			const pick = chosen.shift() ?? null;
			if (pick === null) return r.fulfill({ json: { ok: true, cancelled: true } });
			if (typeof pick === 'string') return r.fulfill({ json: { ok: true, result: `chose ${pick}`, folder: pick } });
			return r.fulfill({ status: pick.status, json: { error: { code: pick.refused, message: 'refused' } } });
		}
		if (endpoint === 'new-note') return r.fulfill({ json: { ok: true, result: 'wrote notes/2026-11-26-main-tex.md', how: 'wrote', path: 'notes/2026-11-26-main-tex.md' } });
		return r.fulfill({ json: { ok: true, result: 'done' } });
	});
	return sent;
}

// the config as this loom publishes it, whether or not the committed fixture was built by one: the folder New note uses is a setting Settings may change
test.beforeEach(({ page }) =>
	serveKept(page, (m) => {
		if (!m.config) return;
		m.config.notes ??= { dir: '', default: 'notes' };
		if (!m.config.editable.includes('notes.dir')) m.config.editable.push('notes.dir');
	})
);

test('New note in a document toolbar is given the whole document, and says where a Markdown note was written', async ({ page }) => {
	const sent = await publisher(page, ['annotate', 'new-note']);
	await page.goto('/master/drafting/main');
	const button = page.getByTestId('item-controls').first().getByTestId('toolbar-new-note');
	await expect(button).toHaveText('New note');
	// a reasonable size: as tall as the toolbar's other controls
	expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(22);
	await button.click();
	await expect.poll(() => sent['new-note']?.[0]).toMatchObject({ link: 'quilt:drafting/main.tex', quote: '' });
	expect(String(sent['new-note'][0].title)).toContain('main');
	await expect(page.getByTestId('toast')).toContainText('New note: notes/2026-11-26-main-tex.md');
});

test('New note is not offered where no publisher runs it', async ({ page }) => {
	await publisher(page, ['annotate']);
	await page.goto('/master/drafting/main');
	await expect(page.getByTestId('item-controls').first().getByTestId('toggle-annotation-row')).toBeVisible();
	await expect(page.getByTestId('toolbar-new-note')).toHaveCount(0);
});

test("Settings › Notes: the folder is the quilt's, saved with its settings; the command is the person's, saved at once and never to config.toml", async ({ page }) => {
	const outside = { refused: 'outside-quilt', status: 409 };
	const sent = await publisher(page, ['settings-save', 'notes-settings', 'notes-choose', 'new-note'], [null, outside, 'drafting']);
	await page.goto('/master/drafting/main');
	await settings(page, 'notes');
	await expect(page.getByTestId('settings-window')).toContainText('a dialog loom opens outside the browser, which an agent cannot answer');
	// the command the person keeps for this quilt is read, and where it is kept said
	const command = page.getByTestId('notes-command');
	await expect(command).toHaveValue('emacsclient -n {request}');
	await expect(page.getByTestId('notes-command-kept')).toContainText('notes.toml');
	await command.fill("emacsclient -n -e '(my-new-note \"{request}\")'");
	await page.getByTestId('notes-command-save').click();
	await expect.poll(() => sent['notes-settings']?.at(-1)).toEqual({ command: "emacsclient -n -e '(my-new-note \"{request}\")'" });
	await expect(page.getByTestId('notes-command-save')).toBeDisabled();
	// the folder is shown as a path in the quilt and chosen in the system's dialog, never from a list
	const row = page.getByTestId('setting-notes.dir');
	const folder = page.getByTestId('notes-dir');
	const choose = page.getByTestId('notes-dir-choose');
	await expect(folder).toHaveText('notes/(the default)');
	await expect(row.locator('select')).toHaveCount(0);
	await expect(choose).toHaveText('Choose…');
	// a reasonable size: as tall as the panel's other buttons
	expect((await choose.boundingBox())!.height).toBeGreaterThanOrEqual(26);
	// cancelled, nothing changes
	await choose.click();
	await expect.poll(() => sent['notes-choose']?.length).toBe(1);
	await expect(folder).toHaveText('notes/(the default)');
	await expect(page.getByTestId('settings-save')).toHaveCount(0);
	// a folder outside the quilt is refused in plain words, and nothing changes
	await choose.click();
	await expect(row.getByTestId('setting-refused')).toHaveText('That folder is outside this quilt. A note links into its quilt, so its folder is inside it; nothing was changed.');
	await expect(folder).toHaveText('notes/(the default)');
	// a folder inside it waits for Save, as every quilt setting does
	await choose.click();
	await expect(folder).toHaveText('drafting/');
	await expect(row.getByTestId('setting-refused')).toHaveCount(0);
	await page.getByTestId('settings-save').click();
	await expect.poll(() => sent['settings-save']?.[0]).toEqual({ changes: { 'notes.dir': 'drafting' } });
	expect(JSON.stringify(sent['settings-save'])).not.toContain('emacsclient');
	expect(sent['notes-choose'].every((body) => Object.keys(body).length === 0)).toBe(true);
});

test('Settings › Notes: where loom has no folder dialog, the folder is typed as a path in the quilt', async ({ page }) => {
	const sent = await publisher(page, ['settings-save', 'notes-settings', 'notes-choose'], [{ refused: 'no-dialog', status: 501 }]);
	await page.goto('/master/drafting/main');
	await settings(page, 'notes');
	await page.getByTestId('notes-dir-choose').click();
	await expect(page.getByTestId('setting-notes.dir').getByTestId('setting-refused')).toContainText('cannot show a folder dialog');
	const typed = page.getByTestId('config-notes.dir');
	await expect(typed).toHaveAttribute('placeholder', 'notes');
	await typed.fill('/drafting/');
	await typed.press('Enter');
	await page.getByTestId('settings-save').click();
	await expect.poll(() => sent['settings-save']?.[0]).toEqual({ changes: { 'notes.dir': 'drafting' } });
});
