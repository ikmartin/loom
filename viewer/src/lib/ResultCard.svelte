<script lang="ts">
	// A result's card over the page by its statement, for a result whose \lean names no Lean: its head and ×, then the person's notes on it (`Noted`). A result naming its Lean shows the same notes at the foot of its Lean's card.
	import type { Snippet } from 'svelte';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { docs } from './words/docs';

	let {
		printed,
		style,
		place = 'below',
		onheight,
		onclose,
		onpointerenter,
		onpointerleave,
		children
	}: {
		printed: string;
		style: string;
		place?: Placement;
		onheight: (px: number) => void;
		onclose: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** The notes on it (`Noted`). */
		children: Snippet;
	} = $props();
	let height = $state(0);

	$effect(() => onheight(height));
</script>

<div class="card result" role="group" aria-label={docs.notes.card} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
	<header>
		<span>{printed}</span>
		<button class="icon-button" aria-label={docs.records.close} use:hovercard={{ text: docs.records.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
	{@render children()}
</div>

<style>
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin: -4px -6px 0 0;
		color: var(--ink-faint);
		font-size: 12px;
	}
	/* the notes stand right under the head, with no rule between */
	.result :global(.noted) {
		margin-top: 2px;
		padding-top: 0;
		border-top: 0;
	}
</style>
