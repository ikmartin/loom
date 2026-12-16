import { describe, expect, it } from 'vitest';
import type { Listed } from '../../src/lib/api';
import { named, settled } from '../../src/lib/documents';
import { landing, moved } from '../../src/lib/tabstrip';
import { tabsFrom, ui } from '../../src/lib/ui.svelte';

const paths = () => ui.tabs.map((t) => t.path);
const closeAll = () => {
	while (ui.tabs.length) ui.close(0);
};
/** The tabs of a quilt, as `loom serve` kept them (null for one never opened), read. */
const load = (quilt: string, kept: unknown) => ui.load(quilt, (async () => new Response(JSON.stringify(kept))) as typeof fetch);
const tex = (path: string, opens: Listed['opens'] = 'document', read_by?: string[]): Listed => ({ path, opens, read_by });

describe('Docs’ tabs', () => {
	it('read back as kept, the shown one within them, and as none where nothing readable was kept', () => {
		expect([null, 'words', { tabs: [{ path: 3 }], shown: 0 }, { tabs: [{ path: null }], shown: 0 }].map(tabsFrom)).toEqual([null, null, null, null]);
		expect(tabsFrom({ tabs: [], shown: -1 })).toEqual({ tabs: [], shown: -1 });
		const kept = tabsFrom({ tabs: [{ path: 'a.md', verbatim: true, line: 12 }, { path: 'v1.tex', document: true }], shown: 7 });
		expect(kept).toEqual({ tabs: [{ path: 'a.md', document: false, verbatim: true, source: null, line: 12 }, { path: 'v1.tex', document: true, verbatim: false, source: null }], shown: 1 });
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
		expect(tabsFrom(JSON.parse(JSON.stringify({ tabs: ui.tabs, shown: 0 })))?.tabs[0].state).toBe('?k=1#top');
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

describe('which document is meant', () => {
	it('is the one on screen, else the only one of them open, else the only one there is, and never a guess', () => {
		const fit = ['v1.tex', 'v2.tex'];
		expect(settled(fit, ['v1.tex', 'v2.tex'], 'v2.tex')).toBe('v2.tex');
		expect(settled(fit, ['v1.tex', 'other.tex'], 'other.tex')).toBe('v1.tex');
		expect(settled(['v1.tex'], ['v2.tex'], 'v2.tex')).toBe('v1.tex');
		expect([settled(fit, [], null), settled(fit, fit, null), settled([], fit, 'v1.tex')]).toEqual([null, null, null]);
	});
});
