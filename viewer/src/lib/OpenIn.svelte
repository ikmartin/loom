<script lang="ts">
	// Open in, in Docs' head beside View: the file on screen opened outside loom, in the person's editor where it is text (Settings › Files sets the command) and in its own application where it is not. One icon button, named and hovered by what it opens in; where loom refuses, its reason stands beside it until the pointer leaves or the file changes.
	import { openOutside } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { mine } from './mine.svelte';
	import { docs } from './words/docs';

	const words = docs.openIn;
	let { path, to }: { path: string; to: 'editor' | 'app' } = $props();
	/** Why the file did not open; '' while nothing is said. */
	let refused = $state('');
	$effect(() => {
		void path;
		refused = '';
	});

	async function open(): Promise<void> {
		const no = await openOutside(path);
		refused = no ? words.refused(no) : '';
	}
</script>

{#if refused}<span class="refused" role="status" title={refused}>{refused}</span>{/if}
<button class="icon-button" aria-label={to === 'editor' ? words.editor : words.app} use:hovercard={{ text: words.hover(path, to, mine.settings.files.editor), delay: QUICK }} onclick={() => void open()}><Icon name="out" /></button>

<style>
	.refused {
		min-width: 0;
		overflow: hidden;
		font-size: 12px;
		color: var(--state-incomplete);
		text-overflow: ellipsis;
		white-space: nowrap;
	}
</style>
