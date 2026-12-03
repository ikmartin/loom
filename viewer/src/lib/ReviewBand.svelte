<script lang="ts">
	// The band over the review copy: it says the copy is not the paper, takes the person back to the paper in one click, and names each suggestion applied without red or left out, with why.
	import type { Reviewed } from './api';
	import { docs } from './words/docs';

	const words = docs.review;

	let { said, named, onback }: { said: Reviewed; named: (id: string) => string; onback: () => void } = $props();
</script>

<section class="review-band" aria-label={words.band}>
	<p>
		<strong>{words.band}</strong>
		<button class="back" onclick={onback}>{words.back}</button>
	</p>
	{#if said.unmarked.length || said.left.length}
		<ul>
			{#each said.unmarked as id (id)}<li data-record={id}>{named(id)}: {words.unmarked}</li>{/each}
			{#each said.left as l (l.id)}<li data-record={l.id} data-why={l.why}>{named(l.id)}: {words.left(l.why, l.message)}</li>{/each}
		</ul>
	{/if}
</section>

<style>
	.review-band {
		padding: 8px var(--gap-wide);
		background: var(--state-incomplete-wash);
		border-bottom: 2px solid var(--state-incomplete);
		font-size: 13px;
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
		padding: 4px 12px;
		font: inherit;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
		cursor: pointer;
		white-space: nowrap;
	}
	ul {
		margin: 6px 0 0;
		padding-left: 18px;
		color: var(--ink-soft);
	}
</style>
