import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { SERVED } from '../../playwright.config';

// Comments and suggestions on Markdown and Org files, on the real `loom serve` (`served.py`), each test on files of its own in its quilt: the person files on words of the page as it is rendered and as it is written, an agent by its commands; both stay on their words as the file is edited above and around them; Keep changes the file by those words alone and Undo puts them back; what cannot be filed on says why; nothing filed draws the page again; and Review lists each with its file.

const served = `http://127.0.0.1:${SERVED}`;

const LESSON = `# Random walks

A walk starts at the origin and moves one step at a time.

## The reflection principle

The number of paths that touch the level $a$ and end at $b$ is the number that end at $2a - b$.

This holds because each path can be *reflected* after its first visit, a bijection of the paths.

## Exercises

Show that the walk returns to the origin.
`;
const STOPPING = `#+title: Optional stopping

A fair game stays fair at a bounded stopping time.

* Statement
:PROPERTIES:
:ID: st-ID
:END:
If $T$ is bounded then \\(M_T\\) has the mean of \\(M_0\\), as [[file:walks.md][the lesson]] shows.

| condition | why                         |
|-----------+-----------------------------|
| bounded   | finitely many steps to check |

#+include: "other.org"
`;

/** The quilt the server serves, and a folder of it for this test alone, holding the lesson, the note and a file the note includes. */
async function course(page: Page): Promise<{ quilt: string; folder: string }> {
	// the tabs and the person's settings are this page's alone, as the tests share the server's
	await page.route('**/api/tabs', (route) => route.fulfill({ json: null }));
	let mine: { settings: Record<string, object> } | null = null;
	await page.route('**/api/settings', async (route) => {
		mine ??= (await (await route.fetch({ method: 'GET', postData: undefined })).json()) as { settings: Record<string, object> };
		if (route.request().method() === 'POST') for (const [table, keys] of Object.entries(route.request().postDataJSON() as Record<string, object>)) mine.settings[table] = { ...mine.settings[table], ...keys };
		await route.fulfill({ json: mine });
	});
	await page.goto(`${served}/`);
	const quilt = await page.evaluate(() => fetch('/api/here').then((r) => r.json()).then((h) => h.quilt as string));
	const folder = `c${Math.random().toString(36).slice(2, 10)}`;
	mkdirSync(join(quilt, folder));
	writeFileSync(join(quilt, folder, 'walks.md'), LESSON);
	writeFileSync(join(quilt, folder, 'stopping.org'), STOPPING.replace('st-ID', folder));
	writeFileSync(join(quilt, folder, 'other.org'), 'Words another file holds.\n');
	return { quilt, folder };
}

/** Open `name` of `folder` from the file tree, once its page is typeset. */
async function open(page: Page, folder: string, name: string): Promise<void> {
	const tree = page.getByRole('region', { name: 'Files' });
	const row = tree.getByRole('button', { name, exact: true });
	const fold = tree.getByRole('button', { name: `▸ ${folder}` });
	if (await fold.or(tree.getByRole('button', { name: `▾ ${folder}` })).first().waitFor().then(() => fold.isVisible())) await fold.click();
	await row.first().click();
	await expect(page.locator('.one:not(.off) .rendered mjx-container svg').first()).toBeAttached({ timeout: 20_000 });
}

/** Select from the first text of the page on screen holding `from` to the first from there on holding `to`, or past the first formula after it where `to` is null, as a drag would. */
async function select(page: Page, from: string, to: string | null = from): Promise<void> {
	await expect(page.locator('.one:not(.off) :is(.rendered .body, .source pre)').last()).toBeVisible();
	await page.evaluate(
		([from, to]) => {
			const within = [...document.querySelectorAll('.one:not(.off) :is(.rendered .body, .source pre)')].filter((x) => getComputedStyle(x).visibility === 'visible').at(-1)!;
			const walk = document.createTreeWalker(within, NodeFilter.SHOW_TEXT);
			const texts: Text[] = [];
			while (walk.nextNode()) texts.push(walk.currentNode as Text);
			const a = texts.findIndex((t) => t.data.includes(from!));
			const range = document.createRange();
			range.setStart(texts[a], texts[a].data.indexOf(from!));
			const formula = [...within.querySelectorAll('mjx-container svg')].find((m) => texts[a].compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING);
			const b = to === null ? null : texts.find((t, i) => i >= a && t.data.includes(to, i === a ? t.data.indexOf(from!) : 0))!;
			if (b) range.setEnd(b, b.data.indexOf(to!, b === texts[a] ? b.data.indexOf(from!) : 0) + to!.length);
			else range.setEndAfter(formula!.parentElement!);
			getSelection()!.removeAllRanges();
			getSelection()!.addRange(range);
			(b?.parentElement ?? formula!).dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
		},
		[from, to]
	);
}

const shown = (page: Page): Locator => page.locator('.one:not(.off)');
const button = (page: Page) => page.getByRole('button', { name: 'Act on the selected words' });

/** Take `what` from the menu at the selected words, once loom has said where they come from. */
async function choose(page: Page, what: string): Promise<void> {
	await expect(button(page)).toBeVisible();
	await button(page).click();
	await page.getByRole('menu').getByRole('menuitem', { name: what }).click();
}

async function comment(page: Page, says: string): Promise<void> {
	await choose(page, 'Comment');
	await page.locator('.composer textarea').fill(says);
	await page.getByRole('button', { name: 'File', exact: true }).click();
	await expect(page.locator('.composer')).toBeHidden();
}

/** Run one of an agent's commands in the quilt, on the HOME the server has. */
function agent(quilt: string, ...args: string[]): string {
	const home = join(dirname(quilt), 'home');
	return execFileSync('uv', ['run', '--locked', '--project', join(process.cwd(), '../loom'), 'loom', ...args], {
		cwd: quilt,
		encoding: 'utf-8',
		env: { ...process.env, CLAUDECODE: '1', UV_CACHE_DIR: process.env.UV_CACHE_DIR ?? '', HOME: home, XDG_CONFIG_HOME: join(home, '.config'), XDG_DATA_HOME: join(home, '.local/share'), XDG_STATE_HOME: join(home, '.local/state'), XDG_CACHE_HOME: join(home, '.cache') }
	});
}

/** Whether the marks `marks` cover the text `words` of the page on screen, its first line at least. */
async function covers(page: Page, marks: Locator, words: string): Promise<boolean> {
	const at = await page.evaluate((words) => {
		const walk = document.createTreeWalker(document.querySelector('.one:not(.off) .body')!, NodeFilter.SHOW_TEXT);
		while (walk.nextNode()) {
			const t = walk.currentNode as Text;
			if (!t.data.includes(words)) continue;
			const r = document.createRange();
			r.setStart(t, t.data.indexOf(words));
			r.setEnd(t, t.data.indexOf(words) + words.length);
			const q = r.getClientRects()[0];
			return { x: q.left, y: q.top, right: q.right, bottom: q.bottom };
		}
		return null;
	}, words);
	const m = (await marks.count()) ? await marks.first().boundingBox() : null;
	return !!at && !!m && m.x <= at.x + 1 && m.x + m.width >= at.right - 1 && m.y <= at.y + 2 && m.y + m.height >= at.bottom - 2;
}

test('a person’s comment and an agent’s suggestion on a lesson stay on their words as it is edited above and around them, and Keep changes the file by those words alone', async ({ page }) => {
	const { quilt, folder } = await course(page);
	const file = join(quilt, folder, 'walks.md');
	await open(page, folder, 'walks.md');
	// a formula selected is kept as it is written
	await select(page, 'that touch the level ', null);
	await choose(page, 'Comment');
	await expect(page.locator('.composer pre.source')).toHaveText('that touch the level $a$');
	await page.locator('.composer textarea').fill('From below only?');
	await page.getByRole('button', { name: 'File', exact: true }).click();
	const comments = shown(page).locator('.mark.comment');
	await expect(comments).toHaveCount(1);
	agent(quilt, 'suggest', '--document', `${folder}/walks.md`, '--old', 'a bijection of the paths', '--new', 'a bijection between the two kinds of path', '--why', 'It names the two sets.');
	const suggestions = shown(page).locator('.mark.suggestion');
	await expect(suggestions).toHaveCount(1);

	// the person edits the lesson in their editor: text above, the heading renamed, the words around
	const edited = LESSON.replace('A walk starts', 'This lesson is the first.\n\nA walk starts').replace('## The reflection principle', '## Reflection').replace('The number of paths', 'Here the number of paths').replace('This holds because', 'It holds since');
	writeFileSync(file, edited);
	await expect(shown(page).locator('.body')).toContainText('It holds since');
	await expect.poll(() => covers(page, comments, 'that touch the level')).toBe(true);
	await expect.poll(() => covers(page, suggestions, 'a bijection of the paths')).toBe(true);

	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	const card = page.locator('.card.suggestion');
	await expect(card).toContainText('It names the two sets.');
	await expect(card.getByRole('button', { name: 'Preview' })).toHaveCount(0);
	await card.getByRole('button', { name: 'Keep', exact: true }).click();
	await expect(card).toContainText('Kept in the source.');
	expect(readFileSync(file, 'utf-8')).toBe(edited.replace('a bijection of the paths', 'a bijection between the two kinds of path'));
	await expect(shown(page).locator('.body')).toContainText('between the two kinds of path');
	await card.getByRole('button', { name: 'Undo', exact: true }).click();
	await expect(card.getByRole('button', { name: 'Keep', exact: true })).toBeVisible();
	expect(readFileSync(file, 'utf-8')).toBe(edited);
	await expect.poll(() => covers(page, suggestions, 'a bijection of the paths')).toBe(true);
});

for (const accept of ['card', 'Review']) {
	test(`an edited suggestion kept from ${accept} writes the person's text through loom serve and Undo restores the file`, async ({ page }) => {
		const { quilt, folder } = await course(page);
		const file = join(quilt, folder, 'walks.md');
		await open(page, folder, 'walks.md');
		agent(quilt, 'suggest', '--document', `${folder}/walks.md`, '--old', 'a bijection of the paths', '--new', 'a bijection between the two kinds of path');
		await expect(shown(page).locator('.mark.suggestion')).toHaveCount(1);
		await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
		const card = page.locator('.card.suggestion');
		const id = await card.getAttribute('data-record');
		const mine = 'a one-to-one correspondence of paths';
		await card.getByRole('button', { name: 'Edit', exact: true }).click();
		await card.getByRole('textbox').fill(mine);
		if (accept === 'Review') await page.getByRole('navigation', { name: 'Views' }).getByRole('button', { name: 'Review', exact: true }).click();
		const surface = accept === 'card' ? card : page.locator(`.item[data-id="${id}"]`);
		await surface.getByRole('button', { name: 'Keep', exact: true }).click();
		await expect(surface).toContainText('Kept in the source, with your edit.');
		expect(readFileSync(file, 'utf-8')).toBe(LESSON.replace('a bijection of the paths', mine));
		const events = readFileSync(join(quilt, '.loom/suggestions.jsonl'), 'utf-8').trim().split('\n').map((line) => JSON.parse(line));
		expect(events.find((event) => event.id === id && event.event === 'kept')?.new).toBe(mine);
		await surface.getByRole('button', { name: 'Undo', exact: true }).click();
		await expect.poll(() => readFileSync(file, 'utf-8')).toBe(LESSON);
	});
}

test('a comment on an Org note Emacs rendered marks its words over the page, drawing nothing of it again, and goes with its heading’s ID', async ({ page }) => {
	const { quilt, folder } = await course(page);
	const asked: string[] = [];
	page.on('request', (r) => r.url().includes('/api/page?') && r.url().includes('stopping.org') && asked.push(r.url()));
	await open(page, folder, 'stopping.org');
	// a save is seen within a second, and each, another test's among them, reads the page again: with none of those, nothing is read
	await page.waitForTimeout(1500);
	const saves = () => page.evaluate(() => fetch('/api/state').then((r) => r.json()).then((s) => s.pages as number));
	const before = await saves();
	await page.waitForTimeout(300);
	const drawn = asked.length;
	await page.evaluate(() => {
		const said = ((window as unknown as { changes: number }).changes = 0);
		new MutationObserver((seen) => ((window as unknown as { changes: number }).changes += seen.length)).observe(document.querySelector('.one:not(.off) .body')!, { subtree: true, childList: true, attributes: true, characterData: true });
		return said;
	});
	await select(page, 'is bounded', 'has the mean of');
	await comment(page, 'Is this enough?');
	await expect(shown(page).locator('.mark.comment')).toHaveCount(1);
	await select(page, 'finitely many steps');
	await comment(page, 'How many?');
	await expect(shown(page).locator('.mark.comment')).toHaveCount(2);
	const read = asked.length - drawn;
	if ((await saves()) === before) expect(read).toBe(0);
	expect(await page.evaluate(() => (window as unknown as { changes: number }).changes)).toBe(0);

	const file = join(quilt, folder, 'stopping.org');
	writeFileSync(file, STOPPING.replace('st-ID', folder).replace('* Statement', '* Two words first\nNew.\n\n* The theorem'));
	await expect(shown(page).locator('.body')).toContainText('The theorem', { timeout: 20_000 });
	await expect.poll(() => covers(page, shown(page).locator('.mark.comment'), 'is bounded then')).toBe(true);
	expect(agent(quilt, 'resolve', '--document', `${folder}/stopping.org`, 'The theorem')).toContain('the heading "The theorem"');
});

test('Verbatim takes and shows what Rendered does, the arrows step through both, and View hides the marks', async ({ page }) => {
	const { folder } = await course(page);
	await open(page, folder, 'walks.md');
	await select(page, 'one step at a time');
	await comment(page, 'In which direction?');
	await page.getByRole('button', { name: /^View/ }).click();
	await page.getByRole('menuitemradio', { name: /Verbatim/ }).click();
	await expect(shown(page).locator('.source .mark.comment')).toHaveCount(1);
	// a selection ending within a formula's source takes it whole there too
	await select(page, 'end at $2a');
	await choose(page, 'Suggest');
	await expect(page.getByRole('textbox', { name: 'the new text, as the file writes it' })).toHaveValue('end at $2a - b$');
	await page.locator('.composer textarea').fill('stop at $2a - b$');
	await page.getByRole('button', { name: 'File', exact: true }).click();
	await expect(shown(page).locator('.source .mark.suggestion')).toHaveCount(1);
	const next = page.getByRole('button', { name: /^Next comment or suggestion/ });
	await next.click();
	await expect(page.locator('.card.comment')).toContainText('In which direction?');
	await next.click();
	await expect(page.locator('.card.suggestion')).toBeVisible();
	await page.keyboard.press('Escape');
	await page.getByRole('button', { name: /^View/ }).click();
	await page.getByRole('menuitem', { name: /Hide marks/ }).click();
	await expect(shown(page).locator('.source .mark').first()).toBeHidden();
	await page.getByRole('button', { name: /^View/ }).click();
	await page.getByRole('menuitem', { name: /Show marks/ }).click();
	await page.getByRole('button', { name: /^View/ }).click();
	await page.getByRole('menuitemradio', { name: /Rendered/ }).click();
	await expect(shown(page).locator('.rendered .mark')).toHaveCount(2);
});

test('marks stay on their words as the text moves sideways without changing width', async ({ page }) => {
	await page.setViewportSize({ width: 1440, height: 900 });
	const { folder } = await course(page);
	await open(page, folder, 'walks.md');
	await select(page, 'one step at a time');
	await comment(page, 'In which direction?');
	const marks = shown(page).locator('.mark.comment');
	await expect.poll(() => covers(page, marks, 'one step at a time')).toBe(true);
	const before = (await marks.first().boundingBox())!;
	const width = () => page.evaluate(() => document.querySelector('.one:not(.off) .body')!.getBoundingClientRect().width);
	const wide = await width();
	await page.setViewportSize({ width: 1300, height: 900 });
	expect(await width()).toBe(wide);
	await expect.poll(() => covers(page, marks, 'one step at a time')).toBe(true);
	expect((await marks.first().boundingBox())!.x).not.toBe(before.x);
	await page.setViewportSize({ width: 1440, height: 900 });
	await expect.poll(() => covers(page, marks, 'one step at a time')).toBe(true);
});

test('the words a comment is being written on stay marked as the window narrows, the column folds and a save moves them', async ({ page }) => {
	await page.setViewportSize({ width: 1440, height: 900 });
	const { quilt, folder } = await course(page);
	await open(page, folder, 'walks.md');
	await select(page, 'a bijection');
	await choose(page, 'Comment');
	const box = page.locator('.composer');
	await box.locator('textarea').fill('half writ');
	const marked = shown(page).locator('.picked');
	const under = async () => (await box.boundingBox())!.y - ((await marked.last().boundingBox()) ?? { y: 0 }).y;
	await expect.poll(() => covers(page, marked, 'a bijection')).toBe(true);
	for (const width of [1300, 800, 1440, null]) {
		if (width) await page.setViewportSize({ width, height: 900 });
		else await page.getByRole('button', { name: 'Hide the column' }).click();
		await expect.poll(() => covers(page, marked, 'a bijection')).toBe(true);
		expect(await under()).toBeLessThan(60);
	}
	writeFileSync(join(quilt, folder, 'walks.md'), LESSON.replace('A walk starts', 'New words.\n\nMore of them.\n\nA walk starts'));
	await expect(shown(page).locator('.body')).toContainText('More of them', { timeout: 20_000 });
	await expect.poll(() => covers(page, marked, 'a bijection')).toBe(true);
	expect(await under()).toBeLessThan(60);
	await expect(box.locator('textarea')).toHaveValue('half writ');
	await page.getByRole('button', { name: 'File', exact: true }).click();
	await expect.poll(() => covers(page, shown(page).locator('.mark.comment'), 'a bijection')).toBe(true);
	// words that leave the file are marked no more, and what was written stays to be copied
	await select(page, 'one step at a time');
	await choose(page, 'Comment');
	await box.locator('textarea').fill('half writ');
	writeFileSync(join(quilt, folder, 'walks.md'), LESSON.replace('one step at a time', 'by steps'));
	await expect(shown(page).locator('.body')).toContainText('by steps', { timeout: 20_000 });
	await expect(marked).toHaveCount(0);
	await expect(box.locator('textarea')).toHaveValue('half writ');
});

test('marks in a wide code block scroll with it and are cut to its box, and the arrows bring them back into it', async ({ page }) => {
	const { quilt, folder } = await course(page);
	const wide = Array.from({ length: 60 }, (_, i) => `word${i}`).join(' ');
	writeFileSync(join(quilt, folder, 'wide.md'), `# Wide\n\nA formula $x$.\n\n\`\`\`\n${wide}\n\`\`\`\n`);
	await open(page, folder, 'wide.md');
	await select(page, 'word2 word3 word4');
	await comment(page, 'Near.');
	const [pre, marks] = [shown(page).locator('.body pre'), shown(page).locator('.mark.comment')];
	const to = (words: string) => pre.evaluate((el, i) => void (el.scrollLeft = i < 0 ? 0 : (el.scrollWidth * i) / el.textContent!.length), words ? wide.indexOf(words) : -1);
	await to('word39');
	await select(page, 'word40 word41');
	await comment(page, 'Far.');
	await to('');
	await expect.poll(() => covers(page, marks, 'word2 word3 word4')).toBe(true);
	await expect(marks).toHaveCount(1);
	// scrolled into its middle, the near one is cut at the block's edge
	await to('word3');
	await expect.poll(async () => Math.abs((await marks.first().boundingBox())!.x - (await pre.boundingBox())!.x)).toBeLessThan(3);
	await to('word39');
	await expect.poll(() => covers(page, marks, 'word40 word41')).toBe(true);
	await expect(marks).toHaveCount(1);
	await to('');
	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	await expect(page.locator('.card.comment')).toContainText('Far.');
	await expect.poll(() => covers(page, marks, 'word40 word41')).toBe(true);
	const [block, mark] = [(await pre.boundingBox())!, (await marks.first().boundingBox())!];
	expect(mark.x).toBeGreaterThan(block.x);
	expect(mark.x + mark.width).toBeLessThan(block.x + block.width);
});

test('words of two paragraphs, or of a file the note includes, are offered Quote alone, saying why', async ({ page }) => {
	const { folder } = await course(page);
	const offers = async (why: RegExp) => {
		await expect(button(page)).toHaveAttribute('aria-description', why);
		await button(page).click();
		await expect(page.getByRole('menuitem')).toHaveText(['Quote']);
		await page.keyboard.press('Escape');
	};
	await open(page, folder, 'walks.md');
	await select(page, 'one step at a time', 'that touch');
	await offers(/more than one paragraph/);
	await open(page, folder, 'stopping.org');
	await select(page, 'another file');
	await offers(/written in another file.*Open that file/);
});

test('a suggestion on words that stand twice in their paragraph is refused, saying what to select', async ({ page }) => {
	const { folder } = await course(page);
	await open(page, folder, 'walks.md');
	await select(page, 'number');
	await choose(page, 'Suggest');
	await page.locator('.composer textarea').fill('count');
	await page.getByRole('button', { name: 'File', exact: true }).click();
	await expect(page.locator('.composer')).toContainText('These words stand more than once in the same passage. Select the words beside them too.');
	await expect(page.locator('.composer textarea')).toHaveValue('count');
});

test('the bar says how many comments and suggestions a note’s page does not show, and where they are', async ({ page }) => {
	const { quilt, folder } = await course(page);
	const file = join(quilt, folder, 'hidden.md');
	writeFileSync(file, '# Hidden\n\nA formula $x$.\n\n<div>\nwords inside a block\n</div>\n\nWords that go.\n\nWords that stay.\n');
	await open(page, folder, 'hidden.md');
	const said = shown(page).locator('header .status');
	const verbatim = async (on: boolean) => {
		await page.getByRole('button', { name: /^View/ }).click();
		await page.getByRole('menuitemradio', { name: on ? /Verbatim/ : /Rendered/ }).click();
	};
	await select(page, 'that go');
	await comment(page, 'Where to?');
	await expect(shown(page).locator('.mark.comment')).toHaveCount(1);
	await expect(said).toHaveCount(0);
	// nor is one filed for agents, marked too, though the arrows pass it by
	agent(quilt, 'comment', '--document', `${folder}/hidden.md`, '--for', 'agents', '--quote', 'that stay', '--says', 'Settle this.');
	await expect(shown(page).locator('.mark.comment')).toHaveCount(2);
	await expect(said).toHaveCount(0);
	await verbatim(true);
	await select(page, 'inside a block');
	await comment(page, 'Why raw HTML?');
	await expect(shown(page).locator('.source .mark.comment')).toHaveCount(3);
	await expect(said).toHaveCount(0);
	await verbatim(false);
	await expect(said).toHaveText('1 not shown: see Verbatim');
	agent(quilt, 'suggest', '--document', `${folder}/hidden.md`, '--old', 'Words that go', '--new', 'Words that leave');
	await expect(shown(page).locator('.mark.suggestion')).toHaveCount(1);
	writeFileSync(file, readFileSync(file, 'utf-8').replace('Words that go.\n\n', ''));
	await expect(said).toHaveText('3 not shown: see Verbatim and Review');
	await expect(said).toHaveAttribute('title', 'Comments and suggestions not shown on this page: 1 shows in Verbatim; 1 lost its place, as the words left the file or stand in it more than once: Review lists it; 1 lost its place, as the words left the file or stand in it more than once, a comment of yours: “Where to?”.');
});

test('a Keep of words changed on disk meanwhile writes nothing, and the edit made there stands', async ({ page }) => {
	const { quilt, folder } = await course(page);
	const file = join(quilt, folder, 'walks.md');
	await open(page, folder, 'walks.md');
	await select(page, 'returns to the origin');
	await choose(page, 'Suggest');
	await page.locator('.composer textarea').fill('comes back to the origin');
	await page.getByRole('button', { name: 'File', exact: true }).click();
	await expect(shown(page).locator('.mark.suggestion')).toHaveCount(1);
	await page.getByRole('button', { name: /^Next comment or suggestion/ }).click();
	const keep = page.locator('.card.suggestion').getByRole('button', { name: 'Keep', exact: true });
	await expect(keep).toBeVisible();
	const mine = LESSON.replace('returns to the origin', 'visits the origin again').replace('A walk starts', 'Each walk starts');
	writeFileSync(file, mine);
	await keep.click({ timeout: 2000 }).catch(() => {}); // the card may have gone stale already
	await expect(shown(page).locator('.body')).toContainText('Each walk starts');
	await expect(shown(page).locator('.mark.stale')).toHaveCount(1);
	expect(readFileSync(file, 'utf-8')).toBe(mine);
	await expect(page.locator('.card.suggestion')).toContainText('cannot be kept');
});

test('a comment half written on a note is kept while another tab is on screen, and Review lists what is filed there with its file and keeps it', async ({ page }) => {
	const { quilt, folder } = await course(page);
	await open(page, folder, 'walks.md');
	await select(page, 'one step at a time');
	await choose(page, 'Comment');
	await page.locator('.composer textarea').fill('half writ');
	await open(page, folder, 'stopping.org');
	await page.getByRole('tab', { name: 'walks.md' }).click();
	await expect(shown(page).locator('.composer textarea')).toHaveValue('half writ');
	await page.getByRole('button', { name: 'Cancel' }).click();
	agent(quilt, 'suggest', '--document', `${folder}/walks.md`, '--old', 'at the origin', '--new', 'at $0$');
	await expect(shown(page).locator('.mark.suggestion')).toHaveCount(1);
	await page.getByRole('navigation').getByText('Review', { exact: true }).click();
	const row = page.locator('article.item').filter({ has: page.locator(`.paper[title="${folder}/walks.md"]`) });
	await expect(row).toContainText('at the origin');
	await row.getByRole('button', { name: 'unfold' }).or(row.locator('.icon-button')).first().click();
	await expect(row.locator('.where')).toContainText(`${folder}/walks.md, line 3`);
	// the file there, over Review, which it never leaves
	const see = row.getByRole('button', { name: `see it in ${folder}/walks.md` });
	await see.click();
	const glance = page.getByRole('dialog', { name: `see it in ${folder}/walks.md` });
	await expect(glance.locator('.rendered .body')).toContainText('A walk starts at the origin');
	await page.keyboard.press('Escape');
	await expect(glance).not.toBeAttached();
	await row.getByRole('button', { name: 'Keep', exact: true }).click();
	await expect(row).toContainText('Kept');
	expect(readFileSync(join(quilt, folder, 'walks.md'), 'utf-8')).toBe(LESSON.replace('at the origin', 'at $0$'));
});

test('an Org note Emacs cannot export shows its source, saying why, and takes comments there', async ({ page }) => {
	const { quilt, folder } = await course(page);
	writeFileSync(join(quilt, folder, 'broken.org'), '* Broken\nWords to comment on, then {{{nowhere}}}.\n');
	const tree = page.getByRole('region', { name: 'Files' });
	await tree.getByRole('button', { name: `▸ ${folder}` }).click();
	await tree.getByRole('button', { name: 'broken.org', exact: true }).click();
	await expect(page.getByRole('note')).toContainText(/Emacs could not render this file, so it is shown as its source: .*nowhere/, { timeout: 20_000 });
	await page.getByRole('button', { name: /^View/ }).click();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toBeDisabled();
	await expect(page.getByRole('menuitemradio', { name: 'Rendered' })).toHaveAttribute('title', /Emacs could not render this file/);
	await page.keyboard.press('Escape');
	await select(page, 'Words to comment on');
	await comment(page, 'Which words?');
	await expect(shown(page).locator('.mark.comment')).toHaveCount(1);

	// mended, it is drawn again as a page, the comment on its words
	writeFileSync(join(quilt, folder, 'broken.org'), '* Broken\nWords to comment on, then no macro.\n');
	await expect(shown(page).locator('.rendered .body')).toContainText('then no macro', { timeout: 20_000 });
	await expect(page.getByRole('note')).toHaveCount(0);
	await expect.poll(() => covers(page, shown(page).locator('.mark.comment'), 'Words to comment on')).toBe(true);
});
