<script lang="ts">
	// A result's statement beside its Lean, as the person reads the two to confirm that the Lean states what the statement states: the paper's statement as it reads; each declaration its \lean names as lean/ writes it, each of the project's own declarations that statement names under it, and Lean's verdict in the Lean check's words. Side by side where there is room, else one above the other.
	import type { Declared } from './api';
	import Tex from './Tex.svelte';
	import { docs } from './words/docs';

	const words = docs.confirmations;

	let { statement, lean }: { statement: string; lean: Declared[] } = $props();
</script>

<div class="beside">
	<section aria-label={words.paper}>
		<h4>{words.paper}</h4>
		<Tex tex={statement} />
	</section>
	<section aria-label={words.lean}>
		<h4>{words.lean}</h4>
		{#each lean as d (d.name)}
			<pre>{d.text || words.unwritten(d.name)}</pre>
			{#each d.uses as u (u.name)}
				<p class="uses">{words.uses(u.name)}</p>
				<pre>{u.text || words.unwritten(u.name)}</pre>
			{/each}
			<p class="verdict">{d.said}</p>
		{/each}
	</section>
</div>

<style>
	.beside {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
		gap: 6px 16px;
		margin: 6px 0;
	}
	h4 {
		margin: 0 0 2px;
		color: var(--ink-faint);
		font: 500 11px/1.4 var(--sans);
		letter-spacing: 0.04em;
		text-transform: uppercase;
	}
	pre {
		margin: 2px 0;
		padding: 6px 8px;
		border-radius: 6px;
		background: var(--neutral-wash);
		font: 12px/1.45 var(--mono);
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.uses,
	.verdict {
		margin: 4px 0 2px;
		color: var(--ink-faint);
		font-size: 12px;
	}
	.verdict {
		margin-bottom: 8px;
	}
	section > :last-child {
		margin-bottom: 0;
	}
</style>
