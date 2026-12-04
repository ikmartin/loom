<script lang="ts">
	// The reader's controls, quiet in the pane's head: the page and its stepper, the zoom with fit to width, then for the document the marks shown or hidden, the stepper over notes and suggestions, filing on the selection, and the review copy in place of the paper or beside it. Each has a hover card naming the leader's keys that do the same. Where the head is narrow, the zoom and the stepper over records, then the rest but the page, go into the menu its ⋯ opens. A typed page or zoom is taken on Enter or on leaving the box, and put back on Escape.
	import { hovercard } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { describe, KEYS, type DocsCommand } from './leader';
	import type { Reading } from './pdf';
	import { ui } from './ui.svelte';
	import { docs } from './words/docs';
	import { percent, stepZoom } from './zoom';

	const words = docs.bar;

	let {
		view,
		steps = null,
		filing = null,
		copy = null,
		beside = null,
		onpage,
		onstep,
		onfile,
		oncopy
	}: {
		/** Where the reader is in the PDF on screen; null hides the page and the zoom. */
		view: Reading | null;
		/** The stepper over notes and suggestions: the one held open, counted from 1 (0 for none), of how many; null hides it, the marks and filing. */
		steps?: { at: number; count: number } | null;
		/** Whether words are selected to file on. */
		filing?: boolean | null;
		/** The review copy's toggle: off, compiling or on; null hides it. */
		copy?: 'off' | 'busy' | 'on' | null;
		/** Whether the review copy may stand beside the paper here; null hides the choice. */
		beside?: boolean | null;
		onpage: (page: number) => void;
		onstep: (by: 1 | -1) => void;
		onfile: () => void;
		oncopy: () => void;
	} = $props();

	let more = $state(false);
	let spill = $state<HTMLElement>();
	let pageBox = $state<HTMLInputElement>();
	let pageText = $state('');
	let zoomText = $state('');
	let editing = $state<'page' | 'zoom' | null>(null);
	const keys = (c: DocsCommand) => `${describe(ui.leader)} ${KEYS[c]}`;

	$effect(() => {
		if (editing !== 'page') pageText = String(view?.page ?? '');
		if (editing !== 'zoom') zoomText = view ? percent(view.scale) : '';
	});

	/** Put the caret in the page box, as the leader's g does. */
	export function focusPage(): void {
		pageBox?.focus();
	}

	function commit(which: 'page' | 'zoom', drop: boolean): void {
		editing = null;
		if (drop || !view) return;
		const n = Number.parseFloat((which === 'page' ? pageText : zoomText).replace(/[^0-9.]/g, ''));
		if (!Number.isFinite(n) || n <= 0) return;
		if (which === 'page') onpage(n);
		else ui.setZoom(n / 100);
	}

	function typed(e: KeyboardEvent, which: 'page' | 'zoom'): void {
		if (e.key !== 'Enter' && e.key !== 'Escape') return;
		e.preventDefault();
		e.stopPropagation();
		commit(which, e.key === 'Escape');
		(e.currentTarget as HTMLInputElement).blur();
	}
</script>

<svelte:window
	onpointerdown={(e) => more && !spill?.contains(e.target as Node) && (more = false)}
	onkeydown={(e) => more && e.key === 'Escape' && (more = false)}
/>

{#snippet zoom()}
	{#if view}
		<span class="group zoom">
			<button class="icon-button" aria-label={words.zoomOut(keys('zoomOut'))} use:hovercard={{ text: words.zoomOut(keys('zoomOut')) }} onclick={() => ui.setZoom(stepZoom(view.scale, -1))}><Icon name="minus" /></button>
			<input
				class="box zoom-at"
				inputmode="decimal"
				aria-label={words.zoom}
				use:hovercard={{ text: words.zoomHint }}
				bind:value={zoomText}
				onfocus={(e) => ((editing = 'zoom'), e.currentTarget.select())}
				onblur={() => editing === 'zoom' && commit('zoom', false)}
				onkeydown={(e) => typed(e, 'zoom')}
			/>
			<button class="icon-button" aria-label={words.zoomIn(keys('zoomIn'))} use:hovercard={{ text: words.zoomIn(keys('zoomIn')) }} onclick={() => ui.setZoom(stepZoom(view.scale, 1))}><Icon name="plus" /></button>
			<button class="icon-button" class:on={view.fit} aria-pressed={view.fit} aria-label={words.fit(keys('fit'))} use:hovercard={{ text: words.fit(keys('fit')) }} onclick={() => ui.setZoom(null)}><Icon name="fit" /></button>
		</span>
	{/if}
{/snippet}

{#snippet stepper()}
	{#if steps}
		<span class="group steps">
			<button class="icon-button" aria-label={words.previous(keys('previous'))} use:hovercard={{ text: words.previous(keys('previous')) }} disabled={!steps.count} onclick={() => onstep(-1)}><Icon name="left" /></button>
			<span class="count"><Icon name="note" size={13} />{steps.at ? `${steps.at} / ${steps.count}` : steps.count}</span>
			<button class="icon-button" aria-label={words.next(keys('next'))} use:hovercard={{ text: words.next(keys('next')) }} disabled={!steps.count} onclick={() => onstep(1)}><Icon name="right" /></button>
		</span>
	{/if}
{/snippet}

{#snippet marking()}
	{#if steps}
		{@const said = ui.marks ? words.hideMarks(keys('marks')) : words.showMarks(keys('marks'))}
		<span class="group marking">
			<button class="icon-button" class:on={!ui.marks} aria-pressed={!ui.marks} aria-label={said} use:hovercard={{ text: said }} onclick={() => ui.showMarks(!ui.marks)}><Icon name={ui.marks ? 'eye' : 'eye-off'} /></button>
			{#if filing !== null}
				{@const said = filing ? words.file(keys('file')) : words.fileNone(keys('file'))}
				<button class="icon-button" aria-label={said} use:hovercard={{ text: said }} aria-disabled={!filing} onclick={() => filing && onfile()}><Icon name="pen" /></button>
			{/if}
		</span>
	{/if}
	{#if copy}
		{@const said = copy === 'on' ? words.paper(keys('copy')) : words.copy(keys('copy'))}
		<span class="group copying">
			<button class="icon-button" class:on={copy !== 'off'} class:busy={copy === 'busy'} aria-pressed={copy !== 'off'} aria-label={said} use:hovercard={{ text: said }} onclick={oncopy}><Icon name="copy" /></button>
			{#if beside !== null && copy === 'on'}
				{@const said = ui.beside ? words.apart(keys('beside')) : words.beside(keys('beside'))}
				<button class="icon-button" class:on={ui.beside} aria-pressed={ui.beside} aria-label={said} use:hovercard={{ text: said }} onclick={() => ui.setBeside(!ui.beside)}><Icon name="beside" /></button>
			{/if}
		</span>
	{/if}
{/snippet}

<div class="bar" role="toolbar" aria-label={words.label}>
	{#if view}
		<span class="group page">
			<button class="icon-button" aria-label={words.previousPage(keys('pageUp'))} use:hovercard={{ text: words.previousPage(keys('pageUp')) }} disabled={view.page <= 1} onclick={() => onpage(view.page - 1)}><Icon name="left" /></button>
			<input
				class="box page-at"
				inputmode="numeric"
				aria-label={words.page}
				use:hovercard={{ text: words.pageHint(keys('page')) }}
				bind:this={pageBox}
				bind:value={pageText}
				onfocus={(e) => ((editing = 'page'), e.currentTarget.select())}
				onblur={() => editing === 'page' && commit('page', false)}
				onkeydown={(e) => typed(e, 'page')}
			/>
			<span class="of">/ {view.count}</span>
			<button class="icon-button" aria-label={words.nextPage(keys('pageDown'))} use:hovercard={{ text: words.nextPage(keys('pageDown')) }} disabled={view.page >= view.count} onclick={() => onpage(view.page + 1)}><Icon name="right" /></button>
		</span>
	{/if}
	<span class="wide">{@render zoom()}{@render stepper()}</span>
	<span class="mid">{@render marking()}</span>
	{#if view || steps || copy}
		<span class="spill-at" bind:this={spill}>
			<button class="icon-button more" aria-label={words.more} aria-expanded={more} use:hovercard={{ text: words.more }} onclick={() => (more = !more)}><Icon name="more" /></button>
			{#if more}
				<div class="spill" role="group" aria-label={words.more}>
					<span class="wide">{@render zoom()}{@render stepper()}</span>
					<span class="mid">{@render marking()}</span>
				</div>
			{/if}
		</span>
	{/if}
</div>

<style>
	.bar,
	.group,
	.wide,
	.mid {
		display: flex;
		align-items: center;
		gap: 2px;
		white-space: nowrap;
	}
	.bar {
		gap: 10px;
	}
	.wide,
	.mid {
		gap: 10px;
	}
	.bar :global(.icon-button:disabled),
	.bar :global(.icon-button[aria-disabled='true']) {
		opacity: 0.35;
		cursor: default;
	}
	.bar :global(.icon-button.on) {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	.busy {
		animation: busy 1.2s ease-in-out infinite alternate;
	}
	@keyframes busy {
		to {
			opacity: 0.4;
		}
	}
	.box {
		height: 22px;
		padding: 0 4px;
		font: inherit;
		font-size: 12.5px;
		font-variant-numeric: tabular-nums;
		text-align: center;
		color: var(--ink);
		background: var(--leaf);
		border: 1px solid transparent;
		border-radius: var(--rad-pill);
	}
	.box:hover {
		border-color: var(--rule);
	}
	.box:focus {
		outline: none;
		border-color: var(--accent);
		background: var(--sheet);
	}
	.page-at {
		width: 3em;
	}
	.zoom-at {
		width: 3.6em;
	}
	.of,
	.count {
		color: var(--ink-faint);
		font-size: 12.5px;
		font-variant-numeric: tabular-nums;
	}
	.count {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 4px;
		min-width: 4.2em;
	}
	.spill-at {
		position: relative;
		display: none;
	}
	.spill {
		position: absolute;
		top: 32px;
		right: 0;
		z-index: 60;
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 6px;
		padding: 6px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	.spill .wide,
	.spill .mid {
		display: none;
		flex-direction: column;
		align-items: flex-end;
		gap: 6px;
	}
	/* a narrow head: the zoom and the stepper over records go into the menu, then the rest but the page */
	@container head (max-width: 680px) {
		.bar > .wide {
			display: none;
		}
		.spill-at,
		.spill .wide {
			display: flex;
		}
	}
	@container head (max-width: 460px) {
		.bar > .mid {
			display: none;
		}
		.spill .mid {
			display: flex;
		}
	}
</style>
