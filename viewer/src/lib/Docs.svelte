<script lang="ts">
	// Docs' pane: the quilt's document as its PDF, followed as `loom serve` compiles it, each result TeX reported outlined on it; a new PDF replaces the old at the same place, a save that did not compile shows TeX's message under the last good PDF, and ⌘K goes to a result. A PDF of the quilt chosen in the file tree opens in the same reader over the document, which keeps its place beneath until the PDF is closed.
	import { onMount } from 'svelte';
	import { fileUrl, report, type Result, type State } from './api';
	import Jump from './Jump.svelte';
	import type { PdfPages } from './pdf';
	import { statusOf, stoppedAt } from './status';
	import { ui } from './ui.svelte';
	import { docs as words } from './words/docs';

	let { now, connected }: { now: State | null; connected: boolean } = $props();
	let shown = $state<number | null>(null);
	let results = $state<Result[]>([]);
	let pages = $state.raw<PdfPages | null>(null);
	let reader = $state.raw<typeof PdfPages | null>(null);
	let unreadable = $state(false);
	let scroller: HTMLDivElement;
	let layer: HTMLDivElement;
	let asked: number | null = null;
	const status = $derived(statusOf(now, shown !== null));
	const failed = $derived(now?.last && !now.last.ok ? now.last : null);

	onMount(() => {
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			reader = PdfPages;
			pages = new PdfPages(scroller, (version, outlined) => {
				shown = version;
				results = outlined?.results ?? [];
			});
		});
		return () => {
			gone = true;
			pages?.destroy();
		};
	});

	// each new PDF of the document, asked for once with its report; a server started again numbers its PDFs afresh, and one refused as replaced is asked for again with the next state
	$effect(() => {
		const v = now?.pdf ?? null;
		if (!connected) asked = null;
		if (!pages || !connected || v === null || v === asked) return;
		asked = v;
		pages.show(`/api/pdf?v=${v}`, v, report(v)).catch(() => {
			if (asked === v) asked = null;
		});
	});

	// a PDF of the quilt over the document, each in a reader of its own, so it opens at its first page
	$effect(() => {
		const path = ui.opened;
		unreadable = false;
		if (!reader || !path) return;
		const file = new reader(layer);
		file.show(fileUrl(path), 1).catch(() => {
			if (ui.opened === path) unreadable = true;
		});
		return () => {
			file.destroy();
			layer.replaceChildren();
		};
	});
</script>

<div class="docs">
	<header>
		{#if ui.opened}
			<span class="name">{ui.opened}</span>
			<button class="icon-button" title={words.pane.close(ui.opened)} aria-label={words.pane.close(ui.opened)} onclick={() => (ui.opened = null)}>×</button>
		{:else}
			<span class="name">{now?.document ?? ''}</span>
			<span class="status" data-tone={status.tone}>{status.words}</span>
		{/if}
	</header>
	<div class="view">
		<div class="reader pages" class:under={ui.opened} bind:this={scroller}></div>
		<div class="reader file" class:under={!ui.opened} data-file={ui.opened ?? ''} bind:this={layer}></div>
		{#if ui.opened && unreadable}
			<p class="waiting">{words.pane.unreadable}</p>
		{:else if !ui.opened && shown === null && !failed}
			<p class="waiting">{status.words || words.pane.opening}</p>
		{/if}
		{#if ui.jumping}
			<Jump
				{results}
				onjump={(r) => {
					ui.jumping = false;
					ui.opened = null;
					pages?.reveal(r.id);
				}}
				onclose={() => (ui.jumping = false)}
			/>
		{/if}
	</div>
	{#if failed && !ui.opened}
		<section class="failed" aria-label={words.pane.error}>
			{#if failed.file}<h2>{stoppedAt(failed.file, failed.line)}</h2>{/if}
			<pre>{failed.message}</pre>
		</section>
	{/if}
</div>

<style>
	.docs {
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	header {
		display: flex;
		align-items: center;
		gap: var(--gap-tight);
		height: 36px;
		padding: 0 var(--gap) 0 var(--gap-wide);
		border-bottom: 1px solid var(--rule);
		background: var(--paper);
	}
	.name {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.status {
		margin-left: auto;
		color: var(--ink-soft);
	}
	.status[data-tone='failed'] {
		color: var(--state-incomplete);
	}
	header .icon-button {
		font-size: 18px;
		line-height: 1;
	}
	.view {
		flex: 1;
		position: relative;
		min-height: 0;
		background: var(--leaf);
	}
	.reader {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.reader.under {
		visibility: hidden;
	}
	.reader :global(.sheet) {
		position: relative;
	}
	.reader :global(.page) {
		position: absolute;
		left: 50%;
		transform: translateX(-50%);
		background: white;
		box-shadow: 0 1px 3px rgb(0 0 0 / 20%);
	}
	.reader :global(.page > div:first-child),
	.reader :global(.page canvas) {
		display: block;
		width: 100%;
		height: 100%;
	}
	.reader :global(.outline) {
		position: absolute;
		border: 1px solid var(--outline);
		border-radius: 3px;
		pointer-events: none;
	}
	.reader :global(.outline.after) {
		border-top-style: dashed;
	}
	.reader :global(.outline.before) {
		border-bottom-style: dashed;
	}
	.reader :global(.outline span) {
		position: absolute;
		left: calc(100% + 4px);
		top: 0;
		font-size: 10px;
		line-height: 1.2;
		color: var(--outline-name);
		white-space: nowrap;
	}
	.reader :global(.outline.found) {
		animation: found 2.5s ease-out forwards;
	}
	@keyframes found {
		from {
			border-color: var(--outline-found);
			box-shadow: 0 0 0 2px var(--outline);
			background: var(--outline-found-wash);
		}
	}
	.waiting {
		position: absolute;
		top: 30%;
		width: 100%;
		margin: 0;
		text-align: center;
		color: var(--ink-soft);
	}
	.failed {
		max-height: 35vh;
		overflow: auto;
		padding: 8px 16px;
		background: var(--state-incomplete-wash);
		border-top: 2px solid var(--state-incomplete);
	}
	.failed h2 {
		margin: 0 0 4px;
		font-size: 13px;
		font-weight: 600;
	}
	.failed pre {
		margin: 0;
		font: 12px/1.4 var(--mono);
		white-space: pre-wrap;
	}
</style>
