// The bar's "Fast" gate on a scratch copy of relloc: a save to its new PDF drawn on the page, against one plain pdflatex run and one latexmk run of the same edit; and, in headless Chromium at 1440×900, the answer to a hover on a mark and on a bar control, a click on a card's act and a keystroke. README.md beside this file says what it needs and how to read what it prints.
//
// Usage: node tests/tools/fast/measure.mjs --root DIR [--paper DIR] [--reps 3]

import { execFileSync, spawn, spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { loadavg } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const LOOM = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const { chromium } = createRequire(join(LOOM, '../viewer/package.json'))('@playwright/test');
const MARKERS = ['AI_AGENT', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT', 'CODEX_SANDBOX', 'CURSOR_AGENT', 'GEMINI_CLI'];
/** The sentence each save changes, on the page of the mark the viewer's measures use, and the comment that makes that mark. */
const EDITED = /(Throughout the main body of this paper we use the Romagny fixed stack)( \(edit \d+\))?/;
const ON = ['Definition 2.1', '--quote', 'be a group algebraic space', '--says', 'Which group?'];
/** The designed delays the viewer waits before answering (`Docs.svelte`'s DWELL, `hovercards.svelte.ts`'s QUICK, `+page.svelte`'s WHICH_KEY_DELAY). */
const DESIGNED = { mark: 80, barCold: 250, barWarm: 0, resolve: 0, reopen: 0, leader: 250, jump: 0 };

const { values: args } = parseArgs({ options: { root: { type: 'string' }, paper: { type: 'string' }, reps: { type: 'string', default: '3' } } });
if (!args.root) throw new Error('--root DIR is required: a scratch folder for the copies, a scratch HOME and the results');
const common = execFileSync('git', ['rev-parse', '--path-format=absolute', '--git-common-dir'], { cwd: LOOM, encoding: 'utf8' }).trim();
const paper = resolve(args.paper ?? join(dirname(common), 'tests/fixtures/relloc'));
const [root, reps] = [resolve(args.root), Number(args.reps)];
const [home, quilt, plain] = ['home', 'relloc', 'plain'].map((d) => join(root, d));
const OURS = ['home', 'relloc', 'plain', 'texmf-var', 'fast.json'];
if (existsSync(root) && readdirSync(root).some((n) => !OURS.includes(n))) throw new Error(`${root} holds files of its own: give a new folder, or one an earlier run made`);
for (const d of [quilt, plain]) rmSync(d, { recursive: true, force: true }), cpSync(paper, d, { recursive: true });
const env = { ...process.env, HOME: home, XDG_CONFIG_HOME: join(home, '.config'), XDG_DATA_HOME: join(home, '.local/share'), XDG_STATE_HOME: join(home, '.local/state'), XDG_CACHE_HOME: join(home, '.cache') };
for (const m of MARKERS) delete env[m];
mkdirSync(join(root, 'texmf-var'), { recursive: true });
// biber unpacks itself where loom's first compile had it unpack (`tex.biber_folder`)
const texEnv = { ...env, TEXMFVAR: join(root, 'texmf-var'), PAR_GLOBAL_TMPDIR: join(home, '.cache/loom/biber') };

let edits = 0;
/** Change the sentence in `folder`'s draft3.tex, as a save from an editor would, and say when. */
function save(folder) {
	const file = join(folder, 'draft3.tex');
	const text = readFileSync(file, 'utf8').replace(EDITED, `$1 (edit ${++edits})`);
	const at = Date.now();
	writeFileSync(file, text);
	return at;
}

/** Milliseconds `cmd` takes in the plain copy, run once after a save there. */
function plainRun(cmd, extra) {
	save(plain);
	const t = performance.now();
	const done = spawnSync(cmd, [...extra, '-interaction=nonstopmode', '-synctex=1', 'draft3.tex'], { cwd: plain, env: texEnv, stdio: 'ignore' });
	if (done.status !== 0) console.error(`${cmd} ended with ${done.status}`);
	return performance.now() - t;
}

const serve = spawn('uv', ['run', '--locked', '--project', LOOM, 'loom', 'serve', quilt, '--port', '0'], { env, detached: true, stdio: ['ignore', 'ignore', 'pipe'] });
let said = '';
const port = await new Promise((ok, no) => {
	serve.stderr.on('data', (d) => {
		said += d;
		const listening = /127\.0\.0\.1:(\d+)\//.exec(said);
		if (listening) ok(Number(listening[1]));
	});
	serve.on('exit', () => no(new Error(`loom serve ended:\n${said}`)));
});
const base = `http://127.0.0.1:${port}`;
const state = async (since) => (await fetch(`${base}/api/state${since === undefined ? '' : `?since=${since}`}`)).json();
/** The server's state once `ok` holds of it, waiting for each change. */
async function until(ok) {
	let s = await state();
	while (!ok(s)) s = await state(s.version);
	return s;
}

const results = {};
const note = (name, value) => (results[name] ??= []).push(Math.round(value));
let browser;
try {
	const first = await until((s) => s.pdf !== null && !s.compiling && s.last);
	if (!first.last.ok) throw new Error(`relloc did not compile: ${first.last.message}`);
	execFileSync('uv', ['run', '--locked', '--project', LOOM, 'loom', 'comment', ...ON, '--quilt', quilt], { env, stdio: 'ignore' });
	plainRun('latexmk', ['-pdf']); // the plain copy's first, full compile, untimed
	const load = [loadavg()[0]];

	browser = await chromium.launch();
	const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
	await page.addInitScript(() => {
		/** Arm a measure: once the first `type` event has come (at once for none), and then `selector` matches (none matches, `gone`), as one whose text is not `not` where given, the milliseconds since that event at the next frame, and the time then. */
		window.fast = (type, selector, gone = false, not = null) => {
			let t0 = type ? null : performance.now();
			if (type) addEventListener(type, (e) => (t0 ??= e.timeStamp), { capture: true, once: true });
			const ready = () => {
				const els = [...document.querySelectorAll(selector)].filter((el) => not === null || el.textContent.trim() !== not);
				return gone ? els.length === 0 : els.length > 0;
			};
			window.done = new Promise((ok) => {
				const seen = () => t0 !== null && ready() && (watch.disconnect(), clearTimeout(timer), requestAnimationFrame(() => ok({ ms: performance.now() - t0, at: Date.now() })));
				const watch = new MutationObserver(seen);
				watch.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
				const timer = setTimeout(() => (watch.disconnect(), ok(null)), 60_000);
			});
		};
	});
	await page.goto(base);
	const mark = page.locator('.mark.comment').first();
	await mark.waitFor({ state: 'attached' });
	const id = await mark.getAttribute('data-record');
	await mark.evaluate((el) => el.scrollIntoView({ block: 'center' }));
	const centre = async (loc) => ((b) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 }))(await loc.boundingBox());
	/** Time `act` from its first `type` event to `selector`'s answer on the page. */
	async function timed(name, type, selector, act, gone = false, not = null) {
		await page.evaluate(([t, s, g, n]) => window.fast(t, s, g, n), [type, selector, gone, not]);
		await act();
		const got = await page.evaluate(() => window.done);
		if (!got) throw new Error(`${name}: no answer within a minute`);
		note(name, got.ms);
		return got;
	}
	/** The pointer away over the file column, every card and the leader gone, and long enough for no hover card to be warm. */
	async function rest() {
		await page.keyboard.press('Escape');
		await page.mouse.move(80, 450);
		await page.waitForTimeout(800);
	}

	const bar = page.getByRole('toolbar', { name: 'reader' }).locator('button:visible');
	const card = page.locator('.card.comment');
	for (let i = 0; i < reps; i++) {
		await rest();
		const m = await centre(mark);
		await timed('mark', 'pointermove', '.card.comment', () => page.mouse.move(m.x, m.y));
		await rest();
		const [a, b] = [await centre(bar.nth(0)), await centre(bar.nth(1))];
		await timed('barCold', 'pointermove', '.hovercard', () => page.mouse.move(a.x, a.y));
		const was = (await page.locator('.hovercard').textContent()).trim();
		await timed('barWarm', 'pointermove', '.hovercard', () => page.mouse.move(b.x, b.y), false, was);
		await rest();
		await page.mouse.click(m.x, m.y);
		const resolve = await centre(card.getByRole('button', { name: 'Resolve' }));
		await timed('resolve', 'click', `.mark[data-record="${id}"]`, () => page.mouse.click(resolve.x, resolve.y), true);
		const reopen = await centre(card.getByRole('button', { name: 'Reopen' }));
		await timed('reopen', 'click', `.mark[data-record="${id}"]`, () => page.mouse.click(reopen.x, reopen.y));
		await rest();
		await timed('leader', 'keydown', '.which', () => page.keyboard.press('Control+KeyL'));
		await rest();
		await timed('jump', 'keydown', '.jump', () => page.keyboard.press('Control+KeyK'));
	}
	await rest();

	for (let i = 0; i < reps; i++) {
		note('pdflatex', plainRun('pdflatex', []));
		note('latexmk', plainRun('latexmk', ['-pdf']));
		const was = await state();
		const served = until((s) => s.pdf !== was.pdf && !s.compiling).then((s) => ({ at: Date.now(), seconds: s.last.seconds }));
		await page.evaluate((v) => window.fast(null, `.sheet:not([data-pdf="${v}"])`), was.pdf);
		const at = save(quilt);
		const [drawn, ready] = [await page.evaluate(() => window.done), await served];
		note('page', drawn.at - at);
		note('compile', ready.seconds * 1000);
		note('ready', ready.at - at);
	}
	load.push(loadavg()[0]);

	const row = (name, runs, unit = 'ms') => `${name.padEnd(48)}${runs.map((v) => (unit === 's' ? `${(v / 1000).toFixed(2)} s` : `${v} ms`).padStart(10)).join('')}`;
	const within = (runs, limit) => `${runs.filter((v) => v <= limit).length} of ${runs.length} runs within`;
	const lines = [`relloc at 1440×900; load average ${load.map((x) => x.toFixed(2)).join(' at the start, ')} at the end`, '', 'save to page; the bar: within one pdflatex run plus a second'];
	for (const [k, name] of [['pdflatex', 'one pdflatex run'], ['latexmk', 'one latexmk run'], ['compile', 'loom: its compile, latexmk with its hooks'], ['ready', 'loom: save to its new PDF served'], ['page', 'loom: save to its new PDF drawn on the page']])
		lines.push(row(name, results[k], 's'));
	const slack = results.page.map((v, i) => v - results.pdflatex[i]);
	lines.push(`${row('drawn, less the pdflatex run beside it', slack, 's')}  ${within(slack, 1000)}`, '', 'in the viewer; the bar: answered within 100 ms, a designed delay apart');
	for (const [k, name] of [['mark', 'hover on a mark to its card'], ['barCold', 'hover on a bar control to its hover card'], ['barWarm', 'the next control, a hover card just shown'], ['resolve', "click on a card's Resolve to its mark gone"], ['reopen', 'click on Reopen to its mark back'], ['leader', 'leader key to the which-key list'], ['jump', '⌘K to the box that goes to a result']])
		lines.push(`${row(name, results[k])}  ${within(results[k], DESIGNED[k] + 100)}, designed ${DESIGNED[k]} ms`);
	console.log(lines.join('\n'));
	writeFileSync(join(root, 'fast.json'), JSON.stringify({ load, designed: DESIGNED, results }, null, 1));
} finally {
	await browser?.close();
	if (serve.exitCode === null) process.kill(-serve.pid, 'SIGTERM');
}
