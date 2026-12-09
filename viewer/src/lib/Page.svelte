<script lang="ts">
	// A Markdown or Org file's page (Rendered), as `loom serve` rebuilt it from its allowlist, its mathematics typeset by MathJax; each block marked with its line, so Rendered and Verbatim scroll to one place. A link into the quilt opens its file in Docs (`onfollow`), one to a result by its label (`loom:LABEL`) shows it in the paper (`onresult`), its hover card naming the head the paper prints now, one within the page scrolls to its anchor, one to the web opens in a new tab. Words selected on it are said with the lines of the file they stand on (`onselect`). Under the page stand the notes that link to it (`linked`), each opening as a link into the quilt does. Read again whenever the quilt's markup is saved (`version`) or a new PDF is made (`printed`), keeping the line at the view's place. A file that does not render says why (`onread`), and Docs shows its source.
	import { tick } from 'svelte';
	import { page, type Note, type Page } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { lineOf, MARGIN, scrollToLine, watchSelected, type Passage } from './lines';
	import { typeset } from './mathjax';
	import { docs as words } from './words/docs';

	let {
		path,
		version = 0,
		printed = 0,
		anchor = null,
		onread = () => {},
		onfollow = () => {},
		onresult = () => {},
		onselect = () => {},
		linked = []
	}: {
		path: string;
		version?: number;
		/** The PDF's version, a new one of which reads the page again, so a link to a result shows the head it prints now. */
		printed?: number;
		anchor?: string | null;
		onread?: (p: Page | null) => void;
		onfollow?: (path: string, anchor: string | null) => void;
		onresult?: (label: string) => void;
		/** The words selected on the page, with the lines of the file they stand on; null once none are. */
		onselect?: (p: Passage | null) => void;
		linked?: Note[];
	} = $props();
	let scroller: HTMLDivElement;
	let body: HTMLDivElement;
	let drawn = false;
	let wanted: number | null = null;
	let refused = $state<string[]>([]);
	/** The hover cards of the page's links to results, made again with each render. */
	const cards: { destroy(): void }[] = [];
	$effect(() => () => {
		for (const card of cards.splice(0)) card.destroy();
	});
	$effect(() => watchSelected(body, () => path, (p) => onselect(p)));

	$effect(() => {
		const file = path;
		void [version, printed];
		let gone = false;
		page(file)
			.then(async (got) => {
				if (gone) return;
				onread(got);
				refused = got.refused;
				if (got.html === null) return;
				// a line asked for and not yet scrolled to, as when a save read the page again while it was first typeset, wins over the view's place
				const at = wanted ?? (drawn ? lineOf(scroller) : null);
				for (const card of cards.splice(0)) card.destroy();
				body.innerHTML = got.html;
				for (const el of body.querySelectorAll<HTMLElement>('[data-why]')) el.title = words.page.why[el.dataset.why ?? ''] ?? '';
				// a link to a result names its head as the paper prints it now, in loom's hover card
				for (const el of body.querySelectorAll<HTMLElement>('a[data-label]')) {
					const head = el.getAttribute('title') || el.textContent || '';
					el.removeAttribute('title');
					cards.push(hovercard(el, { text: words.notes.toResult(head), delay: QUICK }));
				}
				drawn = true;
				await tick();
				// the person scrolling while the formulas are typeset keeps the place they scrolled to
				const still = scroller.scrollTop;
				await typeset(body);
				if (gone) return;
				if (scroller.scrollTop !== still) wanted = null;
				else if (at !== null) scrollToLine(scroller, at);
				else if (anchor) reveal(anchor);
				wanted = null;
			})
			.catch(() => {
				if (!gone) onread(null);
			});
		return () => (gone = true);
	});

	function reveal(name: string): void {
		const el = [...body.querySelectorAll<HTMLElement>('[data-anchor]')].find((e) => e.dataset.anchor === name);
		if (el) scroller.scrollTop += el.getBoundingClientRect().top - scroller.getBoundingClientRect().top - MARGIN / 2;
	}

	function click(e: MouseEvent): void {
		const a = (e.target as Element).closest('a');
		if (!a || a.target === '_blank') return;
		e.preventDefault();
		if (a.dataset.label) return onresult(a.dataset.label);
		const to = a.dataset.path;
		if (to && to !== path) onfollow(to, a.dataset.fragment ?? null);
		else if (a.dataset.fragment) reveal(a.dataset.fragment);
	}

	/** The line at the view's place, with a fraction; before the page is drawn, the line waiting to be shown, or null. */
	export function top(): number | null {
		return drawn ? lineOf(scroller) : wanted;
	}

	/** Scroll `line` to the view's place, once the page is drawn. */
	export function show(line: number): void {
		if (drawn) scrollToLine(scroller, line);
		else wanted = line;
	}
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="rendered" bind:this={scroller} data-file={path} onclick={click}>
	{#if refused.length}<p class="refused" role="note">{words.page.refused(refused)}</p>{/if}
	<div class="body" bind:this={body}></div>
	{#if linked.length}
		<section class="linked" aria-label={words.notes.linkedFrom}>
			<h2>{words.notes.linkedFrom}</h2>
			{#each linked as n (n.path)}
				<button use:hovercard={{ text: words.notes.open(n.path), delay: QUICK }} onclick={(e) => (e.stopPropagation(), onfollow(n.path, null))}><span>{n.title}</span> <span class="path">{n.path}</span></button>
			{/each}
		</section>
	{/if}
	<div class="room"></div>
</div>

<style>
	.rendered {
		position: absolute;
		inset: 0;
		overflow: auto;
		background: var(--paper);
	}
	.refused {
		max-width: var(--measure);
		margin: 12px auto 0;
		padding: 6px 12px;
		font-size: 12.5px;
		color: var(--state-stale);
		border-left: 2px solid var(--state-stale);
	}
	/* the notes that link here, under the page's words; then room to scroll the last line up */
	.linked {
		max-width: var(--measure);
		margin: 24px auto 0;
		padding: 10px 32px 0;
		border-top: 1px solid var(--rule);
	}
	.room {
		height: 40vh;
	}
	.linked h2 {
		margin: 0 0 4px;
		font: 600 12px var(--sans);
		color: var(--ink-faint);
	}
	.linked button {
		display: flex;
		gap: 8px;
		align-items: baseline;
		width: 100%;
		min-height: 28px;
		padding: 3px 6px;
		font: inherit;
		text-align: left;
		color: var(--link);
		background: none;
		border: 0;
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.linked button:hover {
		background: var(--neutral-wash);
	}
	.linked .path {
		color: var(--ink-faint);
		font-size: 12px;
	}
	.body {
		max-width: var(--measure);
		margin: 0 auto;
		padding: 20px 32px 0;
		font: var(--text-size) / 1.6 var(--text-face);
		color: var(--ink);
		overflow-wrap: break-word;
	}
	.body :global(h1),
	.body :global(h2),
	.body :global(h3),
	.body :global(h4) {
		font-family: var(--text-face);
		font-weight: 600;
		line-height: 1.3;
		margin: 1.4em 0 0.5em;
	}
	.body :global(h1) {
		font-size: 1.6em;
	}
	.body :global(h2) {
		font-size: 1.3em;
	}
	.body :global(h3) {
		font-size: 1.1em;
	}
	.body :global(a) {
		color: var(--link);
		text-decoration: none;
	}
	.body :global(a:hover) {
		text-decoration: underline;
	}
	.body :global(pre),
	.body :global(code) {
		font-family: var(--mono);
		font-size: 0.85em;
	}
	.body :global(pre) {
		padding: 10px 12px;
		overflow-x: auto;
		background: var(--leaf);
		border-radius: var(--rad-pill);
	}
	.body :global(blockquote) {
		margin-left: 0;
		padding-left: 1em;
		color: var(--ink-soft);
		border-left: 2px solid var(--rule);
	}
	.body :global(table) {
		border-collapse: collapse;
	}
	.body :global(th),
	.body :global(td) {
		padding: 3px 10px;
		border: 1px solid var(--rule);
	}
	.body :global(img) {
		max-width: 100%;
	}
	.body :global(.m-math) {
		overflow-x: auto;
	}
	.body :global(.m-env) {
		margin: 1em 0;
		padding: 2px 14px;
		border-left: 3px solid var(--outline-name);
		background: var(--outline-found-wash);
	}
	.body :global(.m-env-definition),
	.body :global(.m-env-construction) {
		border-left-color: var(--accent);
	}
	.body :global(.m-env-remark),
	.body :global(.m-env-slogan) {
		border-left-color: var(--rule-strong);
	}
	.body :global(.m-env-label) {
		margin-bottom: 0.2em;
		font: 600 0.85em var(--text-face);
		color: var(--ink-soft);
	}
	.body :global(details.m-env-proof) {
		background: none;
		border-left-color: var(--rule-strong);
	}
	.body :global(summary.m-env-label) {
		cursor: pointer;
	}
	.body :global(.m-transclusion-source) {
		margin-top: -0.4em;
		font: 12px var(--text-face);
		text-align: right;
	}
	.body :global([data-why]) {
		color: var(--ink-faint);
		text-decoration: underline dotted;
		cursor: help;
	}
</style>
