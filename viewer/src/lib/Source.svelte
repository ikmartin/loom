<script lang="ts">
	// A file of the quilt as it is written (Verbatim): each line numbered and marked with its number, so Rendered and Verbatim scroll to one place, and each line's words with the character of the file they start at (`passages.ts`), and words selected are said with the lines they stand on (`onselect`). What marks it and stands over it scrolls with it (`children`). Read again whenever the quilt's markup is saved (`version`), keeping the line at the view's place.
	import { tick, type Snippet } from 'svelte';
	import { source } from './api';
	import { lineOf, scrollToLine, watchSelected, type Passage } from './lines';

	let { path, version = 0, onselect = () => {}, ondrawn = () => {}, children }: { path: string; version?: number; onselect?: (p: Passage | null) => void; /** The digest of the text on screen, each time it is drawn. */ ondrawn?: (digest: string) => void; children?: Snippet } = $props();
	/** Each line, with the character it starts at. */
	let lines = $state.raw<{ text: string; at: number }[] | null>(null);
	let scroller: HTMLDivElement;
	let wanted: number | null = null;
	$effect(() => watchSelected(scroller, () => path, (p) => onselect(p)));

	$effect(() => {
		const file = path;
		void version;
		let gone = false;
		source(file)
			.then(async ({ text, digest }) => {
				if (gone) return;
				const at = lines === null ? wanted : lineOf(scroller);
				let from = 0;
				lines = text.replace(/\n$/, '').split('\n').map((text) => ({ text, at: (from += [...text].length + 1) - [...text].length - 1 }));
				await tick();
				ondrawn(digest);
				if (at !== null) scrollToLine(scroller, at);
				wanted = null;
			})
			.catch(() => {
				if (!gone) lines = [];
			});
		return () => (gone = true);
	});

	/** The line at the view's place, with a fraction; null before the file is read, unless a line waits to be shown. */
	export function top(): number | null {
		return lines === null ? wanted : lineOf(scroller);
	}

	/** Scroll `line` to the view's place, once the file is read. */
	export function show(line: number): void {
		if (lines === null) wanted = line;
		else scrollToLine(scroller, line);
	}
</script>

<div class="source" bind:this={scroller} data-file={path}>
	{#if lines}
		<pre>{#each lines as { text, at }, i (i)}<div class="line" data-line={i + 1}><span class="n" aria-hidden="true">{i + 1}</span><span data-at={at}>{text || ' '}</span></div>{/each}</pre>
	{/if}
	{@render children?.()}
</div>

<style>
	.source {
		position: absolute;
		inset: 0;
		overflow: auto;
		background: var(--paper);
	}
	pre {
		margin: 0;
		padding: 16px 24px 40vh 0;
		font: 13px/1.55 var(--mono);
		color: var(--ink);
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.line {
		display: grid;
		grid-template-columns: 4.5em 1fr;
	}
	.n {
		padding-right: 1.2em;
		text-align: right;
		color: var(--ink-faint);
		user-select: none;
	}
</style>
