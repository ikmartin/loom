<script lang="ts">
	// The person's notes on a result, on its card: New note, which runs their command or writes the note in the quilt's notes folder, linking back by the result's label; each note that links here, which opens in a tab of its own; and, where the result has no label, the one loom proposes, which Add a label files as the person's suggestion, written only by Keep. What New note or Add a label did is said under them, so nothing above it moves.
	import type { Note } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import type { Made } from './notes.svelte';
	import { docs } from './words/docs';

	const words = docs.notes;

	let {
		printed,
		labels,
		proposed,
		linking,
		folder,
		command,
		busy = false,
		made = null,
		suggested = false,
		place = 'below',
		onnote,
		onlabel,
		onopen
	}: {
		printed: string;
		labels: string[];
		/** The label loom proposes for a result with none. */
		proposed: string;
		linking: Note[];
		folder: string;
		/** Whether the person has set a new-note command. */
		command: boolean;
		busy?: boolean;
		made?: Made | null;
		/** Whether Add a label has filed its suggestion. */
		suggested?: boolean;
		place?: Placement;
		/** Make a note, given the label the field holds for a result with none. */
		onnote: (label: string) => void;
		onlabel: (label: string) => void;
		onopen: (path: string) => void;
	} = $props();
	let value = $state('');
	let seen = '';
	$effect(() => {
		if (proposed !== seen) value = seen = proposed;
	});
</script>

<section class="noted" aria-label={words.section}>
	<div class="head">
		<span>{words.section}</span>
		<button class="new" use:hovercard={{ text: words.newHint(printed, folder, command, labels[0] ?? (value.trim() || proposed), !labels.length), place, delay: QUICK }} onclick={() => onnote(labels.length ? '' : value.trim())} disabled={busy}>{words.newNote}</button>
	</div>
	{#each linking as n (n.path)}
		<button class="note" use:hovercard={{ text: words.open(n.path), place, delay: QUICK }} onclick={() => onopen(n.path)}><span class="title">{n.title}</span><span class="path">{n.path}</span></button>
	{:else}
		<p class="quiet">{words.none}</p>
	{/each}
	{#if labels.length}
		<p class="quiet">{words.labelled(labels[0])}</p>
	{:else}
		<p class="quiet">{words.unlabelled}</p>
		<div class="add">
			<input class="mono" bind:value aria-label={words.labelField} spellcheck="false" disabled={suggested} use:hovercard={{ text: words.labelFieldHint, place, delay: QUICK }} onkeydown={(e) => e.key === 'Enter' && value.trim() && onlabel(value.trim())} />
			<button use:hovercard={{ text: words.addLabelHint(value.trim()), place, delay: QUICK }} onclick={() => onlabel(value.trim())} disabled={busy || suggested || !value.trim()}>{words.addLabel}</button>
		</div>
	{/if}
	{#if made}<p class="said" class:refused={made.refused} role="status">{made.said}</p>{/if}
</section>

<style>
	.noted {
		margin-top: 8px;
		padding-top: 6px;
		border-top: 1px solid var(--rule);
	}
	.head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		margin-bottom: 4px;
		color: var(--ink-faint);
		font-size: 12px;
	}
	/* New note on a 28-pixel target, as tall as the rows under it */
	.noted .new.new {
		min-height: 28px;
	}
	/* each note a row: its title, then its path, faint; the whole row opens it, drawn flat over the cards' own buttons */
	.noted .note.note {
		display: flex;
		align-items: baseline;
		gap: 8px;
		width: 100%;
		min-height: 28px;
		margin: 2px 0;
		padding: 3px 6px;
		text-align: left;
		background: none;
		border-color: transparent;
		border-radius: var(--rad-control);
	}
	.noted .note.note:hover {
		background: var(--neutral-wash);
	}
	.title {
		flex: 0 1 auto;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.path {
		flex: 1 1 0;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink-faint);
		font-size: 11.5px;
		direction: rtl;
		text-align: right;
	}
	p {
		margin: 4px 0;
	}
	.quiet,
	.said {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.refused {
		color: var(--state-incomplete);
	}
	.add {
		display: flex;
		gap: 6px;
	}
	input {
		flex: 1;
		min-width: 0;
		min-height: 28px;
		padding: 2px 6px;
		font: 12px/1.35 var(--mono);
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
	}
</style>
