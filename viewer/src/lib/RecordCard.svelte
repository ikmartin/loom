<script lang="ts">
	// A record's card over the page: a note (its words, its author, the words it was filed on where the page now differs) with Resolve; or a suggested edit, its changed words typeset from source, the old struck and the new marked, with Preview, Discard and Keep, or, stale, saying it cannot be kept or previewed and offering to leave it for an agent to redo, or that it is left, or that its new text already stands, and Discard. Once an act is done the card says so and offers the act that takes it back in its place: Undo after Keep, Reopen after Discard or Resolve. × closes it.
	import type { Snippet } from 'svelte';
	import type { Note, Suggestion } from './api';
	import { changed, fragment } from './tex';
	import Tex from './Tex.svelte';
	import { ui } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.records;

	let {
		note = null,
		suggestion = null,
		done = null,
		refused = null,
		busy = false,
		previewing = false,
		preview,
		style,
		onheight,
		onkeep,
		onundo,
		onredo,
		ondiscard,
		onresolve,
		onreopen,
		onpreview,
		onclose,
		onpointerenter,
		onpointerleave
	}: {
		note?: Note | null;
		suggestion?: Suggestion | null;
		/** What the person did on this card, still on screen: `kept`, `discarded` or `resolved`. */
		done?: 'kept' | 'discarded' | 'resolved' | null;
		refused?: string | null;
		busy?: boolean;
		previewing?: boolean;
		/** How the suggestion prints, drawn under its words while `previewing`. */
		preview?: Snippet;
		style: string;
		onheight: (px: number) => void;
		onkeep?: () => void;
		onundo?: () => void;
		onredo?: () => void;
		ondiscard?: () => void;
		onresolve?: () => void;
		onreopen?: () => void;
		onpreview?: () => void;
		onclose?: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
	} = $props();
	let height = $state(0);

	$effect(() => onheight(height));
</script>

{#snippet head(text: string)}
	<header>
		<span>{text}</span>
		<button class="icon-button" title={words.close} aria-label={words.close} onclick={onclose}>×</button>
	</header>
{/snippet}

{#if note}
	<div class="card note" role="dialog" tabindex="-1" aria-label={words.opened} data-record={note.id} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
		{@render head(words.by(note.by, note.time))}
		{#if note.body}<p><Tex tex={note.body} /></p>{/if}
		{#if note.quote && note.quote !== note.now}
			<p class="was"><span class="label">{words.originally}</span> <Tex tex={note.quote} /></p>
		{/if}
		{#if refused}<p class="refused">{refused}</p>{/if}
		<div class="actions">
			{#if done}
				<span class="said">{words.resolved}</span>
				<button onclick={onreopen} disabled={busy}>{words.reopen}</button>
			{:else}
				<button onclick={onresolve} disabled={busy}>{words.resolve}</button>
			{/if}
		</div>
	</div>
{:else if suggestion}
	{@const stale = !done && suggestion.state === 'stale'}
	<div class="card suggestion" class:stale role="dialog" tabindex="-1" aria-label={words.card} data-record={suggestion.id} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
		{@render head(`${words.suggestion} · ${suggestion.by}`)}
		<p class="edit"><Tex html={changed(fragment(suggestion.old), fragment(suggestion.new), ui.names, 6)} /></p>
		{#if suggestion.body}<p class="why"><Tex tex={suggestion.body} /></p>{/if}
		{#if previewing && !done && !stale}{@render preview?.()}{/if}
		{#if refused}<p class="refused">{refused}</p>{/if}
		{#if stale}<p class="said">{suggestion.made ? words.made : suggestion.task ? words.asked : words.stale}</p>{/if}
		<div class="actions">
			{#if done}
				<span class="said">{done === 'kept' ? words.kept : words.discarded}</span>
				<button onclick={done === 'kept' ? onundo : onreopen} disabled={busy}>{done === 'kept' ? words.undo : words.reopen}</button>
			{:else if stale}
				{#if !suggestion.task && !suggestion.made}<button title={words.redoHint} onclick={onredo} disabled={busy}>{words.redo}</button>{/if}
				<button onclick={ondiscard} disabled={busy}>{words.discard}</button>
			{:else}
				<button class="quiet" aria-pressed={previewing} title={docs.preview.hint} onclick={onpreview}>{docs.preview.show}</button>
				<button onclick={ondiscard} disabled={busy}>{words.discard}</button>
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
		margin: -4px -6px 0 0;
		color: var(--ink-faint);
		font-size: 12px;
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
	.actions .said {
		margin-right: auto;
	}
	.stale .edit {
		color: var(--ink-soft);
	}
	.refused {
		color: var(--state-incomplete);
	}
	.actions .quiet {
		margin-right: auto;
		border-color: transparent;
		background: none;
		color: var(--ink-soft);
	}
	.actions .quiet[aria-pressed='true'] {
		color: var(--ink);
		background: var(--neutral-wash);
	}
</style>
