<script lang="ts">
	// One setting's values as one control, v0.1's: a row of choices, the chosen one raised, each with a hover card saying what it gives; every choice has the same border and weight, so a click moves none. `dim` draws it faint where something else decides, its choice shown.
	import { hovercard, QUICK } from '../hovercards.svelte';

	let { label, options, current, pick, dim = false }: { label: string; options: Record<string, readonly string[]>; current: string; pick: (v: string) => void; dim?: boolean } = $props();
</script>

<div class="seg" class:dim role="radiogroup" aria-label={label} aria-disabled={dim}>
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
		border: 1px solid transparent;
		border-radius: 6px;
		cursor: pointer;
	}
	button:hover {
		color: var(--ink);
	}
	button[aria-checked='true'] {
		color: var(--ink);
		background: var(--sheet);
		border-color: var(--rule-strong);
		box-shadow: 0 1px 2px rgb(0 0 0 / 8%);
	}
	.dim {
		opacity: 0.5;
	}
	.dim button {
		cursor: default;
	}
	button:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 1px;
	}
</style>
