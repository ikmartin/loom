<script lang="ts">
	// Review: one list of what waits for the person's decision, in the paper's order, read again whenever a log, the PDF or a save changes (`/api/waiting`). A sentence atop it states the whole; the queue chosen in the column narrows it. Each item opens in place to show what it stands on and is decided where it stands, by a POST from this page; a row acted on stays where it stood, saying what was done, with the act that takes it back, until Review is left.
	import { untrack } from 'svelte';
	import { send, waiting, type Item, type State } from './api';
	import ReviewItem from './ReviewItem.svelte';
	import { ui } from './ui.svelte';
	import { review as words, type Queue } from './words/review';

	let { now, connected }: { now: State | null; connected: boolean } = $props();
	let list = $state.raw<{ pdf: number | null; items: Item[] } | null>(null);
	let opened = $state<string | null>(null);
	let acted = $state.raw(new Map<string, { item: Item; at: number; done: string }>());
	let busy = $state<string | null>(null);
	let refused = $state.raw<Record<string, string>>({});

	const queueOf = (i: Item): Queue => (i.kind === 'check' ? 'checks' : i.kind === 'gap' ? 'gaps' : (`${i.kind}s` as Queue));

	// what waits, read afresh when a log, the PDF or a save changes
	$effect(() => {
		void [now?.records, now?.pdf, now?.pages];
		if (connected) untrack(() => void load());
	});

	async function load(): Promise<void> {
		const got = await waiting().catch(() => null);
		if (!got) return;
		list = got;
		const n: Partial<Record<Queue, number>> = { all: got.items.length };
		for (const i of got.items) n[queueOf(i)] = (n[queueOf(i)] ?? 0) + 1;
		ui.counts = n;
	}

	/** The list as shown: what waits, each row acted on back where it stood. */
	const rows = $derived.by(() => {
		const out = (list?.items ?? []).filter((i) => !acted.has(i.id));
		for (const a of [...acted.values()].sort((x, y) => x.at - y.at)) out.splice(Math.min(a.at, out.length), 0, a.item);
		return out.filter((i) => ui.queue === 'all' || queueOf(i) === ui.queue);
	});

	/** Do `act` to `item` as its POST asks, then keep its row where it stood with what was done, or take it back out. */
	async function act(item: Item, what: string): Promise<void> {
		const { id } = item;
		const record = item.record ?? id;
		const [path, body]: [string, object] = {
			keep: ['/api/keep', { id: record }],
			undo: [acted.get(item.id)?.done === 'kept' ? '/api/undo' : '/api/reopen', { id: record }],
			reopen: ['/api/reopen', { id }],
			discard: ['/api/discard', { id: record }],
			resolve: ['/api/resolve', { id }],
			redo: ['/api/redo', { id: record }],
			drop: ['/api/drop', { id }],
			check: ['/api/checks', { v: list?.pdf, result: item.result }]
		}[what] as [string, object];
		busy = item.id;
		const answer = await send(path, body);
		busy = null;
		refused = { ...refused, [item.id]: answer.ok ? '' : words.refused(answer.body.error, answer.body.message) };
		if (!answer.ok) return;
		const next = new Map(acted);
		const done = { keep: 'kept', discard: 'discarded', resolve: 'resolved', check: 'checked' }[what];
		if (done) next.set(item.id, { item, at: (list?.items ?? []).findIndex((i) => i.id === item.id), done });
		else next.delete(item.id);
		acted = next;
		await load();
	}
</script>

<section class="review" aria-label={words.name}>
	<header>
		<p class="whole">{list ? words.whole(ui.counts) : words.loading}</p>
		{#if ui.queue !== 'all'}<p class="only">{words.only(words.queues[ui.queue])}</p>{/if}
	</header>
	<div class="list">
		{#each rows as item (item.id)}
			<ReviewItem
				{item}
				open={opened === item.id}
				done={acted.get(item.id)?.done ?? null}
				busy={busy === item.id}
				refused={refused[item.id] || null}
				ontoggle={() => (opened = opened === item.id ? null : item.id)}
				onact={(what) => void act(item, what)}
			/>
		{:else}
			{#if list && ui.queue !== 'all'}<p class="none">{words.none}</p>{/if}
		{/each}
	</div>
</section>

<style>
	.review {
		height: 100%;
		overflow: auto;
		padding: var(--gap-wide) var(--gap-wide) 40vh;
	}
	header,
	.list {
		max-width: 52rem;
		margin: 0 auto;
	}
	header {
		margin-bottom: var(--gap);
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
