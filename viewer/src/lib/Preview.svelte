<script lang="ts">
	// How a suggestion prints, on its card: the lines of the review copy its new text prints on, across the text block, drawn at the page's own scale from the one copy every preview shares, scrolled sideways to the new text where the card is narrower than the block; while that copy compiles, or where it holds no such lines, it says so.
	import type { PDFDocumentProxy } from 'pdfjs-dist';
	import type { Block, Reviewed } from './api';
	import { crop } from './pdf';
	import { docs } from './words/docs';

	const words = docs.preview;
	/** Points shown above and below the lines the new text prints on, and the most of it shown; points beside the text block. */
	const CONTEXT = 5;
	const TALLEST = 260;
	const SIDE = 6;

	let {
		id,
		copy,
		busy,
		failed,
		block,
		scale
	}: { id: string; copy: { said: Reviewed; doc: Promise<PDFDocumentProxy> } | null; busy: boolean; failed: string | null; block: Block | null; scale: number } = $props();
	let band = $state<HTMLDivElement>();
	let drawn = $state(false);
	const left = $derived(copy?.said.left.find((l) => l.id === id));
	const at = $derived(copy?.said.at?.[id]);
	const said = $derived(busy || (!copy && !failed) ? words.compiling : failed ? words.failed(failed) : left ? words.left(left.why, left.message) : !at || !block ? words.nowhere : copy?.said.unmarked.includes(id) ? words.unmarked : '');

	$effect(() => {
		const el = band;
		if (!el || !copy || !at || !block || left) return;
		const [page, top, bottom, from] = at;
		const high = top + CONTEXT;
		const box = { left: block.left - SIDE, right: block.left + block.width + SIDE, top: high, bottom: Math.max(bottom - CONTEXT, high - TALLEST) };
		let gone = false;
		void copy.doc
			.then((doc) => crop(doc, page, box, (box.right - box.left) * scale))
			.then((canvas) => {
				if (gone) return;
				el.replaceChildren(canvas);
				el.scrollLeft = from === undefined ? 0 : Math.max(0, (from - box.left) * scale - 24);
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
		margin: 8px 0 0;
	}
	p {
		margin: 0 0 4px;
		color: var(--ink-soft);
		font-size: 12px;
	}
	.band {
		max-width: 100%;
		overflow-x: auto;
		background: white;
		border-radius: var(--rad-pill);
		box-shadow: inset 0 0 0 1px var(--rule);
		line-height: 0;
	}
	.band:empty {
		display: none;
	}
</style>
