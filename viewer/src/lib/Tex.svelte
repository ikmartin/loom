<script lang="ts">
	// A fragment of the paper's LaTeX as it reads (`tex.ts`), its formulas typeset by MathJax from source with the quilt's macros (`mathjax.ts`), its references and citations as the PDF prints them; until MathJax has run, the source shows. Given a span, its words are marked, or struck through and followed by `insert`, wherever no formula is cut, and brought into view; given `html`, a change already marked (`changed`), that is shown.
	import { typeset } from './mathjax';
	import { marked } from './tex';
	import { ui } from './ui.svelte';

	let { tex = '', span = null, insert, html }: { tex?: string; span?: [number, number] | null; insert?: string; html?: string } = $props();
	let el: HTMLElement;

	$effect(() => {
		el.innerHTML = html ?? marked(tex, span, insert, ui.names);
		void typeset(el)
			.then(() => span && el.querySelector('mark, del')?.scrollIntoView({ block: 'nearest' }))
			.catch(() => {});
	});
</script>

<span class="tex" bind:this={el}></span>

<style>
	.tex {
		font-family: var(--text-face);
		font-size: var(--card-text);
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
	.tex :global(mark.todo) {
		padding: 0 3px;
		background: none;
		border: 1px dashed var(--state-stale);
		border-radius: 3px;
		color: var(--state-stale);
	}
	.tex :global(del) {
		text-decoration-color: var(--state-incomplete);
		color: var(--ink-faint);
	}
	/* a formula is drawn, so a strike through text does not reach it: draw one across it */
	.tex :global(del mjx-container) {
		background: linear-gradient(transparent calc(50% - 0.75px), var(--state-incomplete) calc(50% - 0.75px), var(--state-incomplete) calc(50% + 0.75px), transparent calc(50% + 0.75px));
	}
	.tex :global(ins) {
		text-decoration: none;
		background: var(--mark-suggestion);
	}
	/* a change inside a formula (`tex.within`), drawn as the same marks */
	.tex :global(.loom-del) {
		fill: var(--ink-faint);
	}
	.tex :global(.loom-del > line) {
		stroke: var(--state-incomplete);
	}
	.tex :global(.loom-ins > rect[data-bgcolor]) {
		fill: var(--mark-suggestion);
	}
</style>
