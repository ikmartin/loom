<script lang="ts">
	// A fragment of the paper's LaTeX as it reads (`tex.ts`), its formulas typeset by MathJax from source with the quilt's macros (`mathjax.ts`), its references and citations as the PDF prints them; until MathJax has run, the source shows, and a formula MathJax cannot set shows as its source, wrapped. A display wider than the text scrolls sideways inside it. Given a span, its words are marked, or struck through and followed by `insert`, wherever no formula is cut, and brought into view; given `html`, as a change already marked (`changed`) is, that is shown. Where a formula cannot be set, or holds a macro MathJax does not know, whose name it draws in red, `instead`, if given, shows in place of the whole.
	import { typeset } from './mathjax';
	import { marked } from './tex';
	import { namesHere } from './names';

	let { tex = '', span = null, insert, html, instead = '' }: { tex?: string; span?: [number, number] | null; insert?: string; html?: string; instead?: string } = $props();
	let el: HTMLElement;
	const names = namesHere();

	$effect(() => {
		el.innerHTML = html ?? marked(tex, span, insert, names());
		void typeset(el)
			.then(() => {
				if (instead && (el.querySelector('[data-mml-node="merror"], [data-mml-node="mtext"][fill="red"]') || el.textContent?.includes('\\('))) el.textContent = instead;
				for (const f of el.querySelectorAll('mjx-container:has([data-mml-node="merror"])')) {
					const source = Object.assign(document.createElement('code'), { className: 'unset', textContent: f.getAttribute('data-tex') ?? f.textContent });
					f.replaceWith(source);
				}
				if (span) el.querySelector('mark, del')?.scrollIntoView({ block: 'nearest' });
			})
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
	/* a display struck or added is as wide as it is set, so its mark covers it and no more, and scrolls inside the text where it is wider */
	.tex :global(:is(del, ins) mjx-container[display='true']) {
		width: fit-content;
		max-width: 100%;
	}
	.tex :global(ins mjx-container[display='true']) {
		background: var(--mark-suggestion);
	}
	/* a display struck row by row (`tex.strike`) takes no strike across it */
	.tex :global(del mjx-container:has(.loom-del)) {
		background: none;
	}
	.tex :global(.loom-del > line) {
		stroke: var(--state-incomplete);
	}
	.tex :global(code.unset) {
		font-family: var(--mono);
		font-size: 0.9em;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
</style>
