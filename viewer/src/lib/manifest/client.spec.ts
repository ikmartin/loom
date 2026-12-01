import { expect, it, vi } from 'vitest';
import { store } from './client.svelte';
import type { AdoptionReview, Annotation, Manifest, PendingChange } from './types';

const choices = (revision: number, keys: string[]) => ({ revision, keys }) as unknown as AdoptionReview['choices'];

it('replaces the manifest whole when an adoption is acknowledged, never writing into the one held', () => {
	const other = { kind: 'pull' };
	const held = { contributions: [{ kind: 'adopt', copy: 'c', fingerprint: 'f', choices: choices(1, []) }, other] } as unknown as Manifest;
	store.manifest = held;

	store.setAdoption('c', 'f', choices(2, ['k']));
	const now = store.manifest!;
	expect(now).not.toBe(held);
	expect((held.contributions?.[0] as AdoptionReview).choices.revision).toBe(1);
	expect((now.contributions?.[0] as AdoptionReview).choices.keys).toEqual(['k']);
	expect(now.contributions?.[1]).toBe(other);

	// a late acknowledgement of an older revision changes nothing
	store.setAdoption('c', 'f', choices(1, []));
	expect(store.manifest).toBe(now);
	store.manifest = null;
});

it('holds rows made pending again in every manifest that does not list them, until they are let go, never writing into the one held', async () => {
	const row = { id: 'e-1', kind: 'suggested', old: 'a', new: 'b', state: 'ready' } as unknown as PendingChange;
	const held = { changes: [] } as unknown as Manifest;
	store.manifest = held;
	let landed = () => {};
	store.hold([row], new Promise<void>((r) => (landed = r)));
	expect(held.changes).toEqual([]);
	expect(store.manifest?.changes).toEqual([row]);
	landed();
	await new Promise((r) => setTimeout(r));
	expect(store.manifest?.changes).toEqual([]);
	store.manifest = null;
});

it('keeps a held row through a manifest that predates the act it undoes and the publication of that act, showing it once where a manifest lists it', async () => {
	const row = { id: 'e-1', kind: 'suggested', old: 'a', new: 'b', state: 'ready' } as unknown as PendingChange;
	const serving = (changes: PendingChange[]) => vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ changes })));
	store.url = '/manifest.json';
	try {
		// the manifest shown when the undo is answered is the one from before the Keep's publication, and lists the row
		serving([row]);
		await store.refresh();
		let landed = () => {};
		store.hold([row], new Promise<void>((r) => (landed = r)));
		expect(store.manifest?.changes?.map((c) => c.id)).toEqual(['e-1']);
		// the Keep's publication lists it no more; the undo's has not landed
		serving([]);
		await store.refresh();
		expect(store.manifest?.changes).toEqual([row]);
		// the undo's publication lists it, once
		const again = { ...row };
		serving([again]);
		await store.refresh();
		expect(store.manifest?.changes).toEqual([again]);
		landed();
		await new Promise((r) => setTimeout(r));
		expect(store.manifest?.changes).toEqual([again]);
	} finally {
		vi.unstubAllGlobals();
		store.url = '';
		store.manifest = null;
	}
});

it('shows an annotation a write answered in every manifest until its publication lands, then the manifest’s own', async () => {
	const note = { id: 'a-1', status: 'open', in_reply_to: null } as unknown as Annotation;
	const reply = { id: 'a-2', status: 'open', in_reply_to: 'a-1' } as unknown as Annotation;
	const serving = (annotations: Record<string, Annotation>) => vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ changes: [], annotations })));
	store.url = '/manifest.json';
	try {
		serving({ 'a-1': note });
		await store.refresh();
		let landed = () => {};
		const until = new Promise<void>((r) => (landed = r));
		const resolved = { ...note, status: 'resolved' } as Annotation;
		store.holdAnnotation(reply, until);
		store.holdAnnotation(resolved, until);
		expect(Object.values(store.manifest!.annotations)).toEqual([resolved, reply]);
		// a manifest from before the publication changes neither
		serving({ 'a-1': { ...note }, 'a-0': { ...note, id: 'a-0' } as Annotation });
		await store.refresh();
		expect(store.manifest!.annotations['a-1']).toBe(resolved);
		expect(store.manifest!.annotations['a-2']).toBe(reply);
		// the publication lands: what loom published is shown
		const published = { 'a-1': { ...note, status: 'resolved' }, 'a-2': { ...reply } } as Record<string, Annotation>;
		serving(published);
		await store.refresh();
		landed();
		await new Promise((r) => setTimeout(r));
		expect(store.manifest!.annotations).toEqual(published);
		expect(store.manifest!.annotations['a-2']).not.toBe(reply);
	} finally {
		vi.unstubAllGlobals();
		store.url = '';
		store.manifest = null;
	}
});
