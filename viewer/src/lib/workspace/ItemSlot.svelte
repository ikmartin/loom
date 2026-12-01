<script lang="ts">
	// One item in a pane's body. A document is drawn in a box of its own, which `content-visibility: hidden` keeps laid out while another tab stands in front of it, so showing it again costs a frame rather than laying out every element; any other kind is drawn as before, with no box, since several fill the pane by `height: 100%`.
	import type { Item } from './item';
	import { kinds } from './registry';
	import { setShown } from './state.svelte';

	let { item, key, shown }: { item: Item; key: string; shown: boolean } = $props();

	setShown(() => shown);
	const Renderer = $derived(kinds[item.kind].renderer);
</script>

<div class="item-slot" class:boxed={item.kind === 'document'} class:away={!shown} data-item-key={key}>
	<Renderer {item} />
</div>

<style>
	.item-slot {
		display: contents;
	}
	.item-slot.boxed {
		display: block;
	}
	/* laid out still, and neither drawn, hit nor taking room */
	.item-slot.boxed.away {
		content-visibility: hidden;
	}
</style>
