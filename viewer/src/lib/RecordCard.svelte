<script lang="ts">
	// A record's card over the page, headed by its variant's name drawn in its look, else its kind's in the plain look it has on the page: a comment (its words, its author, the words it was filed on where the page now differs) with Resolve and Delete, each holding its place once done with the act that takes it back, Reopen or Undo, the other held empty; or a suggestion, its changed words typeset from source, the old struck and the new marked, with Preview, Discard and Keep, or, stale, saying it cannot be kept or previewed and offering to leave it for an agent to redo, or that it is left, or that its new text already stands, and Discard. Once an act is done the card says so and offers the act that takes it back in its place: Undo after Keep or Delete, Reopen after Discard or Resolve; an undone Keep says it is being placed again, and offers nothing until the compile has. Either shows its thread of replies under its words, with a field to reply in while no act is done on the card (`Thread`). The preview opens under the acts, so they stay where they are; a preview wider than the card scrolls inside it, the card's head spanning it and its acts staying where they stood. Each button's hover card says what it does; × closes the card.
	import type { Snippet } from 'svelte';
	import type { Comment, Suggestion } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import { PLAIN, variantOf, vars } from './looks';
	import { shared } from './quilt.svelte';
	import Icon from './Icon.svelte';
	import { changed, fragment } from './tex';
	import Tex from './Tex.svelte';
	import Thread from './Thread.svelte';
	import { ui } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.records;

	let {
		comment = null,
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
		ondelete,
		onreopen,
		onpreview,
		onreply,
		onclose,
		onpointerenter,
		onpointerleave,
		place = 'below'
	}: {
		comment?: Comment | null;
		suggestion?: Suggestion | null;
		/** What the person did on this card, still on screen: `kept`, `discarded`, `resolved`, `deleted`, or `undone` until the compile places the edit again. */
		done?: 'kept' | 'discarded' | 'resolved' | 'deleted' | 'undone' | null;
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
		ondelete?: () => void;
		onreopen?: () => void;
		onpreview?: () => void;
		/** Send a reply in the record's thread; true once loom has filed it. */
		onreply?: (text: string) => Promise<boolean>;
		onclose?: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** Where its buttons' hover cards open: away from the words it is about, `above` where it stands over them. */
		place?: Placement;
	} = $props();
	let height = $state(0);

	$effect(() => onheight(height));
</script>

{#snippet head(kind: 'comment' | 'suggestion', id: string | undefined, text: string)}
	{@const v = variantOf(kind, id, shared.settings.variants)}
	{@const look = v ?? PLAIN[kind]}
	<header>
		<span><span class="look-sample look-{look.style}" style={vars(look)}>{v ? v.name : kind === 'comment' ? words.comment : words.suggestion}</span> · {text}</span>
		<button class="icon-button" aria-label={words.close} use:hovercard={{ text: words.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
{/snippet}

{#snippet slot(sizes: string[], shown: [string, string, (() => void) | undefined] | null)}
	{#if shown}
		<button class="slot" use:hovercard={{ text: shown[1], place, delay: QUICK }} onclick={shown[2]} disabled={busy}>{#each sizes as s (s)}<span class="sizer" aria-hidden="true">{s}</span>{/each}<span>{shown[0]}</span></button>
	{:else}
		<button class="slot gone" aria-hidden="true" tabindex="-1" disabled>{#each sizes as s (s)}<span class="sizer">{s}</span>{/each}</button>
	{/if}
{/snippet}

{#snippet act(label: string, hint: string, onclick: (() => void) | undefined, primary = false)}
	<button class:primary use:hovercard={{ text: hint, place, delay: QUICK }} {onclick} disabled={busy}>{label}</button>
{/snippet}

{#if comment}
	<div class="card comment" role="dialog" tabindex="-1" aria-label={words.opened} data-record={comment.id} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
		{@render head('comment', comment.variant, words.by(comment.name || comment.by, comment.time))}
		{#if comment.body}<p><Tex tex={comment.body} /></p>{/if}
		{#if comment.quote && comment.quote !== comment.now}
			<p class="was"><span class="label">{words.originally}</span> <Tex tex={comment.quote} /></p>
		{/if}
		<Thread thread={comment.thread} waiting={!!comment.answering} {busy} {place} room onreply={done ? undefined : onreply} />
		{#if refused}<p class="refused">{refused}</p>{/if}
		<div class="actions">
			{#if done}<span class="said">{done === 'deleted' ? words.deleted : words.resolved}</span>{/if}
			{@render slot([words.resolve, words.reopen], done === 'resolved' ? [words.reopen, words.reopenHint, onreopen] : done ? null : [words.resolve, words.resolveHint, onresolve])}
			{@render slot([words.delete, words.undo], done === 'deleted' ? [words.undo, words.undeleteHint, onreopen] : done ? null : [words.delete, words.deleteHint, ondelete])}
		</div>
	</div>
{:else if suggestion}
	{@const stale = !done && suggestion.state === 'stale'}
	<div class="card suggestion" class:stale role="dialog" tabindex="-1" aria-label={words.card} data-record={suggestion.id} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
		{@render head('suggestion', suggestion.variant, suggestion.name || suggestion.by)}
		<p class="edit"><Tex html={changed(fragment(suggestion.old), fragment(suggestion.new), ui.names, 6)} /></p>
		{#if suggestion.body}<p class="why"><Tex tex={suggestion.body} /></p>{/if}
		<Thread thread={suggestion.thread} waiting={!!suggestion.answering} {busy} {place} room onreply={done ? undefined : onreply} />
		{#if refused}<p class="refused">{refused}</p>{/if}
		{#if stale}<p class="said">{suggestion.made ? words.made : suggestion.task ? words.asked : words.stale}</p>{/if}
		<div class="actions">
			{#if done === 'undone'}
				<span class="said">{words.undone}</span>
			{:else if done}
				<span class="said">{done === 'kept' ? words.kept : words.discarded}</span>
				{#if done === 'kept'}{@render act(words.undo, words.undoHint, onundo)}{:else}{@render act(words.reopen, words.reopenHint, onreopen)}{/if}
			{:else if stale}
				{#if !suggestion.task && !suggestion.made}{@render act(words.redo, words.redoHint, onredo)}{/if}
				{@render act(words.discard, words.discardHint, ondiscard)}
			{:else}
				<button class="quiet" aria-pressed={previewing} use:hovercard={{ text: docs.preview.hint, place, delay: QUICK }} onclick={onpreview}>{docs.preview.show}</button>
				{@render act(words.discard, words.discardHint, ondiscard)}
				{@render act(words.keep, words.keepHint, onkeep, true)}
			{/if}
		</div>
		{#if previewing && !done && !stale}{@render preview?.()}{/if}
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
	/* a comment's acts hold their places: each sized to the widest of its two words, the one not offered held empty */
	.slot {
		display: inline-grid;
		justify-items: center;
	}
	.slot > span {
		grid-area: 1 / 1;
	}
	.sizer,
	.gone {
		visibility: hidden;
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
