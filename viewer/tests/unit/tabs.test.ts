import { describe, expect, it } from 'vitest';
import { landing, moved } from '../../src/lib/tabstrip';
import { tabsFrom, ui } from '../../src/lib/ui.svelte';

describe('Docs’ tabs', () => {
	it('read back as kept, the shown one within them, and as the main document’s tab alone where nothing readable was kept', () => {
		const main = { tabs: [{ path: null, verbatim: false, source: null }], shown: 0, lacking: false };
		expect(tabsFrom(null)).toEqual(main);
		expect(tabsFrom('not json')).toEqual(main);
		expect(tabsFrom('{"tabs":[{"path":3}],"shown":0}')).toEqual(main);
		expect(tabsFrom('{"tabs":[],"shown":-1}')).toEqual({ tabs: [], shown: -1, lacking: false });
		const kept = tabsFrom('{"tabs":[{"path":"a.md","verbatim":true,"line":12},{"path":null}],"shown":7}');
		expect(kept).toEqual({ tabs: [{ path: 'a.md', verbatim: true, source: null, line: 12 }, { path: null, verbatim: false, source: null }], shown: 1, lacking: false });
	});

	it('open a file once, show the one after a closed tab or else the one before, and put the main document first again', () => {
		ui.open('a.md');
		ui.open('b.pdf');
		ui.open('a.md');
		expect(ui.tabs.map((t) => t.path)).toEqual([null, 'a.md', 'b.pdf']);
		expect(ui.opened).toBe('a.md');
		ui.close(1);
		expect(ui.opened).toBe('b.pdf');
		ui.close(1);
		expect([ui.shown, ui.opened]).toEqual([0, null]);
		ui.close(0);
		expect([ui.tab, ui.shown]).toEqual([null, -1]);
		ui.open('c.org');
		ui.open(null);
		expect(ui.tabs.map((t) => t.path)).toEqual([null, 'c.org']);
		ui.prune(new Set(['a.md']));
		expect([ui.tabs.map((t) => t.path), ui.shown]).toEqual([[null], 0]);
	});

	it('move to the gap they are dropped in, counted as they stood, the one shown staying shown', () => {
		const spans = [0, 100, 200].map((left) => ({ left, width: 100 }));
		expect([-20, 49, 51, 149, 151, 260, 900].map((x) => landing(spans, x))).toEqual([0, 0, 1, 1, 2, 3, 3]);
		const all = ['a', 'b', 'c', 'd'];
		expect([0, 1, 2, 3, 4].map((gap) => moved(all, 1, gap).join(''))).toEqual(['bacd', 'abcd', 'abcd', 'acbd', 'acdb']);
		expect(moved(all, 3, 0)).toEqual(['d', 'a', 'b', 'c']);

		for (const name of ['x.md', 'y.md', 'z.md']) ui.open(name);
		ui.show(1);
		ui.move(1, 4);
		expect([ui.tabs.map((t) => t.path), ui.opened]).toEqual([[null, 'y.md', 'z.md', 'x.md'], 'x.md']);
		ui.move(1, 0);
		expect([ui.tabs.map((t) => t.path), ui.shown]).toEqual([['y.md', null, 'z.md', 'x.md'], 3]);
		ui.move(9, 0);
		expect(ui.tabs).toHaveLength(4);
	});

	it('hold none for the document where the quilt has none, and open it once one is named', () => {
		while (ui.tabs.length) ui.close(0);
		ui.open(null);
		ui.open('a.md');
		ui.show(0);
		ui.follow(null);
		expect([ui.tabs.map((t) => t.path), ui.opened]).toEqual([['a.md'], 'a.md']);
		ui.open(null);
		expect(ui.tabs).toHaveLength(1);
		ui.follow('paper.tex');
		expect([ui.tabs.map((t) => t.path), ui.shown]).toEqual([[null, 'a.md'], 0]);
		// one the person closed stays closed
		ui.close(0);
		ui.follow('paper.tex');
		expect(ui.tabs.map((t) => t.path)).toEqual(['a.md']);
	});
});
