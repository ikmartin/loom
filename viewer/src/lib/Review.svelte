<script lang="ts">
	// Review: one list of what waits for the person's decision, in the paper's order, read again whenever a log, the PDF or a save changes (`/api/waiting`); or, from the column's foot, what they decided in the last seven days. A sentence atop it, which stays in view, states the whole; the queue chosen in the column narrows it. Each item opens in place, and is decided where it stands by a POST from this page. Rows never move under the pointer: a list read while it is over them waits until it leaves, and a row acted on stays between the neighbours it had, saying what was done, with the act that takes it back, until Review is left; an undone Keep stays so until the compile that places it again. j and k move between rows.
	import { tick, untrack } from 'svelte';
	import { send, waiting, type Item, type State, type Waiting } from './api';
	import Glance from './Glance.svelte';
	import ReviewItem from './ReviewItem.svelte';
	import { ui } from './ui.svelte';
	import { review as words, type Queue } from './words/review';

	/** A row acted on: the item as it stood, the ids of its neighbours then, what was done (null once taken back, until the list holds it again), and what the act made (a check's id). */
	type Pin = { item: Item; before: string | null; after: string | null; done: string | null; made?: string };

	let { now, connected }: { now: State | null; connected: boolean } = $props();
	let incoming = $state.raw<Waiting | null>(null);
	let list = $state.raw<Waiting | null>(null);
	let over = $state(false);
	let opened = $state<string | null>(null);
	let pins = $state.raw(new Map<string, Pin>());
	let busy = $state<string | null>(null);
	let refused = $state.raw<Record<string, string>>({});
	let seeing = $state<{ page: number; y: number } | null>(null);
	let section: HTMLElement;

	const queueOf = (i: Item): Queue => (i.kind === 'gap' ? 'todos' : i.kind === 'task' ? 'tasks' : (`${i.kind}s` as Queue));
	const deciding = $derived(ui.queue === 'decided');

	// what waits, read afresh when a log, the PDF or a save changes
	$effect(() => {
		void [now?.records, now?.pdf, now?.pages];
		if (connected) untrack(() => void load());
	});

	async function load(): Promise<void> {
		const got = await waiting().catch(() => null);
		if (!got) return;
		incoming = got;
		const n: Partial<Record<Queue, number>> = { decided: got.decided.length };
		for (const i of got.items) n[queueOf(i)] = (n[queueOf(i)] ?? 0) + 1;
		ui.counts = { ...n, all: got.items.length - (n.tasks ?? 0) };
	}

	// the list read is shown once the pointer is off the rows, and a pin whose row has come back as it was is let go
	$effect(() => {
		const got = incoming;
		if (!got || untrack(() => over)) return;
		list = got;
		const next = new Map(untrack(() => pins));
		for (const [k, pin] of next) {
			const back = k.startsWith('all:') && got.items.find((i) => i.id === pin.item.id);
			if (back && (pin.done === null || (pin.done === 'undone' && back.state === 'placed'))) next.delete(k);
		}
		pins = next;
	});

	/** A row's pin, by the list it stands in: what waits, or what was decided. */
	const key = (id: string) => `${deciding ? 'decided' : 'all'}:${id}`;

	/** The rows on screen: the list read, each pinned row between the neighbours it had. */
	const rows = $derived.by(() => {
		const out = ((deciding ? list?.decided : list?.items) ?? []).filter((i) => !pins.has(key(i.id)));
		for (const [k, pin] of pins) {
			if (!k.startsWith(key(''))) continue;
			const after = out.findIndex((i) => i.id === pin.before);
			const before = out.findIndex((i) => i.id === pin.after);
			out.splice(after >= 0 ? after + 1 : before >= 0 ? before : out.length, 0, pin.item);
		}
		return out.filter((i) => deciding || ui.queue === 'all' || queueOf(i) === ui.queue);
	});
	const doneOf = (i: Item) => (pins.has(key(i.id)) ? (pins.get(key(i.id))?.done ?? null) : deciding ? (i.done ?? null) : null);

	/** Do `what` to `item` as its POST asks, then pin its row where it stood, saying what was done. */
	async function act(item: Item, what: string): Promise<void> {
		const { id } = item;
		const record = item.record ?? id;
		const done = doneOf(item);
		const [path, body]: [string, object] = {
			keep: ['/api/keep', { id: record }],
			undo: [done === 'kept' ? '/api/undo' : '/api/reopen', { id: record }],
			reopen: ['/api/reopen', { id }],
			discard: ['/api/discard', { id: record }],
			resolve: ['/api/resolve', { id }],
			redo: ['/api/redo', { id: record }],
			drop: ['/api/drop', { id }],
			withdraw: ['/api/withdraw', { id: pins.get(key(id))?.made ?? id }],
			check: ['/api/checks', { v: list?.pdf, result: item.result }]
		}[what] as [string, object];
		busy = id;
		const answer = await send(path, body);
		busy = null;
		refused = { ...refused, [id]: answer.ok ? '' : words.refused(answer.body.error, answer.body.message) };
		if (!answer.ok) return;
		if (what === 'redo' || what === 'drop') {
			// the edit and its task stand in one place under two ids: the list read shows the one now, where the other was
			await load();
			list = incoming;
			return;
		}
		const shown = ((deciding ? list?.decided : list?.items) ?? []).map((i) => pins.get(key(i.id))?.item ?? i);
		const at = shown.findIndex((i) => i.id === id);
		const was = pins.get(key(id));
		const now = deciding ? 'back' : ({ keep: 'kept', discard: 'discarded', resolve: 'resolved', check: 'checked', undo: done === 'kept' ? 'undone' : null }[what] ?? null);
		const made = typeof answer.body.id === 'string' ? answer.body.id : undefined;
		pins = new Map(pins).set(key(id), { item, before: was?.before ?? shown[at - 1]?.id ?? null, after: was?.after ?? shown[at + 1]?.id ?? null, done: now, made });
		await load();
	}

	async function toggle(item: Item): Promise<void> {
		opened = opened === item.id ? null : item.id;
		await tick();
		if (opened) section.querySelector(`.item[data-id="${CSS.escape(opened)}"]`)?.scrollIntoView({ block: 'nearest' });
	}

	/** j and k move to the next row and the one before, as a list in a mail reader does. */
	function keydown(e: KeyboardEvent): void {
		if ((e.key !== 'j' && e.key !== 'k') || e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest('input, textarea, [contenteditable]')) return;
		const folds = [...section.querySelectorAll<HTMLElement>('.item .icon-button')];
		const here = folds.findIndex((f) => f.closest('.item')?.contains(document.activeElement));
		const to = folds[Math.max(0, Math.min(folds.length - 1, here < 0 ? 0 : here + (e.key === 'j' ? 1 : -1)))];
		to?.focus();
		to?.closest('.item')?.scrollIntoView({ block: 'nearest' });
	}
</script>

<svelte:window onkeydown={keydown} />

<section class="review" aria-label={words.name} bind:this={section}>
	<header>
		<p class="whole">{!list ? words.loading : deciding ? words.decided(list.decided.length) : words.whole(ui.counts)}</p>
		{#if ui.queue !== 'all' && !deciding}<p class="only">{words.only(words.queues[ui.queue])}</p>{/if}
	</header>
	<div class="list" role="presentation" onpointerenter={() => (over = true)} onpointerleave={() => ((over = false), incoming && (incoming = { ...incoming }))}>
		{#each rows as item (item.id)}
			<ReviewItem
				{item}
				open={opened === item.id}
				done={doneOf(item)}
				busy={busy === item.id}
				refused={refused[item.id] || null}
				document={now?.document ?? ''}
				ontoggle={() => void toggle(item)}
				onact={(what) => void act(item, what)}
				onsee={() => (seeing = item.at ?? null)}
			/>
		{:else}
			{#if list && ui.queue !== 'all'}<p class="none">{words.none}</p>{/if}
		{/each}
	</div>
	{#if seeing && list?.pdf}<Glance pdf={list.pdf} at={seeing} name={now?.document ?? ''} onclose={() => (seeing = null)} />{/if}
</section>

<style>
	.review {
		position: relative;
		height: 100%;
		overflow: auto;
		padding: 0 var(--gap-wide) 40vh;
	}
	header,
	.list {
		max-width: 52rem;
		margin: 0 auto;
	}
	header {
		position: sticky;
		top: 0;
		z-index: 2;
		padding: var(--gap-wide) 0 var(--gap);
		background: var(--paper);
		border-bottom: 1px solid var(--rule);
	}
	.whole {
		margin: 0;
		font-size: 14px;
	}
	.only,
	.none {
		margin: 4px 0 0;
		color: var(--ink-soft);
		font-size: 12.5px;
	}
</style>
