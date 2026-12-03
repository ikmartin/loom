<script lang="ts">
	// A record's card beside the page: an opened note (its words, its author, and the words it was filed on where the page now differs), or a suggested edit, its changed words typeset from source, the old struck and the new marked, with Keep, and Undo once kept; a stale one says it cannot be kept and offers to leave it for an agent to redo, or says it is left, or that its new text already stands, and offers Discard.
	import type { Note, Suggestion } from './api';
	import { changed, fragment } from './tex';
	import Tex from './Tex.svelte';
	import { ui } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.records;

	let {
		note = null,
		suggestion = null,
		kept = false,
		refused = null,
		busy = false,
		style,
		onheight,
		onkeep,
		onundo,
		onredo,
		ondiscard,
		onclose
	}: {
		note?: Note | null;
		suggestion?: Suggestion | null;
		kept?: boolean;
		refused?: string | null;
		busy?: boolean;
		style: string;
		onheight: (px: number) => void;
		onkeep?: () => void;
		onundo?: () => void;
		onredo?: () => void;
		ondiscard?: () => void;
		onclose?: () => void;
	} = $props();
	let height = $state(0);

	$effect(() => onheight(height));
</script>

{#if note}
	<div class="card note" role="dialog" aria-label={words.opened} data-record={note.id} {style} bind:clientHeight={height}>
		<header>
			<span>{words.by(note.by, note.time)}</span>
			<button class="icon-button" title={words.close} aria-label={words.close} onclick={onclose}>×</button>
		</header>
		{#if note.body}<p><Tex tex={note.body} /></p>{/if}
		{#if note.quote && note.quote !== note.now}
			<p class="was"><span class="label">{words.originally}</span> <Tex tex={note.quote} /></p>
		{/if}
	</div>
{:else if suggestion}
	<div class="card suggestion" class:stale={suggestion.state === 'stale'} role="group" aria-label={words.card} data-record={suggestion.id} {style} bind:clientHeight={height}>
		<header>
			<span>{words.suggestion} · {suggestion.by}</span>
			{#if kept}<button class="icon-button" title={words.close} aria-label={words.close} onclick={onclose}>×</button>{/if}
		</header>
		<p class="edit"><Tex html={changed(fragment(suggestion.old), fragment(suggestion.new), ui.names, 6)} /></p>
		{#if suggestion.body}<p class="why"><Tex tex={suggestion.body} /></p>{/if}
		{#if refused}<p class="refused">{refused}</p>{/if}
		{#if !kept && suggestion.state === 'stale'}<p class="said">{suggestion.made ? words.made : suggestion.task ? words.asked : words.stale}</p>{/if}
		<div class="actions">
			{#if kept}
				<span class="said">{words.kept}</span>
				<button onclick={onundo} disabled={busy}>{words.undo}</button>
			{:else if suggestion.state === 'stale'}
				{#if !suggestion.task && !suggestion.made}<button title={words.redoHint} onclick={onredo} disabled={busy}>{words.redo}</button>{/if}
				<button onclick={ondiscard} disabled={busy}>{words.discard}</button>
			{:else}
				<button class="primary" onclick={onkeep} disabled={busy}>{words.keep}</button>
			{/if}
		</div>
	</div>
{/if}

<style>
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		color: var(--ink-faint);
		font-size: 12px;
		min-height: 20px;
	}
	p {
		margin: 4px 0;
	}
	.why :global(.tex) {
		font-size: 12.5px;
	}
	.why,
	.label,
	.said {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.stale .edit {
		color: var(--ink-soft);
	}
	.refused {
		color: var(--state-incomplete);
	}
</style>
