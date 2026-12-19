<script lang="ts">
	// A comment's or a suggestion's flat thread, under the acts that decide it: its last two replies, oldest first, each its author and day above its words, the earlier ones folded behind "N earlier replies", which unfolds in place; then, while its field is open (`replies`, by the record's id, so a draft follows no other record and outlives the card), a field and Send, or ⌘Enter. A reply sent stands in the field's place, in the thread's face, with Undo where Send was, until the card or the row closes; Undo takes it back and puts its words in the field again. While the pointer rests on the card (`hold`) the thread shown waits, so an agent's answer moves nothing under it. A line beneath says so while an agent is left to answer the person's last reply.
	import { untrack } from 'svelte';
	import type { Reply } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import { replies, replyId } from './replies.svelte';
	import Tex from './Tex.svelte';
	import { docs, who } from './words/docs';

	const words = docs.records;

	let {
		id,
		thread = [],
		waiting = false,
		busy = false,
		place = 'below',
		hold = false,
		takes = false,
		closed = false,
		toggle = false,
		onreply,
		onfiled,
		onundo
	}: {
		/** The record's id, which keeps its draft. */
		id: string;
		thread?: Reply[];
		/** Whether an agent is left to answer the person's last reply. */
		waiting?: boolean;
		busy?: boolean;
		place?: Placement;
		/** Whether the pointer rests on the card: the thread shown waits until it leaves. */
		hold?: boolean;
		/** Whether the record takes a reply now. */
		takes?: boolean;
		/** Whether an agent resolved the comment while the person was on it, so that sending reopens it too. */
		closed?: boolean;
		/** Whether the thread offers Reply itself, under the replies, where no row of acts holds it. */
		toggle?: boolean;
		/** Send a reply; the reply as filed, null where loom refused it. */
		onreply?: (text: string, key: string) => Promise<Reply | null>;
		/** A reply whose answer was lost is seen to have been filed. */
		onfiled?: () => void;
		/** Take the reply `key` back; true once loom has. */
		onundo?: (key: string) => Promise<boolean>;
	} = $props();

	let shown = $state.raw<Reply[]>(untrack(() => thread));
	let sent = $state<Reply | null>(null);
	let gone = $state<string[]>([]);
	let unfolded = $state(false);
	let field: HTMLTextAreaElement | undefined = $state();

	$effect(() => {
		const t = thread;
		if (!hold) shown = t;
	});
	$effect(() => {
		if (replies.open[id]) untrack(() => field?.focus());
	});

	/** The replies shown: those standing, the one just sent apart, as it stands in the field's place. */
	const all = $derived(shown.filter((r) => r.id !== sent?.id && !gone.includes(r.id)));
	const seen = $derived(unfolded || all.length <= 2 ? all : all.slice(-2));
	const signed = (r: Reply) => words.by(`${who(r.by, r.name, r.called, r.client)}${r.closed ? ` ${words.closed}` : ''}`, r.time);
	const sends = $derived(closed ? words.sendAgain : words.send);

	async function send(): Promise<void> {
		const at = id; // once loom answers, this card may have closed or show another record
		const text = replies.drafts[at] ?? '';
		if (!text.trim() || busy || !onreply) return;
		let got = await onreply(text, (replies.keys[at] ??= replyId()));
		// an earlier Send of this draft was filed, its answer lost and its words changed since: what stands in the field goes as a reply of its own
		if (got && got.body !== text) got = await onreply(text, (replies.keys[at] = replyId()));
		if (got) filed(at, got);
	}

	/** Loom has filed record `at`'s draft as `r`: it stands in the field's place, or, where more was typed since, in the thread, what stands in the field a draft of its own. */
	function filed(at: string, r: Reply): void {
		delete replies.keys[at];
		if ((replies.drafts[at] ?? '') !== r.body) return;
		sent = r;
		delete replies.drafts[at];
		replies.open[at] = false;
	}
	// a reply whose answer was lost is in the thread loom gives next
	$effect(() => {
		const mine = thread.find((r) => r.id === replies.keys[id]);
		if (mine && !busy) untrack(() => (filed(id, mine), onfiled?.()));
	});

	async function undo(): Promise<void> {
		const [at, was] = [id, sent];
		if (!was || busy || !onundo || !(await onundo(was.id))) return;
		gone = [...gone, was.id];
		sent = null;
		replies.drafts[at] = was.body;
		replies.open[at] = true;
	}
</script>

{#snippet label(said: string)}
	<span class="sizer" aria-hidden="true">{sends}</span><span class="sizer" aria-hidden="true">{words.undo}</span><span>{said}</span>
{/snippet}

{#if all.length}
	<div class="replies">
		{#if seen.length < all.length}
			<button class="earlier" use:hovercard={{ text: words.earlierHint, place, delay: QUICK }} onclick={() => (unfolded = true)}>{words.earlier(all.length - seen.length)}</button>
		{/if}
		<ol class="thread" aria-label={words.thread}>
			{#each seen as r (r.id)}
				<li><span class="who">{signed(r)}</span><Tex said tex={r.body} /></li>
			{/each}
		</ol>
	</div>
{/if}
{#if sent}
	<div class="answer">
		<div class="said"><span class="who">{signed(sent)}</span><Tex said tex={sent.body} /></div>
		<button use:hovercard={{ text: words.unreplyHint, place, delay: QUICK }} disabled={busy} onclick={() => void undo()}>{@render label(words.undo)}</button>
	</div>
{:else if takes && replies.open[id]}
	<div class="answer">
		<textarea
			bind:this={field}
			value={replies.drafts[id] ?? ''}
			rows="2"
			aria-label={words.replyField}
			placeholder={words.replyField}
			oninput={(e) => (replies.drafts[id] = e.currentTarget.value)}
			onkeydown={(e) => {
				if (e.key !== 'Enter' || !(e.metaKey || e.ctrlKey)) return;
				e.preventDefault();
				void send();
			}}
		></textarea>
		<button use:hovercard={{ text: closed ? words.sendAgainHint : words.sendHint, place, delay: QUICK }} disabled={busy || !(replies.drafts[id] ?? '').trim()} onclick={() => void send()}>{@render label(sends)}</button>
	</div>
{:else if takes && toggle}
	<button class="quiet" use:hovercard={{ text: words.replyHint, place, delay: QUICK }} onclick={() => (replies.open[id] = true)}>{words.reply}</button>
{/if}
{#if waiting}<p class="waiting">{words.answering}</p>{/if}

<style>
	.thread {
		margin: 0;
		padding: 0 0 0 8px;
		list-style: none;
		border-left: 2px solid var(--rule);
	}
	.replies {
		margin-top: 6px;
	}
	.thread li + li {
		margin-top: 6px;
	}
	.who {
		display: block;
		color: var(--ink-faint);
		font-size: 12px;
	}
	.earlier {
		all: unset;
		display: inline-flex;
		align-items: center;
		min-height: 28px;
		padding: 0 6px;
		margin: -4px 0 0 4px;
		color: var(--link);
		font-size: 12px;
		cursor: pointer;
	}
	.earlier:hover,
	.earlier:focus-visible {
		text-decoration: underline;
	}
	.waiting {
		margin: 4px 0 0;
		color: var(--ink-soft);
		font-size: 12px;
	}
	/* the field and the reply sent in its place: one row, its button at the top right, so Undo stands where Send was */
	.answer {
		display: flex;
		gap: var(--gap-tight, 6px);
		align-items: flex-start;
		margin-top: 6px;
	}
	.said {
		flex: 1;
		min-width: 0;
		padding: 0 0 0 8px;
		border-left: 2px solid var(--rule);
	}
	textarea {
		flex: 1;
		min-width: 0;
		min-height: 28px;
		resize: none;
		padding: 4px 6px;
		font-family: var(--text-face);
		font-size: var(--card-text);
		line-height: 1.5;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
	}
	button:not(.earlier) {
		min-height: 28px;
		padding: 3px 10px;
		font: inherit;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--paper);
		color: var(--ink);
		cursor: pointer;
	}
	button.quiet {
		margin-top: 6px;
		border-color: transparent;
		background: none;
		color: var(--ink-soft);
	}
	button:disabled {
		opacity: 0.5;
		cursor: default;
	}
	/* Send and Undo sized alike, each to the wider of the two, so one stands exactly where the other was */
	.answer button {
		display: inline-grid;
		justify-items: center;
	}
	.answer button > span {
		grid-area: 1 / 1;
	}
	.sizer {
		visibility: hidden;
	}
</style>
