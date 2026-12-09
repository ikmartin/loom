import { describe, expect, it } from 'vitest';
import { tabsFrom, ui } from '../../src/lib/ui.svelte';

describe('Docs’ tabs', () => {
	it('read back as kept, the shown one within them, and as the main document’s tab alone where nothing readable was kept', () => {
		const main = { tabs: [{ path: null, verbatim: false, source: null }], shown: 0 };
		expect(tabsFrom(null)).toEqual(main);
		expect(tabsFrom('not json')).toEqual(main);
		expect(tabsFrom('{"tabs":[{"path":3}],"shown":0}')).toEqual(main);
		expect(tabsFrom('{"tabs":[],"shown":-1}')).toEqual({ tabs: [], shown: -1 });
		const kept = tabsFrom('{"tabs":[{"path":"a.md","verbatim":true,"line":12},{"path":null}],"shown":7}');
		expect(kept).toEqual({ tabs: [{ path: 'a.md', verbatim: true, source: null, line: 12 }, { path: null, verbatim: false, source: null }], shown: 1 });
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
});
