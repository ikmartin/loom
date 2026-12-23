<script lang="ts">
	// Review: one list of what waits for the person's decision, in the paper's order, read again whenever a log, the PDF or a save changes, or a scan of the person's folder of PDFs ends (`/api/waiting`); or, from the column's foot, what they decided in the last seven days. A sentence atop it, which stays in view, states the whole; the queue chosen in the column narrows it, and so does a document chosen there, where the quilt has more than one with something in it, when each row says which it stands in, as one on a Markdown or Org file always does; under it, how many records stand on a document no compile here has placed, or on a name no document has now. Each item opens in place, and is decided where it stands by a POST from this page. Rows never move under the pointer: a list read while it is over them waits until it leaves, marking each row the logs have moved on from meanwhile, which then offers nothing; a row acted on stays between the neighbours it had on screen, saying what was done, with the act that takes it back where the pointer is, until Review is left; an undone Keep stays so until the compile that places it again, and an edit left for an agent or taken back shows the task or the edit at once. The sentence atop it wraps where the pane is narrow and stands two lines tall, so no count it gives moves the rows. j and k move between rows.
	import { tick, untrack } from 'svelte';
	import { send, waiting, type Answer, type Item, type Reply, type State, type Waiting } from './api';
	import Glance from './Glance.svelte';
	import ReviewItem, { offered } from './ReviewItem.svelte';
	import { isNote, named } from './documents';
	import type { Names } from './tex';
	import { macrosOf } from './macros.svelte';
	import { proposing } from './proposing.svelte';
	import { replies } from './replies.svelte';
	import { edits } from './edits.svelte';
	import { scan } from './scan.svelte';
	import { ui } from './ui.svelte';
	import { QUEUES, review as words, type Queue } from './words/review';

	/** A row acted on, by the id of the row of the list it covers: the item it shows (an edit left for an agent shows its task), the ids of its neighbours on screen then, what was done (null once taken back, until the list holds it again), the act pressed and those after it, whose places the act taking it back holds, what the act made (a confirmation's id), and the queue it was done in, where it stays shown whatever its kind became. */
	type Pin = { item: Item; before: string | null; after: string | null; done: string | null; pressed: string; trail: string[]; made?: string; queue: Queue };

	let { now, connected }: { now: State | null; connected: boolean } = $props();
	let incoming = $state.raw<Waiting | null>(null);
	let list = $state.raw<Waiting | null>(null);
	let over = $state(false);
	let opened = $state<string | null>(null);
	let pins = $state.raw(new Map<string, Pin>());
	let busy = $state<string | null>(null);
	let refused = $state.raw<Record<string, string>>({});
	/** Why the PDF of each proposed work acted on was not kept, by its id: '' where no reason is known, null once it was kept or the Add taken back; the list says it of one not acted on here (`unkept`). */
	let unkept = $state.raw<Record<string, string | null>>({});
	let seeing = $state<{ document: string; at: { page: number; y: number } | number } | null>(null);
	let section: HTMLElement;

	const queueOf = (i: Item): Queue => (i.agents ? 'agents' : i.kind === 'todo' ? 'todos' : i.kind === 'task' ? 'tasks' : (`${i.kind}s` as Queue));
	/** Whether a queue stands under Waiting for you, and so in Everything. */
	const mine = (q: Queue) => (QUEUES as readonly Queue[]).includes(q);
	const deciding = $derived(ui.queue === 'decided');

	const compiled = $derived(Object.entries(now?.docs ?? {}).map(([d, s]) => `${d} ${s.pdf}`).join('\n'));
	// what waits, read afresh when a log, the PDF or a save changes, or a scan of the person's folder ends
	$effect(() => {
		void [now?.records, compiled, now?.pages, scan.ended];
		if (connected) untrack(() => void load());
	});

	async function load(): Promise<void> {
		const got = await waiting().catch(() => null);
		if (!got) return;
		keep(got);
		incoming = got;
	}

	/** Keep the row the person is writing a reply on, and their words with it, where `got` says an agent resolved its comment, the pointer over the list or not: pinned before the list is read, so its field never goes. */
	function keep(got: Waiting): void {
		const at = deciding ? -1 : all.findIndex((i) => i.id === opened);
		const closing = at >= 0 && replies.open[all[at].id] && !pinOf(all[at].id)?.done ? got.decided.find((i) => i.id === opened)?.closing : undefined;
		if (closing) pins = new Map(pins).set(key(all[at].id), { item: { ...all[at], closing }, before: all[at - 1]?.id ?? null, after: all[at + 1]?.id ?? null, done: 'closed', pressed: '', trail: [], queue: ui.queue });
	}

	/** Whether an item stands in the document the list is narrowed to, or the list is not. */
	/** What a row's words read by: its document's macros, what its PDF prints, the library's ids by head, and a label named in them shown at its place over Review. */
	function namesOf(document: string): Names {
		if (isNote(document)) return { note: true };
		const printed = list?.pdfs[document]?.printed;
		return { ...printed, macros: document ? macrosOf(document, list?.pdfs[document]?.v) : undefined, nodes: list?.nodes, go: (label) => printed?.at?.[label] && (seeing = { document, at: printed.at[label] }) };
	}
	const within = (i: Item) => !ui.narrowed || i.document === ui.narrowed;
	const waits = $derived((incoming?.items ?? []).filter(within));
	/** How many of the tasks waiting for an agent are the library's, how many are runs, and how many answer a reply of the person's. */
	const works = $derived(waits.filter((i) => i.work && i.asks).length);
	const runs = $derived(waits.filter((i) => i.asks === 'run').length);
	const answers = $derived(waits.filter((i) => i.asks === 'reply').length);
	// what the column counts: each queue's items, and each document's among what waits for the person
	$effect(() => {
		if (!incoming) return;
		const n: Partial<Record<Queue, number>> = { decided: incoming.decided.filter(within).length };
		for (const i of waits) n[queueOf(i)] = (n[queueOf(i)] ?? 0) + 1;
		ui.counts = { ...n, all: waits.filter((i) => mine(queueOf(i))).length };
		const found = new Set([...incoming.items, ...incoming.decided].map((i) => i.document).filter(Boolean));
		for (const d of [...Object.keys({ ...incoming.unplaced, ...incoming.gone }), ui.narrowed].filter(Boolean)) found.add(d);
		ui.papers = [...found].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })).map((path) => ({ path, n: incoming!.items.filter((i) => i.document === path && mine(queueOf(i))).length }));
	});
	const several = $derived(ui.papers.length > 1);
	const titles = $derived(named(ui.papers.map((p) => p.path)));
	const left = (of: Record<string, number> = {}) => Object.entries(of).filter(([d]) => !ui.narrowed || d === ui.narrowed).map(([d, n]): [string, number, number] => [d, n, incoming?.unlisted?.[d]?.agents ?? 0]);
	/** Each document Decided can list none of, with how many comments agents resolved there lately. */
	const elsewhere = $derived(Object.entries(incoming?.unlisted ?? {}).filter(([d, n]) => n.resolved && (!ui.narrowed || d === ui.narrowed)).map(([d, n]): [string, number] => [d, n.resolved]));
	/** Whether Decided leaves out what agents resolved; and how many of those it holds. */
	let own = $state(false);
	const theirs = $derived((incoming?.decided ?? []).filter((i) => i.closing && within(i)).length);
	const unplaced = $derived(left(incoming?.unplaced));
	const gone = $derived(left(incoming?.gone));

	/** Whether a pin shows a row waiting, its own acts live: one taken back, an edit left for an agent, a task to redo an edit dropped; a library's task dropped is done with. */
	const live = (pin: Pin) => pin.done === null || pin.done === 'asked' || pin.done === 'later' || (pin.done === 'dropped' && !pin.item.asks);

	// the list read is shown once the pointer is off the rows; a pin showing a row waiting is let go, the list saying how it stands, and an undone Keep once the list places it
	$effect(() => {
		const got = incoming;
		if (!got || untrack(() => over)) return;
		list = got;
		const next = new Map(untrack(() => pins));
		for (const [k, pin] of next) {
			const placed = got.items.some((i) => i.id === pin.item.id && i.state === 'placed');
			if (k.startsWith('all:') && (live(pin) || (pin.done === 'undone' && placed))) next.delete(k);
		}
		pins = next;
	});

	// one reopened so stands in its own list, as the person's, once another is chosen
	$effect(() => {
		void ui.queue;
		untrack(() => (pins = new Map([...pins].filter(([k, p]) => deciding || p.done !== 'yours' || !k.startsWith('all:')))));
	});

	/** A row's pin, by the list it stands in: what waits, or what was decided. */
	const key = (id: string) => `${deciding ? 'decided' : 'all'}:${id}`;

	/** Every row of the list on screen, whatever the queue: the list read, each pinned row between the neighbours it had, a pin whose neighbours are pinned placed once they are. */
	const all = $derived.by(() => {
		const out = ((deciding ? list?.decided : list?.items) ?? []).filter((i) => !pins.has(key(i.id)));
		let left = [...pins].filter(([k]) => k.startsWith(key('')));
		while (left.length) {
			const placed = left.filter(([, pin]) => {
				const after = out.findIndex((i) => i.id === pin.before);
				const before = out.findIndex((i) => i.id === pin.after);
				if (after < 0 && before < 0) return false;
				out.splice(after >= 0 ? after + 1 : before, 0, pin.item);
				return true;
			});
			if (!placed.length) out.push(...left.map(([, pin]) => pin.item));
			left = placed.length ? left.filter((x) => !placed.includes(x)) : [];
		}
		return out;
	});
	const rows = $derived(all.filter((i) => within(i) && (deciding ? !(own && i.closing) : pinOf(i.id)?.queue === ui.queue || (ui.queue === 'all' ? mine(queueOf(i)) : queueOf(i) === ui.queue))));
	/** The key of the pin showing a row, by the row's id; its own key where none does. */
	const keyOf = (id: string) => (pins.has(key(id)) ? key(id) : ([...pins].find(([k, p]) => k.startsWith(key('')) && p.item.id === id)?.[0] ?? key(id)));
	const pinOf = (id: string) => pins.get(keyOf(id));
	const doneOf = (i: Item) => (pinOf(i.id) ? (pinOf(i.id)?.done ?? null) : deciding ? (i.done ?? null) : null);

	/** Each row on screen the logs have moved on from since the list was read, while the pointer rested on it: why it offers nothing now. */
	const moved = $derived.by(() => {
		const out: Record<string, string> = {};
		if (!incoming || !list || incoming === list || deciding) return out;
		for (const i of all) {
			const pin = pinOf(i.id);
			const j = incoming.items.find((x) => x.id === i.id);
			if ((pin && !live(pin)) || (j && j.kind === i.kind && j.state === i.state && !!j.made === !!i.made)) continue;
			out[i.id] = words.moved(incoming.items.some((x) => x.redoes && x.redoes === (i.record ?? i.id)));
		}
		return out;
	});

	/** Do `what` to `item` as its POST asks (a `reply` saying `said`, or an `unreply` taking one back, the reply `key`), then pin its row where it stood, saying what was done; the POST's answer where done, null where refused. A comment's reply that leaves an agent to answer it pins its row as replied; any other reply, or one taken back, pins it waiting still, its thread as it now stands, until the list is read again. */
	async function act(item: Item, what: string, key = '', said = '', more: object = {}): Promise<Answer['body'] | null> {
		const { id, document } = item;
		const record = item.record ?? id;
		const text = what === 'keep' && record in edits ? edits[record] : undefined;
		const done = doneOf(item);
		const k = keyOf(id);
		const was = pins.get(k);
		const shown = offered(item, opened === id);
		const [path, body]: [string, object] = {
			keep: ['/api/keep', { document, id: record, ...(text === undefined ? {} : { new: text }) }],
			undo: [done === 'kept' ? '/api/undo' : '/api/reopen', { id: record }],
			reopen: ['/api/reopen', { id }],
			discard: ['/api/discard', { id: record }],
			resolve: ['/api/resolve', { id }],
			delete: ['/api/delete', { id }],
			redo: ['/api/redo', { document, id: record }],
			drop: ['/api/drop', { id }],
			withdraw: ['/api/withdraw', { id: was?.made ?? id }],
			reply: ['/api/reply', { id: record, body: said, reply: key, ...(done === 'closed' ? { reopen: true } : {}) }],
			unreply: ['/api/unreply', { id: record, reply: key }],
			confirm: ['/api/confirm', { document, v: list?.pdfs[document]?.v, result: item.result }],
			copy: ['/api/library/copy', { work: item.work?.id, pdf: item.pdf }],
			aside: ['/api/library/aside', { work: item.work?.id, pdf: item.pdf }],
			unaside: ['/api/library/aside', { work: item.work?.id, pdf: item.pdf, back: true }],
			add: ['/api/library/proposal/add', { id, ...proposing.sent(item) }],
			same: ['/api/library/proposal/decide', { id, outcome: 'same', ...more }],
			decline: ['/api/library/proposal/decide', { id, outcome: 'declined', ...more }],
			later: ['/api/library/proposal/decide', { id, outcome: 'later' }],
			undecide: ['/api/library/proposal/decide', { id, outcome: 'reopened' }],
			refetch: ['/api/library/proposal/pdf', { id }]
		}[what] as [string, object];
		busy = id;
		const answer = await send(path, body);
		busy = null;
		refused = { ...refused, [id]: answer.ok ? '' : words.refused(answer.body.error, answer.body.message) };
		if (what === 'add' || what === 'refetch' || what === 'undecide') unkept = { ...unkept, [id]: answer.ok && answer.body.unkept ? words.refused((answer.body.unkept as Answer['body']).error, (answer.body.unkept as Answer['body']).message) : what === 'refetch' && !answer.ok ? (unkept[id] ?? '') : null };
		if (!answer.ok) return null;
		if (text !== undefined) {
			item = { ...item, edited: text === item.new ? null : text };
			delete edits[record];
		}
		const at = all.findIndex((i) => i.id === id);
		const now = what === 'reopen' && (item.agents || item.closing) ? 'yours' : what === 'undecide' && answer.body.removed ? 'unadded' : what === 'refetch' ? done : deciding ? 'back' : ({ keep: 'kept', discard: 'discarded', resolve: 'resolved', delete: 'deleted', confirm: 'confirmed', redo: 'asked', drop: 'dropped', copy: 'copied', aside: 'aside', unaside: null, add: 'added', same: 'same', decline: 'declined', later: 'later', undecide: null, refetch: done, reply: answer.body.task && item.kind === 'comment' ? 'replied' : null, unreply: null, undo: done === 'kept' ? 'undone' : null }[what] ?? null);
		const made = typeof answer.body.id === 'string' ? answer.body.id : undefined;
		// the edit and its task stand in one place under two ids: the row shows the one now, where the other was
		const shows: Item = what === 'later' ? { ...item, state: 'later' } : what === 'redo' && made ? { ...item, kind: 'task', id: made, record } : what === 'drop' && !item.asks ? { ...item, kind: 'suggestion', id: record } : what === 'reply' ? { ...item, thread: [...(item.thread ?? []).filter((r) => r.id !== key), answer.body.reply as Reply] } : what === 'unreply' ? { ...item, thread: (item.thread ?? []).filter((r) => r.id !== key) } : item;
		const held = was?.done ? was : { pressed: what, trail: shown.includes(what) ? shown.slice(shown.indexOf(what) + 1) : [] };
		const near = { before: was?.before ?? all[at - 1]?.id ?? null, after: was?.after ?? all[at + 1]?.id ?? null };
		pins = new Map(pins).set(k, { item: shows, ...near, done: now, pressed: held.pressed, trail: held.trail, made: made ?? was?.made, queue: was?.queue ?? ui.queue });
		await load();
		return answer.body;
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
		<p class="whole">
			<span class="yours">{!list ? words.loading : deciding ? words.decided((ui.counts.decided ?? 0) - (own ? theirs : 0), own && theirs > 0) : words.whole(ui.counts)}</span>
			{#if list && !deciding && words.agents(ui.counts, works, answers, runs)}{' '}<span class="agents">{words.agents(ui.counts, works, answers, runs)}</span>{/if}
		</p>
		{#if ui.narrowed || (ui.queue !== 'all' && !deciding)}<p class="only">{words.only(ui.queue === 'all' || deciding ? '' : words.queues[ui.queue], ui.narrowed)}</p>{/if}
		{#if unplaced.length && !deciding}<p class="only">{words.unplaced(unplaced)}</p>{/if}
		{#if elsewhere.length && deciding}<p class="only">{words.elsewhere(elsewhere)}</p>{/if}
		{#if theirs && deciding}<p class="only"><button class="own" onclick={() => (own = !own)}>{own ? words.every(theirs) : words.own}</button></p>{/if}
		{#if gone.length && !deciding}<p class="only">{words.lost(gone)}</p>{/if}
	</header>
	<div class="list" role="presentation" onpointerenter={() => (over = true)} onpointerleave={() => ((over = false), incoming && (incoming = { ...incoming }))}>
		{#each rows as item (item.id)}
			<ReviewItem
				{item}
				open={opened === item.id}
				done={doneOf(item)}
				pressed={pinOf(item.id)?.pressed}
				trail={pinOf(item.id)?.trail}
				moved={moved[item.id] ?? null}
				busy={busy === item.id}
				refused={refused[item.id] || null}
				unkept={item.id in unkept ? unkept[item.id] : item.unkept ? '' : null}
				paper={item.document && (several || isNote(item.document)) ? titles[item.document] : ''}
				names={namesOf(item.document)}
				ontoggle={() => void toggle(item)}
				onact={(what, more) => void act(item, what, '', '', more)}
				onreply={async (said, key) => ((await act(item, 'reply', key, said))?.reply as Reply | undefined) ?? null}
				onfiled={() => (refused = { ...refused, [item.id]: '' })}
				onunreply={async (key) => !!(await act(pinOf(item.id)?.item ?? item, 'unreply', key))}
				onsee={() => (seeing = { document: item.document, at: item.at ?? item.lines?.[0] ?? 1 })}
			/>
		{:else}
			{#if list && (ui.queue !== 'all' || ui.narrowed)}<p class="none">{words.none}</p>{/if}
		{/each}
	</div>
	{#if seeing && (typeof seeing.at === 'number' || list?.pdfs[seeing.document])}<Glance document={seeing.document} pdf={list?.pdfs[seeing.document]?.v} at={seeing.at} onclose={() => (seeing = null)} />{/if}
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
	/* wrapped where the pane is narrow, never clipped, and two lines tall whatever it counts, so a change of count that wraps it moves no row under the pointer */
	.whole {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 12px;
		align-items: baseline;
		align-content: flex-start;
		min-height: calc(2 * 1.45 * 14px + 2px);
		margin: 0;
		font-size: 14px;
		line-height: 1.45;
	}
	.agents {
		color: var(--ink-soft);
		font-size: 12.5px;
	}
	.own {
		padding: 0;
		font: inherit;
		color: var(--link);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.only,
	.none {
		margin: 4px 0 0;
		color: var(--ink-soft);
		font-size: 12.5px;
	}
</style>
