<script lang="ts">
	// The suggestion an agent's suggestion revises or redoes, under the new one's why: a quiet line naming it, which unfolds in place to its edit, its why and its thread, read only, so the person sees what their reply asked beside what the agent made of it.
	import type { Revised } from './api';
	import { namesHere } from './names';
	import { changed, fragment } from './tex';
	import Tex from './Tex.svelte';
	import Thread from './Thread.svelte';
	import { docs } from './words/docs';

	const words = docs.records;
	const names = namesHere();

	let { was, note = false }: { was: Revised; note?: boolean } = $props();
	let open = $state(false);
	const cut = (tex: string) => fragment(tex, note ? false : undefined);
</script>

<div class="revised">
	<button class="toggle" aria-expanded={open} onclick={() => (open = !open)}>{words.revises(was.thread.some((r) => r.by === 'person'))}</button>
	{#if open}
		<div class="was">
			<p><Tex html={changed(cut(was.old), cut(was.new), names(), 6)} /></p>
			{#if was.body}<p><Tex said tex={was.body} /></p>{/if}
			<Thread id={was.id} thread={was.thread} />
		</div>
	{/if}
</div>

<style>
	.revised {
		color: var(--ink-soft);
		font-size: 12px;
	}
	/* a link's look, as the thread's earlier replies have: its classes doubled to weigh over the card's own buttons (`.cards .card button`) */
	.revised.revised > button.toggle.toggle {
		all: unset;
		display: inline-flex;
		align-items: center;
		min-height: 24px;
		color: var(--link);
		font-size: 12px;
		cursor: pointer;
	}
	.revised.revised > button.toggle.toggle:hover,
	.revised.revised > button.toggle.toggle:focus-visible {
		text-decoration: underline;
	}
	/* the earlier suggestion set in from the new one's text, as a quote is */
	.was {
		padding-left: 8px;
		border-left: 2px solid var(--rule);
	}
	p {
		margin: 4px 0;
	}
</style>
