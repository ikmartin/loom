<script lang="ts">
	// The gear at the column's head, and atop its folded strip: it opens Settings' window over the page (`settings/Window.svelte`), as the leader's key does, and its hover card says what the window holds.
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { describe, KEYS } from './leader';
	import { ui } from './ui.svelte';
	import { frame as words } from './words/frame';

	/** Where its hover card stands: under the gear in the open column, beside it in the folded strip. */
	let { place = 'below' }: { place?: Placement } = $props();
</script>

<button
	class="icon-button"
	class:on={ui.settings}
	aria-label={words.settings.open}
	aria-haspopup="dialog"
	aria-expanded={ui.settings}
	use:hovercard={{ text: words.settings.hover(`${describe(ui.leader)} ${KEYS.settings}`), place, delay: QUICK }}
	onclick={() => (ui.settings = !ui.settings)}
>
	<Icon name="gear" />
</button>

<style>
	.on {
		color: var(--ink);
		background: var(--neutral-wash);
	}
</style>
