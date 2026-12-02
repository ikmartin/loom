<script lang="ts">
	// The quilt's main document as its PDF, followed as `loom serve` compiles it: a new PDF replaces the old at the same place, and a save that did not compile shows TeX's message under the last good PDF.
	import { onMount } from 'svelte';
	import { follow, type State } from '$lib/api';
	import { statusOf, stoppedAt } from '$lib/status';

	let now = $state<State | null>(null);
	let connected = $state(true);
	let shown = $state<number | null>(null);
	let scroller: HTMLDivElement;
	const status = $derived(statusOf(now, connected, shown !== null));
	const failed = $derived(now?.last && !now.last.ok ? now.last : null);

	onMount(() => {
		const stop = new AbortController();
		let pages: import('$lib/pdf').PdfPages | null = null;
		let asked: number | null = null;
		void import('$lib/pdf').then(({ PdfPages }) => {
			if (stop.signal.aborted) return;
			pages = new PdfPages(scroller, (version) => (shown = version));
			void follow((next) => {
				connected = next !== null;
				if (next === null) {
					asked = null; // a server started again numbers its PDFs afresh
					return;
				}
				now = next;
				if (next.pdf !== null && next.pdf !== asked) {
					asked = next.pdf;
					pages?.show(`/api/pdf?v=${next.pdf}`, next.pdf).catch(() => (asked = null)); // asked for again with the next state
				}
			}, stop.signal);
		});
		return () => {
			stop.abort();
			pages?.destroy();
		};
	});
</script>

<svelte:head>
	<title>{now?.document ?? 'loom'}</title>
</svelte:head>

<main>
	<div class="view">
		<div class="pages" bind:this={scroller}></div>
		{#if shown === null && !failed}
			<p class="waiting">{status.words || 'opening the PDF'}</p>
		{/if}
	</div>
	{#if failed}
		<section class="failed" aria-label="compile error">
			{#if failed.file}<h2>{stoppedAt(failed.file, failed.line)}</h2>{/if}
			<pre>{failed.message}</pre>
		</section>
	{/if}
	<footer>
		<span class="document">{now?.document ?? ''}</span>
		<span class="status" data-tone={status.tone} title={connected ? 'connected to loom serve' : 'not connected'}>
			{status.words}<span class="dot"></span>
		</span>
	</footer>
</main>

<style>
	:global(html, body) {
		margin: 0;
		height: 100%;
	}
	main {
		display: flex;
		flex-direction: column;
		height: 100vh;
		font: 13px/1.4 system-ui, sans-serif;
		color: #222;
		background: #e6e6e6;
	}
	.view {
		flex: 1;
		position: relative;
		min-height: 0;
	}
	.pages {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.pages :global(.sheet) {
		position: relative;
	}
	.pages :global(.page) {
		position: absolute;
		left: 50%;
		transform: translateX(-50%);
		background: white;
		box-shadow: 0 1px 3px #0003;
	}
	.pages :global(.page canvas) {
		display: block;
		width: 100%;
		height: 100%;
	}
	.waiting {
		position: absolute;
		top: 30%;
		width: 100%;
		margin: 0;
		text-align: center;
		color: #666;
	}
	.failed {
		max-height: 35vh;
		overflow: auto;
		padding: 8px 16px;
		background: #fff4f2;
		border-top: 2px solid #c8412b;
	}
	.failed h2 {
		margin: 0 0 4px;
		font-size: 13px;
		font-weight: 600;
	}
	.failed pre {
		margin: 0;
		font: 12px/1.4 ui-monospace, Menlo, monospace;
		white-space: pre-wrap;
	}
	footer {
		display: flex;
		justify-content: space-between;
		align-items: center;
		height: 26px;
		padding: 0 12px;
		background: #f7f7f7;
		border-top: 1px solid #ccc;
		color: #555;
	}
	.status {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.dot {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: #2e9d4e;
	}
	[data-tone='busy'] .dot {
		background: #d69a1c;
	}
	[data-tone='failed'] .dot {
		background: #c8412b;
	}
	[data-tone='offline'] .dot {
		background: #999;
	}
</style>
