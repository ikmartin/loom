<script module lang="ts">
	/** The view last chosen, which the window opens on again during this visit; a stale suggestion, which cannot be shown as it would print, opens on its source. */
	let last: 'pdf' | 'source' = 'pdf';
</script>

<script lang="ts">
	// A suggestion compared, in a window over the frame as Settings opens its own, which takes nothing while it is open: side by side, the passage as the paper prints it now, edged red and its old words inked red, beside how the review copy prints it with the edit kept, edged green and its new words, red in the copy, turned green, each cropped across the text block at one width and scale on every page its words print on, the two scrolling together; or its source as git shows a diff (`sourcediff.ts`). Its why, Keep and Discard (or, stale, Leave for an agent to redo and Discard) stand at its foot; Escape, the backdrop or × closes it. A side with nothing to show says why: the copy compiling or failed, the suggestion left out of it, its words gone (stale). While the person is editing the new text on the card (`draft`), both views show their text, and the foot says so.
	import { onMount, untrack } from 'svelte';
	import type { PDFDocumentProxy } from 'pdfjs-dist';
	import type { Block, Reviewed, Suggestion } from './api';
	import { hovercard, hovercards, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { PLAIN, variantOf, vars } from './looks';
	import { crop } from './pdf';
	import { shared } from './quilt.svelte';
	import Seg from './settings/Seg.svelte';
	import { sourceDiff } from './sourcediff';
	import Tex from './Tex.svelte';
	import { ui } from './ui.svelte';
	import { docs, who } from './words/docs';

	const words = docs.preview;
	const acts = docs.records;
	/** Points shown above and below a passage's words, within the text block and as far again past it; points beside the text block. */
	const CONTEXT = 14;
	const SIDE = 6;
	/** The most pixels to a point a crop is drawn at, however wide the window; pixels between the two sides. */
	const LARGEST = 2.2;
	const GAP = 20;
	/** The red the old words are inked in on the paper's side, and the green the new words are, red in the review copy, on its side. */
	const INK = 'rgb(196 32 32)';
	const GREEN = [0, 118, 52];
	/** Pixels of a side's coloured edge, beside its crops. */
	const EDGE = 3;

	type Span = [page: number, top: number, bottom: number];

	let {
		suggestion,
		printed = '',
		paper,
		version,
		copy,
		busy,
		failed,
		block,
		draft,
		acting = false,
		refused = null,
		onkeep,
		ondiscard,
		onredo,
		onclose
	}: {
		suggestion: Suggestion;
		/** What the PDF prints for the result it stands on, '' where none. */
		printed?: string;
		/** The PDF on screen, which `suggestion.boxes` stand on, and its version, a change of which draws it again. */
		paper: () => Promise<PDFDocumentProxy> | null;
		version: number | null;
		copy: { said: Reviewed; doc: Promise<PDFDocumentProxy> } | null;
		busy: boolean;
		failed: string | null;
		block: Block | null;
		/** The person's text in place of the agent's, while they edit it on the card; the copy is then compiled with it. */
		draft?: string;
		acting?: boolean;
		refused?: string | null;
		onkeep: () => void;
		ondiscard: () => void;
		onredo: () => void;
		onclose: () => void;
	} = $props();

	const id = $derived(suggestion.id);
	const v = $derived(variantOf('suggestion', suggestion.variant, shared.settings.variants));
	const look = $derived(v ?? PLAIN.suggestion);
	const stale = $derived(suggestion.state === 'stale');
	const rows = $derived(sourceDiff(suggestion.old, draft ?? suggestion.new));
	let view = $state(untrack(() => (suggestion.state === 'stale' ? 'source' : last)));
	/** Each page the old words print on now, with their top and bottom there. */
	const before = $derived.by((): Span[] => {
		const by = new Map<number, Span>();
		for (const [page, , bottom, , top] of suggestion.boxes) {
			const was = by.get(page);
			by.set(page, was ? [page, Math.max(was[1], top), Math.min(was[2], bottom)] : [page, top, bottom]);
		}
		return [...by.values()].sort((a, b) => a[0] - b[0]);
	});
	const leftOut = $derived(copy?.said.left.find((l) => l.id === id));
	const after = $derived.by((): Span[] => {
		const at = copy?.said.at?.[id];
		return copy?.said.spans?.[id] ?? (at ? [[at[0], at[1], at[2]]] : []);
	});
	const nowSays = $derived(version === null || !block || !before.length ? words.gone : '');
	const keptSays = $derived(leftOut ? words.left(leftOut.why, leftOut.message) : busy || (!copy && !failed) ? words.compiling : failed ? words.failed(failed) : !after.length || !block ? words.nowhere : '');
	const unmarked = $derived(!keptSays && !!copy?.said.unmarked.includes(id));

	let box = $state<HTMLElement>();
	let width = $state(0);
	/** Each side's width: half the window's body less the gap between them. */
	const sideWidth = $derived((width - GAP) / 2);
	let nowBand = $state<HTMLDivElement>();
	let keptBand = $state<HTMLDivElement>();
	let drawn = $state({ now: false, kept: false });

	/** Draw `spans` of `doc` into `el`, one crop to a page across the text block, `px` wide, its context above and below fading out; on the paper's side, the old words' ink turned red; what stops it. */
	function draw(el: HTMLElement | undefined, doc: Promise<PDFDocumentProxy> | null | undefined, spans: Span[], px: number, side: 'now' | 'kept'): (() => void) | void {
		if (!el || !doc || !block || !spans.length || px <= 0) return;
		const b = block;
		const head = b.paper - b.top;
		const foot = head - b.height;
		const across = b.width + 2 * SIDE;
		const scale = Math.min(LARGEST, (px - EDGE) / across);
		let gone = false;
		void doc
			.then((pdf) =>
				Promise.all(
					spans.map(async ([page, top, bottom]) => {
						const box = { left: b.left - SIDE, right: b.left + b.width + SIDE, top: Math.min(top, head) + CONTEXT, bottom: Math.max(bottom, foot) - CONTEXT };
						const canvas = await crop(pdf, page, box, across * scale);
						const fade = CONTEXT * scale;
						canvas.style.maskImage = `linear-gradient(transparent, black ${fade}px, black calc(100% - ${fade}px), transparent)`;
						if (side === 'now') redden(canvas, page, box, scale);
						else greenen(canvas);
						return canvas;
					})
				)
			)
			.then((canvases) => {
				if (gone) return;
				el.replaceChildren(...canvases);
				drawn[side] = true;
			})
			.catch(() => {});
		return () => {
			gone = true;
		};
	}

	/** Turn the ink of the old words on `page` red where `canvas` holds `box` at `scale`: a red laid over them that only darkens what is lighter than it, so the page stays white. */
	function redden(canvas: HTMLCanvasElement, page: number, box: { left: number; top: number }, scale: number): void {
		const ctx = canvas.getContext('2d');
		if (!ctx) return;
		const k = scale * (window.devicePixelRatio || 1);
		ctx.setTransform(1, 0, 0, 1, 0, 0);
		ctx.globalCompositeOperation = 'lighten';
		ctx.fillStyle = INK;
		for (const [p, left, bottom, right, top] of suggestion.boxes) if (p === page) ctx.fillRect((left - box.left - 1) * k, (box.top - top - 1) * k, (right - left + 2) * k, (top - bottom + 2) * k);
	}

	/** Turn the review copy's red ink in `canvas` green, as much green as there was red, so its edges stay smooth; grey and black ink are left as they are. */
	function greenen(canvas: HTMLCanvasElement): void {
		const ctx = canvas.getContext('2d');
		if (!ctx || !canvas.width || !canvas.height) return;
		const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
		const d = image.data;
		for (let i = 0; i < d.length; i += 4) {
			const ink = (d[i] - Math.max(d[i + 1], d[i + 2])) / 255;
			if (ink < 0.12) continue;
			const white = d[i + 1] / 255 / (1 - ink || 1);
			for (let c = 0; c < 3; c++) d[i + c] = Math.round(white * (255 * (1 - ink) + GREEN[c] * ink));
		}
		ctx.putImageData(image, 0, 0);
	}

	$effect(() => {
		void version;
		if (view === 'pdf' && !stale && !nowSays) return draw(nowBand, paper(), before, sideWidth, 'now');
	});
	$effect(() => {
		if (view === 'pdf' && !stale && !keptSays) return draw(keptBand, copy?.doc, after, sideWidth, 'kept');
	});

	// the window takes the focus, and gives it back to what had it once the frame takes it again; the frame takes nothing while it is open
	onMount(() => {
		const had = document.activeElement as HTMLElement | null;
		ui.comparing = true;
		box?.focus();
		return () => {
			ui.comparing = false;
			queueMicrotask(() => (had?.focus(), hovercards.disarm()));
		};
	});

	/** Stand over the frame, outside it, so the frame can take nothing while the window can. */
	function over(node: HTMLElement) {
		document.body.appendChild(node);
		return { destroy: () => node.remove() };
	}
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

{#snippet act(label: string, hint: string, onclick: () => void, primary = false)}
	<button class="act" class:primary use:hovercard={{ text: hint, place: 'above', delay: QUICK }} {onclick} disabled={acting}>{label}</button>
{/snippet}

{#snippet side(kind: 'now' | 'kept', said: string)}
	<section class="side {kind}" aria-label={kind === 'now' ? words.now : words.kept}>
		<h3>{kind === 'now' ? words.now : words.kept}</h3>
		{#if said}<p class="said">{said}</p>{/if}
		{#if kind === 'kept' && unmarked}<p class="said">{words.unmarked}</p>{/if}
		{#if !said}
			{#if kind === 'now'}<div class="band" role="img" aria-label={words.now} data-drawn={drawn.now} bind:this={nowBand}></div>{:else}<div class="band" role="img" aria-label={words.kept} data-drawn={drawn.kept} bind:this={keptBand}></div>{/if}
		{/if}
	</section>
{/snippet}

<div class="compare" use:over>
	<div class="backdrop" role="presentation" onpointerdown={onclose}></div>
	<div class="win" role="dialog" aria-modal="true" aria-label={words.label} tabindex="-1" data-record={id} bind:this={box}>
		<header>
			<span class="who"><span class="look-sample look-{look.style}" style={vars(look)}>{v ? v.name : acts.suggestion}</span> · {who(suggestion.by, suggestion.name, '', suggestion.client)} {words.on(printed)}</span>
			<Seg label={words.viewsLabel} options={words.views} current={view} pick={(v) => (view = last = v === 'source' ? 'source' : 'pdf')} />
			<button class="icon-button" aria-label={acts.close} use:hovercard={{ text: acts.closeHint, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
		</header>
		<div class="body">
			{#if view === 'source'}
				<div class="diff" role="list">
					{#each rows as r, k (k)}
						{#if r.sign === '…'}
							<div class="row skip" role="listitem">⋯ {words.skipped(r.skipped)}</div>
						{:else}
							<div class="row" class:removed={r.sign === '-'} class:added={r.sign === '+'} role="listitem" aria-label={r.sign === '-' ? words.removed : r.sign === '+' ? words.added : undefined}>
								<span class="sign" aria-hidden="true">{r.sign}</span><span class="code">{#each r.parts as [changed, text], j (j)}{#if changed}<mark>{text}</mark>{:else}{text}{/if}{/each}</span>
							</div>
						{/if}
					{/each}
				</div>
			{:else if stale}
				<p class="said whole">{suggestion.made ? acts.made : words.stale}</p>
			{:else}
				<div class="sides" bind:clientWidth={width}>
					{@render side('now', nowSays)}
					{@render side('kept', keptSays)}
				</div>
			{/if}
		</div>
		<footer>
			<div class="why">
				{#if suggestion.body}<Tex said tex={suggestion.body} />{/if}
				{#if draft !== undefined}<p class="yours">{words.yours}</p>{/if}
				{#if refused}<p class="refused" role="alert">{refused}</p>{/if}
			</div>
			{#if stale}
				{#if !suggestion.task && !suggestion.made}{@render act(acts.redo, acts.redoHint, onredo)}{/if}
				{@render act(acts.discard, acts.discardHint, ondiscard)}
			{:else}
				{@render act(acts.discard, acts.discardHint, ondiscard)}
				{@render act(acts.keep, acts.keepHint, onkeep, true)}
			{/if}
		</footer>
	</div>
</div>

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		z-index: 84;
		background: rgb(0 0 0 / 18%);
	}
	/* as tall as what it shows, its top kept where it stands as the view changes, so switching views moves only its foot */
	.win {
		--top: max(var(--gap), 5dvh);
		position: fixed;
		top: var(--top);
		left: 50%;
		z-index: 85;
		transform: translateX(-50%);
		display: flex;
		flex-direction: column;
		width: min(1280px, calc(100vw - 2 * var(--gap)));
		max-height: calc(100dvh - 2 * var(--top));
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
		outline: none;
		overflow: hidden;
	}
	header,
	footer {
		display: flex;
		align-items: center;
		gap: var(--gap);
		padding: 10px 12px 10px 18px;
	}
	header {
		border-bottom: 1px solid var(--rule);
	}
	.who {
		flex: 1;
		min-width: 0;
		color: var(--ink-faint);
		font-size: 12.5px;
	}
	footer {
		border-top: 1px solid var(--rule);
		padding: 10px 18px;
	}
	.why {
		flex: 1;
		min-width: 0;
		max-height: 6.5em;
		overflow-y: auto;
		color: var(--ink-soft);
		font-size: 12.5px;
	}
	.why :global(.tex) {
		font-size: 13px;
	}
	.refused {
		margin: 4px 0 0;
		color: var(--state-incomplete);
	}
	.yours {
		margin: 4px 0 0;
		color: var(--ink-soft);
		font-size: 12px;
	}
	.act {
		font: inherit;
		padding: 4px 14px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--paper);
		color: var(--ink);
		cursor: pointer;
	}
	.act.primary {
		background: var(--link);
		border-color: var(--link);
		color: var(--sheet);
	}
	.act:disabled {
		opacity: 0.5;
		cursor: default;
	}
	/* one scroll for both sides, so they move together */
	.body {
		flex: 1 1 auto;
		min-height: 0;
		overflow: auto;
		padding: 0 18px 18px;
	}
	.sides {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 20px;
		align-items: start;
	}
	.side {
		--edge: var(--state-incomplete);
		min-width: 0;
	}
	.side.kept {
		--edge: var(--state-accepted);
	}
	/* each side's name stays in view above its crops, in its edge's colour */
	h3 {
		position: sticky;
		top: 0;
		margin: 0;
		padding: 14px 0 6px;
		font-size: 12px;
		font-weight: 600;
		color: var(--edge);
		background: var(--sheet);
	}
	.band {
		display: flex;
		flex-direction: column;
		line-height: 0;
		border-left: 3px solid var(--edge); /* EDGE */
		border-radius: var(--rad-pill);
		box-shadow: 0 0 0 1px color-mix(in srgb, var(--edge) 45%, transparent);
		background: white;
		overflow: hidden;
	}
	.band:empty {
		min-height: 48px;
	}
	/* a page break between two crops */
	.band :global(canvas + canvas) {
		border-top: 1px dashed var(--rule-strong);
	}
	.said {
		margin: 6px 0;
		color: var(--ink-soft);
		font-size: 12.5px;
	}
	.said.whole {
		margin: 18px 0;
	}
	/* the source, as git shows a diff: removed lines on red, added on green, what changed on each a shade deeper */
	.diff {
		margin-top: 14px;
		font: 12.5px/1.55 var(--mono);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		overflow: hidden;
	}
	.row {
		display: flex;
		padding: 1px 12px 1px 0;
	}
	.sign {
		flex: none;
		width: 26px;
		text-align: center;
		color: var(--ink-faint);
		user-select: none;
	}
	.code {
		flex: 1;
		min-width: 0;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.removed {
		background: color-mix(in srgb, var(--state-incomplete) 10%, transparent);
	}
	.added {
		background: color-mix(in srgb, var(--state-accepted) 11%, transparent);
	}
	.removed .sign {
		color: var(--state-incomplete);
	}
	.added .sign {
		color: var(--state-accepted);
	}
	mark {
		color: inherit;
		border-radius: 2px;
	}
	.removed mark {
		background: color-mix(in srgb, var(--state-incomplete) 28%, transparent);
	}
	.added mark {
		background: color-mix(in srgb, var(--state-accepted) 30%, transparent);
	}
	.skip {
		padding: 2px 12px 2px 26px;
		color: var(--ink-faint);
		background: var(--leaf);
	}
</style>
