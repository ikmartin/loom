<script lang="ts">
	// A work's tab in the Library: its kept PDF in the reader Docs uses (`pdf.ts`), at the person's zoom, with the reader's bar, its digest menu and a View ▾ whose one item turns the digest marks on or off, off until the person turns them on; where loom holds no PDF of it, what would bring one. With the marks on, each result loom placed on the page has a mark in the margin by its head's line, its status in the one vocabulary (`library.markOf`) and its number, and a hairline down the margin beside the rest of it, as the result whose page is open has with them off; a mark's hover card says how its result stands, and a click opens the result's page (`NodeCard.svelte`) as a card over the page beside its place, below the statement or above it where only that fits, never on it, held until ×, Escape or a click elsewhere on the pages, and never moved by what is done in it. A result the column chooses is brought into view with its page open, at the top of the view where loom does not know its place.
	import { onMount, untrack } from 'svelte';
	import Acts from './Acts.svelte';
	import type { Result } from './api';
	import { rectOf, type Rect } from './float';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { adding } from './adding.svelte';
	import { carriesFiles, listed, markOf, pdfUrl, type Brief, type Row } from './library';
	import { CARD, mine } from './mine.svelte';
	import NodeCard from './NodeCard.svelte';
	import { boxes, LINE } from './outline';
	import type { Geometry, PdfPages, Reading } from './pdf';
	import ReaderBar from './ReaderBar.svelte';
	import { shelf } from './shelf.svelte';
	import { ui } from './ui.svelte';
	import ViewMenu from './ViewMenu.svelte';
	import { library as words } from './words/library';

	let { id }: { id: string } = $props();
	const work = $derived(shelf.work(id));
	const opened = $derived(shelf.opened[id]);
	let scroller: HTMLDivElement;
	let overlay: HTMLDivElement;
	let pages = $state.raw<PdfPages | null>(null);
	let geometry = $state.raw<Geometry | null>(null);
	let reading = $state<Reading | null>(null);
	let unreadable = $state(false);
	/** The result whose page is open, and where its card stands, placed once it shows and again once its height is known. */
	let held = $state<string | null>(null);
	/** `top` is the card's top edge, or, where it stands above its statement (`up`), its foot, so it grows upward away from the statement as what it shows comes in. */
	let cardAt = $state<{ left: number; top: number; width: number; max: number; settled: boolean; up?: boolean } | null>(null);
	/** Pixels between a card and its statement, and the least room a card takes on a side before it stands at the view's foot. */
	const GAP = 6;
	const ROOM = 200;
	/** Pixels kept above a statement's head when the page is scrolled to fit its card below it. */
	const HEAD = 24;
	/** The card's height, once known. */
	let cardHeight = 180;
	let keeping: ReturnType<typeof setTimeout> | undefined;
	/** Whether a file is dragged over the place a work with no PDF would show one. */
	let dropping = $state(false);
	let shown = '';
	let handled = 0;

	onMount(() => {
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			pages = new PdfPages(scroller, () => (geometry = pages?.geometry() ?? null), { overlay, onreading: (v) => ((reading = v), kept()) });
			pages.setZoom(untrack(() => ui.zoom));
		});
		return () => {
			gone = true;
			pages?.destroy();
		};
	});

	$effect(() => {
		const z = ui.zoom;
		pages?.setZoom(z);
	});

	// the kept PDF, shown again only when another is kept
	$effect(() => {
		const w = opened;
		if (!pages || !w?.pdf) return;
		const url = pdfUrl(w);
		if (url === shown) return;
		shown = url;
		unreadable = false;
		const at = shelf.places[id];
		pages.show(url, 1).then(
			() => at && pages?.goTo(at.page, at.y),
			() => {
				unreadable = true;
				shown = '';
			}
		);
	});

	/** Where a result's statement stands on the pages, in their pixels, from its head to its end on whichever page that falls; null where loom does not know its place. */
	function rectFor(r: Row | undefined): Rect | null {
		const block = opened?.block;
		const rects = r?.start && block ? boxes(r as unknown as Result, block).flatMap((b) => rectOf([b], geometry) ?? []) : [];
		return rects.length ? { ...rects[0], bottom: rects[rects.length - 1].bottom } : null;
	}

	/** Each placed result's mark and hairline, in the pages' pixels; with the marks off, the one whose page is open alone, so its card says what it is about. */
	const marks = $derived.by(() => {
		const block = opened?.block;
		if (!geometry || !block) return [];
		return (opened?.nodes ?? []).flatMap((r) => {
			if (!shelf.marks && r.id !== held) return [];
			const p = r.start && geometry?.pages[r.start.page - 1];
			if (!r.start || !p || !geometry) return [];
			const lines = boxes(r as unknown as Result, block).flatMap((b) => rectOf([b], geometry) ?? []);
			return [{ r, mark: markOf(r), x: lines[0]?.left ?? p.left, y: p.top + (p.points[1] - r.start.y - LINE) * geometry.scale, lines }];
		});
	});

	/** Where the card for `node` stands, `height` pixels tall, never on its statement and always within the view: below it where it fits, else above it where it fits, else below it with the page scrolled so the statement's head sits near the view's top, or, for a statement too long for that, so its end and the card fill the view's foot, the card's height capped so it scrolls inside. Where loom does not know its place, at the view's top. */
	function place(node: string, height: number, settled: boolean): typeof cardAt {
		const view = { left: scroller.scrollLeft, top: scroller.scrollTop, right: scroller.scrollLeft + scroller.clientWidth, bottom: scroller.scrollTop + scroller.clientHeight };
		const at = rectFor(opened?.nodes.find((n) => n.id === node)) ?? { left: view.left + 24, right: view.left + 24, top: view.top, bottom: view.top + 6 };
		const width = Math.min(CARD[mine.settings.appearance.width] + 60, scroller.clientWidth - 24);
		const left = Math.max(view.left + 8, Math.min(at.left, view.right - width - 8));
		const below = view.bottom - 8 - (at.bottom + GAP);
		const above = at.top - GAP - (view.top + 8);
		if (height <= below) return { left, top: at.bottom + GAP, width, max: below, settled };
		if (height <= above) return { left, top: at.top - GAP, width, max: above, settled, up: true };
		const tall = scroller.clientHeight;
		const max = Math.min(height, Math.max(ROOM, tall - (at.bottom - at.top) - 2 * GAP - HEAD - 8));
		// once the card stands there, since the page may not reach so far before it does
		const want = Math.max(0, Math.max(at.top - HEAD, at.bottom + GAP + max + 8 - tall));
		requestAnimationFrame(() => (scroller.scrollTop = want));
		return { left, top: at.bottom + GAP, width, max, settled };
	}

	$effect(() => {
		shelf.held[id] = held;
	});

	/** Keep where the pages are read, a moment after they stop moving, for a reload. */
	function kept(): void {
		clearTimeout(keeping);
		keeping = setTimeout(() => {
			const at = pages?.here();
			if (at) shelf.keepPlace(id, at);
		}, 400);
	}

	function hold(node: string): void {
		held = node;
		cardHeight = 180;
		cardAt = place(node, 180, false);
	}

	/** Bring result `node` into view and open its page; another work's opens in its own tab. */
	function show(node: string): void {
		const r = opened?.nodes.find((n) => n.id === node);
		if (r?.start) pages?.goTo(r.start.page, r.start.y + 30);
		hold(node);
	}

	function go(to: Brief): void {
		if (to.work === id) show(to.id);
		else shelf.open(to.work, to.id);
	}

	// a result the column chose, once the pages are laid out
	$effect(() => {
		const a = shelf.asked;
		void geometry;
		if (!a || a.work !== id || a.n === handled || (opened?.pdf && !geometry)) return;
		handled = a.n;
		untrack(() => show(a.node));
	});

	// the pages laid out anew, at another zoom or width, place the card again by its statement
	$effect(() => {
		void geometry;
		const node = untrack(() => held);
		if (node) cardAt = untrack(() => place(node, cardHeight, !!cardAt?.settled));
	});

	function clicked(e: MouseEvent): void {
		const t = e.target as Element;
		if (held && !t.closest('.node-card, .digest')) held = null;
	}
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && held && (held = null)} />

<div class="work">
	<header>
		<ReaderBar view={work?.pdf ? reading : null} onpage={(n) => pages?.goToPage(n)} onstep={() => {}} oncopy={() => {}} />
		{#if work}<Acts {work} />{/if}
		{#if work?.pdf}<ViewMenu digest={{ on: shelf.marks, set: (on) => (shelf.marks = on) }} />{/if}
	</header>
	{#if shelf.marks && opened?.pdf && opened.nodes.length && !opened.block}<p class="band" role="note">{words.work.unplaced}</p>{/if}
	<div class="view">
		<div class="reader" bind:this={scroller} onclick={clicked} role="presentation">
			<div class="cards" bind:this={overlay}>
				{#each marks as m (m.r.id)}
					{#each m.lines as l, i (i)}<div class="line {m.mark}" style={`left:${l.left - 3}px; top:${l.top}px; height:${l.bottom - l.top}px`}></div>{/each}
					<button
						class="digest {m.mark}"
						class:held={held === m.r.id}
						style={`left:${m.x - 6}px; top:${m.y}px`}
						aria-label={words.mark(m.r.head.replace(/ of .*$/, ''), words.marks[m.mark])}
						use:hovercard={{ text: words.mark(m.r.head.replace(/ of .*$/, ''), words.marks[m.mark]), place: 'above', delay: QUICK }}
						onclick={() => hold(m.r.id)}><span class="status-mark {m.mark}" aria-hidden="true"></span>{m.r.number}</button
					>
				{/each}
				{#if held && cardAt && opened}
					<NodeCard
						node={held}
						work={opened}
						style={`left:${cardAt.left}px; ${cardAt.up ? `bottom:${-cardAt.top}px` : `top:${cardAt.top}px`}; width:${cardAt.width}px; max-height:${cardAt.max}px`}
						onclose={() => (held = null)}
						ongo={go}
						onheight={(px) => {
							if (px && held && cardAt && !cardAt.settled) cardAt = place(held, (cardHeight = px), true);
						}}
					/>
				{/if}
			</div>
		</div>
		{#if work && !work.pdf}
			<div
				class="none"
				class:drop={dropping}
				role="presentation"
				ondragover={(e) => carriesFiles(e) && (e.preventDefault(), (dropping = true))}
				ondragleave={() => (dropping = false)}
				ondrop={(e) => {
					e.preventDefault();
					dropping = false;
					void adding.drop(id, [...(e.dataTransfer?.files ?? [])]);
				}}
			>
				<p>{words.work.noPdf}</p>
				<p class="quiet">{work.tex ? words.work.noPdfTex : work.arxiv ? words.work.noPdfArxiv : words.work.noPdfNone}</p>
				<p class="quiet">{words.work.noPdfGive}</p>
				<div class="pdfs">
					{#each shelf.pdfs as path (path)}<button disabled={!!shelf.busy[id]} use:hovercard={{ text: words.acts.giveHint(false, listed(work)), delay: QUICK }} onclick={() => shelf.give(id, path)}>{path}</button>{:else}<span class="quiet">{words.work.noQuiltPdfs}</span>{/each}
				</div>
			</div>
		{:else if unreadable}
			<p class="none">{words.work.unreadable}</p>
		{/if}
	</div>
</div>

<style>
	.work {
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	header {
		display: flex;
		align-items: center;
		gap: var(--gap-tight);
		height: 36px;
		padding: 0 var(--gap) 0 var(--gap-wide);
		border-bottom: 1px solid var(--rule);
		background: var(--paper);
	}
	header :global(.acts) {
		flex: none;
	}
	.view {
		position: relative;
		flex: 1;
		min-height: 0;
	}
	.reader {
		position: absolute;
		inset: 0;
		overflow: auto;
		background: var(--leaf);
	}
	.cards {
		position: absolute;
		inset: 0 auto auto 0;
		width: 0;
		height: 0;
	}
	/* a band atop the pages, which they stand below, so nothing over them is hidden */
	.band {
		margin: 0;
		padding: 6px var(--gap-wide);
		font-size: 12.5px;
		color: var(--ink-soft);
		background: var(--leaf);
		border-bottom: 1px solid var(--rule);
	}
	/* a mark in the margin, right-aligned to just left of the statement's edge, centred on its head's line */
	.digest {
		position: absolute;
		z-index: 10;
		transform: translate(-100%, -50%);
		display: inline-flex;
		align-items: center;
		gap: 5px;
		height: 22px;
		padding: 0 6px;
		font: 11.5px var(--sans);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		color: var(--ink-soft);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: 11px;
		cursor: pointer;
	}
	.digest:hover,
	.digest.held {
		color: var(--ink);
		border-color: var(--rule-strong);
	}
	.line {
		position: absolute;
		width: 2px;
		background: var(--rule-strong);
		opacity: 0.6;
		pointer-events: none;
	}
	.line.compare,
	.line.changed {
		background: var(--state-stale);
	}
	.line.matches {
		background: var(--state-accepted);
	}
	.none {
		position: absolute;
		inset: 18vh 0 auto;
		max-width: 30rem;
		margin: 0 auto;
		padding: 0 var(--gap-wide);
		font-size: 14px;
		color: var(--ink-soft);
	}
	.none p {
		margin: 0 0 var(--gap-tight);
	}
	.none.drop {
		outline: 2px dashed var(--link);
		outline-offset: 12px;
	}
	.pdfs {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		max-height: 40vh;
		overflow-y: auto;
	}
	.pdfs button {
		padding: 3px 0;
		font: inherit;
		font-size: 13px;
		text-align: left;
		overflow-wrap: anywhere;
		color: var(--link);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.quiet {
		font-size: 13px;
		color: var(--ink-faint);
	}
</style>
