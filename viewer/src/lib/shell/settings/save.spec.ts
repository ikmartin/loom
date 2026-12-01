// Save on the draft of the quilt settings, against a stubbed write and publication: what it sent leaves the draft once it has landed, and an edit made while it landed waits for the next Save.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { QuiltSettings } from '$lib/manifest/types';

const config = {
	editable: ['quilt.name', 'quilt.prefix'],
	read_only: [],
	quilt: { name: 'ring', main: '', home: '', prefix: 'r', engine: 'pdflatex', history: '.loom/records/history', research_state: 'research-state.md' },
	library: { online: false },
	lint: { disable: [], codes: [] },
	agents: { deny: [], protected: [], layer: true, variant: 'mcp', stale: false, command: '', clients: [] },
	warnings: []
} as unknown as QuiltSettings;

let land: () => void = () => {};
const sent: unknown[] = [];
vi.mock('$lib/manifest/client.svelte', () => ({ store: { manifest: { config } } }));
vi.mock('$lib/manifest/updating.svelte', () => ({ landed: () => new Promise<void>((resolve) => (land = resolve)) }));
vi.mock('$lib/write', () => ({ write: async (_: string, body: unknown) => (sent.push(body), { ok: true, publication: 2 }) }));

type Module = typeof import('./draft.svelte');
let m: Module;

beforeEach(async () => {
	sent.length = 0;
	vi.resetModules();
	m = await import('./draft.svelte');
});

describe('Save on the settings draft', () => {
	it('keeps an edit made while the save lands, and drops what it sent', async () => {
		const { draft } = m;
		draft.set('quilt.name', 'rings');
		const saving = draft.save();
		await vi.waitFor(() => expect(sent).toEqual([{ changes: { 'quilt.name': 'rings' } }]));
		expect(draft.busy).toBe(true);
		draft.set('quilt.prefix', 's-y');
		land();
		expect(await saving).toBe(true);
		expect(draft.busy).toBe(false);
		expect(draft.changes).toEqual({ 'quilt.prefix': 's-y' });
	});

	it('keeps a key sent once and edited again while the save lands', async () => {
		const { draft } = m;
		draft.set('quilt.name', 'rings');
		const saving = draft.save();
		await vi.waitFor(() => expect(sent).toHaveLength(1));
		draft.set('quilt.name', 'ringed');
		land();
		await saving;
		expect(draft.changes).toEqual({ 'quilt.name': 'ringed' });
	});
});
