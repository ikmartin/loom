<script lang="ts">
	// The Library's one message: what the last act on a work is doing, then what it did or why not, wrapped within its box; it stays until the next act or its ×. It stands at the foot of the Library's column, or of the view while the column is folded.
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { shelf } from './shelf.svelte';
	import { library as words } from './words/library';
</script>

{#if shelf.said}
	<p class="said" class:running={shelf.said.running} role="status">
		<span>{shelf.said.text}</span>
		{#if !shelf.said.running}<button class="icon-button" aria-label={words.acts.dismiss} use:hovercard={{ text: words.acts.dismiss, delay: QUICK }} onclick={() => (shelf.said = null)}><Icon name="close" /></button>{/if}
	</p>
{/if}

<style>
	.said {
		display: flex;
		align-items: flex-start;
		gap: 4px;
		margin: 0;
		padding: 6px 4px 6px 10px;
		font-size: 12px;
		line-height: 1.45;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		overflow-wrap: anywhere;
	}
	.said span {
		flex: 1;
		padding-top: 5px;
	}
	.running {
		color: var(--ink-soft);
	}
</style>
