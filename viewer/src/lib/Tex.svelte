<script lang="ts">
	// A fragment of the paper's LaTeX as it reads (`tex.ts`), its formulas typeset by MathJax from source with the quilt's macros (`mathjax.ts`); until MathJax has run, the source shows.
	import { typeset } from './mathjax';
	import { prose } from './tex';

	let { tex }: { tex: string } = $props();
	let el: HTMLElement;

	$effect(() => {
		el.innerHTML = prose(tex);
		void typeset(el).catch(() => {});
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
</style>
