<script lang="ts">
	// The Library: its own tabs, the list of works leftmost and a tab for each work opened, each closed by its ×; the list as a reference manager has it, searched by title, author or key, filtered from the column, sorted by any column, each row opening its work in a tab and holding its digest menu; and each work's tab (`Work.svelte`), kept laid out while another shows so it keeps its place. Read again whenever the library's logs change, whoever wrote them.
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import Acts from './Acts.svelte';
	import type { State } from './api';
	import { byline, decode, short } from './library';
	import { shelf, type Column } from './shelf.svelte';
	import Work from './Work.svelte';
	import { library as words } from './words/library';

	let { now, connected }: { now: State | null; connected: boolean } = $props();
	const COLUMNS: Column[] = ['title', 'authors', 'year', 'digested'];

	$effect(() => {
		void now?.records;
		if (connected) void shelf.load();
	});

	const rows = $derived(shelf.shelf ? shelf.listed() : []);

	function sortBy(c: Column): void {
		shelf.sort = { by: c, up: shelf.sort.by === c ? !shelf.sort.up : true };
	}
</script>

<section class="library" aria-label={words.name}>
	<div class="tabs" role="tablist" aria-label={words.tabs.label}>
		<button class="tab" role="tab" aria-selected={shelf.shown === null} use:hovercard={{ text: words.tabs.worksHint, delay: QUICK }} onclick={() => (shelf.shown = null)}>{words.tabs.works}</button>
		{#each shelf.tabs as id (id)}
			{@const w = shelf.work(id)}
			{#if w}
				<span class="tab" class:on={shelf.shown === id}>
					<button role="tab" aria-selected={shelf.shown === id} use:hovercard={{ text: `${decode(w.title)}. ${short(w)}`, delay: QUICK }} onclick={() => (shelf.shown = id)}>{short(w)}</button>
					<button class="icon-button" aria-label={words.tabs.close(short(w))} use:hovercard={{ text: words.tabs.closeHint, delay: QUICK }} onclick={() => shelf.close(id)}><Icon name="close" /></button>
				</span>
			{/if}
		{/each}
	</div>
	<div class="body">
		<div class="works" class:away={shelf.shown !== null}>
			<header>
				<input type="search" placeholder={words.list.search} aria-label={words.list.search} bind:value={shelf.query} />
			</header>
			{#if !shelf.shelf}
				<p class="quiet">{words.loading}</p>
			{:else if !shelf.shelf.works.length}
				<p class="quiet">{words.list.empty}</p>
			{:else}
				<table>
					<thead>
						<tr>
							{#each COLUMNS as c (c)}
								<th class={c} aria-sort={shelf.sort.by === c ? (shelf.sort.up ? 'ascending' : 'descending') : undefined}>
									<button use:hovercard={{ text: words.list.sort(words.list.columns[c]), delay: QUICK }} onclick={() => sortBy(c)}>{words.list.columns[c]}<span class="arrow" aria-hidden="true">{shelf.sort.by === c ? (shelf.sort.up ? '↑' : '↓') : ''}</span></button>
								</th>
							{/each}
							<th class="act"></th>
						</tr>
					</thead>
					<tbody>
						{#each rows as w (w.id)}
							<tr onclick={() => shelf.open(w.id)} class:open={shelf.tabs.includes(w.id)}>
								<td class="title"><button aria-label={words.list.open(short(w))} onclick={(e) => (e.stopPropagation(), shelf.open(w.id))}>{decode(w.title) || w.key}</button></td>
								<td class="authors">{byline(w.authors)}</td>
								<td class="year">{w.year}</td>
								<td class="digested">{words.list.digested(w.results, w.stubs)}</td>
								<td class="act"><Acts work={w} /></td>
							</tr>
						{/each}
					</tbody>
				</table>
				{#if !rows.length}<p class="quiet">{words.list.none}</p>{/if}
				{#if shelf.shelf.problems.length}<p class="quiet" title={shelf.shelf.problems.join('\n')}>{words.list.problems(shelf.shelf.problems.length)}</p>{/if}
			{/if}
		</div>
		{#each shelf.tabs as id (id)}
			<div class="tabbed" class:away={shelf.shown !== id} inert={shelf.shown !== id}><Work {id} /></div>
		{/each}
	</div>
</section>

<style>
	.library {
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	.tabs {
		display: flex;
		align-items: flex-end;
		height: 36px;
		padding: 0 var(--gap);
		overflow-x: auto;
		background: var(--leaf);
		border-bottom: 1px solid var(--rule);
	}
	.tab {
		display: inline-flex;
		align-items: center;
		flex: none;
		max-width: 220px;
		height: 32px;
		margin-bottom: -1px;
		padding: 0 4px 0 12px;
		font: inherit;
		font-size: 12.5px;
		color: var(--ink-soft);
		background: none;
		border: 1px solid transparent;
		border-bottom: 0;
		border-radius: 6px 6px 0 0;
		cursor: pointer;
	}
	button.tab {
		padding-right: 12px;
	}
	.tab[aria-selected='true'],
	.tab.on {
		color: var(--ink);
		background: var(--paper);
		border-color: var(--rule);
	}
	.tab button[role='tab'] {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		padding: 0;
		font: inherit;
		color: inherit;
		background: none;
		border: 0;
		cursor: pointer;
	}
	.body {
		position: relative;
		flex: 1;
		min-height: 0;
	}
	.works,
	.tabbed {
		position: absolute;
		inset: 0;
	}
	/* a tab not shown stays laid out, so its pages keep their place */
	.away {
		visibility: hidden;
	}
	.works {
		container-type: inline-size;
		overflow: auto;
		padding: 0 var(--gap-wide) var(--gap-wide);
	}
	header {
		position: sticky;
		top: 0;
		z-index: 2;
		display: flex;
		padding: var(--gap) 0 var(--gap-tight);
		background: var(--paper);
	}
	input {
		width: min(340px, 100%);
		height: 28px;
		padding: 0 10px;
		font: inherit;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	table {
		width: 100%;
		border-collapse: collapse;
		table-layout: fixed;
	}
	th {
		position: sticky;
		top: 48px;
		z-index: 1;
		height: 28px;
		text-align: left;
		font-weight: 400;
		background: var(--paper);
		border-bottom: 1px solid var(--rule);
	}
	th button {
		padding: 0 10px;
		font: inherit;
		font-size: 11.5px;
		color: var(--ink-faint);
		background: none;
		border: 0;
		cursor: pointer;
	}
	th button:hover {
		color: var(--ink);
	}
	.arrow {
		display: inline-block;
		width: 1em;
	}
	td {
		height: 28px;
		padding: 0 10px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink-soft);
	}
	tbody tr {
		cursor: pointer;
	}
	tbody tr:nth-child(even) {
		background: var(--neutral-wash);
	}
	tbody tr:hover {
		background: var(--link-wash);
	}
	td.title button {
		max-width: 100%;
		padding: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		font: 14px var(--serif);
		color: var(--ink);
		background: none;
		border: 0;
		cursor: pointer;
	}
	tr.open td.title button {
		font-weight: 600;
	}
	.authors {
		width: 22%;
	}
	.year {
		width: 64px;
	}
	.digested {
		width: 150px;
	}
	td.digested {
		font-size: 12px;
	}
	.act {
		width: 210px;
	}
	td.act {
		overflow: visible;
	}
	/* a row's digest… shows while the pointer or the focus is on its row, its menu is open or an act runs, so twenty rows are not twenty buttons; its place is kept, so nothing moves */
	tbody tr:not(:hover):not(:focus-within) td.act :global(.toggle[aria-expanded='false']:not(:disabled)) {
		opacity: 0;
	}
	/* a narrow pane keeps the title wide: how far a work is digested shows in its tab's column instead, and narrower still its year in its tab's column, what an act did in its button's hover card */
	@container (width < 820px) {
		.digested {
			display: none;
		}
		.act {
			width: 150px;
		}
	}
	@container (width < 600px) {
		.year {
			display: none;
		}
		.authors {
			width: 30%;
		}
		.act {
			width: 92px;
		}
		td.act :global(.said) {
			display: none;
		}
	}
	.quiet {
		color: var(--ink-faint);
		font-size: 12.5px;
	}
</style>
