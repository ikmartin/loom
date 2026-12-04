<script lang="ts">
	// How a suggestion prints, on its card: the band of the review copy its new text prints on, across the text block, drawn from the one copy every preview shares; while that copy compiles, or where it holds no such band, it says so.
	import type { PDFDocumentProxy } from 'pdfjs-dist';
	import type { Block, Reviewed } from './api';
	import { crop } from './pdf';
	import { docs } from './words/docs';

	const words = docs.preview;
	/** Points shown above and below the lines the new text prints on, and the most of it shown. */
	const CONTEXT = 5;
	const TALLEST = 260;

	let { id, copy, busy, failed, block }: { id: string; copy: { said: Reviewed; doc: Promise<PDFDocumentProxy> } | null; busy: boolean; failed: string | null; block: Block | null } = $props();
	let band = $state<HTMLDivElement>();
	let drawn = $state(false);
	const left = $derived(copy?.said.left.find((l) => l.id === id));
	const at = $derived(copy?.said.at?.[id]);
	const said = $derived(busy || (!copy && !failed) ? words.compiling : failed ? words.failed(failed) : left ? words.left(left.why, left.message) : !at || !block ? words.nowhere : copy?.said.unmarked.includes(id) ? words.unmarked : '');

	$effect(() => {
		const el = band;
		if (!el || !copy || !at || !block || left) return;
		const [page, top, bottom] = at;
		const high = top + CONTEXT;
		const box = { left: block.left - 6, right: block.left + block.width + 6, top: high, bottom: Math.max(bottom - CONTEXT, high - TALLEST) };
		let gone = false;
		void copy.doc
			.then((doc) => crop(doc, page, box, el.parentElement?.clientWidth ?? 300))
			.then((canvas) => {
				if (gone) return;
				el.replaceChildren(canvas);
				drawn = true;
			})
			.catch(() => {});
		return () => {
			gone = true;
		};
	});
</script>

<div class="preview" role="figure" aria-label={words.label} data-drawn={drawn}>
	{#if said}<p>{said}</p>{/if}
	<div class="band" bind:this={band}></div>
</div>

<style>
	.preview {
		margin: 6px 0 2px;
	}
	p {
		margin: 0 0 4px;
		color: var(--ink-soft);
		font-size: 12px;
	}
	.band {
		background: white;
		border-radius: var(--rad-pill);
		box-shadow: inset 0 0 0 1px var(--rule);
		overflow: hidden;
		line-height: 0;
	}
	.band:empty {
		display: none;
	}
</style>
