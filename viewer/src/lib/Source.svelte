<script lang="ts">
	// A file of the quilt as it is written (Verbatim): each line numbered and marked with its number, so Rendered and Verbatim scroll to one place, and each line's words with the character of the file they start at (`passages.ts`), and words selected are said with the lines they stand on (`onselect`). What marks it and stands over it scrolls with it (`children`). Read again whenever the quilt's markup is saved (`version`), keeping the line at the view's place. Of a file too long to draw whole, its beginning, which `oncut` says; in place of one loom serve gives no text of, why, until it does.
	import { tick, type Snippet } from 'svelte';
	import { source } from './api';
	import { holdsLine, lineOf, scrollToLine, watchSelected, type Passage } from './lines';
	import { docs as words } from './words/docs';

	let { path, version = 0, onselect = () => {}, ondrawn = () => {}, oncut = () => {}, children }: { path: string; version?: number | string; onselect?: (p: Passage | null) => void; /** The digest of the text on screen, each time it is drawn. */ ondrawn?: (digest: string) => void; /** How much of the file is shown, '' for all of it. */ oncut?: (said: string) => void; children?: Snippet } = $props();
	/** Each line, with the character it starts at. */
	let lines = $state.raw<{ text: string; at: number }[] | null>(null);
	let drawn = '';
	let refused = $state('');
	let flashing = $state(0);
	let scroller: HTMLDivElement;
	let wanted: number | null = null;
	$effect(() => watchSelected(scroller, () => path, (p) => onselect(p)));
	$effect(() => holdsLine(scroller));

	$effect(() => {
		const file = path;
		void version;
		let gone = false;
		source(file)
			.then(async ({ text, digest, whole, shown, refused: no }) => {
				if (gone) return;
				oncut(whole && shown ? words.source.cut(shown, whole, flashing > text.split('\n').length ? flashing : 0) : '');
				refused = no ? words.source.refused(file, no) : '';
				if (lines && text === drawn && !no) return ondrawn(digest);
				const at = lines === null ? wanted : lineOf(scroller);
				drawn = text;
				if (no) return void ((lines = null), (wanted = at));
				let from = 0;
				lines = text.replace(/\n$/, '').split('\n').map((text) => ({ text, at: (from += [...text].length + 1) - [...text].length - 1 }));
				await tick();
				ondrawn(digest);
				if (at !== null) scrollToLine(scroller, at);
				wanted = null;
			})
			.catch(() => {
				if (!gone) lines ??= [];
			});
		return () => (gone = true);
	});

	/** The line at the view's place, with a fraction; null before the file is read, unless a line waits to be shown. */
	export function top(): number | null {
		return lines === null ? wanted : lineOf(scroller);
	}

	/** Scroll `line` to the view's place, once the file is read; `found`, the line a link names, flashes too, as it may stand anywhere in a short file. */
	export function show(line: number, found = false): void {
		flashing = found ? line : 0;
		if (lines === null) wanted = line;
		else scrollToLine(scroller, line);
	}
</script>

<div class="source" bind:this={scroller} data-file={path}>
	{#if lines}
		<pre>{#each lines as { text, at }, i (i)}<div class="line" class:found={i + 1 === flashing} data-line={i + 1}><span class="n" aria-hidden="true">{i + 1}</span><span data-at={at}>{text || ' '}</span></div>{/each}</pre>
	{/if}
	{#if refused}<p class="refused" role="note">{refused}</p>{/if}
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
	.refused {
		margin: 30vh var(--gap-wide) 0;
		text-align: center;
		color: var(--ink-soft);
	}
	.line.found {
		animation: found 2.5s ease-out forwards;
	}
	@keyframes found {
		from {
			background: var(--outline-found-wash);
		}
	}
	.n {
		padding-right: 1.2em;
		text-align: right;
		color: var(--ink-faint);
		user-select: none;
	}
</style>
