<script lang="ts">
	// The box that files a comment or a suggestion on a selection, or starts a note of the person's own on it, as chosen from the selection's menu (`kind`), which its head names. A comment shows the source the selection maps to, which is what is kept, and under its field, where its kind has two or more variants, their names on one quiet line, each with a hover card saying when to use it, the first chosen (a kind's one variant is filed with it unasked). A suggestion's field starts as that source, and how the new text reads shows once it differs. A note takes its title, the words selected until the person types another, saying where the words' result has no label yet; what its making did is said under the buttons, and Cancel turns to Close at the same width, so nothing moves under the pointer. It stands below the selected words, never on them.
	import { untrack } from 'svelte';
	import type { Picked } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import type { Made } from './notes.svelte';
	import { shared } from './quilt.svelte';
	import Tex from './Tex.svelte';
	import { namesHere } from './names';
	import { docs } from './words/docs';

	const words = docs.records;
	const notes = docs.notes;

	let {
		picked,
		kind,
		printed,
		selected = '',
		unlabelled = false,
		style,
		onfile,
		onnote,
		onclose
	}: {
		picked: Picked;
		/** What the box makes, chosen before it opens. */
		kind: 'comment' | 'suggestion' | 'note';
		printed: string;
		/** The words selected, as the PDF prints them: a new note's title until the person types another. */
		selected?: string;
		/** Whether the words' result has no label, so a note on them cannot link back to it. */
		unlabelled?: boolean;
		style: string;
		onfile: (kind: 'comment' | 'suggestion', text: string, why: string, variant: string) => Promise<string | null>;
		/** Start a note titled so; null once Docs has opened the note written, else what to say. */
		onnote: (title: string) => Promise<Made | null>;
		onclose: () => void;
	} = $props();
	const names = namesHere();
	const head = $derived(picked.head || printed);
	let title = $state(untrack(() => short(selected)));
	let made = $state<Made | null>(null);
	let comment = $state('');
	let changed = $state(untrack(() => picked.quote));
	let why = $state('');
	let refused = $state<string | null>(null);
	let busy = $state(false);
	let field: HTMLTextAreaElement | HTMLInputElement | undefined = $state();
	/** The kind's variants, and the one chosen, its first until another is. */
	const variants = $derived(shared.settings.variants.filter((v) => v.kind === kind));
	let chosen = $state<Record<string, string>>({});
	const variant = $derived(variants.find((v) => v.id === chosen[kind]) ?? variants[0]);

	$effect(() => field?.focus());

	async function file(): Promise<void> {
		busy = true;
		if (kind === 'note') made = await onnote(title.trim());
		else refused = await onfile(kind, kind === 'comment' ? comment : changed, why, variant?.id ?? '');
		busy = false;
	}
	/** Cancel's words and Close's in one cell, so the button keeps its width once a note is made. */
	const leaves = [words.cancel, notes.close];
	/** Whether a note is made, so nothing is left to cancel. */
	const done = $derived(kind === 'note' && !!made && !made.refused);

	/** Selected words as a title: one line, cut at a word within 80 characters. */
	function short(words: string): string {
		const line = words.split(/\s+/).join(' ').trim();
		return line.length <= 80 ? line : `${line.slice(0, 80).replace(/\s+\S*$/, '')}…`;
	}
</script>

<div class="composer card" role="dialog" tabindex="-1" aria-label={words.file} {style} onkeydown={(e) => e.key === 'Escape' && onclose()}>
	<header>
		{words.on[kind]} <b>{head}</b>{#if picked.display}<span>, {words.display}</span>{:else if !picked.quote}<span>, {words.whole}</span>{/if}
	</header>
	{#if picked.quote && kind !== 'suggestion'}<pre class="source">{picked.quote}</pre>{/if}
	{#if kind === 'comment'}
		<textarea bind:this={field} bind:value={comment} aria-label={words.commentField} placeholder={words.commentField} rows="3"></textarea>
		{#if variants.length > 1}
			<div class="variants" role="radiogroup" aria-label={words.variant}>
				{#each variants as v (v.id)}
					<button role="radio" aria-checked={v === variant} use:hovercard={{ text: words.variantHint(v.when), delay: QUICK }} onclick={() => (chosen = { ...chosen, [kind]: v.id })}>{v.name}</button>
				{/each}
			</div>
		{/if}
	{:else if kind === 'suggestion'}
		<textarea bind:this={field} bind:value={changed} aria-label={names().note ? words.newFieldNote : words.newField} rows="3" spellcheck="false" class="mono"></textarea>
		{#if changed !== picked.quote}<div class="preview"><span class="label">{words.preview}</span> <Tex tex={changed} /></div>{/if}
		<input bind:value={why} aria-label={words.whyField} placeholder={words.whyField} />
	{:else}
		<label class="titled"><span class="label">{notes.title}</span><input bind:this={field} bind:value={title} use:hovercard={{ text: notes.titleHint, delay: QUICK }} onkeydown={(e) => e.key === 'Enter' && !busy && !done && void file()} /></label>
		{#if unlabelled}<p class="hint">{notes.noLink(head)}</p>{/if}
	{/if}
	{#if refused && kind !== 'note'}<p class="refused">{refused}</p>{/if}
	<div class="actions">
		<button class="act" onclick={onclose}>{#each leaves as label (label)}<span class:shown={label === (done ? notes.close : words.cancel)}>{label}</span>{/each}</button>
		<button class="primary" onclick={file} disabled={busy || (kind === 'note' ? done : kind === 'comment' ? !comment.trim() : changed === picked.quote)}>{kind === 'note' ? notes.make : words.save}</button>
	</div>
	{#if made && kind === 'note'}<p class:refused={made.refused} class="hint said" role="status">{made.said}</p>{/if}
</div>

<style>
	.composer header {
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
	/* one quiet line under the field: the variants' names, the one chosen in ink and underlined; `.card` again, to outweigh the cards' own buttons */
	.variants {
		display: flex;
		flex-wrap: wrap;
		gap: 2px;
		margin: 2px 0 0 -6px;
	}
	.composer.card .variants button[role='radio'] {
		min-height: 28px;
		padding: 0 6px;
		font-size: 12px;
		color: var(--ink-faint);
		background: none;
		border: 0;
	}
	.composer.card .variants button[role='radio']:hover {
		color: var(--ink);
	}
	.composer.card .variants button[aria-checked='true'] {
		color: var(--ink);
		text-decoration: underline;
		text-underline-offset: 3px;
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
	/* the title's field beside its name */
	.titled {
		display: flex;
		align-items: center;
		gap: 6px;
	}
	.titled input {
		flex: 1;
		min-width: 0;
	}
	.said {
		margin: 6px 0 0;
	}
	/* a button's words stacked in one cell, the one shown as visible as the box, which a tab out of sight hides: it keeps its width whichever it says */
	.act {
		display: inline-grid;
	}
	.act > span {
		grid-area: 1 / 1;
		visibility: hidden;
	}
	.act > span.shown {
		visibility: inherit;
	}
</style>
