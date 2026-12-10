<script lang="ts">
	// The band over the review copy, a line or two high: it says the copy is not the paper, takes the person back to the paper in one click, and counts the suggestions the copy shows without red or leaves out, a count that opens to a sentence each, its old and new words typeset.
	import type { Reviewed } from './api';
	import { fragment } from './tex';
	import Tex from './Tex.svelte';
	import { docs } from './words/docs';

	const words = docs.review;

	/** A suggestion as the band names it: the head of what it stands on, and its old and new words. */
	export type Named = { head: string; old: string; new: string };

	let { said, named, onback }: { said: Reviewed; named: (id: string) => Named | null; onback: () => void } = $props();
	const apart = $derived([...said.unmarked.map((id) => ({ id, why: 'unmarked', message: '' })), ...said.left]);
	let open = $state(false);
</script>

<section class="review-band" aria-label={words.band}>
	<p>
		<strong>{words.band}</strong>
		{#if apart.length}<button class="aside" aria-expanded={open} onclick={() => (open = !open)}>{words.apart(said.unmarked.length, said.left.length)} {open ? '▴' : '▾'}</button>{/if}
		<button class="back" onclick={onback}>{words.back}</button>
	</p>
	{#if apart.length && open}
		<div>
			<ul>
				{#each apart as a (a.id)}
					{@const n = named(a.id)}
					<li data-record={a.id} data-why={a.why}>
						{#if n}{n.head ? `${n.head}: ` : ''}{words.edit} “<Tex tex={fragment(n.old)} />” → “<Tex tex={fragment(n.new)} />” {words.why(a.why, a.message)}{:else}{words.edit} {words.why(a.why, a.message)}{/if}
					</li>
				{/each}
			</ul>
		</div>
	{/if}
</section>

<style>
	.review-band {
		padding: 5px var(--gap-wide);
		background: var(--state-incomplete-wash);
		border-bottom: 2px solid var(--state-incomplete);
		font-size: 12.5px;
	}
	p {
		display: flex;
		align-items: center;
		gap: var(--gap);
		margin: 0;
	}
	strong {
		margin-right: auto;
		font-weight: 600;
		color: var(--state-incomplete);
	}
	.back {
		padding: 3px 10px;
		font: inherit;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
		cursor: pointer;
		white-space: nowrap;
	}
	.aside {
		padding: 3px 4px;
		font: inherit;
		color: var(--ink-soft);
		background: none;
		border: 0;
		cursor: pointer;
		white-space: nowrap;
	}
	ul {
		max-height: 30vh;
		overflow: auto;
		margin: 4px 0 0;
		padding-left: 18px;
		color: var(--ink-soft);
	}
	li :global(.tex) {
		font-size: 13px;
	}
</style>
