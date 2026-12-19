import type { Page, Route } from '@playwright/test';
import { expect, test } from './policed';
import { pdf, QUILT, serve } from './stand-in';

// Who starts with loom's orientation (Settings › Agents), against a stand-in for `loom serve` (`stand-in.ts`): one choice of three, each saying what it does; the quilt's roles under two of them, each with the line of its file, a switch that sends the file as it was listed, and the line before and after; a switch refused, a file loom cannot read, a quilt without roles, and what the choice does not reach.

const reader = { path: '.claude/agents/reader.md', name: 'reader', why: '', digest: 'sha256:1', on: true, line: '', click: 'omitClaudeMd: true', stale: '' };
const left = { ...reader, digest: 'sha256:2', on: false, line: 'omitClaudeMd: true', click: '' };
const odd = { path: '.claude/agents/odd.md', name: 'odd', why: 'it sets model twice', line: '', out: false };

/** Settings › Agents on a quilt whose settings answer as `held` says after `QUILT`; each choice sent is in `chosen`, each switch in `ticked`, answered by `tick`. */
async function stand(page: Page, held: Partial<typeof QUILT>, tick: () => { status?: number; json: object } = () => ({ json: {} })) {
	await serve(page, { 1: pdf(['one']) });
	const [chosen, ticked]: [object[], object[]] = [[], []];
	let orientation = 'every';
	const said = () => ({ ...QUILT, settings: { ...QUILT.settings, agents: { deny: [], orientation } }, ...held });
	await page.route('**/api/quilt', async (route: Route) => {
		if (route.request().method() === 'POST') {
			chosen.push(route.request().postDataJSON() as object);
			orientation = (chosen.at(-1) as { agents: { orientation: string } }).agents.orientation;
		}
		await route.fulfill({ json: said() });
	});
	await page.route('**/api/role', async (route: Route) => {
		ticked.push(route.request().postDataJSON() as object);
		const { status, json } = tick();
		await route.fulfill({ status: status ?? 200, json: status ? json : { ...said(), ...json } });
	});
	await page.goto('/');
	await page.getByRole('button', { name: 'Settings' }).first().click();
	const window = page.getByRole('dialog', { name: 'Settings' });
	await window.getByRole('navigation').getByRole('button', { name: 'Agents' }).click();
	return { window, chosen, ticked, pick: (name: string) => window.getByRole('radio', { name, exact: true }).click() };
}

test('each of three choices says what it does to an agent, and under two of them each role has a switch that changes one line of its file, shown before and after', async ({ page }) => {
	const { window, chosen, ticked, pick } = await stand(page, { roles: [odd, { ...reader, mute: true }] }, () => ({ json: { roles: [odd, left] } }));
	await expect(window.getByRole('radio', { name: 'Every agent', exact: true })).toHaveAttribute('aria-checked', 'true');
	await expect(window.getByRole('switch', { name: /starts with loom’s orientation$/ })).toHaveCount(0);
	await pick('Only on request');
	await expect(window).toContainText('An agent starts with one line about the page, and reads it when its work needs it or you type /loom.');
	await expect(window).toContainText('run as the main session, not as a helper of another, it starts with the line too');
	await pick('Every agent except those I choose');
	expect(chosen).toEqual([{ agents: { orientation: 'request' } }, { agents: { orientation: 'except' } }]);
	await expect(window).toContainText('A role switched off also starts without your CLAUDE.md instructions');
	await expect(window).toContainText('Run as the main session, not as a helper of another, it gets them all the same.');
	await expect(window).toContainText('Loom leaves odd.md alone: it sets model twice.');
	const toggle = window.getByRole('switch', { name: /starts with loom’s orientation$/ });
	await expect(toggle).toHaveCount(1); // none for the file loom cannot read
	await expect(toggle).toBeChecked();
	await expect(window.locator('.set', { has: page.getByRole('switch', { name: /starts with loom’s orientation$/ }) })).toHaveText('reader'); // no line, so nothing under its name
	await toggle.hover();
	await expect(page.getByRole('tooltip')).toContainText('loom adds the line omitClaudeMd: true.');
	await toggle.click();
	await expect(window).toContainText('reader.md: had no line about it, now omitClaudeMd: true.');
	await expect(toggle).not.toBeChecked();
	expect(ticked).toEqual([{ path: reader.path, digest: reader.digest, on: false }]);
});

test('a switch loom refuses says why on its own row and stands as the file does', async ({ page }) => {
	const { window, pick } = await stand(page, { roles: [reader] }, () => ({ status: 409, json: { error: 'refused', message: 'reader.md changed since it was listed here' } }));
	await pick('Every agent except those I choose');
	const toggle = window.getByRole('switch', { name: /starts with loom’s orientation$/ });
	for (const _ of [1, 2]) {
		await toggle.click();
		await expect(window.locator('.what.warn')).toHaveText('reader.md changed since it was listed here');
		await expect(toggle).toBeChecked();
	}
});

test('a quilt without roles says where they come from, and one without the orientation that no agent gets it', async ({ page }) => {
	const { window, pick } = await stand(page, {});
	await pick('Only on request');
	await expect(window).toContainText('This quilt has none. A role is an agent with a name and a task of its own, which you or Claude Code write as a file in .claude/agents/');
	await page.unrouteAll({ behavior: 'ignoreErrors' });
	const none = await stand(page, { placed: false, roles: [reader] });
	await none.pick('Only on request');
	await expect(none.window).toContainText('This quilt does not hold the page yet, so no agent gets it.');
	await expect(none.window.getByRole('switch', { name: /starts with loom’s orientation$/ })).toHaveCount(0);
});

test('what the choice does not reach is said under it: the files the person edited, a role that opts out or may, a line of loom’s from another choice', async ({ page }) => {
	const held = { ...odd, why: 'a comment follows its line', line: 'omitClaudeMd: true', out: true };
	const { window, pick } = await stand(page, {
		unreached: ['.claude/skills/loom/SKILL.md', '.claude/skills/loom-flow/SKILL.md', '.claude/skills/loom-quick/SKILL.md'],
		roles: [held, { ...odd, path: '.claude/agents/plain.md' }, left, { ...reader, path: '.claude/agents/b.md', stale: 'skills: [loom]' }]
	});
	await expect(window).toContainText('You edited .claude/skills/loom/SKILL.md, so loom keeps it and this choice does not reach it: agents can still read it on request, until you delete it.');
	await expect(window).toContainText('You edited loom-flow, loom-quick in .claude/skills/, so loom keeps them and this choice does not reach them.');
	await expect(window).toContainText('reader starts without it all the same, as its own file says omitClaudeMd: true.');
	await expect(window).toContainText('odd.md may start without it: a comment follows its line. Loom wrote its line omitClaudeMd: true; take it out there.');
	await expect(window).not.toContainText('plain.md'); // nothing in it opts out
	await expect(window).toContainText('b.md still holds skills: [loom], which loom wrote for another choice. Choose again here to have it taken out.');
	await expect(window).toContainText('except its own helpers Explore and Plan');
	await pick('Every agent except those I choose');
	await expect(window).toContainText('Loom leaves odd.md alone: a comment follows its line. Loom wrote its line omitClaudeMd: true.');
});

test('on request, a role whose tools leave out Skill says on its own row that it gets nothing of loom’s, until it is switched on', async ({ page }) => {
	const mute = { ...reader, on: false, click: 'skills: [loom]', mute: true };
	const on = { ...mute, on: true, line: 'skills: [loom]', click: '' };
	const { window, pick } = await stand(page, { roles: [mute, { ...left, path: '.claude/agents/c.md', name: 'other' }] }, () => ({ json: { roles: [on] } }));
	await pick('Only on request');
	const said = window.getByText('Its tools leave out Skill, so it gets nothing of loom’s unless you switch it on.');
	await expect(said).toHaveCount(1);
	await window.getByRole('switch', { name: /^reader/ }).click();
	await expect(window).toContainText('reader.md: had no line about it, now skills: [loom].');
	await expect(said).toHaveCount(0);
});

test('Clients has a switch for each agent’s app, both on, and switching Codex off sends the list without it and says how Codex follows the choice', async ({ page }) => {
	await serve(page, { 1: pdf(['one']) });
	const sent: object[] = [];
	let clients = ['claude', 'codex'];
	await page.route('**/api/quilt', async (route: Route) => {
		if (route.request().method() === 'POST') {
			sent.push(route.request().postDataJSON() as object);
			clients = (sent.at(-1) as { agents: { clients: string[] } }).agents.clients;
		}
		await route.fulfill({ json: { ...QUILT, settings: { ...QUILT.settings, agents: { deny: [], orientation: 'except', clients } } } });
	});
	await page.goto('/');
	await page.getByRole('button', { name: 'Settings' }).first().click();
	const window = page.getByRole('dialog', { name: 'Settings' });
	await window.getByRole('navigation').getByRole('button', { name: 'Agents' }).click();
	const codex = window.getByRole('switch', { name: 'Loom writes files for Codex' });
	await expect(window.getByRole('switch', { name: 'Loom writes files for Claude Code' })).toBeChecked();
	await expect(codex).toBeChecked();
	await expect(window).toContainText('Codex has no roles to switch off');
	await codex.click();
	expect(sent).toEqual([{ agents: { clients: ['claude'] } }]);
	await expect(codex).not.toBeChecked();
	await expect(window).not.toContainText('Codex has no roles to switch off');
});
