<script lang="ts">
	// A fragment of the paper's LaTeX as it reads (`tex.ts`), its formulas typeset by MathJax from source with the quilt's macros (`mathjax.ts`); until MathJax has run, the source shows. Given a span, its words are marked, or struck through and followed by `insert`, wherever no formula is cut, and brought into view.
	import { typeset } from './mathjax';
	import { marked } from './tex';

	let { tex, span = null, insert }: { tex: string; span?: [number, number] | null; insert?: string } = $props();
	let el: HTMLElement;

	$effect(() => {
		el.innerHTML = marked(tex, span, insert);
		void typeset(el)
			.then(() => span && el.querySelector('mark, del')?.scrollIntoView({ block: 'nearest' }))
			.catch(() => {});
	});
</script>

<span class="tex" bind:this={el}></span>

<style>
	.tex {
		font-family: var(--serif);
		font-size: 14px;
		line-height: 1.5;
		overflow-wrap: anywhere;
	}
	.tex :global(mjx-container[display='true']) {
		margin: 4px 0;
		overflow-x: auto;
	}
	.tex :global(mark) {
		background: var(--mark-note);
		color: inherit;
	}
	.tex :global(del) {
		text-decoration-color: var(--state-incomplete);
		color: var(--ink-soft);
	}
	.tex :global(ins) {
		text-decoration: none;
		background: var(--mark-suggestion);
	}
</style>
