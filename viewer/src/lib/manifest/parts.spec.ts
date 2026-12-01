// A manifest read against the one before it: what changed is read anew and is equal to a whole parse, and every part that did not change is the object already held.
import { describe, expect, it, vi } from 'vitest';
import { entries, ManifestReader } from './parts';
import { store } from './client.svelte';
import type { Manifest } from './types';

/** A manifest written as loom writes it, `json.dumps(…, indent=1)`. */
const written = (m: unknown): string => JSON.stringify(m, null, 1);

const base = () => ({
	generated: '2026-11-30T10:00:00Z',
	nodes: {
		'q-0001': { id: 'q-0001', taxon: 'theorem', src: [10, 200], reached_by: ['main.tex'] },
		'q-0002': { id: 'q-0002', taxon: 'lemma', src: [210, 400], reached_by: ['main.tex'] }
	},
	keys: {
		'q-0001': { node: 'q-0001', state: 'draft', hash: 'a1' },
		'q-0001/proof': { node: 'q-0001', state: 'draft', hash: 'b1' },
		'q-0002': { node: 'q-0002', state: 'accepted', hash: 'c1' }
	},
	files: { 'main.tex': { bytes: 900 }, 'refs.bib': { bytes: 40 } },
	annotations: { 'a-1': { id: 'a-1', status: 'open', target: { key: 'q-0001' } } },
	masters: [{ path: 'main.tex', default: true }],
	changes: [],
	tags: {}
});

describe('ManifestReader', () => {
	it('cuts an object written at a depth into its entries, and refuses one laid out otherwise', () => {
		const text = written({ a: 1, 'b\\"c': { d: [1, 2] } });
		const cut = entries(text, 1)!;
		expect([...cut.keys()]).toEqual(['"a"', '"b\\\\\\"c"']);
		expect(cut.get('"a"')).toBe('"a": 1');
		expect(entries(JSON.stringify({ a: 1 }), 1)).toBeNull();
		expect(entries('{}', 1)).toBeNull();
	});

	it('keeps every part a new manifest did not change, and reads a changed key anew', () => {
		const r = new ManifestReader();
		const first = base();
		const a = r.read(written(first));
		expect(a).toEqual(first);
		const next = base();
		next.generated = '2026-11-30T10:01:00Z';
		next.keys['q-0001/proof'] = { ...next.keys['q-0001/proof'], state: 'stale', hash: 'b2' };
		const b = r.read(written(next));
		expect(b).toEqual(next);
		expect(b.annotations).toBe(a.annotations);
		expect(b.nodes).toBe(a.nodes);
		expect(b.files).toBe(a.files);
		expect(b.masters).toBe(a.masters);
		expect(b.keys).not.toBe(a.keys);
		expect(b.keys['q-0001']).toBe(a.keys['q-0001']);
		expect(b.keys['q-0002']).toBe(a.keys['q-0002']);
		expect(b.keys['q-0001/proof']).not.toBe(a.keys['q-0001/proof']);
		expect(b.keys['q-0001/proof'].state).toBe('stale');
		expect(Object.keys(b.keys)).toEqual(['q-0001', 'q-0001/proof', 'q-0002']);
	});

	it('drops a removed file and keeps the files that stay', () => {
		const r = new ManifestReader();
		const a = r.read(written(base()));
		const next = base() as ReturnType<typeof base> & { files: Record<string, unknown> };
		delete next.files['refs.bib'];
		const b = r.read(written(next));
		expect(b).toEqual(next);
		expect(Object.keys(b.files ?? {})).toEqual(['main.tex']);
		expect(b.files).not.toBe(a.files);
		expect(b.files?.['main.tex']).toBe(a.files?.['main.tex']);
	});

	it('reads a new annotation, keeping the ones already there', () => {
		const r = new ManifestReader();
		const a = r.read(written(base()));
		const next = base() as ReturnType<typeof base> & { annotations: Record<string, unknown> };
		next.annotations['a-2'] = { id: 'a-2', status: 'open', target: { key: 'q-0002' } };
		const b = r.read(written(next));
		expect(b).toEqual(next);
		expect(b.annotations).not.toBe(a.annotations);
		expect(b.annotations['a-1']).toBe(a.annotations['a-1']);
		expect(b.annotations['a-2'].target.key).toBe('q-0002');
		expect(b.nodes).toBe(a.nodes);
	});

	it('reads the last entry of a section as it moves to the middle, and a section that becomes empty', () => {
		const r = new ManifestReader();
		const a = r.read(written(base()));
		const next = base() as ReturnType<typeof base> & { nodes: Record<string, unknown>; annotations: Record<string, unknown> };
		next.nodes['q-0003'] = { id: 'q-0003', taxon: 'remark', src: [410, 500], reached_by: [] };
		next.annotations = {};
		const b = r.read(written(next));
		expect(b).toEqual(next);
		expect(b.nodes['q-0002']).toEqual(a.nodes['q-0002']);
		expect(b.nodes['q-0001']).toBe(a.nodes['q-0001']);
	});

	it('reads text laid out otherwise whole, and refuses what is not JSON', () => {
		const r = new ManifestReader();
		const a = r.read(JSON.stringify(base()));
		expect(a).toEqual(base());
		const b = r.read(JSON.stringify(base()));
		expect(b.nodes).not.toBe(a.nodes);
		expect(() => r.read('{\n "a": {\n  "b": 1,\n  "c": oops\n }\n}')).toThrow(SyntaxError);
	});

	it('gives the store a new manifest whose unchanged parts are the objects it held', async () => {
		let served = base();
		vi.stubGlobal('fetch', async () => new Response(written(served)));
		store.url = '/manifest.json';
		try {
			await store.refresh();
			const a = store.manifest as Manifest;
			served = base();
			served.generated = 'later';
			served.nodes['q-0002'] = { ...served.nodes['q-0002'], src: [211, 401] };
			await store.refresh();
			const b = store.manifest as Manifest;
			expect(b).not.toBe(a);
			expect(b.annotations).toBe(a.annotations);
			expect(b.keys).toBe(a.keys);
			expect(b.nodes['q-0001']).toBe(a.nodes['q-0001']);
			expect(b.nodes['q-0002'].src).toEqual([211, 401]);
		} finally {
			vi.unstubAllGlobals();
			store.url = '';
			store.manifest = null;
		}
	});
});
