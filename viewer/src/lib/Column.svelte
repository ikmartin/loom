<script lang="ts">
	// The left column, v0.1's frame: the quilt's name, Settings and the fold at its head, each with a hover card; the four views' names, each with a hover card, the only controls that change view; beneath them the view's own column (Docs: Library, where the library holds a work, which opens its works over Docs, then the quilt's files; the Library: which works it lists, or the work open and its results; Review: what waits for the person, Everything first and then each kind by name, the to-dos in the source, what waits for an agent and the comments for agents below a rule, where more than one document has something there, those documents, one of which narrows the list, and what was decided lately at the foot, each with how many items it holds and a hover card saying what it is for); and one foot, the dot that is green while loom serve answers. While the Library shows, a file dropped anywhere on the column goes to the panel that adds works, as on its list. Folded, a strip of the four names with the fold and Settings above them and the dot at its foot.
	import { adding } from './adding.svelte';
	import type { Listing } from './api';
	import FileTree from './FileTree.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { describe, KEYS } from './leader';
	import { carriesFiles, listed } from './library';
	import LibraryColumn from './LibraryColumn.svelte';
	import Settings from './Settings.svelte';
	import { shelf } from './shelf.svelte';
	import { keep, kept, ui } from './ui.svelte';
	import { named } from './documents';
	import { docs } from './words/docs';
	import { frame as words, VIEWS } from './words/frame';
	import { BELOW, QUEUES, review, type Queue } from './words/review';

	let { listing, connected }: { listing: Listing | null; connected: boolean } = $props();
	const titles = $derived(named(ui.papers.map((p) => p.path)));
	const foot = $derived(connected ? words.foot.connected : words.foot.offline);
	function dropped(e: DragEvent): void {
		if (ui.view !== 'library' || !carriesFiles(e)) return;
		e.preventDefault();
		if (e.type === 'drop') void adding.files([...e.dataTransfer!.files]);
	}
	/** Whether the library holds a work to open in Docs: as last read, and until it is read as this browser last knew it for the quilt, so the tree below Library does not move as the works come. */
	const WORKS = 'loom.works';
	const holds = $derived(shelf.shelf ? shelf.shelf.works.some(listed) : !!listing && kept(`${WORKS} ${listing.quilt}`) === 'some');
	$effect(() => {
		if (shelf.shelf && listing) keep(`${WORKS} ${listing.quilt}`, holds ? 'some' : 'none');
	});
	const keys = $derived(`${describe(ui.leader)} ${KEYS.tree}`);
</script>

{#snippet fold()}
	<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5">
		<path d="M8.5 4 4.5 8l4 4M12.5 4l-4 4 4 4" />
	</svg>
{/snippet}

{#snippet names(place: 'below' | 'beside')}
	<nav class={place === 'below' ? 'views' : 'strip'} aria-label={words.views.nav}>
		{#each VIEWS as v (v)}
			<button
				class:on={ui.view === v}
				aria-current={ui.view === v ? 'page' : undefined}
				data-view={v}
				onclick={() => (ui.view = v)}
				use:hovercard={{ text: words.views[v].hover, place, delay: QUICK }}>{words.views[v].name}</button
			>
		{/each}
	</nav>
{/snippet}

{#snippet queue(q: Queue)}
	<button class:on={ui.queue === q} class:apart={q === BELOW[0]} class:foot={q === 'decided'} aria-pressed={ui.queue === q} onclick={() => (ui.queue = q)} use:hovercard={{ text: review.hovers[q], place: 'beside', delay: QUICK }}>
		<span>{review.queues[q]}</span><span class="n">{ui.counts[q] ?? 0}</span>
	</button>
{/snippet}

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<aside class="column" class:folded={ui.folded} ondragover={dropped} ondrop={dropped}>
	{#if ui.folded}
		<button class="icon-button unfold" aria-label={words.column.show} aria-expanded="false" use:hovercard={{ text: words.column.showHint(keys), place: 'beside', delay: QUICK }} onclick={() => ui.fold(false)}>
			{@render fold()}
		</button>
		<Settings place="beside" />
		{@render names('beside')}
	{:else}
		<div class="head">
			<span class="name">{listing?.quilt ?? words.column.unnamed}</span>
			<Settings />
			<button class="icon-button" aria-label={words.column.hide} aria-expanded="true" use:hovercard={{ text: words.column.hideHint(keys), delay: QUICK }} onclick={() => ui.fold(true)}>
				{@render fold()}
			</button>
		</div>
		{@render names('below')}
		<div class="part">
			{#if ui.view === 'docs' && listing}
				{#if holds}
					<button class="works" class:on={ui.picking} aria-haspopup="dialog" aria-expanded={ui.picking} aria-controls="docs-works" use:hovercard={{ text: docs.works.hint, place: 'beside', delay: QUICK }} onclick={() => (ui.picking = !ui.picking)}>{docs.works.open}</button>
				{/if}
				<FileTree {listing} />
			{/if}
			{#if ui.view === 'library'}<LibraryColumn />{/if}
			{#if ui.view === 'review'}
				<section class="queues" aria-label={review.queues.head}>
					<h2>{review.queues.head}</h2>
					{#each [...QUEUES, ...BELOW] as const as q (q)}{@render queue(q)}{/each}
					{#if ui.papers.length > 1}
						<h2 class="papers">{review.papers.head}</h2>
						<div class="list" role="group" aria-label={review.papers.head}>
							{#each [{ path: '', n: -1 }, ...ui.papers] as p (p.path)}
								<button class:on={ui.narrowed === p.path} aria-pressed={ui.narrowed === p.path} onclick={() => (ui.narrowed = p.path)} use:hovercard={{ text: p.path ? review.papers.hint(p.path) : review.papers.allHint, place: 'beside', delay: QUICK }}>
									<span class="cut">{p.path ? titles[p.path] : review.papers.all}</span>{#if p.path}<span class="n">{p.n}</span>{/if}
								</button>
							{/each}
						</div>
					{/if}
					{@render queue('decided')}
				</section>
			{/if}
		</div>
	{/if}
	<footer title={ui.folded ? foot : undefined}>
		<span class="dot" class:live={connected}></span>
		{#if !ui.folded}<span>{foot}</span>{/if}
	</footer>
</aside>

<style>
	.column {
		display: flex;
		flex-direction: column;
		gap: var(--gap-hair);
		width: var(--rail-left);
		height: 100vh;
		padding: var(--gap) 5px 0 14px;
		background: var(--leaf);
		border-right: 1px solid var(--rule);
		position: relative;
		z-index: 20;
	}
	.column.folded {
		width: var(--rail-folded);
		align-items: center;
		padding: 10px 0 0;
	}
	.head {
		display: flex;
		align-items: center;
		gap: 2px;
		margin-bottom: var(--gap-hair);
	}
	.name {
		margin-right: auto;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-weight: 500;
	}
	/* the strip's fold points the other way, out */
	.unfold {
		transform: scaleX(-1);
	}
	.views {
		display: flex;
		gap: 16px;
		margin: 0 9px var(--gap-tight) 0;
		border-bottom: 1px solid var(--rule);
		font-size: 12.5px;
	}
	nav button {
		padding: 4px 0 6px;
		font: inherit;
		color: var(--ink-soft);
		background: none;
		border: 0;
		cursor: pointer;
		white-space: nowrap;
	}
	nav button:hover {
		color: var(--ink);
	}
	.views button {
		margin-bottom: -1px;
	}
	.views button.on {
		color: var(--ink);
		box-shadow: inset 0 -2px 0 var(--accent);
	}
	.strip {
		width: 100%;
		margin-top: var(--gap-tight);
	}
	.strip button {
		display: block;
		width: 100%;
		padding: 6px 0;
		font-size: 11px;
		color: var(--ink-faint);
		border-left: 2px solid transparent;
	}
	.strip button.on {
		color: var(--ink);
		font-weight: 500;
		border-left-color: var(--accent);
	}
	.part {
		flex: 1;
		min-height: 0;
		display: flex;
		flex-direction: column;
	}
	.works {
		flex: none;
		width: calc(100% - 9px);
		margin-bottom: var(--gap-tight);
		padding: 4px 6px 4px 4px;
		font: inherit;
		font-size: 12px;
		text-align: left;
		color: var(--ink-soft);
		background: var(--neutral-wash);
		border: 0;
		border-radius: 4px;
		cursor: pointer;
	}
	.works:hover,
	.works.on {
		color: var(--ink);
	}
	.queues h2 {
		margin: 0 0 4px;
		padding: 3px 2px 2px 4px;
		font-size: 12px;
		font-weight: 500;
		border-bottom: 1px solid var(--rule);
	}
	.queues button {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		width: calc(100% - 9px);
		padding: 4px 6px 4px 4px;
		font: inherit;
		font-size: 12px;
		text-align: left;
		color: var(--ink-soft);
		background: none;
		border: 0;
		border-radius: 4px;
		cursor: pointer;
	}
	.queues button:hover {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	.queues button.on {
		color: var(--ink);
		font-weight: 600;
		background: var(--neutral-wash);
	}
	.queues .n {
		color: var(--ink-faint);
		font-variant-numeric: tabular-nums;
	}
	.queues {
		flex: 1;
		display: flex;
		flex-direction: column;
	}
	/* the documents, between the queues and what was decided, scrolling where they are many */
	.queues .papers {
		margin-top: 18px;
	}
	.queues .list {
		min-height: 0;
		overflow: auto;
	}
	.queues .cut {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	/* the to-dos in the source and what waits for an agent, below a rule; what was decided, below another at the column's foot */
	.queues .apart,
	.queues .foot {
		margin-top: 8px;
		box-shadow: 0 -5px 0 -4px var(--rule);
	}
	.queues .foot {
		margin: auto 0 8px;
	}
	footer {
		display: flex;
		align-items: center;
		gap: 8px;
		align-self: stretch;
		margin: 0 -5px 0 -14px;
		padding: 8px 14px;
		font-size: 12px;
		color: var(--ink-soft);
		border-top: 1px solid var(--rule);
	}
	.folded footer {
		margin: auto 0 0;
		justify-content: center;
		padding: 12px 0;
	}
	.dot {
		flex: none;
		width: 8px;
		height: 8px;
		border-radius: 50%;
		box-shadow: inset 0 0 0 1.5px var(--ink-faint);
	}
	.dot.live {
		background: var(--state-accepted);
		box-shadow: none;
	}
</style>
