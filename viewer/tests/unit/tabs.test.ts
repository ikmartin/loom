import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Listed } from '../../src/lib/api';
import { named, settled } from '../../src/lib/documents';
import { landing, moved } from '../../src/lib/tabstrip';
import { arrives, panesFrom, ui } from '../../src/lib/ui.svelte';

const paths = () => ui.tabs.map((t) => t.path);
const closeAll = () => {
	while (ui.tabs.length) ui.close(0);
};
/** The tabs of a quilt's one pane, as `loom serve` kept them (null for one never opened), read. */
const load = (quilt: string, kept: object | null) => ui.load(quilt, (async () => new Response(JSON.stringify(kept && { ...kept, panes: [kept] }))) as typeof fetch, quilt);
const tex = (path: string, opens: Listed['opens'] = 'document', read_by?: string[]): Listed => ({ path, opens, read_by });

describe('Docs’ tabs', () => {
	it('read back as kept, the shown one within them, and as none where nothing readable was kept', () => {
		expect([null, 'words', { panes: [3] }, { panes: [{ tabs: [{ path: 3 }], shown: 0 }] }].map(panesFrom)).toEqual([null, null, null, null]);
		const none = { tabs: [], shown: -1 };
		expect(panesFrom({ panes: [none], at: 0, split: 0.5 })).toEqual({ panes: [none], at: 0, split: 0.5 });
		const pane = { tabs: [{ path: 'a.md', verbatim: true, line: 12 }, { path: 'v1.tex', document: true }], shown: 7 };
		const read = { tabs: [{ path: 'a.md', document: false, verbatim: true, source: null, line: 12 }, { path: 'v1.tex', document: true, verbatim: false, source: null }], shown: 1 };
		expect(panesFrom({ panes: [pane, pane], at: 1, split: 0.3 })).toEqual({ panes: [read, read], at: 1, split: 0.3 });
		// a pane with no tab is none, and what divides them is within them
		expect(panesFrom({ panes: [none, pane], at: 1, split: 7 })).toEqual({ panes: [read], at: 0, split: 0.5 });
	});

	it('open a file once, each new one last, and show the one after a closed tab or else the one before', () => {
		for (const name of ['v1.tex', 'v2.tex']) ui.open(name, true);
		ui.open('a.md');
		ui.open('v1.tex', true);
		expect([paths(), ui.opened, ui.document, ui.documents]).toEqual([['v1.tex', 'v2.tex', 'a.md'], 'v1.tex', 'v1.tex', ['v1.tex', 'v2.tex']]);
		ui.close(0);
		expect(ui.opened).toBe('v2.tex');
		ui.show(1);
		expect([ui.document, ui.documents]).toEqual([null, ['v2.tex']]);
		ui.close(1);
		expect([ui.shown, ui.opened]).toEqual([0, 'v2.tex']);
		ui.close(0);
		expect([ui.tab, ui.shown]).toEqual([null, -1]);
	});

	it('hold what a link asked of an HTML file, until another link opens it otherwise; the file tree shows it as it stands', () => {
		ui.choose({ path: 'w.html', opens: 'widget' }, '?k=1#top');
		expect([paths(), ui.tab?.state]).toEqual([['w.html'], '?k=1#top']);
		expect(panesFrom(JSON.parse(JSON.stringify({ panes: [{ tabs: ui.tabs, shown: 0 }] })))?.panes[0].tabs[0].state).toBe('?k=1#top');
		ui.choose({ path: 'w.html', opens: 'widget' }, '#two');
		expect([paths(), ui.tab?.state]).toEqual([['w.html'], '#two']);
		ui.choose({ path: 'w.html', opens: 'widget' });
		expect(ui.tab?.state).toBe('#two');
		closeAll();
	});

	it('belong to their quilt: one seen for the first time opens its document where it has one alone, and nothing otherwise; one whose tabs were all closed opens none', async () => {
		await load('one', null);
		ui.settle([tex('paper.tex'), tex('intro.tex', 'part', ['paper.tex']), tex('a.md', 'markup')]);
		expect([paths(), ui.document]).toEqual([['paper.tex'], 'paper.tex']);
		await load('drafts', null);
		ui.settle([tex('v1.tex'), tex('v2.tex')]);
		expect(paths()).toEqual([]);
		await load('closed', { tabs: [], shown: -1 });
		ui.settle([tex('paper.tex')]);
		expect(paths()).toEqual([]);
		// the one already read is not read again
		ui.open('paper.tex', true);
		await load('closed', null);
		expect(paths()).toEqual(['paper.tex']);
	});

	it('set against the quilt’s files close those of files it lists no longer, and hold each as its file opens now', async () => {
		const tabs = [{ path: 'gone.tex', document: true }, { path: 'was.tex', document: true }, { path: 'now.tex' }, { path: 'a.md' }];
		await load('changed', { tabs, shown: 2 });
		ui.settle([tex('was.tex', 'source'), tex('now.tex'), tex('a.md', 'markup')]);
		expect([paths(), ui.opened, ui.documents]).toEqual([['was.tex', 'now.tex', 'a.md'], 'now.tex', ['now.tex']]);
		// a source that begins a document while it is open stays at its source
		ui.began([tex('was.tex')]);
		expect(ui.tabs[0]).toMatchObject({ document: true, verbatim: true });
		closeAll();
	});

	it('open on the file the quilt names in front, in the tab it has or a new one, every other tab as it was, and say one no tab shows', async () => {
		const files = [tex('v1.tex'), tex('part.tex', 'part', ['v1.tex']), tex('a.md', 'markup'), tex('home.html', 'widget')];
		const kept = [{ path: 'v1.tex', document: true, verbatim: true, source: 'part.tex' }, { path: 'a.md', document: false, verbatim: false, source: null, line: 12 }];
		const opens = async (quilt: string, path: string, why: 'missing' | null = null, tabs: object | null = { tabs: kept, shown: 1 }) => {
			await load(quilt, tabs && { ...tabs, lands: true });
			expect([ui.tab, ui.ready]).toEqual([null, !tabs]); // no kept tab shows first
			ui.settle(files, { path, why });
			return [paths(), ui.opened];
		};
		expect(await opens('on html', 'home.html')).toEqual([['v1.tex', 'a.md', 'home.html'], 'home.html']);
		expect(ui.tabs.slice(0, 2)).toEqual(kept);
		expect(await opens('on a document', 'v1.tex')).toEqual([['v1.tex', 'a.md'], 'v1.tex']);
		expect(ui.tabs).toEqual(kept);
		expect(await opens('on a part', 'part.tex')).toEqual([['v1.tex', 'a.md', 'part.tex'], 'part.tex']);
		expect(ui.tabs.slice(0, 2)).toEqual(kept);
		// a work of the library keeps its tab beside them, though no file has its name
		const work = { path: '/library/q-1-ref.pdf', work: { id: 'q-1-ref', name: 'Smith 2024' }, document: false, verbatim: false, source: null };
		expect(await opens('with a work', 'home.html', null, { tabs: [work, { ...work, path: 'lost.md', work: undefined }], shown: 1 })).toEqual([[work.path, 'home.html'], 'home.html']);
		expect([await opens('first seen', 'a.md', null, null), ui.unopened]).toEqual([[['a.md'], 'a.md'], null]);
		expect([await opens('gone', 'gone.html', 'missing'), ui.unopened]).toEqual([[['v1.tex', 'a.md'], 'a.md'], { path: 'gone.html', why: 'missing' }]);
		expect(await opens('gone, first seen', 'gone.html', 'missing', null)).toEqual([['v1.tex'], 'v1.tex']);
		closeAll();
	});

	it('come to the quilt afresh once for each browser tab and each run of loom serve', () => {
		const held = new Map<string, string>();
		vi.stubGlobal('sessionStorage', { getItem: (k: string) => held.get(k) ?? null, setItem: (k: string, v: string) => void held.set(k, v) });
		expect(['one', 'one', 'two', 'two'].map(arrives)).toEqual([true, false, true, false]);
		vi.unstubAllGlobals();
	});

	it('hold a work of the library under a name no file has, once, through a reload and a list of the quilt’s files', async () => {
		ui.open('a.md');
		ui.openWork('q-1-ref', 'Smith 2024');
		ui.open('a.md');
		ui.openWork('q-1-ref', 'Smith 2024');
		expect([ui.tabs.length, ui.tab?.work, ui.document, ui.opened?.startsWith('/')]).toEqual([2, { id: 'q-1-ref', name: 'Smith 2024' }, null, true]);
		await load('reads', JSON.parse(JSON.stringify({ tabs: ui.tabs, shown: 1 })));
		ui.settle([tex('paper.tex')]);
		expect(ui.tabs).toMatchObject([{ work: { id: 'q-1-ref', name: 'Smith 2024' }, document: false }]);
		expect(ui.shown).toBe(0);
		closeAll();
	});

	it('show a .tex file documents read in the one on screen, or the only one open or reading it, at its place, and else as its source', () => {
		const shared = tex('shared.tex', 'part', ['v1.tex', 'v2.tex']);
		ui.choose(shared);
		expect([ui.opened, ui.document]).toEqual(['shared.tex', null]);
		closeAll();
		ui.choose(tex('v2.tex'));
		ui.open('a.md');
		ui.choose(shared);
		expect([paths(), ui.document, ui.tab?.source, ui.goal]).toEqual([['v2.tex', 'a.md'], 'v2.tex', 'shared.tex', { document: 'v2.tex', file: 'shared.tex' }]);
		ui.choose(tex('v2.tex'));
		expect(ui.tab?.source).toBeNull();
		ui.choose(tex('v1.tex'));
		ui.choose(shared);
		expect(ui.document).toBe('v1.tex');
		ui.open('a.md');
		ui.choose(shared);
		expect([ui.opened, ui.document]).toEqual(['shared.tex', null]);
		closeAll();
		ui.choose(tex('intro.tex', 'part', ['paper.tex']));
		expect([ui.document, ui.tab?.source]).toEqual(['paper.tex', 'intro.tex']);
		closeAll();
		expect(ui.goal).toBeNull();
	});

	it('are named by their files, with the folders that tell two of one name apart', () => {
		expect(named(['v1/main.tex', 'v2/main.tex', 'notes/a.md', 'main.tex'])).toEqual({ 'v1/main.tex': 'v1/main.tex', 'v2/main.tex': 'v2/main.tex', 'notes/a.md': 'a.md', 'main.tex': 'main.tex' });
		expect(named(['a/x/m.tex', 'b/x/m.tex'])['a/x/m.tex']).toBe('a/x/m.tex');
	});

	it('move to the gap they are dropped in, counted as they stood, the one shown staying shown', () => {
		const spans = [0, 100, 200].map((left) => ({ left, width: 100 }));
		expect([-20, 49, 51, 149, 151, 260, 900].map((x) => landing(spans, x))).toEqual([0, 0, 1, 1, 2, 3, 3]);
		const all = ['a', 'b', 'c', 'd'];
		expect([0, 1, 2, 3, 4].map((gap) => moved(all, 1, gap).join(''))).toEqual(['bacd', 'abcd', 'abcd', 'acbd', 'acdb']);
		expect(moved(all, 3, 0)).toEqual(['d', 'a', 'b', 'c']);

		for (const name of ['w.md', 'x.md', 'y.md', 'z.md']) ui.open(name);
		ui.show(1);
		ui.move(1, 4);
		expect([ui.tabs.map((t) => t.path), ui.opened]).toEqual([['w.md', 'y.md', 'z.md', 'x.md'], 'x.md']);
		ui.move(1, 0);
		expect([ui.tabs.map((t) => t.path), ui.shown]).toEqual([['y.md', 'w.md', 'z.md', 'x.md'], 3]);
		ui.move(9, 0);
		expect(ui.tabs).toHaveLength(4);
		closeAll();
	});
});

/** Each pane's files, the one it shows marked, the pane in use in brackets. */
const panes = () => ui.panes.map((p, i) => ((said) => (i === ui.at ? `[${said}]` : said))(p.tabs.map((t, j) => t.path + (j === p.shown ? '*' : '')).join(' ')));

describe('Two panes', () => {
	beforeEach(() => {
		while (ui.all.length) ui.close(0);
		ui.room = 1200;
		for (const name of ['a.md', 'b.pdf', 'c.html']) ui.open(name);
	});

	it('come of a tab sent to a side, and go with their last tab; one sent back takes the place asked', () => {
		ui.show(1);
		ui.send(1);
		expect(panes()).toEqual(['a.md c.html*', '[b.pdf*]']);
		const tab = ui.tab;
		ui.send(0, 1, { gap: 1 });
		expect(panes()).toEqual(['[a.md b.pdf* c.html]']);
		expect(ui.tab).toBe(tab); // the tab itself, so its reader is not made anew
		ui.send(2, 0, { left: true });
		expect(panes()).toEqual(['[c.html*]', 'a.md b.pdf*']);
		ui.close(0);
		expect([panes(), ui.split]).toEqual([['[a.md b.pdf*]'], 0.5]);
	});

	it('hold one file at two places: a pane’s only tab sent beside itself, or a copy asked for; a tab sent where its file is open takes that one’s place', () => {
		ui.send(2, 0, { copy: true });
		expect(panes()).toEqual(['a.md b.pdf c.html*', '[c.html*]']);
		expect(ui.panes[0].tabs[2]).not.toBe(ui.panes[1].tabs[0]);
		ui.panes[0].tabs[2].line = 7;
		ui.show(0, 0);
		ui.send(2, 0, { copy: true }); // which shows the one there
		expect([panes(), ui.tab?.line]).toEqual([['a.md* b.pdf c.html', '[c.html*]'], undefined]);
		ui.send(2, 0);
		expect([panes(), ui.tab?.line]).toEqual([['a.md* b.pdf', '[c.html*]'], 7]);
		ui.close(0);
		ui.close(0);
		ui.send(0);
		expect(panes()).toEqual(['b.pdf*', '[b.pdf*]']);
	});

	it('open a file asked for in the pane in use, or where it is open; a link in the other pane, but for one from a page to a page', () => {
		ui.send(1); // a.md c.html | b.pdf
		ui.use(0);
		ui.open('d.pdf');
		expect(panes()).toEqual(['[a.md c.html d.pdf*]', 'b.pdf*']);
		ui.open('b.pdf');
		expect(panes()).toEqual(['a.md c.html d.pdf*', '[b.pdf*]']);

		ui.show(0, 0);
		const note = ui.tab!;
		ui.open('b.pdf', false, 'page=3', note);
		expect([panes(), ui.goal]).toEqual([['a.md* c.html d.pdf', '[b.pdf*]'], { document: 'b.pdf', page: 3 }]);
		ui.open('d.pdf', false, null, note); // open behind the note alone, which stays where it is
		expect(panes()).toEqual(['a.md* c.html d.pdf', '[b.pdf d.pdf*]']);
		ui.open('e.md', false, 'part', note);
		expect([panes(), ui.anchor]).toEqual([['[a.md c.html d.pdf e.md*]', 'b.pdf d.pdf*'], { tab: ui.tab, to: 'part' }]);
		ui.open('f.md', false, null, ui.other);
		expect(panes()[0]).toBe('[a.md c.html d.pdf e.md f.md*]');
		// with no room for two, a link opens where it is
		ui.show(0, 0);
		ui.room = 500;
		ui.open('g.pdf', false, null, note);
		expect([panes()[0], ui.other]).toEqual(['[a.md c.html d.pdf e.md f.md g.pdf*]', null]);
	});

	it('offer the leader the tab before and after, the other pane, and the tab shown moved there or opened in both, as the window has room', () => {
		const offered = () => ['previousTab', 'nextTab', 'otherPane', 'across', 'both'].filter((c) => c in ui.commands);
		expect(offered()).toEqual(['previousTab', 'nextTab', 'across', 'both']);
		ui.commands.nextTab!();
		expect(ui.opened).toBe('a.md');
		ui.commands.previousTab!();
		expect(ui.opened).toBe('c.html');
		ui.commands.across!();
		expect([panes(), offered()]).toEqual([['a.md b.pdf*', '[c.html*]'], ['otherPane', 'across', 'both']]);
		ui.commands.otherPane!();
		expect(ui.opened).toBe('b.pdf');
		ui.room = 600;
		expect(offered()).toEqual(['previousTab', 'nextTab', 'otherPane']);
		ui.room = 1200;
		expect(panes()).toEqual(['[a.md b.pdf*]', 'c.html*']);
	});

	it('name the document on screen, the pane in use’s before the other’s, and each open in both once', () => {
		ui.open('v1.tex', true);
		ui.send(3);
		ui.open('v2.tex', true);
		expect([ui.document, ui.documents]).toEqual(['v2.tex', ['v1.tex', 'v2.tex']]);
		ui.use(0);
		expect(ui.document).toBe('v2.tex');
		ui.send(1, 1, { copy: true });
		expect([panes(), ui.documents]).toEqual([['[a.md b.pdf c.html v2.tex*]', 'v1.tex v2.tex*'], ['v2.tex', 'v1.tex']]);
	});

	it('are kept for the quilt, and by each browser tab for itself, so a reload never brings another’s', async () => {
		const held = new Map<string, string>();
		vi.stubGlobal('sessionStorage', { getItem: (k: string) => held.get(k) ?? null, setItem: (k: string, v: string) => void held.set(k, v) });
		const sent: { tabs: unknown }[] = [];
		vi.stubGlobal('fetch', async (_: string, init: RequestInit) => (sent.push(JSON.parse(init.body as string)), new Response(null, { status: 204 })));
		await load('two windows', null);
		ui.settle(['a.md', 'b.pdf'].map((path) => ({ path, opens: 'markup' })));
		ui.open('a.md');
		ui.open('b.pdf');
		ui.send(1);
		ui.split = 0.3;
		ui.keepTabs();
		await vi.waitFor(() => expect(sent.at(-1)?.tabs).toMatchObject({ panes: [{ tabs: [{ path: 'a.md' }] }, { tabs: [{ path: 'b.pdf' }] }], at: 1, split: 0.3 }));
		const n = sent.length;
		ui.keepTabs(true); // leaving with nothing changed since, so another's later tabs stay the ones kept
		expect(sent).toHaveLength(n);
		const mine = new Map(held);
		await load('another', null);
		held.clear();
		for (const [k, v] of mine) held.set(k, v);
		await load('two windows', { tabs: [{ path: 'x.md' }], shown: 0 });
		expect([panes(), ui.split]).toEqual([['a.md*', '[b.pdf*]'], 0.3]);
		held.clear();
		await load('another', null);
		held.clear();
		await load('two windows', { tabs: [{ path: 'x.md' }], shown: 0 });
		expect(panes()).toEqual(['[x.md*]']);
		vi.unstubAllGlobals();
		closeAll();
	});
});

describe('which document is meant', () => {
	it('is the one on screen, else the only one of them open, else the only one there is, and never a guess', () => {
		const fit = ['v1.tex', 'v2.tex'];
		expect(settled(fit, ['v1.tex', 'v2.tex'], 'v2.tex')).toBe('v2.tex');
		expect(settled(fit, ['v1.tex', 'other.tex'], 'other.tex')).toBe('v1.tex');
		expect(settled(['v1.tex'], ['v2.tex'], 'v2.tex')).toBe('v1.tex');
		expect([settled(fit, [], null), settled(fit, fit, null), settled([], fit, 'v1.tex')]).toEqual([null, null, null]);
	});
});
