<script lang="ts">
	// The box that files a comment or a suggestion on a selection, or starts a note of the person's own on it: it shows the LaTeX the selection maps to, which is what is kept, the variants of the kind chosen where it has two or more, each its name in its look with a hover card saying when to use it, the first chosen (a kind's one variant is filed with it unasked), for a suggestion the new text as it will read, and for a note its title, saying where the words' result has no label to link back by. Its act keeps one width whatever it says. It stands below the selected words, never on them.
	import { untrack } from 'svelte';
	import type { Picked } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { vars } from './looks';
	import type { Made } from './notes.svelte';
	import { shared } from './quilt.svelte';
	import Tex from './Tex.svelte';
	import { docs } from './words/docs';

	const words = docs.records;
	const notes = docs.notes;

	let {
		picked,
		printed,
		unlabelled = false,
		style,
		onfile,
		onnote,
		onclose
	}: {
		picked: Picked;
		printed: string;
		/** Whether the words' result has no label, so a note on them cannot link back to it. */
		unlabelled?: boolean;
		style: string;
		onfile: (kind: 'comment' | 'suggestion', text: string, why: string, variant: string) => Promise<string | null>;
		/** Start a note titled so; null once Docs has opened the note written, else what to say. */
		onnote: (title: string) => Promise<Made | null>;
		onclose: () => void;
	} = $props();
	const head = $derived((picked.head || printed).replace(/^./, (c) => c.toUpperCase()));
	let kind = $state<'comment' | 'suggestion' | 'note'>('comment');
	let title = $state(untrack(() => head));
	let made = $state<Made | null>(null);
	let comment = $state('');
	let changed = $state(untrack(() => picked.quote));
	let why = $state('');
	let refused = $state<string | null>(null);
	let busy = $state(false);
	let field: HTMLTextAreaElement | undefined = $state();
	/** The kind's variants, and the one chosen, its first until another is. */
	const variants = $derived(shared.settings.variants.filter((v) => v.kind === kind));
	let chosen = $state<Record<string, string>>({});
	const variant = $derived(variants.find((v) => v.id === chosen[kind]) ?? variants[0]);

	$effect(() => field?.focus());

	async function file(): Promise<void> {
		busy = true;
		if (kind === 'note') made = await onnote(title.trim() || head);
		else refused = await onfile(kind, kind === 'comment' ? comment : changed, why, variant?.id ?? '');
		busy = false;
	}
	/** The act's words, each in the same cell so the button keeps the widest's width. */
	const acts = [words.save, notes.make];
</script>

<div class="composer card" role="dialog" tabindex="-1" aria-label={words.file} {style} onkeydown={(e) => e.key === 'Escape' && onclose()}>
	{#if picked.result === null && picked.paragraph == null}
		<p>{words.nowhere}</p>
		<div class="actions"><button onclick={onclose}>{words.close}</button></div>
	{:else}
		<header>
			<b>{head}</b>
			{#if picked.display}<span>{words.display}</span>{:else if !picked.quote}<span>{words.whole}</span>{/if}
		</header>
		{#if picked.quote}<pre class="source">{picked.quote}</pre>{/if}
		<div class="kinds">
			<button aria-pressed={kind === 'comment'} use:hovercard={{ text: words.commentHint, delay: QUICK }} onclick={() => (kind = 'comment')}>{words.comment}</button>
			<button aria-pressed={kind === 'suggestion'} use:hovercard={{ text: words.suggestHint, delay: QUICK }} onclick={() => (kind = 'suggestion')} disabled={!picked.quote}>{words.suggest}</button>
			<button class="note" aria-pressed={kind === 'note'} use:hovercard={{ text: notes.hint, delay: QUICK }} onclick={() => (kind = 'note')}>{notes.newNote}</button>
		</div>
		{#if variants.length > 1 && kind !== 'note'}
			<div class="variants" role="radiogroup" aria-label={words.variant}>
				<span class="label" aria-hidden="true">{words.variantLabel}</span>
				{#each variants as v (v.id)}
					<button role="radio" aria-checked={v === variant} use:hovercard={{ text: words.variantHint(v.when), delay: QUICK }} onclick={() => (chosen = { ...chosen, [kind]: v.id })}><span class="look-sample look-{v.style}" style={vars(v)}>{v.name}</span></button>
				{/each}
			</div>
		{/if}
		{#if kind === 'comment'}
			<textarea bind:this={field} bind:value={comment} aria-label={words.commentField} placeholder={words.commentField} rows="3"></textarea>
		{:else if kind === 'suggestion'}
			<textarea bind:value={changed} aria-label={words.newField} rows="3" spellcheck="false" class="mono"></textarea>
			<div class="preview"><span class="label">{words.preview}</span> <Tex tex={changed} /></div>
			<input bind:value={why} aria-label={words.whyField} placeholder={words.whyField} />
		{:else}
			<input bind:value={title} aria-label={notes.title} placeholder={notes.title} onkeydown={(e) => e.key === 'Enter' && !busy && !made && void file()} />
			{#if unlabelled}<p class="hint">{notes.noLink(head)}</p>{/if}
		{/if}
		{#if !picked.quote && kind !== 'note'}<p class="hint">{words.noWords}</p>{/if}
		{#if refused && kind !== 'note'}<p class="refused">{refused}</p>{/if}
		{#if made && kind === 'note'}<p class:refused={made.refused} class="hint" role="status">{made.said}</p>{/if}
		<div class="actions">
			<button onclick={onclose}>{words.cancel}</button>
			<button class="primary act" onclick={file} disabled={busy || (kind === 'note' ? !!made && !made.refused : kind === 'comment' ? !comment.trim() : changed === picked.quote)}>
				{#each acts as label (label)}<span class:shown={label === (kind === 'note' ? notes.make : words.save)}>{label}</span>{/each}
			</button>
		</div>
	{/if}
</div>

<style>
	.composer header {
		display: flex;
		gap: var(--gap-tight);
		align-items: baseline;
		color: var(--ink-soft);
	}
	.composer header b {
		color: var(--ink);
	}
	.source {
		max-height: 6.5em;
		overflow: auto;
		margin: 6px 0;
		padding: 4px 6px;
		font: 12px/1.35 var(--mono);
		white-space: pre-wrap;
		background: var(--leaf);
		border-radius: var(--rad-pill);
	}
	.kinds,
	.variants {
		display: flex;
		flex-wrap: wrap;
		gap: var(--gap-hair);
		margin: 6px 0;
	}
	/* a variant is its name drawn in its look, on a target as tall as the kinds' */
	.variants .label {
		align-self: center;
		margin-right: 2px;
	}
	.composer.card .variants button {
		min-height: 28px;
		padding: 0 6px;
		font-size: 12.5px;
	}
	/* the kind and the variant chosen drawn pressed, as Settings draws a choice; `.card` again, to outweigh the cards' own buttons */
	.composer.card .variants button[aria-checked='true'],
	.composer.card .kinds button[aria-pressed='true'] {
		background: var(--link-wash);
		border-color: var(--link);
	}
	textarea,
	input {
		width: 100%;
		font: inherit;
		padding: 4px 6px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
	}
	.mono {
		font: 12px/1.35 var(--mono);
	}
	.preview {
		margin: 6px 0;
	}
	.label,
	.hint {
		color: var(--ink-faint);
		font-size: 12px;
	}
	.refused {
		color: var(--state-incomplete);
	}
	/* New note stands apart from the two kinds of annotation */
	.kinds .note {
		margin-left: 8px;
	}
	/* the act's words stacked in one cell, the one shown visible: the button keeps its width whichever it says */
	.act {
		display: inline-grid;
	}
	.act > span {
		grid-area: 1 / 1;
		visibility: hidden;
	}
	.act > span.shown {
		visibility: visible;
	}
</style>
