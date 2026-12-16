<script lang="ts">
	// An item's document over Review, as its PDF, at the page and height an item stands at, or a Markdown or Org file as its page, at a line, or as its source where it does not render; a panel the person closes with its × or Escape. It never changes view, and the links of a file's page go nowhere in it.
	import { onMount, tick } from 'svelte';
	import { about } from './api';
	import Page from './Page.svelte';
	import Source from './Source.svelte';
	import { review as words } from './words/review';

	let { document: name, pdf = 0, at, onclose }: { document: string; pdf?: number; at: { page: number; y: number } | number; onclose: () => void } = $props();
	let scroller: HTMLDivElement;
	let file = $state<Page | Source>();
	let unrendered = $state(false);

	onMount(() => {
		if (typeof at === 'number') return file?.show(at);
		const { page, y } = at;
		let pages: { destroy: () => void } | null = null;
		let gone = false;
		void import('./pdf').then(async ({ PdfPages }) => {
			if (gone) return;
			const reader = new PdfPages(scroller);
			pages = reader;
			if (await reader.show(`/api/pdf?${about(name, { v: pdf })}`, pdf).catch(() => false)) reader.goTo(page, y);
		});
		return () => {
			gone = true;
			pages?.destroy();
		};
	});
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

<div class="glance" role="dialog" aria-label={words.see(name)}>
	<header>
		<span>{words.see(name)}</span>
		<button class="icon-button" title={words.close} aria-label={words.close} onclick={onclose}>×</button>
	</header>
	<div class="reader" bind:this={scroller}>
		{#if typeof at === 'number'}
			{#if unrendered}<Source bind:this={file} path={name} />{:else}<Page bind:this={file} path={name} onread={(p) => p?.html === null && ((unrendered = true), void tick().then(() => typeof at === 'number' && file?.show(at)))} />{/if}
		{/if}
	</div>
</div>

<style>
	.glance {
		position: absolute;
		inset: 12px 12px 12px 18%;
		z-index: 10;
		display: flex;
		flex-direction: column;
		background: var(--leaf);
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
		overflow: hidden;
	}
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 2px 6px 2px 14px;
		background: var(--paper);
		border-bottom: 1px solid var(--rule);
		color: var(--ink-soft);
	}
	header .icon-button {
		font-size: 18px;
	}
	.reader {
		position: relative;
		flex: 1;
		overflow: auto;
	}
</style>
