<script lang="ts">
	// What changed since a confirmation, part by part, as the card and Review's opened row both show it: each part named (its statement, a result it uses and through which, a Lean declaration or one that declaration's statement uses), then the paper's words with the old struck and the new marked, or the Lean as it was struck above the Lean as it is now.
	import type { Part } from './api';
	import { changed } from './tex';
	import Tex from './Tex.svelte';
	import { namesHere } from './names';
	import { docs } from './words/docs';

	const words = docs.confirmations;

	let { parts }: { parts: Part[] } = $props();
	const names = namesHere();
</script>

{#each parts as p, k (k)}
	<p class="part">{words.part(p)}</p>
	<div class="source">
		{#if !p.now}{words.gone}{:else if p.kind === 'lean' || p.kind === 'meant'}{#if p.was}<pre class="was">{p.was}</pre>{/if}<pre>{p.now}</pre>{:else}<Tex html={changed(p.was, p.now, names())} />{/if}
	</div>
{/each}

<style>
	.part {
		margin: 6px 0 2px;
		color: var(--ink-soft);
		font-size: 12px;
		font-style: italic;
	}
	.source {
		max-height: 40vh;
		overflow: auto;
		padding: 6px 10px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	pre {
		margin: 0;
		font: 12px/1.45 var(--mono);
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	pre.was {
		color: var(--ink-faint);
		text-decoration: line-through;
	}
</style>
