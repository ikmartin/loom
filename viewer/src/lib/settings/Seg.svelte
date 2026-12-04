<script lang="ts">
	// One setting's values as one control, v0.1's: a row of choices, the chosen one raised, each with a hover card saying what it gives.
	import { hovercard, QUICK } from '../hovercards.svelte';

	let { label, options, current, pick }: { label: string; options: Record<string, readonly string[]>; current: string; pick: (v: string) => void } = $props();
</script>

<div class="seg" role="radiogroup" aria-label={label}>
	{#each Object.entries(options) as [v, [said, hint]] (v)}
		<button role="radio" aria-checked={current === v} use:hovercard={{ text: hint, delay: QUICK }} onclick={() => pick(v)}>{said}</button>
	{/each}
</div>

<style>
	/* the chosen value is a raised chip inside the control, rounded on its own, so its outline follows its corners */
	.seg {
		display: inline-flex;
		gap: 2px;
		padding: 2px;
		border: 1px solid var(--rule);
		border-radius: 9px;
		background: var(--leaf);
	}
	button {
		min-height: 26px;
		padding: 3px 11px;
		font: inherit;
		font-size: 12.5px;
		white-space: nowrap;
		color: var(--ink-soft);
		background: none;
		border: 0;
		border-radius: 6px;
		cursor: pointer;
	}
	button:hover {
		color: var(--ink);
	}
	button[aria-checked='true'] {
		color: var(--ink);
		font-weight: 500;
		background: var(--sheet);
		box-shadow:
			0 0 0 1px var(--rule-strong),
			0 1px 2px rgb(0 0 0 / 8%);
	}
	button:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 1px;
	}
</style>
