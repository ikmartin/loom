<script lang="ts">
	// The reader's controls, quiet in the pane's head: the page and its stepper, the zoom with fit to width, the stepper over comments and suggestions, with how many comments for agents it leaves out or takes in, and the review copy in place of the paper or beside it. Each has a hover card naming the leader's keys that do the same, the first quick and the next at once as the pointer sweeps the bar. As many as fit the bar's width show, measured, in the order `FIRST` gives, the rest in the menu its ⋯ opens; a control is drawn pressed or greyed rather than taken away, so nothing in the bar moves when one is pressed. A typed page or zoom is taken on Enter or on leaving the box, and put back on Escape.
	import type { ComponentProps } from 'svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { describe, KEYS, type DocsCommand } from './leader';
	import type { Reading } from './pdf';
	import { ui } from './ui.svelte';
	import { docs } from './words/docs';
	import { percent, stepZoom } from './zoom';

	const words = docs.bar;
	type Group = 'page' | 'zoom' | 'steps' | 'copy';
	/** The groups left to right, and the order they keep their place in the bar as it narrows. */
	const ORDER: Group[] = ['page', 'zoom', 'steps', 'copy'];
	const FIRST: Group[] = ['page', 'copy', 'steps', 'zoom'];
	/** Pixels between two groups. */
	const GAP = 8;

	let {
		view,
		steps = null,
		copy = null,
		beside = null,
		onpage,
		onstep,
		onevery,
		oncopy
	}: {
		/** Where the reader is in the PDF on screen; null hides the page and the zoom. */
		view: Reading | null;
		/** The stepper over comments and suggestions: the one held open, counted from 1 (0 for none), of how many, how many comments for agents stand beside them (`agents`) and whether it steps through those too (`every`), and whether it is greyed (`off`, the paper not on screen); null hides it. */
		steps?: { at: number; count: number; agents?: number; every?: boolean; off?: boolean } | null;
		/** The review copy's toggle: greyed with no suggestion pending (`none`), off, compiling or on; null hides it. */
		copy?: 'none' | 'off' | 'busy' | 'on' | null;
		/** Whether the review copy can stand beside the paper now; null where the pane is too narrow for it, which hides the choice. */
		beside?: boolean | null;
		onpage: (page: number) => void;
		onstep: (by: 1 | -1) => void;
		/** Take the comments for agents into the stepper, or leave them out again. */
		onevery?: () => void;
		oncopy: () => void;
	} = $props();

	let more = $state(false);
	let spill = $state<HTMLElement>();
	let pageBox = $state<HTMLInputElement>();
	let pageText = $state('');
	let zoomText = $state('');
	let editing = $state<'page' | 'zoom' | null>(null);
	let room = $state(0);
	let widths = $state<Record<Group | 'more', number>>({ page: 0, zoom: 0, steps: 0, copy: 0, more: 0 });
	const keys = (c: DocsCommand) => `${describe(ui.leader)} ${KEYS[c]}`;
	const present = $derived(ORDER.filter((g) => ((g === 'page' || g === 'zoom') && view) || (g === 'steps' && steps) || (g === 'copy' && copy)));

	/** The groups the bar shows: as many as fit its width in the order of `FIRST`, room kept for the ⋯ while any is left out; the page always. */
	const shown = $derived.by(() => {
		const order = FIRST.filter((g) => present.includes(g));
		for (let k = order.length; k > 0; k--) {
			const take = order.slice(0, k);
			const need = take.reduce((sum, g) => sum + widths[g], 0) + GAP * (take.length - 1) + (k < order.length ? GAP + widths.more : 0);
			if (need <= room) return new Set(take);
		}
		return new Set(order.slice(0, 1));
	});
	const left = $derived(present.filter((g) => !shown.has(g)));

	$effect(() => {
		if (editing !== 'page') pageText = String(view?.page ?? '');
		if (editing !== 'zoom') zoomText = view ? percent(view.scale) : '';
	});

	$effect(() => {
		if (!left.length) more = false;
	});

	/** Put the caret in the page box, as the leader's g does. */
	export function focusPage(): void {
		pageBox?.focus();
	}

	function commit(which: 'page' | 'zoom', drop: boolean): void {
		editing = null;
		more = false;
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

{#snippet control(name: ComponentProps<typeof Icon>['name'], said: string, onclick: () => void, state: { on?: boolean; off?: boolean; busy?: boolean } = {})}
	<button
		class="icon-button"
		class:on={state.on}
		class:busy={state.busy}
		aria-pressed={state.on === undefined ? undefined : state.on}
		aria-label={said}
		disabled={state.off}
		use:hovercard={{ text: said, delay: QUICK }}
		{onclick}><Icon {name} /></button
	>
{/snippet}

{#snippet group(g: Group, real: boolean)}
	{#if g === 'page' && view}
		<span class="group">
			{@render control('left', words.previousPage(keys('pageUp')), () => onpage(view.page - 1), { off: view.page <= 1 })}
			{#if real}
				<input
					class="box page-at"
					inputmode="numeric"
					aria-label={words.page}
					use:hovercard={{ text: words.pageHint(keys('page')), delay: QUICK }}
					bind:this={pageBox}
					bind:value={pageText}
					onfocus={(e) => ((editing = 'page'), e.currentTarget.select())}
					onblur={() => editing === 'page' && commit('page', false)}
					onkeydown={(e) => typed(e, 'page')}
				/>
			{:else}<input class="box page-at" value={view.count} tabindex="-1" />{/if}
			<span class="of">/ {view.count}</span>
			{@render control('right', words.nextPage(keys('pageDown')), () => onpage(view.page + 1), { off: view.page >= view.count })}
		</span>
	{:else if g === 'zoom' && view}
		<span class="group">
			{@render control('minus', words.zoomOut(keys('zoomOut')), () => ui.setZoom(stepZoom(view.scale, -1)))}
			{#if real}
				<input
					class="box zoom-at"
					inputmode="decimal"
					aria-label={words.zoom}
					use:hovercard={{ text: words.zoomHint, delay: QUICK }}
					bind:value={zoomText}
					onfocus={(e) => ((editing = 'zoom'), e.currentTarget.select())}
					onblur={() => editing === 'zoom' && commit('zoom', false)}
					onkeydown={(e) => typed(e, 'zoom')}
				/>
			{:else}<input class="box zoom-at" tabindex="-1" />{/if}
			{@render control('plus', words.zoomIn(keys('zoomIn')), () => ui.setZoom(stepZoom(view.scale, 1)))}
			{@render control('fit', words.fit(keys('fit')), () => ui.setZoom(null), { on: view.fit })}
		</span>
	{:else if g === 'steps' && steps}
		<span class="group">
			{@render control('left', words.previous(keys('previous')), () => onstep(-1), { off: !steps.count || steps.off })}
			<span class="count" class:off={steps.off}><Icon name="comment" size={13} />{steps.at ? `${steps.at} / ${steps.count}` : steps.count}</span>
			{@render control('right', words.next(keys('next')), () => onstep(1), { off: !steps.count || steps.off })}
			{#if steps.agents}
				{@const said = steps.every ? words.agentsOut(steps.agents) : words.agentsIn(steps.agents)}
				<button class="icon-button for-agents" class:on={steps.every} aria-label={said} disabled={steps.off} use:hovercard={{ text: said, delay: QUICK }} onclick={onevery}>{steps.every ? '−' : '+'}{steps.agents}</button>
			{/if}
		</span>
	{:else if g === 'copy' && copy}
		<span class="group">
			{@render control('copy', copy === 'on' ? words.paper(keys('copy')) : copy === 'none' ? words.copyNone : words.copy(keys('copy')), oncopy, { on: copy === 'on' || copy === 'busy', busy: copy === 'busy', off: copy === 'none' })}
			{#if beside !== null}
				{@render control('beside', ui.beside ? words.apart(keys('beside')) : words.beside(keys('beside')), () => ui.setBeside(!ui.beside), { on: ui.beside && copy === 'on', off: !beside })}
			{/if}
		</span>
	{/if}
{/snippet}

<div class="bar" role="toolbar" aria-label={words.label} bind:clientWidth={room}>
	{#each ORDER as g (g)}{#if shown.has(g)}{@render group(g, true)}{/if}{/each}
	{#if left.length}
		<span class="spill-at" bind:this={spill}>
			<button class="icon-button" aria-label={words.more} aria-expanded={more} use:hovercard={{ text: words.more, delay: QUICK }} onclick={() => (more = !more)}><Icon name="more" /></button>
			{#if more}
				<!-- a menu: it closes once something in it is chosen -->
				<div class="spill" role="group" aria-label={words.more} onclickcapture={(e) => (e.target as Element).closest('button') && queueMicrotask(() => (more = false))}>
					{#each left as g (g)}{@render group(g, true)}{/each}
				</div>
			{/if}
		</span>
	{/if}
</div>
<!-- each group drawn once out of sight, so the bar knows its width before it decides what fits -->
<div class="ruler" aria-hidden="true" inert>
	{#each present as g (g)}<span class="measured" bind:offsetWidth={widths[g]}>{@render group(g, false)}</span>{/each}
	<span class="measured" bind:offsetWidth={widths.more}><span class="icon-button"></span></span>
</div>

<style>
	.bar {
		flex: 1 1 0;
		min-width: 0;
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: 8px;
		white-space: nowrap;
	}
	.group,
	.measured {
		display: flex;
		align-items: center;
		gap: 2px;
		white-space: nowrap;
	}
	.ruler {
		position: fixed;
		top: -200px;
		left: 0;
		visibility: hidden;
		pointer-events: none;
	}
	.ruler .measured {
		position: absolute;
	}
	.bar :global(.icon-button:disabled) {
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
		min-width: 3.8em;
	}
	.for-agents {
		width: auto;
		min-width: 28px;
		padding: 0 4px;
		font-size: 12px;
		font-variant-numeric: tabular-nums;
	}
	.count.off {
		opacity: 0.35;
	}
	.spill-at {
		position: relative;
		display: flex;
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
</style>
