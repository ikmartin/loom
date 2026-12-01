// A document is wired again for a new manifest only where a part its wiring reads changed: an edit that moves every later block's offsets is not one, a key's new state or a new annotation is.
import { describe, expect, it } from 'vitest';
import { ManifestReader } from '$lib/manifest/parts';
import type { Manifest } from '$lib/manifest/types';
import { wiringChanged } from './wiring';

const written = (m: unknown): string => JSON.stringify(m, null, 1);

const base = () => ({
	generated: 't0',
	nodes: { 'q-0001': { taxon: 'theorem', title: '', src: [10, 200], reached_by: ['main.tex'], numbers: { 'main.tex': { number: '1' } } } },
	keys: { 'q-0001': { node: 'q-0001', state: 'draft', hash: 'h1', src: [10, 200] } },
	regions: { 'q-0001#eq': { key: 'q-0001#eq', container: 'q-0001', src: [50, 60] } },
	files: { 'main.tex': { bytes: 900 }, 'refs.bib': { bytes: 40 } },
	contributions: [],
	annotations: { 'a-1': { id: 'a-1', status: 'open' } }
});

/** The manifest before and after `change`, read in turn as the store reads them. */
function pair(change: (m: ReturnType<typeof base>) => void): [Manifest, Manifest] {
	const r = new ManifestReader();
	const a = r.read(written(base()));
	const next = base();
	change(next);
	return [a, r.read(written(next))];
}

describe('wiringChanged', () => {
	it('is false for an edit that moved offsets and a key hash, a removed file and a new time', () => {
		const [a, b] = pair((m) => {
			m.generated = 't1';
			m.nodes['q-0001'].src = [12, 202];
			m.keys['q-0001'] = { ...m.keys['q-0001'], hash: 'h2', src: [12, 202] };
			m.regions['q-0001#eq'].src = [52, 62];
			delete (m.files as Record<string, unknown>)['refs.bib'];
		});
		expect(b.nodes).not.toBe(a.nodes);
		expect(wiringChanged(a, b)).toBe(false);
	});

	it('is true for a key whose state changed', () => {
		const [a, b] = pair((m) => (m.keys['q-0001'].state = 'stale'));
		expect(wiringChanged(a, b)).toBe(true);
	});

	it('is true for a new annotation, and for a node now read in another document', () => {
		expect(wiringChanged(...pair((m) => ((m.annotations as Record<string, unknown>)['a-2'] = { id: 'a-2', status: 'open' })))).toBe(true);
		expect(wiringChanged(...pair((m) => m.nodes['q-0001'].reached_by.push('other.tex')))).toBe(true);
	});

	it('is true for a removed key, and for any part it does not know to be unread', () => {
		expect(wiringChanged(...pair((m) => delete (m.keys as Record<string, unknown>)['q-0001']))).toBe(true);
		expect(wiringChanged(...pair((m) => ((m as Record<string, unknown>).taxa = { theorem: { style: 'plain' } })))).toBe(true);
	});

	it('is true between two manifests parsed whole whose parts differ, and false for one manifest', () => {
		const a = JSON.parse(JSON.stringify(base())) as Manifest;
		const b = JSON.parse(JSON.stringify(base())) as Manifest;
		expect(wiringChanged(a, a)).toBe(false);
		// every part a new object: those read by entry are compared by what is read of them, any other counts as changed
		expect(wiringChanged(a, b)).toBe(true);
	});
});
