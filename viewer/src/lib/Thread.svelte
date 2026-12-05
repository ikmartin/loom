<script lang="ts">
	// A comment's or a suggestion's flat thread: each reply, oldest first, its author and day above its words; a line saying so while an agent is left to answer the person's last; and, while the record takes replies (`onreply`), a field and Reply, or ⌘Enter, which empties the field once loom has filed it. The field comes after the replies, so a reply sent grows the thread above it and leaves text, never a control, where the pointer was; once an act closes the record, the field's place, and the line's, are held empty (`room`), so the acts below them stay where they were.
	import type { Reply } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Tex from './Tex.svelte';
	import { docs } from './words/docs';

	const words = docs.records;

	let {
		thread = [],
		waiting = false,
		busy = false,
		place = 'below',
		room = false,
		onreply
	}: {
		thread?: Reply[];
		/** Whether an agent is left to answer the person's last reply. */
		waiting?: boolean;
		busy?: boolean;
		place?: Placement;
		/** Hold the field's place, empty, where it takes no reply now. */
		room?: boolean;
		/** Send a reply; true once loom has filed it. */
		onreply?: (text: string) => Promise<boolean>;
	} = $props();
	let text = $state('');

	async function send(): Promise<void> {
		if (!text.trim() || busy || !onreply) return;
		if (await onreply(text)) text = '';
	}
</script>

{#if thread.length}
	<ol class="thread" aria-label={words.thread}>
		{#each thread as r, i (i)}
			<li><span class="who">{words.by(r.name || r.by, r.time)}</span><Tex tex={r.body} /></li>
		{/each}
	</ol>
{/if}
{#if waiting}<p class="waiting" class:held={!onreply && room}>{words.answering}</p>{/if}
{#if onreply || room}
	<div class="reply" class:held={!onreply} aria-hidden={!onreply} inert={!onreply}>
		<textarea
			bind:value={text}
			rows="2"
			aria-label={words.replyField}
			placeholder={words.replyField}
			onkeydown={(e) => {
				if (e.key !== 'Enter' || !(e.metaKey || e.ctrlKey)) return;
				e.preventDefault();
				void send();
			}}
		></textarea>
		<button use:hovercard={{ text: words.replyHint, place, delay: QUICK }} disabled={busy || !text.trim()} onclick={() => void send()}>{words.reply}</button>
	</div>
{/if}

<style>
	.thread {
		margin: 6px 0 0;
		padding: 0 0 0 8px;
		list-style: none;
		border-left: 2px solid var(--rule);
	}
	.thread li + li {
		margin-top: 6px;
	}
	.who {
		display: block;
		color: var(--ink-faint);
		font-size: 12px;
	}
	.waiting {
		margin: 4px 0 0;
		color: var(--ink-soft);
		font-size: 12px;
	}
	.reply {
		display: flex;
		gap: var(--gap-tight, 6px);
		align-items: flex-end;
		margin-top: 6px;
	}
	.held {
		visibility: hidden;
	}
	textarea {
		flex: 1;
		min-width: 0;
		min-height: 28px;
		resize: none;
		font: inherit;
		padding: 4px 6px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
	}
	button {
		min-height: 28px;
		padding: 3px 10px;
		font: inherit;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--paper);
		color: var(--ink);
		cursor: pointer;
	}
	button:disabled {
		opacity: 0.5;
		cursor: default;
	}
</style>
