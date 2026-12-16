<script lang="ts">
	// The one hover card on screen (`hovercards.svelte.ts`), over everything at the place its owner set, its foot there where it stands over its owner; Escape takes it down.
	import { hovercards, WIDTH } from './hovercards.svelte';
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && hovercards.disarm()} />

{#if hovercards.shown}
	<div class="hovercard" role="tooltip" style:left="{hovercards.shown.left}px" style:top="{hovercards.shown.top}px" style:width="{WIDTH}px" style:translate={hovercards.shown.up ? '0 -100%' : null}>
		{hovercards.shown.text}
	</div>
{/if}

<style>
	.hovercard {
		position: fixed;
		z-index: 90;
		padding: 10px 12px;
		background: var(--sheet);
		color: var(--ink);
		border: 1px solid var(--rule);
		border-radius: 10px;
		box-shadow: var(--float-shadow);
		font-size: 13px;
		line-height: 1.45;
		overflow-wrap: anywhere;
		max-height: 80vh;
		overflow: hidden;
		pointer-events: none;
	}
</style>
