<script lang="ts">
	// A setting that is on or off, v0.1's switch: a checkbox underneath, so it is read and set as one, with a hover card saying what it does now.
	import { hovercard, QUICK } from '../hovercards.svelte';

	/** `dim`: drawn faint where it acts on nothing now, still set as ever. */
	let { label, hint, checked, set, dim = false }: { label: string; hint: string; checked: boolean; set: (on: boolean) => void; dim?: boolean } = $props();
</script>

<input type="checkbox" role="switch" class:dim {checked} aria-label={label} use:hovercard={{ text: hint, delay: QUICK }} onchange={(e) => set(e.currentTarget.checked)} />

<style>
	input {
		appearance: none;
		position: relative;
		flex: none;
		width: 38px;
		height: 22px;
		margin: 0;
		border-radius: 11px;
		background: var(--rule-strong);
		cursor: pointer;
	}
	input::after {
		content: '';
		position: absolute;
		top: 3px;
		left: 3px;
		width: 16px;
		height: 16px;
		border-radius: 50%;
		background: var(--sheet);
		box-shadow: 0 1px 2px rgb(0 0 0 / 25%);
		transition: left 0.15s;
	}
	input:checked {
		background: var(--link);
	}
	input:checked::after {
		left: 19px;
	}
	input.dim {
		opacity: 0.45;
	}
	input:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 2px;
	}
</style>
