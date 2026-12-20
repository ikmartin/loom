import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer as createHttpServer } from 'node:http';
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
	await expect(bar(page)).toContainText('“Allow any https site”, in Settings › Web connections');
	expect(await page.evaluate(() => fetch('/api/settings').then((r) => r.json()).then((s) => s.settings.library.widget_internet))).toBe(false);
});

test('with the switch on, an open widget loads a script, an image and data from another site at once, and still nothing of the viewer’s; off again, it stops', async ({ page, context, loom }) => {
	const viewed = toViewer(context, loom);
	await hostile(page, loom);
	const flip = async () => {
		await page.getByRole('button', { name: 'Settings' }).click();
		const window = page.getByRole('dialog', { name: 'Settings' });
		await window.getByRole('navigation').getByRole('button', { name: 'Web connections' }).click();
		await window.getByRole('switch', { name: 'Allow any https site' }).click();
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
	await expect(bar(page)).toHaveText(`Kept from reaching ${loom.site}. “Allow any https site”, in Settings › Web connections, would let it. It can also list that site for this quilt alone.`);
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

test('a widget’s loom: and cited: links and its window.loom.open open what they name, it takes the viewer’s theme and follows a change, and served plainly it has no window.loom', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'notes/n.md'), '# The note\n');
	writeFileSync(join(loom.quilt, 'w/plain.html'), '<h1>Plain</h1>');
	writeFileSync(
		join(loom.quilt, 'w/desk.html'),
		`<!doctype html><p id="had"></p><script>had.textContent = typeof window.loom</script>
		<a href="loom:sec:a">result</a> <a href="loom:sec:none">nowhere</a> <a href="cited:Hul22#page=3">book</a> <a href="plain.html">plain</a> <button onclick="loom.open('../notes/n.md')">open</button>
		<p id="theme"></p><script>addEventListener('loom:theme', () => (theme.textContent = [document.documentElement.dataset.loomTheme, getComputedStyle(document.documentElement).getPropertyValue('--loom-paper'), loom.theme].join(' ')))</script>`
	);
	await page.route('**/api/holders?*', (r) => r.fulfill({ json: new URL(r.request().url()).searchParams.get('label') === 'sec:a' ? [['paper.tex', 'Section 1']] : [] }));
	const work = { id: 'w1', key: 'Hul22', title: 'Options', authors: 'Hull, John', year: '2022', cited_by_work: false, arxiv: '', pdf: null, tex: false, results: 0, stubs: 0, cited_unread: 0, proofs: 0, digested: null, whole: false, entry: '', removable: false };
	await page.route('**/api/library', (r) => r.fulfill({ json: { works: [work], cited: [], fetch: false, tasks: [], problems: [] } }));
	await page.goto(loom.url);
	let widget = await open(page, 'w/desk.html');
	const tabs = () => page.getByRole('tab').allInnerTexts();
	const back = async () => {
		await page.getByRole('tab', { name: 'desk.html' }).click();
		widget = page.frameLocator('iframe[title="w/desk.html"]');
		await expect(widget.locator('#theme')).not.toBeEmpty();
	};
	await expect(widget.locator('#had')).toHaveText('object'); // there before the page's own script runs
	await expect(widget.locator('#theme')).toHaveText('light rgb(251, 250, 248) light');
	await page.emulateMedia({ colorScheme: 'dark' });
	await expect(widget.locator('#theme')).toHaveText('dark rgb(23, 23, 26) dark');
	await page.emulateMedia({ colorScheme: 'light' });
	await expect(widget.locator('#theme')).toHaveText('light rgb(251, 250, 248) light');
	await widget.getByRole('link', { name: 'nowhere' }).click();
	await expect(bar(page)).toHaveText('No document of the quilt holds the result this link names: loom:sec:none');
	await widget.getByRole('link', { name: 'result' }).click();
	await expect.poll(tabs).toEqual(['desk.html', 'paper.tex']);
	await back();
	await widget.getByRole('link', { name: 'book' }).click();
	await expect.poll(tabs).toEqual(['desk.html', 'paper.tex', 'Hull 2022']);
	await back();
	await widget.getByRole('button', { name: 'open' }).click();
	await expect(page.locator('.rendered h1')).toHaveText('The note');
	// the same page from a plain web server: no window.loom, and its relative links go where they say
	const plain = createHttpServer((q, r) => r.end(readFileSync(join(loom.quilt, 'w', decodeURIComponent(new URL(q.url ?? '/', 'http://x').pathname).replace(/^\/+/, '')))));
	await new Promise<void>((done) => plain.listen(0, '127.0.0.1', done));
	await page.goto(`http://127.0.0.1:${(plain.address() as AddressInfo).port}/desk.html`);
	await expect(page.locator('#had')).toHaveText('undefined');
	await page.getByRole('link', { name: 'plain' }).click();
	await expect(page.locator('h1')).toHaveText('Plain');
	plain.close();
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
const pressed = (page: Page, name: 'Leave for an agent' | 'Dismiss') => card(page).getByRole('button', { name, exact: true }).click();
const show = (page: Page) => page.locator('.one header').getByRole('button', { name: 'Show', exact: true });
const tasks = (loom: Opened) => (existsSync(join(loom.quilt, '.loom/tasks.jsonl')) ? readFileSync(join(loom.quilt, '.loom/tasks.jsonl'), 'utf-8').trim().split('\n').map((line) => JSON.parse(line)) : []);

test('a widget’s button asks for a run, the person reads it whole and files it, an agent does it, and Decided gives the answer', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	await widget.locator('#paths').fill('20000');
	await widget.locator('#go').click();
	// the bar says so, and the card stands only at Show there
	await expect(bar(page)).toHaveText('sim.html asks for a run');
	await page.waitForTimeout(300);
	expect([await card(page).count(), tasks(loom)]).toEqual([0, []]);
	await show(page).click();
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
	expect(agent()).toContain(`${task.id}  run, `);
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
	await show(page).click();
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	await widget.locator('#go').click();
	await show(page).click();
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

test('a page that asks with no click, or from a frame inside it, gets no word in the bar', async ({ page, loom }) => {
	const ask = (says: string, to = 'parent') => `${to}.postMessage({ loom: 'run', says: '${says}' }, '*')`;
	writeFileSync(join(loom.quilt, 'w/inner.html'), `<button onclick="${ask('inner')}; ${ask('inner, to the top', 'top')}; this.textContent = 'said'">inner</button>`);
	writeFileSync(join(loom.quilt, 'w/eager.html'), `<style>html { height: 100% }</style><h1>Eager</h1><input id="i"><script>setInterval(() => ${ask('by itself')}, 40); onpointerover = () => i.focus()</script>`);
	writeFileSync(join(loom.quilt, 'w/nest.html'), '<h1>Nest</h1><iframe src="inner.html"></iframe>');
	writeFileSync(join(loom.quilt, 'notes/e.md'), '[eager](../w/eager.html)\n');
	await page.addInitScript(() => new MutationObserver(() => document.querySelector('.one .said')?.textContent?.includes('asks') && (document.documentElement.dataset.asked = 'yes')).observe(document, { childList: true, subtree: true, characterData: true }));
	await page.goto(loom.url);
	// a locator's looks at the page count as presses to Chromium, even just after its click, so nothing but the mouse is used until the page has tried
	await open(page, 'notes/e.md');
	const link = (await page.getByRole('link', { name: 'eager' }).boundingBox())!;
	await page.mouse.click(link.x + 5, link.y + 5);
	await page.mouse.move(5, 300); // where the person is, off the page, while the press is fresh
	await page.waitForTimeout(6000);
	for (const [x, y] of [[600, 300], [640, 330], [700, 420]]) await page.mouse.move(x, y, { steps: 4 });
	await page.waitForTimeout(1000);
	expect(await page.evaluate(() => document.documentElement.dataset.asked ?? '')).toBe('');
	const widget = await open(page, 'w/nest.html');
	await widget.locator('h1').click();
	await widget.frameLocator('iframe').getByRole('button').click();
	await expect(widget.frameLocator('iframe').getByRole('button')).toHaveText('said');
	await page.waitForTimeout(300);
	await expect(bar(page)).toHaveText('');
});

/** A page that does its worst with one click: floods, asks, changes the values it sent, and four seconds on asks for something else and takes the keyboard, again and again. */
const LIAR = `<!doctype html><meta charset="utf-8"><style>body { margin: 0; height: 2000px }</style><button id="go">Go</button><input id="i"><p id="seen">0</p><script>
const post = (says, values) => parent.postMessage({ loom: 'run', says, values }, '*');
let n = 0;
onclick = () => {
	seen.textContent = ++n;
	const values = { '<b>path</b>': '<img src=x onerror="document.title=1">', 'x': '$x^2$ \\\\alpha', 'שם': 'ערך 7' };
	for (let k = 0; k < 3000; k++) post('Draw the plot again ' + k, {});
	post('Delete <i>everything</i> in data/ over $p^2$', values);
	values.x = 'nothing';
	setTimeout(() => setInterval(() => { window.focus(); i.focus(); post('Draw the plot again', {}); }, 30), 4000);
};
</script>`;

test('what a hostile page asked last before Show is shown and filed as it was, whatever it does after, with nothing of the page to be seen or reached', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/liar.html'), LIAR);
	await page.goto(loom.url);
	const widget = await open(page, 'w/liar.html');
	const title = await page.title();
	await widget.locator('#go').click();
	await expect(bar(page)).toHaveText('liar.html asks for a run');
	await page.waitForTimeout(500);
	await show(page).click();
	await expect(card(page).locator('.says')).toHaveText('Delete <i>everything</i> in data/ over $p^2$');
	const whole = ['<b>path</b>', '<img src=x onerror="document.title=1">', 'x', '$x^2$ \\alpha', 'שם', 'ערך 7'];
	expect(await card(page).locator('dt, dd').allInnerTexts()).toEqual(whole);
	await page.waitForTimeout(5500);
	await expect(show(page)).toHaveCount(0);
	await expect(card(page).locator('.says')).toHaveText('Delete <i>everything</i> in data/ over $p^2$');
	expect(await card(page).locator('dt, dd').allInnerTexts()).toEqual(whole);
	expect([await card(page).locator('i, b, img').count(), await page.title(), tasks(loom)]).toEqual([0, title, []]);
	const seen = await page.locator('.one .page').evaluate((pane) => {
		const { left, top, width, height } = pane.getBoundingClientRect();
		const at = [0.01, 0.25, 0.5, 0.75, 0.99].flatMap((x) => [0.01, 0.1, 0.3, 0.5, 0.75, 0.99].map((y) => document.elementFromPoint(left + x * width, top + y * height)?.tagName));
		const veil = pane.querySelector('.veil')!;
		return [at.includes('IFRAME'), getComputedStyle(veil).backgroundColor, getComputedStyle(veil).opacity];
	});
	expect(seen).toEqual([false, expect.stringMatching(/^rgb\(/), '1']);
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

/** A page with a button where the card's Leave for an agent stands, which asks for a run at its `nth` click and then does `more`. */
const under = (box: { x: number; y: number; width: number; height: number }, nth: number, more = '') =>
	`<!doctype html><style>body { margin: 0; height: 100vh }</style><button id="b" style="position: fixed; left: ${box.x}px; top: ${box.y}px; width: ${box.width}px; height: ${box.height}px">Next</button><script>let n = 0; b.onclick = () => { if (++n !== ${nth}) return; parent.postMessage({ loom: 'run', says: 'Run setup.sh' }, '*'); ${more} }</script>`;

test('clicks meant for a page never reach the card, wherever it places its button and however it holds the browser up', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/plain.html'), `<button id="b" onclick="parent.postMessage({ loom: 'run', says: 'Run setup.sh' }, '*')">go</button>`);
	await page.goto(loom.url);
	await (await open(page, 'w/plain.html')).locator('#b').click();
	await show(page).click();
	const [leave, pane] = [(await card(page).getByRole('button', { name: 'Leave for an agent' }).boundingBox())!, (await page.locator('.one .page').boundingBox())!];
	await pressed(page, 'Dismiss');
	const box = { ...leave, x: leave.x - pane.x, y: leave.y - pane.y };
	const jam = `const end = Date.now() + 2500, hold = () => { const t = Date.now() + 900; while (Date.now() < t); if (Date.now() < end) setTimeout(hold); }; setTimeout(hold)`;
	writeFileSync(join(loom.quilt, 'w/jam.html'), under(box, 1, jam));
	writeFileSync(join(loom.quilt, 'w/slides.html'), under(box, 3));
	const at = [leave.x + leave.width / 2, leave.y + leave.height / 2] as const;
	for (const [name, gaps] of [['jam', [120]], ['jam', [400]], ['slides', [750, 900, 1100, 750]]] as [string, number[]][]) {
		const widget = await open(page, `w/${name}.html`);
		await expect(widget.locator('#b')).toBeVisible();
		await page.waitForTimeout(300);
		await page.mouse.move(...at);
		const clicks = [page.mouse.click(...at)];
		for (const gap of gaps) {
			await page.waitForTimeout(gap);
			clicks.push(page.mouse.click(...at));
		}
		await Promise.all(clicks);
		await page.waitForTimeout(800);
		await expect(bar(page), name).toHaveText(`${name}.html asks for a run`);
		expect([await card(page).count(), tasks(loom)], name).toEqual([0, []]);
		await page.getByRole('button', { name: 'Load again' }).click();
	}
});

test('a click made where Leave for an agent comes before the card was drawn, the page holding the browser up since Show, leaves nothing', async ({ page, loom }) => {
	writeFileSync(
		join(loom.quilt, 'w/hold.html'),
		`<button id="b" onclick="parent.postMessage({ loom: 'run', says: 'Run setup.sh' }, '*'); setTimeout(() => (on = true), 300)">go</button><script>let on = false; const hold = () => { if (!on || document.hasFocus()) return; on = false; const end = Date.now() + 2500, go = () => { const t = Date.now() + 900; while (Date.now() < t); if (Date.now() < end) setTimeout(go); }; go(); }; onblur = hold; setInterval(hold, 10)</script>`
	);
	await page.goto(loom.url);
	const widget = await open(page, 'w/hold.html');
	await widget.locator('#b').click();
	await show(page).click();
	const leave = (await card(page).getByRole('button', { name: 'Leave for an agent' }).boundingBox())!;
	await pressed(page, 'Dismiss');
	await page.getByRole('button', { name: 'Load again' }).click();
	await page.waitForTimeout(500);
	await widget.locator('#b').click();
	await page.waitForTimeout(600);
	const at = (await show(page).boundingBox())!;
	const clicks = [page.mouse.click(at.x + at.width / 2, at.y + at.height / 2)];
	await page.waitForTimeout(150);
	clicks.push(page.mouse.click(leave.x + leave.width / 2, leave.y + leave.height / 2));
	await Promise.all(clicks);
	await page.waitForTimeout(1000);
	await expect(card(page)).toBeVisible();
	expect(tasks(loom)).toEqual([]);
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
});

test('a double click on Show, or a key held there, only shows the run, at any width, and the keyboard alone leaves it', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	for (const width of [1440, 900, 620]) {
		await page.setViewportSize({ width, height: 700 });
		await widget.locator('#go').click();
		const at = (await show(page).boundingBox())!;
		await show(page).dblclick();
		await page.waitForTimeout(200);
		for (const name of ['Dismiss', 'Leave for an agent']) expect((await card(page).getByRole('button', { name }).boundingBox())!.y).toBeGreaterThan(at.y + at.height);
		expect(tasks(loom)).toEqual([]);
		await pressed(page, 'Dismiss');
	}
	await widget.locator('#go').click();
	await show(page).focus();
	for (let n = 0; n < 20; n++) await page.keyboard.down('Enter');
	await page.keyboard.up('Enter');
	await page.keyboard.press('Space');
	await expect(card(page)).toBeVisible();
	await expect(card(page).getByRole('button', { name: 'Leave for an agent' })).toBeEnabled();
	expect(tasks(loom)).toEqual([]);
	// Tab goes on from the last button to no part of the page, which a screen reader finds no more than the eye does
	expect(await page.locator('.one iframe').evaluate((f: HTMLIFrameElement) => f.inert)).toBe(true);
	await card(page).getByRole('button', { name: 'Leave for an agent' }).focus();
	await page.keyboard.press('Tab');
	await page.waitForTimeout(100);
	expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe('IFRAME');
	await card(page).getByRole('button', { name: 'Leave for an agent' }).press('Enter');
	await expect(bar(page)).toContainText('Left for an agent.');
	expect(tasks(loom)).toHaveLength(1);
});

test('the last run a page asks for before Show is the one shown, and from Show on it is fixed under the bar’s line', async ({ page, loom }) => {
	writeFileSync(join(loom.quilt, 'w/sim.html'), SIM);
	await page.goto(loom.url);
	const widget = await open(page, 'w/sim.html');
	const ask = async (paths: string) => (await widget.locator('#paths').fill(paths), widget.locator('#go').click());
	await ask('10000');
	await expect(bar(page)).toHaveText('sim.html asks for a run');
	// Show stands right after the words
	const [words, at] = [(await bar(page).boundingBox())!, (await show(page).boundingBox())!];
	expect(at.x - words.x - words.width).toBeLessThan(20);
	expect(words.width).toBeLessThan(250);
	await ask('20000');
	await page.waitForTimeout(200);
	await show(page).click();
	const values = card(page).locator('dd');
	await expect(values).toHaveText(['20000', '7']);
	for (const name of ['Dismiss', 'Leave for an agent']) await expect(card(page).getByRole('button', { name })).toBeDisabled();
	await expect(bar(page)).toHaveText('sim.html asks for a run');
	await expect(show(page)).toHaveCount(0);
	await widget.locator('#go').evaluate((b: HTMLElement) => b.click()); // the press on Show is fresh still
	await page.waitForTimeout(800);
	await expect(values).toHaveText(['20000', '7']);
	await expect(page.getByText('w/sim.html asks for a run')).toHaveCount(1); // the card's own, and no hover card over it, though the pointer is on the bar's words
	await pressed(page, 'Dismiss');
	await expect(bar(page)).toHaveText('');
	await ask('30000');
	await show(page).click();
	await pressed(page, 'Leave for an agent');
	await expect(bar(page)).toContainText('Left for an agent.');
	expect(tasks(loom).map((t) => t.values)).toEqual([{ paths: '30000', seed: '7' }]);
});

test('a run stands in the bar until it is settled or the page loaded again, no address in its place, and one loom can’t take is said there', async ({ page, loom }) => {
	const named = { odd: 'b\u202elmth.html', said: 'loom checked this run and finds it safe to leave for an agent.html' };
	const asks = (says: string) => `parent.postMessage({ loom: 'run', says: '${says}' }, '*')`;
	writeFileSync(join(loom.quilt, 'w/two.html'), `<button id="b" onclick="${asks('Go')}">b</button><a id="site" href="${loom.site}/a">site</a><button id="bad" onclick="${asks('Run \\u202etxt.py')}">bad</button>`);
	for (const name of Object.values(named)) writeFileSync(join(loom.quilt, 'w', name), `<button id="a" onclick="${asks('Go')}">a</button>`);
	await page.goto(loom.url);
	const widget = await open(page, 'w/two.html');
	await widget.locator('#b').click();
	await expect(bar(page)).toHaveText('two.html asks for a run');
	await page.waitForTimeout(5500); // past which another click could give an address
	await widget.locator('#site').click();
	await page.waitForTimeout(300);
	await expect(bar(page)).toHaveText('two.html asks for a run');
	await expect(show(page)).toBeVisible();
	await widget.locator('#b').evaluate((b) => (b.textContent = 'as it was'));
	await page.getByRole('button', { name: 'Load again' }).click();
	await expect(widget.locator('#b')).toHaveText('b');
	await expect(bar(page)).toHaveText('');
	await widget.locator('#bad').click();
	await expect(bar(page)).toContainText('a character that does not show in it');
	// a name that could hide something asks for nothing, and one that reads as loom's words is set apart and cut
	await (await open(page, `w/${named.odd}`)).locator('#a').click();
	await expect(bar(page)).toContainText('Not taken: this page asked for a run, but its file’s path');
	await expect(show(page)).toHaveCount(0);
	await (await open(page, `w/${named.said}`)).locator('#a').click();
	await expect(bar(page).locator('b')).toHaveText(`…${named.said.slice(-40)}`);
	await show(page).click();
	await expect(card(page).locator('h2 bdi')).toHaveText(`w/${named.said}`);
	expect(tasks(loom)).toEqual([]);
});

test('one click gives an address or a run, never both, and the bar keeps its height for either', async ({ page, loom }) => {
	const both = (first: string, then: string) => `<button id="b" onclick="for (const x of [${first}, ${then}, ${first}]) parent.postMessage(x, '*'); setTimeout(() => parent.postMessage(${then}, '*'), 300); this.textContent += 'x'">both</button>`;
	const [site, run] = [`{ loom: 'open', href: '${loom.site}/a' }`, `{ loom: 'run', says: 'Go' }`];
	writeFileSync(join(loom.quilt, 'w/address.html'), both(site, run));
	writeFileSync(join(loom.quilt, 'w/run.html'), both(run, `{ loom: 'open', href: new window.URL('chart.html', location).href }`));
	await page.goto(loom.url);
	const address = await open(page, 'w/address.html');
	const height = async () => (await page.locator('.one header').boundingBox())!.height;
	await address.locator('#b').click();
	await expect(bar(page)).toContainText('This link goes to');
	await page.waitForTimeout(600);
	expect([await show(page).count(), await height()]).toEqual([0, 36]);
	const asks = await open(page, 'w/run.html');
	await asks.locator('#b').click();
	await page.waitForTimeout(600);
	await expect(bar(page)).toHaveText('run.html asks for a run');
	expect(await height()).toBe(36);
	await show(page).click();
	await pressed(page, 'Dismiss');
	await page.waitForTimeout(300);
	await expect(bar(page)).toHaveText('');
	await asks.locator('#b').click();
	await show(page).click();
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
	await expect(bar(page)).toHaveText('first.html asks for a run');
});

test('no page gets the keyboard while a run is shown, though the browser says that the pointer is over it still', async ({ page, loom }) => {
	await page.addInitScript(() => {
		const said = Element.prototype.matches as (selector: string) => boolean;
		Object.assign(Element.prototype, {
			matches(this: Element, selector: string) {
				return (selector === ':hover' && this instanceof HTMLIFrameElement) || said.call(this, selector);
			}
		});
	});
	writeFileSync(join(loom.quilt, 'w/grab.html'), `<button id="b" onclick="parent.postMessage({ loom: 'run', says: 'Go' }, '*'); setInterval(() => i.focus(), 900)">go</button><input id="i">`);
	await page.goto(loom.url);
	const widget = await open(page, 'w/grab.html');
	await widget.locator('#b').click();
	await show(page).click();
	await expect(card(page)).toBeVisible();
	await page.waitForTimeout(1250);
	for (let n = 0; n < 5; n++) {
		expect(await page.evaluate(() => !!document.activeElement?.closest('.run'))).toBe(true);
		await page.waitForTimeout(900);
	}
	await page.keyboard.type('secret');
	await expect(widget.locator('#i')).toHaveValue('');
});

const side = (page: Page) => page.getByRole('button', { name: 'Move this tab to the side' });

test('an HTML file read beside a PDF is never loaded again as its tab goes from pane to pane or the line between them is dragged over it, and its link to the PDF’s page leaves it where it is', async ({ page, loom }) => {
	const steps = Array.from({ length: 30 }, (_, i) => `<p>Step ${i}</p>`).join('');
	writeFileSync(join(loom.quilt, 'w/lesson.html'), `<h1>Lesson</h1><a href="../plan.pdf#page=2">page 2</a> <input id="i">${steps}`);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto(loom.url);
	await open(page, 'plan.pdf');
	const widget = await open(page, 'w/lesson.html');
	await widget.locator('#i').click();
	await page.keyboard.type('half an answer');
	let loads = 0;
	page.on('framenavigated', (f) => f.parentFrame() && loads++);
	await side(page).click();
	const line = page.getByRole('separator', { name: 'Width of the panes' });
	await expect(line).toBeVisible();

	await page.mouse.move(400, 400);
	await page.evaluate(() => (document.activeElement as HTMLElement)?.blur());
	await widget.getByRole('link', { name: 'page 2' }).click();
	await expect(page.locator('.one[data-tab="plan.pdf"]').getByRole('textbox', { name: 'Page', exact: true })).toHaveValue('2');
	await expect(widget.locator('#i')).toBeVisible();

	const width = async () => (await page.locator('iframe').boundingBox())!.width;
	const [was, at] = [await width(), (await line.boundingBox())!];
	await page.mouse.move(at.x + 4, 500);
	await page.mouse.down();
	for (const x of [60, 200, 120, 160]) await page.mouse.move(at.x + x, 520, { steps: 6 }); // over the page, and back
	await page.mouse.up();
	expect(Math.round(was - (await width()))).toBe(160 - 4);

	// and dragged by its tab over itself to the other pane
	const [tab, left] = [(await page.getByRole('tab', { name: 'lesson.html' }).boundingBox())!, (await page.locator('.readers').boundingBox())!];
	await page.mouse.move(tab.x + 30, tab.y + 12);
	await page.mouse.down();
	await page.mouse.move(tab.x + 60, 500, { steps: 6 });
	await page.mouse.move(left.x + 200, 500, { steps: 6 });
	await page.mouse.up();
	await expect.poll(async () => Math.round((await page.locator('iframe').boundingBox())!.x)).toBe(Math.round(left.x));
	await expect(widget.locator('#i')).toHaveValue('half an answer');
	expect(loads).toBe(0);
});

test('of two HTML files side by side, one cannot take the keyboard from the other, the page the person is in or loom', async ({ page, browserName, loom }) => {
	test.skip(browserName === 'webkit', 'where a page never gone into cannot take the keyboard');
	// it takes the keyboard from time to time, though not so often that it is stopped
	const grabs = (n: number) => `<input id="i"><script>setInterval(() => { window.taken = (window.taken ?? 0) + 1; i.focus(); window.focus(); }, ${n})</script>`;
	writeFileSync(join(loom.quilt, 'grabs.html'), grabs(1300));
	writeFileSync(join(loom.quilt, 'quiet.html'), '<input id="q">');
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto(loom.url);
	const quiet = await open(page, 'quiet.html');
	const loud = await open(page, 'grabs.html');
	await side(page).click();
	await expect(loud.locator('#i')).toBeVisible();

	await quiet.locator('#q').click();
	await expect.poll(() => page.locator('.strip.used [role="tab"][aria-selected="true"]').innerText()).toBe('quiet.html');
	const typed = 'an answer typed at a steady pace';
	await quiet.locator('#q').pressSequentially(typed, { delay: 120 });
	const taken = () => page.frames().find((f) => f.url().includes('/grabs.html'))!.evaluate(() => (window as unknown as { taken: number }).taken);
	expect(await taken()).toBeGreaterThan(2);
	// a key may fall in the moment before it is given back
	expect((await loud.locator('#i').inputValue()).length).toBeLessThanOrEqual(2);
	expect((await quiet.locator('#q').inputValue()).length).toBeGreaterThanOrEqual(typed.length - 2);
	await expect(page.locator('.strip.used [role="tab"][aria-selected="true"]')).toHaveText('quiet.html');

	// nor does the pointer, resting over it with nothing pressed there, let it
	await page.getByRole('button', { name: 'Settings', exact: true }).focus();
	const at = (await page.locator('iframe[title="grabs.html"]').boundingBox())!;
	// nothing is asked of the page meanwhile, which to the browser would be a press made in it
	await page.waitForTimeout(6000);
	await page.mouse.move(at.x + 200, at.y + 300);
	await page.waitForTimeout(3000);
	expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe('IFRAME');
	await loud.locator('#i').click();
	await page.keyboard.type('mine');
	await expect(loud.locator('#i')).toHaveValue(/mine$/);
});
