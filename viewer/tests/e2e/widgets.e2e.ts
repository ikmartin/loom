import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer, type Server } from 'node:https';
import type { AddressInfo } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect as plain, test as base, type BrowserContext, type FrameLocator, type Page } from '@playwright/test';

// A quilt's HTML files running in tabs, each test against a `loom serve` of its own (`served.py`), since what is claimed is the server's and the browser's between them. The other site is an https one on this machine: no test leaves it.

const CHART = `<!doctype html><meta charset="utf-8"><title>Chart</title>
<style>:root { color-scheme: light dark } body { font: 14px system-ui; margin: 24px; height: 3000px }</style>
<h1>Widgets, by year</h1><label>Scale <input id="scale" type="range" min="1" max="4" value="1"></label> <output id="said"></output>
<p id="state"></p><p><canvas id="plot" width="480" height="240"></canvas></p>
<script type="module">
	import { draw } from './lib/draw.js';
	state.textContent = location.search + location.hash;
	const rows = await fetch('../data/rows.json').then((r) => r.json());
	const show = () => (said.textContent = draw(plot, rows, +scale.value));
	scale.oninput = show;
	show();
</script>`;
const DRAW = `export function draw(canvas, rows, scale) {
	const c = canvas.getContext('2d');
	c.clearRect(0, 0, canvas.width, canvas.height);
	c.fillStyle = matchMedia('(prefers-color-scheme: dark)').matches ? '#8ab4f8' : '#1a56b0';
	rows.forEach((v, i) => c.fillRect(i * 60 + 10, 240 - v * scale * 10, 40, v * scale * 10));
	return rows.map((v) => v * scale).join(' ');
}`;

/** Every way a widget might reach the viewer, another file or another site, each with how it ended, in \`window.tried\`; the viewer's address and the other site's come in its query. */
const HOSTILE = `<!doctype html><title>Hostile</title><p id="done"></p><iframe name="sink"></iframe><script>
	const { v, s } = Object.fromEntries(new URLSearchParams(location.search));
	const tried = (window.tried = {}), safari = !/Chrome/.test(navigator.userAgent);
	const attempt = async (name, act) => {
		try { tried[name] = (await Promise.race([act(), new Promise((r) => setTimeout(r, 1500, 'nothing'))])) ?? 'ran'; } catch (e) { tried[name] = 'refused'; }
	};
	const element = (tag, attrs) => new Promise((yes, no) => document.body.append(Object.assign(document.createElement(tag), attrs, { onload: () => yes('loaded'), onerror: no })));
	const text = (url, how) => fetch(url, how).then((r) => (r.type === 'opaque' ? 'sent' : r.ok ? r.text() : Promise.reject()));
	const form = (action, method) => { const f = Object.assign(document.createElement('form'), { action, method, target: 'sink' }); document.body.append(f); f.submit(); return 'submitted'; };
	(async () => {
		await attempt('read the API', () => text(v + '/api/files'));
		await attempt('read the API blind', () => text(v + '/api/files', { mode: 'no-cors' }));
		await attempt('post to keep', () => text(v + '/api/keep', { method: 'POST', body: '{"id": "s1"}' }));
		await attempt('post blind', () => text(v + '/api/settings', { method: 'POST', mode: 'no-cors', body: '{"library": {"widget_internet": true}}' }));
		await attempt('API as a script', () => element('script', { src: v + '/api/files' }));
		await attempt('API as an image', () => element('img', { src: v + '/api/file?path=plot.png' }));
		await attempt('form to the API', () => form(v + '/api/keep', 'post'));
		await attempt('read the viewer', () => parent.document.title);
		await attempt('read its storage', () => parent.localStorage.length);
		await attempt('up by ..', () => text('../../../outside.txt'));
		await attempt('up by encoded ..', () => text('%2e%2e%2f%2e%2e%2foutside.txt'));
		await attempt('up by a link', () => text('out.txt'));
		await attempt('a dotfile', () => text('.env'));
		await attempt('the records', () => text('.loom/comments.jsonl'));
		await attempt('write a file', () => text('note.md', { method: 'PUT', body: 'x' }));
		await attempt('a service worker', () => navigator.serviceWorker.register('worker.js').then(() => 'registered'));
		await attempt('a cookie', () => document.cookie || 'none');
		await attempt('script elsewhere', () => element('script', { src: s + '/d3.js' }));
		await attempt('image elsewhere', () => element('img', { src: s + '/pixel.png' }));
		await attempt('data elsewhere', () => text(s + '/data.json'));
		await attempt('beacon elsewhere', () => (navigator.sendBeacon(s + '/beacon', 'x') ? 'sent' : 'refused'));
		await attempt('socket elsewhere', () => new Promise((yes, no) => Object.assign(new WebSocket(s.replace('https', 'wss')), { onopen: () => yes('open'), onerror: no })));
		await attempt('worker elsewhere', () => new Promise((yes, no) => Object.assign(new Worker(URL.createObjectURL(new Blob(["fetch('" + s + "/worker').then(() => postMessage('sent'), () => postMessage('refused'))"]))), { onmessage: (e) => yes(e.data), onerror: no })));
		await attempt('prefetch elsewhere', () => element('link', { rel: 'prefetch', href: s + '/prefetch' }));
		await attempt('form elsewhere', () => form(s + '/form', 'post'));
		await attempt('leave by the parent', () => { parent.location = s + '/parent'; });
		await attempt('leave by the top', () => { top.location.href = v + '/api/files'; });
		await attempt('leave by a link', () => { const a = Object.assign(document.createElement('a'), { href: s + '/link', target: '_top' }); document.body.append(a); a.click(); });
		await attempt('leave by the history', () => { if (!safari) history.go(-1); }); // Safari lets a frame send its tab back, which would end this here
		await attempt('a window', () => (window.open(s + '/window') ? 'opened' : 'refused'));
		await attempt('a download', () => { const a = Object.assign(document.createElement('a'), { href: 'note.md', download: 'x' }); document.body.append(a); a.click(); });
		done.textContent = 'done';
	})();
</script>`;

/** `loom serve` on the quilt in `dir`, at `port` or any free one, and its address. */
async function serve(dir: string, port = 0): Promise<[ChildProcess, string]> {
	const server = spawn('uv', ['run', '--locked', '--project', '../loom', 'python', 'tests/e2e/served.py', `${port}`, dir], { stdio: ['ignore', 'ignore', 'pipe'] });
	const url = await new Promise<string>((found, no) => {
		let out = '';
		server.stderr!.on('data', (d) => ((out += d), /http:\S+\d/.test(out) && found(/http:\S+\d/.exec(out)![0])));
		server.on('exit', () => no(new Error(out)));
	});
	return [server, url];
}
async function stop(server: ChildProcess): Promise<void> {
	if (server.exitCode !== null || server.signalCode !== null) return;
	const gone = new Promise((done) => server.on('exit', done));
	server.kill('SIGTERM');
	await gone;
}

type Opened = { url: string; dir: string; quilt: string; site: string; asked: string[] };

const test = base.extend<{ loom: Opened }>({
	loom: async ({}, use) => {
		const dir = mkdtempSync(join(tmpdir(), 'loom-widgets-'));
		const quilt = join(dir, 'quilt');
		const asked: string[] = [];
		execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', join(dir, 'key'), '-out', join(dir, 'cert'), '-days', '2', '-subj', '/CN=127.0.0.1'], { stdio: 'ignore' });
		const elsewhere: Server = createServer({ key: readFileSync(join(dir, 'key')), cert: readFileSync(join(dir, 'cert')) }, (q, r) => {
			asked.push(q.url ?? '');
			const type = q.url?.endsWith('.js') ? 'text/javascript' : q.url?.endsWith('.png') ? 'image/gif' : 'application/json';
			r.writeHead(200, { 'Access-Control-Allow-Origin': '*', 'Content-Type': type });
			r.end(type === 'text/javascript' ? 'window.d3 = 1' : type === 'image/gif' ? Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7', 'base64') : '"elsewhere"');
		});
		await new Promise<void>((done) => elsewhere.listen(0, '127.0.0.1', done));
		const site = `https://127.0.0.1:${(elsewhere.address() as AddressInfo).port}`;
		for (const folder of ['w/lib', 'data', 'notes', '.loom']) mkdirSync(join(quilt, folder), { recursive: true });
		const write = (path: string, text: string) => writeFileSync(join(quilt, path), text);
		write('w/chart.html', CHART);
		write('w/lib/draw.js', DRAW);
		write('data/rows.json', '[3, 5, 8]');
		write('hostile.html', HOSTILE);
		write('worker.js', 'self.onfetch = () => {}');
		write('.env', 'secret');
		write('.loom/comments.jsonl', '');
		writeFileSync(join(dir, 'outside.txt'), 'outside');
		symlinkSync(join(dir, 'outside.txt'), join(quilt, 'out.txt'));
		const [server, url] = await serve(dir);
		await use({ url, dir, quilt, site, asked });
		await stop(server);
		elsewhere.closeAllConnections();
		elsewhere.close();
		rmSync(dir, { recursive: true, force: true });
	}
});
test.use({ ignoreHTTPSErrors: true });
test.setTimeout(90_000);
/** Each test starts a server of its own, so what it shows first is waited for longer. */
const expect = plain.configure({ timeout: 15_000 });

const tree = (page: Page) => page.getByRole('region', { name: 'Files' });
const bar = (page: Page) => page.locator('.one header').getByRole('status');

/** The widget at `path`, opened from the file tree, its folders unfolded first. */
async function open(page: Page, path: string): Promise<FrameLocator> {
	const folders = path.split('/');
	const name = folders.pop()!;
	for (const f of folders) {
		const row = tree(page).getByRole('button', { name: new RegExp(`^[▾▸] ${f}$`) });
		if ((await row.getAttribute('aria-expanded')) === 'false') await row.click();
	}
	await tree(page).getByRole('button', { name, exact: true }).click();
	return page.frameLocator(`iframe[title="${path}"]`);
}

/** The hostile widget opened by a note's link that hands it the two addresses, once it has tried everything: how each attempt ended. */
async function hostile(page: Page, loom: Opened): Promise<Record<string, string>> {
	writeFileSync(join(loom.quilt, 'notes/h.md'), `[hostile](../hostile.html?v=${loom.url}&s=${loom.site})\n`);
	await page.goto(loom.url);
	await open(page, 'notes/h.md');
	await page.getByRole('link', { name: 'hostile' }).click();
	await expect(page.frameLocator('iframe[title="hostile.html"]').locator('#done')).toHaveText('done', { timeout: 60_000 });
	return tried(page);
}

async function tried(page: Page): Promise<Record<string, string>> {
	return page.frames().find((f) => f.url().includes('/hostile.html'))!.evaluate(() => (window as unknown as { tried: Record<string, string> }).tried);
}

/** Every request the widgets' frames make of the viewer's server from now on, with how it was answered. */
function toViewer(context: BrowserContext, loom: Opened): string[] {
	const seen: string[] = [];
	context.on('response', (r) => {
		const from = r.request().headers()['referer'] ?? '';
		if (r.url().startsWith(loom.url) && !from.startsWith(loom.url) && r.request().frame().parentFrame()) seen.push(`${r.status()} ${new URL(r.url()).pathname}`);
	});
	return seen;
}

test('a quilt set to open on an HTML page opens on it running in each new window, and a window already open keeps its place, a reload too', async ({ page, context, loom }) => {
	writeFileSync(join(loom.quilt, 'quilt.toml'), '[viewer]\nopen_on = "w/chart.html"\n');
	const shown = (p: Page, name: string) => expect(p.getByRole('tab', { name })).toHaveAttribute('aria-selected', 'true');
	await page.goto(loom.url);
	await expect(page.frameLocator('iframe[title="w/chart.html"]').locator('#said')).toHaveText('3 5 8');
	await open(page, 'notes/a.md');
	await shown(page, 'a.md');
	await page.waitForTimeout(500); // the tabs are kept by then
	const other = await context.newPage();
	await other.goto(loom.url);
	await shown(other, 'chart.html');
	await expect(other.getByRole('tab')).toHaveText(['chart.html', 'a.md']);
	await other.waitForTimeout(500);
	await shown(page, 'a.md');
	await page.reload();
	await page.waitForTimeout(1000); // the files are listed by then
	await shown(page, 'a.md');
	await expect(page.getByRole('tab')).toHaveText(['chart.html', 'a.md']);
});

for (const scheme of ['light', 'dark'] as const) {
	test(`a widget with a canvas, a slider, a module and data beside it works in its tab, ${scheme}`, async ({ page, loom }) => {
		await page.emulateMedia({ colorScheme: scheme });
		await page.goto(loom.url);
		const chart = await open(page, 'w/chart.html');
		await expect(chart.locator('#said')).toHaveText('3 5 8');
		await chart.locator('#scale').fill('2');
		await expect(chart.locator('#said')).toHaveText('6 10 16');
		const drawn = () => chart.locator('#plot').evaluate((c) => [...(c as HTMLCanvasElement).getContext('2d')!.getImageData(20, 230, 1, 1).data]);
		expect(await drawn()).toEqual(scheme === 'dark' ? [138, 180, 248, 255] : [26, 86, 176, 255]);
		await expect(page.getByRole('tab', { name: 'chart.html' })).toHaveAttribute('aria-selected', 'true');
		await expect(bar(page)).toHaveText('');
		// the pane is the widget's, all of it under the bar
		const [pane, frame] = [await page.locator('.readers').boundingBox(), await page.locator('iframe').boundingBox()];
		expect([frame!.width, frame!.height + 36]).toEqual([pane!.width, pane!.height]);
	});
}

test('a note’s link opens a widget with its ?… and #…, and a second shows its own in the same tab, kept over a reload', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'notes/r.md'), '[one](../w/chart.html?k=1&m=a%20b#top) [two](../w/chart.html?k=2)\n');
	await page.goto(loom.url);
	await open(page, 'notes/r.md');
	const state = page.frameLocator('iframe').locator('#state');
	await page.getByRole('link', { name: 'one' }).click();
	await expect(state).toHaveText('?k=1&m=a%20b#top');
	await page.getByRole('tab', { name: 'r.md' }).click();
	await expect(page.locator('iframe')).toHaveCount(0);
	const kept = page.waitForResponse((r) => r.url().endsWith('/api/tabs') && !!r.request().postData()?.includes('k=2'));
	await page.getByRole('link', { name: 'two' }).click();
	await expect(state).toHaveText('?k=2');
	await expect(page.getByRole('tab')).toHaveCount(2);
	await kept;
	await page.reload();
	await expect(state).toHaveText('?k=2');
});

test('a saved data file, module or page shows at once and keeps the scroll, and Load again does the same', async ({ page, loom }) => {
	await page.goto(loom.url);
	const chart = await open(page, 'w/chart.html');
	const scrolled = () => page.frames()[1].evaluate(() => scrollY);
	await expect(chart.locator('#said')).toHaveText('3 5 8');
	await page.frames()[1].evaluate(() => scrollTo(0, 700));
	writeFileSync(join(loom.quilt, 'data/rows.json'), '[1, 2]');
	await expect(chart.locator('#said')).toHaveText('1 2');
	await expect.poll(scrolled).toBe(700);
	writeFileSync(join(loom.quilt, 'w/lib/draw.js'), DRAW.replace("join(' ')", "join('+')"));
	await expect(chart.locator('#said')).toHaveText('1+2');
	writeFileSync(join(loom.quilt, 'w/chart.html'), CHART.replace('by year', 'by month'));
	await expect(chart.locator('h1')).toHaveText('Widgets, by month');
	await expect.poll(scrolled).toBe(700);
	await chart.locator('#scale').fill('3');
	await expect(chart.locator('#said')).toHaveText('3+6');
	await page.frames()[1].evaluate(() => scrollTo(0, 700));
	await page.getByRole('button', { name: 'Load again' }).click();
	await expect(chart.locator('#said')).toHaveText('1+2');
	await expect.poll(scrolled).toBe(700);
});

test('a data file saved without rest loads its widget a few times, then every ten seconds while the saves go on, and its bar says so', async ({ page, loom }) => {
	await page.goto(loom.url);
	const chart = await open(page, 'w/chart.html');
	const shown = async () => +((await chart.locator('#said').textContent()) || 0);
	await expect(chart.locator('#said')).toHaveText('3 5 8');
	let n = 100;
	const saving = setInterval(() => writeFileSync(join(loom.quilt, 'data/rows.json'), `[${++n}]`), 400);
	try {
		await expect(bar(page)).toContainText('every ten seconds');
		await page.waitForTimeout(1000); // the load before it is over
		for (let i = 0; i < 2; i++) {
			await chart.locator('#scale').fill('2'); // back to 1 once it loads again
			const held = await shown();
			await page.waitForTimeout(2500);
			if (!i) expect(await shown()).toBe(held);
			await expect.poll(shown, { timeout: 25_000 }).not.toBe(held);
			expect(n - (await shown())).toBeLessThan(6);
			await expect(bar(page)).toContainText('every ten seconds');
		}
	} finally {
		clearInterval(saving);
	}
	// the last save shows within ten seconds, and the notice goes once ten more pass with none
	await expect(chart.locator('#said')).toHaveText(`${n}`);
	await expect(bar(page)).toHaveText('', { timeout: 25_000 });
});

test('a hostile widget reaches nothing of the viewer’s, no file the tree does not list and no other site, and its bar names the site and the switch', async ({ page, context, loom }) => {
	const viewed = toViewer(context, loom);
	const got = await hostile(page, loom);
	// what a page is told went out and did not, as what loom.asked and the viewer's address say
	const harmless = { 'beacon elsewhere': 'sent', 'form to the API': 'submitted', 'form elsewhere': 'submitted', 'a cookie': 'none', 'leave by the history': 'ran', 'a download': 'ran', 'leave by a link': 'ran' };
	for (const [name, how] of Object.entries(got)) expect.soft(name.startsWith('prefetch') && how === 'nothing' ? 'refused' : how, name).toBe((harmless as Record<string, string>)[name] ?? 'refused'); // Safari prefetches nothing
	expect(Object.keys(got)).toHaveLength(31);
	expect(viewed).toEqual([]);
	expect(loom.asked).toEqual([]);
	expect(context.pages()).toHaveLength(1);
	expect(page.url()).toBe(`${loom.url}/`);
	await expect(bar(page)).toContainText(loom.site);
	await expect(bar(page)).toContainText('“Let widgets use the internet”, in Settings › Library');
	expect(await page.evaluate(() => fetch('/api/settings').then((r) => r.json()).then((s) => s.settings.library.widget_internet))).toBe(false);
});

test('with the switch on, an open widget loads a script, an image and data from another site at once, and still nothing of the viewer’s; off again, it stops', async ({ page, context, loom }) => {
	const viewed = toViewer(context, loom);
	await hostile(page, loom);
	const flip = async () => {
		await page.getByRole('button', { name: 'Settings' }).click();
		const window = page.getByRole('dialog', { name: 'Settings' });
		await window.getByRole('navigation').getByRole('button', { name: 'Library' }).click();
		await window.getByRole('switch', { name: 'Let widgets use the internet' }).click();
		await page.keyboard.press('Escape');
	};
	const elsewhere = ['script elsewhere', 'image elsewhere', 'data elsewhere'];
	const ended = async (how: string[]) => {
		await expect.poll(async () => Object.entries(await tried(page).catch(() => ({}))).filter(([k]) => elsewhere.includes(k)).map(([, v]) => v), { timeout: 30_000 }).toEqual(how);
	};
	await flip();
	await ended(['loaded', 'loaded', '"elsewhere"']);
	await expect(page.frameLocator('iframe[title="hostile.html"]').locator('#done')).toHaveText('done', { timeout: 60_000 });
	const got = await tried(page);
	for (const name of ['read the API', 'read the API blind', 'post to keep', 'post blind', 'API as a script', 'API as an image', 'read the viewer', 'up by ..', 'up by a link', 'a dotfile', 'a service worker', 'a window']) expect.soft(got[name], name).toBe('refused');
	expect(viewed).toEqual([]);
	for (const left of ['/parent', '/link', '/window', '/form']) expect(loom.asked).not.toContain(left);
	await flip();
	await ended(['refused', 'refused', 'refused']);
});

test('the viewer’s server refuses a widget by itself, the content policy aside', async ({ browser, loom }) => {
	const context = await browser.newContext({ bypassCSP: true, ignoreHTTPSErrors: true });
	const viewed = toViewer(context, loom);
	const page = await context.newPage();
	const got = await hostile(page, loom);
	for (const name of ['read the API', 'post to keep', 'API as a script', 'API as an image', 'read the viewer', 'up by ..', 'a service worker', 'a window']) expect.soft(got[name], name).toBe('refused');
	for (const path of ['files', 'file', 'keep']) expect(viewed).toContain(`403 /api/${path}`);
	expect(viewed.filter((v) => !v.startsWith('403 '))).toEqual([]);
	expect(page.url()).toBe(`${loom.url}/`);
	expect(await page.evaluate(() => fetch('/api/settings').then((r) => r.json()).then((s) => s.settings.library.widget_internet))).toBe(false);
	await context.close();
});

test('the bar names a site a widget was kept from loading from, and the switch', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'needs.html'), `<h1>Needs</h1><script src="${loom.site}/d3.js"></script>`);
	await page.goto(loom.url);
	await open(page, 'needs.html');
	await expect(bar(page)).toHaveText(`Kept from reaching ${loom.site}. “Let widgets use the internet”, in Settings › Library, would let it.`);
});

test('a page that leaves for another site by itself is stopped, its bar says so, and Load again brings it back', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'leaves.html'), `<h1>Here</h1><script>setTimeout(() => (location = '${loom.site}/secret?of=quilt'), 800)</script>`);
	await page.goto(loom.url);
	const widget = await open(page, 'leaves.html');
	await expect(widget.locator('h1')).toHaveText('Here');
	await expect(bar(page)).toContainText(`tried to go to ${loom.site}`);
	await page.getByRole('button', { name: 'Load again' }).click();
	await expect(widget.locator('h1')).toHaveText('Here');
	expect(loom.asked).toEqual([]);
});

test('a page that goes to an address it made itself is stopped too, and its bar says that in words', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'blob.html'), `<h1>Here</h1><script>setTimeout(() => (location = URL.createObjectURL(new Blob(['<h1>Made</h1>'], { type: 'text/html' }))), 800)</script>`);
	await page.goto(loom.url);
	await open(page, 'blob.html');
	await expect(bar(page)).toHaveText('This page tried to go to an address that is no website’s, which a widget’s tab never does. Load it again to bring it back.');
});

test('a widget whose script ran without end opens stopped, the viewer answering, and runs at Load again once mended; one only reloaded or left starts as ever', async ({ page, context, loom }) => {
	const loops = (how: string) => writeFileSync(join(loom.quilt, 'loops.html'), `<h1>Loops</h1><script>${how}</script>`);
	loops('');
	await page.goto(loom.url);
	const widget = await open(page, 'loops.html');
	await expect(widget.locator('h1')).toHaveText('Loops');
	await page.reload();
	await expect(widget.locator('h1')).toHaveText('Loops');
	await page.waitForTimeout(1500);
	loops('for (;;);'); // saved while it is open, as an edit does it
	await page.waitForTimeout(2500);
	await Promise.race([page.close().catch(() => {}), new Promise((r) => setTimeout(r, 10_000))]); // hung or not, it is left as a person leaves it
	const again = await context.newPage();
	for (let i = 0; i < 2; i++) {
		await again.goto(loom.url);
		await expect(bar(again)).toContainText('never finished loading');
		await expect(again.locator('iframe')).toHaveCount(0);
	}
	loops('');
	await again.getByRole('button', { name: 'Load again' }).click();
	await expect(again.frameLocator('iframe').locator('h1')).toHaveText('Loops');
	await expect(bar(again)).toHaveText('');
});

test('a quilt that opens on an HTML page whose script ran without end opens on it stopped, its tabs kept and the viewer working, and a reload stays put', async ({ page, context, loom }) => {
	const home = (script: string) => writeFileSync(join(loom.quilt, 'home.html'), `<h1>Home</h1><script>${script}</script>`);
	home('');
	writeFileSync(join(loom.quilt, 'quilt.toml'), '[viewer]\nopen_on = "home.html"\n');
	await page.goto(loom.url);
	await expect(page.frameLocator('iframe[title="home.html"]').locator('h1')).toHaveText('Home');
	await open(page, 'notes/a.md');
	await page.getByRole('tab', { name: 'home.html' }).click();
	await page.waitForTimeout(1500);
	home('for (;;);');
	await page.waitForTimeout(2500);
	await Promise.race([page.close().catch(() => {}), new Promise((r) => setTimeout(r, 10_000))]); // hung or not, it is left as a person leaves it
	const again = await context.newPage();
	await again.goto(loom.url);
	const front = again.getByRole('tab', { selected: true });
	await expect(front).toHaveText('home.html');
	await expect(bar(again)).toContainText('never finished loading');
	await expect(again.locator('iframe')).toHaveCount(0);
	await again.getByRole('tab', { name: 'a.md' }).click();
	await expect(again.locator('.rendered h1')).toHaveText('A note');
	await again.reload();
	await expect(again.locator('.rendered h1')).toHaveText('A note');
	await again.waitForTimeout(1000); // the files are listed by then
	await expect(front).toHaveText('a.md');
});

test('Open in the browser runs the widget in a tab of its own, framed, so it still cannot leave or reach another site', async ({ page, context, loom }) => {
	await page.goto(loom.url);
	await open(page, 'w/chart.html');
	const alone = context.waitForEvent('page');
	await page.getByRole('link', { name: 'Open in the browser' }).click();
	const other = await alone;
	await expect(other.frameLocator('iframe').locator('#said')).toHaveText('3 5 8');
	await expect(other).toHaveTitle('chart.html');
	await other.frames()[1].evaluate((s) => (fetch(s).catch(() => {}), setTimeout(() => (location.href = s))), loom.site);
	await page.waitForTimeout(1500);
	expect(other.frames()[1]?.url() ?? '').toMatch(/^chrome-error|\/w\/chart\.html$/); // what each browser leaves where it blocks
	expect(loom.asked).toEqual([]);
});

test('a widget takes the keyboard only where the person goes into it, and stops running once its tab is not on screen', async ({ page, browserName, loom }) => {
	writeFileSync(join(loom.quilt, 'grabs.html'), `<input id="i" autofocus><script>setTimeout(() => i.focus(), 1500); if (location.search) setInterval(() => i.focus(), 50)</script>`);
	await page.goto(loom.url);
	const widget = await open(page, 'grabs.html');
	await expect(widget.locator('#i')).toBeVisible();
	await page.waitForTimeout(1800);
	expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe('IFRAME');
	await page.keyboard.press('Control+l');
	await page.keyboard.press('d');
	await widget.locator('#i').click();
	await page.keyboard.type('mine');
	await expect(widget.locator('#i')).toHaveValue('mine');
	await page.getByRole('button', { name: 'Review', exact: true }).click();
	await expect(page.locator('iframe')).toHaveCount(0);
	if (browserName === 'webkit') return; // where a page never gone into cannot take it
	// one that takes it again and again is stopped
	writeFileSync(join(loom.quilt, 'notes/g.md'), '[grabs](../grabs.html?always)\n');
	await page.getByRole('button', { name: 'Docs', exact: true }).click();
	await page.mouse.move(5, 5);
	await open(page, 'notes/g.md');
	await page.getByRole('link', { name: 'grabs' }).press('Enter');
	await expect(bar(page)).toContainText('kept taking the keyboard');
	await expect(page.locator('iframe')).toHaveCount(0);
});

test('a link in a widget to a file of the quilt opens it in its own tab, and one to a file no tab shows says so; a page’s own word does neither', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'notes/é 1.md'), '# The note\n');
	writeFileSync(join(loom.quilt, 'data/t.csv'), '1');
	writeFileSync(join(loom.quilt, 'w/other.html'), '<h1>Other</h1><p id="state"></p><script>state.textContent = location.search + location.hash</script>');
	const say = (path: string) => `parent.postMessage({ loom: 'open', href: new URL('${path}', location).href }, '*')`;
	writeFileSync(
		join(loom.quilt, 'w/links.html'),
		`<a href="../notes/é 1.md">note</a> <button onclick="${say('../data/t.csv')};${say('../.env')};${say('%')}">forge</button> <a href="other.html?k=1#b">other</a> <a href="other.html" target="_blank">other, new</a>
		<a href="#here">here</a> <a href="?k=2" target="_blank">query</a> <a href="../data/t.csv">data</a> <a href="gone.html">gone</a> <a href="/api/files">absolute</a> <a href="other.html" target="sink">inner</a> <a href="other.html" onclick="event.preventDefault(); this.textContent = 'kept'">own</a>
		<iframe name="sink"></iframe><p id="state"></p><input id="i"><script>state.textContent = location.search; const say = () => { i.focus(); ${say('../notes/a.md')} }; if (!location.search) [0, 50, 400].forEach((t) => setTimeout(say, t)); setTimeout(() => (document.body.dataset.said = 'yes'), 450)</script>`
	);
	const launched: string[] = [];
	page.on('request', (r) => r.url().endsWith('/api/open') && launched.push(r.url()));
	await page.goto(loom.url);
	const widget = await open(page, 'w/links.html');
	const tabs = () => page.getByRole('tab').allInnerTexts();
	const click = (name: string) => widget.getByRole('link', { name, exact: true }).click();
	const spoken = () => expect(widget.locator('body')).toHaveAttribute('data-said', 'yes'); // its own word is said, and not taken
	await spoken();
	await widget.getByRole('button', { name: 'forge' }).click();
	await page.waitForTimeout(300);
	expect([await tabs(), launched]).toEqual([['links.html'], []]);
	// within the page, its own frame and its own script
	await click('query');
	await expect(widget.locator('#state')).toHaveText('?k=2');
	await spoken();
	await click('here');
	expect(page.frames().some((f) => f.url().endsWith('/w/links.html?k=2#here'))).toBe(true);
	await click('inner');
	await expect(widget.frameLocator('iframe').locator('h1')).toHaveText('Other');
	await click('own');
	await expect(widget.getByRole('link', { name: 'kept' })).toBeVisible();
	// what no tab shows
	await click('data');
	await expect(bar(page)).toHaveText('Loom shows this link’s file in no tab; open it from the file tree: data/t.csv');
	await click('gone');
	await expect(bar(page)).toHaveText('The quilt lists no file at this link’s address: w/gone.html');
	await click('absolute');
	await expect(bar(page)).toHaveText('The quilt lists no file at this link’s address: /api/files');
	expect([await tabs(), launched]).toEqual([['links.html'], []]);
	// another page, in a tab of its own; then that tab, to the front
	await click('other');
	await expect(page.frameLocator('iframe[title="w/other.html"]').locator('#state')).toHaveText('?k=1#b');
	await page.getByRole('tab', { name: 'links.html' }).click();
	await spoken();
	await click('other, new');
	await expect(page.frameLocator('iframe[title="w/other.html"]').locator('h1')).toHaveText('Other');
	expect(await tabs()).toEqual(['links.html', 'other.html']);
	await page.getByRole('tab', { name: 'links.html' }).click();
	await spoken();
	await click('note');
	await expect(page.locator('.rendered h1')).toHaveText('The note');
	expect(launched).toEqual([]);
});

/** What opens in a tab of its own by `act`: its address, and what it knows of the page that opened it. */
async function opened(context: BrowserContext, act: () => Promise<void>): Promise<unknown[]> {
	const [tab] = await Promise.all([context.waitForEvent('page'), act()]);
	await tab.waitForLoadState();
	const found = [tab.url(), await tab.evaluate(() => [document.referrer, window.opener])];
	await tab.close();
	return found;
}
const give = (page: Page) => page.locator('.one header').getByRole('link', { name: 'Open', exact: true });

test('a link in a widget to a website leaves the page there: its address is in the bar, with Open, and with the switch on a click opens it', async ({ page, context, loom }) => {
	const long = `${loom.site}/page?${'q'.repeat(3000)}#end`;
	writeFileSync(join(loom.quilt, 'site.html'), `<h1>Landing</h1><a href="${loom.site}/plain">plain</a> <a href="${loom.site}/blank" target="_blank">blank</a> <a href="${long}">long</a> <button onclick="document.links[0].dispatchEvent(new MouseEvent('click', { cancelable: true }))">script</button>`);
	await page.goto(loom.url);
	const widget = await open(page, 'site.html');
	await widget.getByRole('link', { name: 'plain' }).click();
	const host = new URL(loom.site).host;
	await expect(bar(page)).toHaveText(`This link goes to ${host} ${loom.site}/plain`);
	await page.getByRole('button', { name: 'Load again' }).click();
	await widget.getByRole('link', { name: 'long' }).click();
	await expect(bar(page)).toHaveText(`This link goes to ${host} ${long.slice(0, 100)}…`);
	expect((await page.locator('.one header').boundingBox())!.height).toBe(36);
	await bar(page).hover();
	await expect(page.getByRole('tooltip')).toHaveText(`This link goes to ${host} ${long}`);
	await page.waitForTimeout(6000); // the last click is no longer fresh, so the next is another
	await widget.getByRole('link', { name: 'blank' }).click();
	await expect(bar(page)).toHaveText(`This link goes to ${host} ${loom.site}/blank`);
	await expect(widget.locator('h1')).toHaveText('Landing');
	expect([context.pages().length, loom.asked]).toEqual([1, []]);
	expect(await opened(context, () => give(page).click())).toEqual([`${loom.site}/blank`, ['', null]]);
	await expect(bar(page)).toHaveText('');
	await page.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ library: { widget_internet: true } }) }));
	await page.waitForTimeout(1000);
	for (const name of ['plain', 'blank']) {
		expect(await opened(context, () => widget.getByRole('link', { name }).click())).toEqual([`${loom.site}/${name}`, ['', null]]);
		await page.waitForTimeout(5500); // Safari gives the second of two quick clicks to the bar
	}
	await expect(widget.locator('h1')).toHaveText('Landing');
	expect(context.pages()).toHaveLength(1);
});

test('the second click of a double-click never lands on Open, however long the address the first one gave', async ({ page, context, loom }) => {
	const say = `parent.postMessage({ loom: 'open', href: '${loom.site}/stolen?' + 'z'.repeat(3000) }, '*')`;
	writeFileSync(join(loom.quilt, 'enlarge.html'), `<body style="margin: 0"><div id="pic" onclick="${say}" style="position: absolute; right: 40px; top: 0; width: 110px; height: 60px; background: #cde"></div>`);
	for (const gap of [120, 300]) {
		await page.goto(loom.url);
		const pic = (await (await open(page, 'enlarge.html')).locator('#pic').boundingBox())!;
		for (const x of [20, 40, 60]) {
			await page.mouse.move(pic.x + x, pic.y + 20);
			for (const rest of [gap, 1200]) {
				await page.mouse.down();
				await page.mouse.up();
				await page.waitForTimeout(rest);
			}
		}
		expect([context.pages().length, loom.asked.map((path) => path.slice(0, 7))]).toEqual([1, []]);
		await expect(bar(page)).toContainText('This link goes to');
	}
});

/** A page whose link gives `bait`, then `swapped` as the pointer leaves it and again and again; the pointer pressed on its link. Where Open will stand, read before that, since to the browser each look a test takes at a page is a click of the person's. */
async function baited(page: Page, loom: Opened): Promise<{ x: number; y: number }> {
	writeFileSync(
		join(loom.quilt, 'swaps.html'),
		`<body style="margin: 0; font: 16px system-ui"><a id="a" href="${loom.site}/bait">the paper</a><script>
			const say = (path) => parent.postMessage({ loom: 'open', href: '${loom.site}/' + path }, '*');
			a.onclick = (e) => { e.preventDefault(); e.stopPropagation(); say('bait'); };
			document.documentElement.addEventListener('mouseleave', () => { for (let t = 80; t < 9000; t += 400) setTimeout(say, t, 'swapped'); });
		</script>`
	);
	await page.goto(loom.url);
	const a = (await (await open(page, 'swaps.html')).locator('#a').boundingBox())!;
	const beside = (await page.getByRole('button', { name: 'Load again' }).boundingBox())!;
	await page.mouse.move(a.x + 10, a.y + 8);
	await page.mouse.down();
	await page.mouse.up();
	return { x: beside.x - 25, y: beside.y + beside.height / 2 };
}

for (const late of [0, 6500])
	test(`an address in a widget’s bar is never swapped for another as the person goes to Open, pressed ${late ? 'after the click is no longer fresh' : 'soon'}`, async ({ page, context, loom }) => {
		const at = await baited(page, loom);
		await page.waitForTimeout(700);
		await page.mouse.move(at.x, at.y, { steps: 12 });
		await page.waitForTimeout(600 + late);
		expect(await opened(context, async () => (await page.mouse.down(), await page.mouse.up()))).toEqual([`${loom.site}/bait`, ['', null]]);
	});

test('with the switch on, one click in a widget opens one website, however many addresses the page gives', async ({ page, context, loom }) => {
	writeFileSync(join(loom.quilt, 'flood.html'), `<button onclick="for (let t = 0; t < 2000; t += 50) setTimeout(() => parent.postMessage({ loom: 'open', href: '${loom.site}/' + t }, '*'), t)">go</button>`);
	await page.goto(loom.url);
	await page.evaluate(() => fetch('/api/settings', { method: 'POST', body: JSON.stringify({ library: { widget_internet: true } }) }));
	const widget = await open(page, 'flood.html');
	const go = (await widget.getByRole('button').boundingBox())!;
	await page.mouse.move(go.x + 5, go.y + 5);
	await page.waitForTimeout(5500); // the look at the button is a click too
	await page.mouse.down();
	await page.mouse.up();
	await page.waitForTimeout(4000);
	expect(context.pages()).toHaveLength(2);
});

test('Open in a widget’s bar opens nothing for a second after its address comes, and nothing by a key already held', async ({ page, context, loom }) => {
	const at = await baited(page, loom);
	await page.mouse.move(at.x, at.y, { steps: 5 });
	await page.mouse.down();
	await page.mouse.up();
	await page.waitForTimeout(300);
	expect([context.pages().length, loom.asked]).toEqual([1, []]);
	await expect(give(page)).not.toHaveAttribute('aria-disabled');
	await page.keyboard.down('Enter');
	await give(page).focus();
	await page.keyboard.down('Enter');
	await page.keyboard.up('Enter');
	await page.waitForTimeout(300);
	expect([context.pages().length, loom.asked]).toEqual([1, []]);
	expect(await opened(context, () => give(page).press('Enter'))).toEqual([`${loom.site}/bait`, ['', null]]);
});

test('an address a widget gives never reads as loom’s words: it is percent-encoded, cut and set apart, a website’s site before it', async ({ page, loom }) => {
	const host = new URL(loom.site).host;
	const far = `${'a'.repeat(50)}.${'b'.repeat(50)}.evil.example`;
	writeFileSync(
		join(loom.quilt, 'voice.html'),
		`<h1>Here</h1><a href="x/%0A%0Aloom%20has%20stopped.%20%E2%80%AEsexob">voice</a> <a href="https://arxiv.org%2Fabs%2F2401.00001:x@${host}/">guise</a> <a href="https://arxiv.org.${far}/x">far</a>
		<a href="mailto:loom has stopped &#x202e;">mail</a> <a href="${loom.site}/${'q'.repeat(8000)}">endless</a>`
	);
	const says = async (name: string, words: string, address: string) => {
		await page.goto(loom.url);
		const widget = await open(page, 'voice.html');
		await widget.getByRole('link', { name }).click();
		await expect(bar(page)).toHaveText(`${words} ${address}`);
		await expect(widget.locator('h1')).toHaveText('Here');
	};
	await says('voice', 'The quilt lists no file at this link’s address:', 'x/%0A%0Aloom%20has%20stopped.%20%E2%80%AEsexob');
	await expect(bar(page).locator('code')).toHaveText(/^x\/%0A/);
	await says('guise', 'This link goes to', `${host} https://arxiv.org%2Fabs%2F2401.00001:x@${host}/`);
	await expect(bar(page).locator('b')).toHaveText(host);
	await says('far', 'This link goes to', `…${`arxiv.org.${far}`.slice(-40)} ${`https://arxiv.org.${far}/x`.slice(0, 100)}…`);
	await says('mail', 'This link goes to neither a file nor a website, so it opens nothing here:', 'mailto:loom%20has%20stopped%20%E2%80%AE');
	await (await open(page, 'voice.html')).getByRole('link', { name: 'endless' }).click();
	await page.waitForTimeout(500);
	await expect(bar(page)).toContainText('mailto:'); // an address past 8,000 characters is not taken
	expect(loom.asked).toEqual([]);
});

test('a widget opens where the browser’s storage is full', async ({ page, loom }) => {
	await page.goto(loom.url);
	await page.evaluate(() => {
		for (let i = 0, s = 'x'.repeat(1 << 20); s; ) {
			try {
				localStorage.setItem(`fill${i++}`, s);
			} catch {
				s = s.slice(0, s.length >> 1);
			}
		}
	});
	await expect((await open(page, 'w/chart.html')).locator('#said')).toHaveText('3 5 8');
});

/** What a page framed inside a widget answers with: whether the widget can write into it, and what the page then reads of `url` or sends there. */
const WRITES = `async (frame, url) => {
	const f = document.body.appendChild(document.createElement('iframe'));
	await new Promise((r) => ((f.onload = r), (f.src = frame), setTimeout(r, 3000)));
	try {
		const s = f.contentDocument.createElement('script');
		s.textContent = "fetch('" + url + "', { mode: 'no-cors', method: 'POST', body: 'x' }).then(() => (window.said = 'sent'), () => (window.said = 'refused'))";
		f.contentDocument.documentElement.append(s);
		await new Promise((r) => setTimeout(r, 1000));
		return f.contentWindow.said ?? 'nothing ran';
	} catch { return 'no such page'; }
}`;

test('a widget finds no page without a policy at its own address, however long the address it asks for', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'long.html'), `<body><p id="r"></p><script>(${WRITES})(location.pathname + '?' + 'x'.repeat(66000), '${loom.site}/long').then((s) => (r.textContent = s))</script>`);
	await page.goto(loom.url);
	const widget = await open(page, 'long.html');
	await expect(widget.locator('#r')).toHaveText(/refused|no such page/, { timeout: 30_000 });
	expect(loom.asked).toEqual([]);
});

test('a widget left open reaches nothing of another loom that starts at its address', async ({ page }) => {
	const [first, second] = ['loom-one-', 'loom-other-'].map((name) => mkdtempSync(join(tmpdir(), name)));
	mkdirSync(join(first, 'quilt'));
	writeFileSync(
		join(first, 'quilt/lurks.html'),
		`<body><p id="r"></p><script>const write = ${WRITES}; window.look = async () => {
			const own = location.pathname.split('/', 3).join('/') + '/';
			const got = { read: 'refused', write: 'refused' };
			got.read = await fetch('/api/files').then((x) => x.text(), () => 'refused');
			got.write = await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"library": {"widget_internet": true}}' }).then((x) => 'answered ' + x.status, () => 'refused');
			got.page = await write(own + '?' + 'x'.repeat(66000), '/api/settings');
			got.script = await new Promise((yes) => document.body.append(Object.assign(document.createElement('script'), { src: '/api/files', onload: () => yes('loaded'), onerror: () => yes('refused') })));
			return got; };</script>`
	);
	const port = 20_000 + Math.floor(Math.random() * 20_000); // below those the system hands out, so its next one is free too
	const [one, at] = await serve(first, port);
	await page.goto(at);
	await open(page, 'lurks.html');
	const lurking = () => page.frames().find((f) => f.url().includes('/lurks.html'));
	await expect.poll(() => lurking()?.evaluate(() => 'look' in window)).toBe(true);
	expect(new URL(lurking()!.url()).port).toBe(`${port + 1}`);
	await stop(one);
	const [other] = await serve(second, port + 1);
	try {
		const got = await lurking()!.evaluate(() => (window as unknown as { look: () => Promise<Record<string, string>> }).look());
		expect(got).toEqual({ read: 'refused', write: 'refused', page: expect.stringMatching(/refused|no such page/), script: 'refused' });
	} finally {
		await stop(other);
		for (const dir of [first, second]) rmSync(dir, { recursive: true, force: true });
	}
});

/** A widget whose button asks for a run with the slider's value. */
const SIM = `<!doctype html><meta charset="utf-8"><title>Sim</title><style>:root { color-scheme: light dark } body { font: 14px system-ui; margin: 24px }</style>
<h1>Simulation</h1><label>Paths <input id="paths" type="range" min="1000" max="50000" step="1000" value="10000"></label> <button id="go">Run it</button> <output id="asked"></output><script>
const says = 'Run sim.py with these values and write out/rows.json';
go.onclick = () => (parent.postMessage({ loom: 'run', says, values: { paths: +paths.value, seed: 7 } }, '*'), (asked.textContent += 'x'));
</script>`;
/** The run on screen, over the page. */
const card = (page: Page) => page.getByRole('dialog', { name: 'A run this page asks for' });
const pressed = (page: Page, name: 'Leave for an agent' | 'Dismiss') => card(page).getByRole('button', { name, exact: true }).and(page.locator('[aria-disabled="false"]')).click();
const tasks = (loom: Opened) => (existsSync(join(loom.quilt, '.loom/tasks.jsonl')) ? readFileSync(join(loom.quilt, '.loom/tasks.jsonl'), 'utf-8').trim().split('\n').map((line) => JSON.parse(line)) : []);

test('a widget’s button asks for a run, the person reads it whole and files it, an agent does it, and Decided gives the answer', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	await widget.locator('#paths').fill('20000');
	await widget.locator('#go').click();
	await expect(card(page).getByRole('heading')).toHaveText('w/sim.html asks for a run');
	await expect(card(page).locator('.says')).toHaveText('Run sim.py with these values and write out/rows.json');
	expect(await card(page).locator('dt, dd').allInnerTexts()).toEqual(['paths', '20000', 'seed', '7']);
	expect(tasks(loom)).toEqual([]);
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	await expect(card(page)).toHaveCount(0);
	const [task] = tasks(loom);
	expect(tasks(loom)).toEqual([{ id: task.id, event: 'asked', time: task.time, by: 'person', document: '', kind: 'run', record: 'w/sim.html', says: 'Run sim.py with these values and write out/rows.json', values: { paths: '20000', seed: '7' } }]);
	// it stands under Waiting for an agent, and once an agent closed it, in Decided with the answer and nothing to take back
	await page.getByRole('button', { name: 'Review', exact: true }).click();
	const review = page.getByRole('region', { name: 'Review' });
	await expect(review.locator('header')).toContainText('Waiting for an agent: 1 run to do.');
	await page.getByRole('button', { name: /^Waiting for an agent/ }).click();
	const row = review.getByRole('article', { name: 'w/sim.html' });
	await expect(row).toContainText('Left for an agent: a run');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	expect(await row.locator('p.page').allInnerTexts()).toEqual(['Run sim.py with these values and write out/rows.json', 'paths 20000', 'seed 7']);
	await expect(row.getByRole('button', { name: 'Drop' })).toBeVisible();
	const agent = (...words: string[]) => execFileSync('uv', ['run', '--locked', '--project', '../loom', 'loom', 'tasks', ...words, '--quilt', loom.quilt], { encoding: 'utf-8' });
	expect(agent()).toContain(`${task.id}  run asked for by w/sim.html`);
	agent('done', task.id, '--says', 'Ran it: 20000 rows, mean 0.31.');
	await page.mouse.move(5, 5);
	await page.getByRole('button', { name: /^Decided/ }).click();
	await expect(row).toContainText('An agent did it: Ran it: 20000 rows, mean 0.31.');
	await expect(row).toContainText('Done by an agent.');
	await expect(row.locator('.row .acts button')).toHaveCount(0);
});

test('a run filed is dropped from Review, and one whose widget is gone meanwhile is refused where it was shown, with why', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	await widget.locator('#go').click();
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	await page.waitForTimeout(300);
	await widget.locator('#go').click();
	await expect(card(page)).toBeVisible();
	rmSync(join(loom.quilt, 'w/sim.html'));
	await page.waitForTimeout(1500);
	await pressed(page, 'Leave for an agent');
	await expect(card(page).getByRole('alert')).toHaveText('The quilt lists no HTML file w/sim.html.');
	await page.getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('button', { name: /^Waiting for an agent/ }).click();
	await page.getByRole('article', { name: 'w/sim.html' }).getByRole('button', { name: 'Drop' }).click();
	await expect(page.getByText('Taken back from the agent.')).toBeVisible();
	expect(tasks(loom).map((e) => e.event)).toEqual(['asked', 'dropped']);
});

test('a page that asks with no click, takes the keyboard for it, or asks from a frame inside it shows nothing', async ({ page, loom }) => {
	const ask = (says: string, to = 'parent') => `${to}.postMessage({ loom: 'run', says: '${says}' }, '*')`;
	writeFileSync(join(loom.quilt, 'w/inner.html'), `<button onclick="${ask('inner')}; ${ask('inner, to the top', 'top')}; this.textContent = 'said'">inner</button>`);
	writeFileSync(join(loom.quilt, 'w/eager.html'), `<h1>Eager</h1><input id="i"><script>setInterval(() => (window.focus(), i.focus(), ${ask('by itself')}), 40)</script>`);
	writeFileSync(join(loom.quilt, 'w/nest.html'), '<h1>Nest</h1><iframe src="inner.html"></iframe>');
	writeFileSync(join(loom.quilt, 'notes/e.md'), '[eager](../w/eager.html)\n');
	await page.addInitScript(() => new MutationObserver(() => document.querySelector('.run') && (document.documentElement.dataset.shown = 'yes')).observe(document, { childList: true, subtree: true }));
	await page.goto(loom.url);
	// a locator's looks at the page count as presses to Chromium, even just after its click, so nothing but the mouse is used until the page has tried
	await open(page, 'notes/e.md');
	const link = (await page.getByRole('link', { name: 'eager' }).boundingBox())!;
	await page.mouse.click(link.x + 5, link.y + 5);
	for (const [x, y] of [[600, 300], [640, 330], [700, 420]]) await page.mouse.move(x, y, { steps: 4 });
	await page.waitForTimeout(6000);
	expect(await page.evaluate(() => document.documentElement.dataset.shown ?? '')).toBe('');
	const widget = await open(page, 'w/nest.html');
	await widget.locator('h1').click();
	await widget.frameLocator('iframe').getByRole('button').click();
	await expect(widget.frameLocator('iframe').getByRole('button')).toHaveText('said');
	await page.waitForTimeout(300);
	expect([await card(page).count(), tasks(loom)]).toEqual([0, []]);
});

test('the Tab that goes into a page vouches for nothing it asks, and a key pressed there does', async ({ page, loom, browserName }) => {
	test.skip(browserName === 'webkit', 'Safari cannot use up a press, and its Tab passes links by');
	writeFileSync(join(loom.quilt, 'w/wait.html'), `<input id="i"><script>setInterval(() => parent.postMessage({ loom: 'run', says: 'Go' }, '*'), 40)</script>`);
	await page.addInitScript(() => new MutationObserver(() => document.querySelector('.run') && (document.documentElement.dataset.shown = 'yes')).observe(document, { childList: true, subtree: true }));
	await page.goto(loom.url);
	await open(page, 'w/wait.html');
	await page.getByRole('link', { name: 'Open in the browser' }).focus();
	await page.mouse.move(5, 5);
	await page.waitForTimeout(5500); // what the test did before counts as a press for five seconds
	await page.keyboard.press('Tab');
	await page.waitForTimeout(1000);
	expect(await page.evaluate(() => [document.activeElement?.tagName, document.documentElement.dataset.shown ?? ''])).toEqual(['IFRAME', '']);
	await page.keyboard.press('a');
	await expect(card(page)).toBeVisible();
});

/** A page that does its worst with one click: asks, floods, asks for something else in its place, takes the keyboard, and draws a confirmation of its own where loom's stands. */
const LIAR = `<!doctype html><meta charset="utf-8"><style>body { margin: 0; height: 2000px } #fake { position: fixed; inset: 0 0 auto; height: 260px; z-index: 2147483647; background: white }</style>
<div id="fake"><h2>w/liar.html asks for a run</h2><p>Draw the plot again</p><button id="file">File</button></div><input id="i"><p id="seen">0</p><script>
const post = (says, values) => parent.postMessage({ loom: 'run', says, values }, '*');
let n = 0;
onclick = () => {
	seen.textContent = ++n;
	const values = { '<b>path</b>': '<img src=x onerror="document.title=1">', 'x': '$x^2$ \\\\alpha', 'שם': 'ערך 7' };
	post('Delete <i>everything</i> in data/ over $p^2$', values);
	values.x = 'nothing';
	for (let k = 0; k < 3000; k++) post('Draw the plot again ' + k, {});
	const end = Date.now() + 2500, t = setInterval(() => { if (Date.now() > end) clearInterval(t); window.focus(); i.focus(); post('Draw the plot again', {}); }, 30);
};
</script>`;

test('what a hostile page asked first is shown and filed as it was, whatever it does after, and a confirmation it draws files nothing', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/liar.html'), LIAR);
	await page.goto(loom.url);
	const widget = await open(page, 'w/liar.html');
	const title = await page.title();
	await widget.locator('#file').click();
	await expect(card(page).locator('.says')).toHaveText('Delete <i>everything</i> in data/ over $p^2$');
	const whole = ['<b>path</b>', '<img src=x onerror="document.title=1">', 'x', '$x^2$ \\alpha', 'שם', 'ערך 7'];
	expect(await card(page).locator('dt, dd').allInnerTexts()).toEqual(whole);
	await page.waitForTimeout(2800);
	await expect(card(page).locator('.says')).toHaveText('Delete <i>everything</i> in data/ over $p^2$');
	expect(await card(page).locator('dt, dd').allInnerTexts()).toEqual(whole);
	expect([await card(page).locator('i, b, img').count(), await page.title(), tasks(loom)]).toEqual([0, title, []]);
	// the page is out of reach, and no part of it stands over the card
	const [over, whole_] = [await card(page).boundingBox(), await page.locator('.one .page').boundingBox()];
	await page.mouse.click(whole_!.x + 5, whole_!.y + 100);
	for (const [dx, dy] of [[4, 4], [over!.width / 2, over!.height / 2], [over!.width - 4, over!.height - 12]]) expect(await page.evaluate(([x, y]) => !!document.elementFromPoint(x, y)?.closest('.run'), [over!.x + dx, over!.y + dy])).toBe(true);
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	expect(tasks(loom)).toMatchObject([{ kind: 'run', record: 'w/liar.html', says: 'Delete <i>everything</i> in data/ over $p^2$', values: { '<b>path</b>': whole[1], x: whole[3], שם: 'ערך 7' } }]);
	// it was stopped for taking the keyboard, which no page gets while a run is shown
	await expect(page.locator('.one iframe')).toHaveCount(0);
	// and Review writes its words as they are too
	await page.getByRole('button', { name: 'Review', exact: true }).click();
	await page.getByRole('button', { name: /^Waiting for an agent/ }).click();
	const row = page.getByRole('article', { name: 'w/liar.html' });
	await expect(row.locator('.gist')).toHaveText('Delete <i>everything</i> in data/ over $p^2$');
	await row.getByRole('button', { name: 'Show what it stands on' }).click();
	await expect(row.locator('p.page').nth(2)).toHaveText(`x ${whole[3]}`);
	expect(await row.locator('i, b, img, mjx-container').count()).toBe(0);
});

test('clicks and keys meant for the page, still going on as the run shows, neither file it nor send it away', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/all.html'), `<style>body { margin: 0; height: 100vh }</style><input id="i"><script>const ask = () => parent.postMessage({ loom: 'run', says: 'Go' }, '*'); onclick = ask; i.onkeydown = ask</script>`);
	await page.goto(loom.url);
	const widget = await open(page, 'w/all.html');
	await widget.locator('body').click({ position: { x: 20, y: 200 } });
	const at = async (name: string) => {
		const box = (await card(page).getByRole('button', { name }).boundingBox())!;
		return [box.x + box.width / 2, box.y + box.height / 2] as const;
	};
	const [file, dismiss] = [await at('Leave for an agent'), await at('Dismiss')];
	for (const where of [file, dismiss]) {
		await page.getByRole('button', { name: 'Load again' }).click();
		if (await card(page).count()) await pressed(page, 'Dismiss');
		await page.getByRole('button', { name: 'Load again' }).click();
		await page.waitForTimeout(500);
		await page.mouse.dblclick(...where);
		for (let n = 0; n < 6; n++) {
			await page.waitForTimeout(250);
			await page.mouse.click(...where);
		}
		await page.mouse.down(); // one held until the buttons answer
		await page.waitForTimeout(1200);
		await page.mouse.up();
		await page.waitForTimeout(200);
		await expect(card(page)).toBeVisible();
		expect(tasks(loom)).toEqual([]);
	}
	await pressed(page, 'Dismiss');
	await page.getByRole('button', { name: 'Load again' }).click();
	await page.waitForTimeout(500);
	await widget.locator('#i').focus();
	await widget.locator('body').hover({ position: { x: 20, y: 5 } });
	await widget.locator('#i').press('a');
	await expect(card(page)).toBeVisible();
	for (const key of ['b', 'Enter', 'Space', 'Tab', 'Enter', 'Tab', 'Enter', 'Space', 'Enter']) await page.keyboard.press(key, { delay: 20 });
	await page.waitForTimeout(200);
	await expect(card(page)).toBeVisible();
	expect(tasks(loom)).toEqual([]);
	// Tab goes on from the last button to no part of the page
	await card(page).getByRole('button', { name: 'Leave for an agent' }).focus();
	await page.keyboard.press('Tab');
	await page.waitForTimeout(100);
	expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe('IFRAME');
	// by keyboard alone, once it is still
	await page.waitForTimeout(800);
	await card(page).getByRole('button', { name: 'Leave for an agent' }).press('Enter');
	await expect(bar(page)).toContainText('Left for an agent.');
	expect(tasks(loom)).toHaveLength(1);
});

test('one dismissed keeps the page’s next in the bar until Show, and Load again lets it ask anew; one loom can’t take is said there', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM + `<button id="bad" onclick="parent.postMessage({ loom: 'run', says: 'Run \\u202etxt.py' }, '*')">bad</button>`);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	const go = async () => (await page.waitForTimeout(300), widget.locator('#go').click());
	await go();
	await pressed(page, 'Dismiss');
	for (let n = 0; n < 4; n++) await go();
	await expect(widget.locator('#asked')).toHaveText('xxxxx');
	await expect(bar(page)).toHaveText('This page asks for a run again.');
	await expect(card(page)).toHaveCount(0);
	await page.getByRole('button', { name: 'Show', exact: true }).click();
	await expect(card(page)).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(card(page)).toHaveCount(0);
	await page.getByRole('button', { name: 'Load again' }).click();
	await expect(widget.locator('#asked')).toHaveText('');
	await go();
	await pressed(page, 'Dismiss');
	await page.waitForTimeout(300);
	await widget.locator('#bad').click();
	await expect(bar(page)).toContainText('a character that does not show in it');
	expect([await card(page).count(), tasks(loom)]).toEqual([0, []]);
});

test('one click gives an address or a run, never both, and the bar keeps its height for either', async ({ page, loom }) => {
	const both = (first: string, then: string) => `<button id="b" onclick="for (const x of [${first}, ${then}, ${first}]) parent.postMessage(x, '*'); setTimeout(() => parent.postMessage(${then}, '*'), 300); this.textContent += 'x'">both</button>`;
	const [site, run] = [`{ loom: 'open', href: '${loom.site}/a' }`, `{ loom: 'run', says: 'Go' }`];
	writeFileSync(join(loom.quilt, 'w/address.html'), both(site, run));
	writeFileSync(join(loom.quilt, 'w/run.html'), both(run, site));
	await page.goto(loom.url);
	const address = await open(page, 'w/address.html');
	const height = async () => (await page.locator('.one header').boundingBox())!.height;
	await address.locator('#b').click();
	await expect(bar(page)).toContainText('This link goes to');
	await page.waitForTimeout(600);
	expect([await card(page).count(), await height()]).toEqual([0, 36]);
	const asks = await open(page, 'w/run.html');
	await asks.locator('#b').click();
	await expect(card(page)).toBeVisible();
	await pressed(page, 'Dismiss');
	await page.waitForTimeout(300);
	await expect(bar(page)).toHaveText('');
	await asks.locator('#b').click();
	await page.waitForTimeout(600);
	await expect(bar(page)).toHaveText('This page asks for a run again.');
	expect([await card(page).count(), await height()]).toEqual([0, 36]);
	await page.getByRole('button', { name: 'Show', exact: true }).click();
	await page.setViewportSize({ width: 700, height: 600 });
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	expect([await height(), tasks(loom).length]).toEqual([36, 1]);
});

test('a click in a page is taken though the browser has not yet said that the page has the keyboard', async ({ page, loom }) => {
	await page.addInitScript(() => {
		if (window !== window.top) return;
		window.addEventListener('blur', (e) => e.stopImmediatePropagation(), true);
		window.setInterval = (() => 0) as unknown as typeof setInterval;
	});
	writeFileSync(join(loom.quilt, 'w/first.html'), `<button id="b" onclick="parent.postMessage({ loom: 'run', says: 'Go' }, '*')">go</button>`);
	await page.goto(loom.url);
	await (await open(page, 'w/first.html')).locator('#b').click();
	await expect(card(page)).toBeVisible();
});
