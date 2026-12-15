<script lang="ts">
	// An item's document as its PDF over Review, at the place an item stands on, as a panel the person closes with its × or Escape; it never changes view.
	import { onMount } from 'svelte';
	import { about } from './api';
	import { review as words } from './words/review';

	let { document: name, pdf, at, onclose }: { document: string; pdf: number; at: { page: number; y: number }; onclose: () => void } = $props();
	let scroller: HTMLDivElement;

	onMount(() => {
		let pages: { destroy: () => void } | null = null;
		let gone = false;
		void import('./pdf').then(async ({ PdfPages }) => {
			if (gone) return;
			const reader = new PdfPages(scroller);
			pages = reader;
			if (await reader.show(`/api/pdf?${about(name, { v: pdf })}`, pdf).catch(() => false)) reader.goTo(at.page, at.y);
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
	<div class="reader" bind:this={scroller}></div>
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
