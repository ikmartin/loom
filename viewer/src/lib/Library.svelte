<script lang="ts">
	// The Library: its own tabs, the list of works leftmost and a tab for each work opened, each closed by its ×, kept open across a reload; the list as a reference manager has it, searched by title, author or key, filtered from the column, sorted by any column, its rows holding their order until the person sorts, filters or searches again; each row opening its work in a tab and offering Edit and Delete beside its digest menu; and each work's tab (`Work.svelte`), kept laid out while another shows so it keeps its place. A PDF dropped from the Finder on a work's row or its tab becomes that work's PDF, one alone; several, or any other file, dropped there or anywhere else in the view open the panel that adds works (`AddWorks.svelte`), as `add works…` does beside the search and in an empty list. A work's details are corrected in a form over the list or its tab, wherever Edit was chosen (`EditDetails.svelte`). Read again whenever the library's logs change, whoever wrote them; the column's message (`Said.svelte`) stands at the view's foot while the column is folded.
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import Acts from './Acts.svelte';
	import { adding } from './adding.svelte';
	import AddWorks from './AddWorks.svelte';
	import type { Listing, State } from './api';
	import EditDetails from './EditDetails.svelte';
	import { details } from './details.svelte';
	import { byline, carriesFiles, decode, listed, short } from './library';
	import RemoveWork from './RemoveWork.svelte';
	import Said from './Said.svelte';
	import { shelf, type Column } from './shelf.svelte';
	import { ui } from './ui.svelte';
	import { strip } from './tabstrip';
	import Work from './Work.svelte';
	import { library as words } from './words/library';

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	const COLUMNS: Column[] = ['title', 'authors', 'year', 'holds', 'digested'];
	/** The row or tab a file is dragged over, which takes it on a drop. */
	let target = $state<string | null>(null);
	/** Whether a file is dragged over the view and not over a work, so a drop adds it. */
	let adds = $state(false);

	/** What the works' answers rest on: the library, and what each document cites as last compiled. */
	const basis = $derived([now?.library, ...Object.entries(now?.docs ?? {}).map(([d, s]) => `${d} ${s.pdf}`)].join('\n'));
	$effect(() => {
		void basis;
		if (connected) void shelf.load();
	});
	$effect(() => {
		shelf.pdfs = (listing?.files ?? []).filter((f) => f.opens === 'pdf').map((f) => f.path);
	});

	const deleting = $derived(shelf.deleting && shelf.work(shelf.deleting));
	const rows = $derived(shelf.shelf ? shelf.rows() : []);
	const hint = (c: Column) => [c === 'holds' ? words.list.holdsHint : c === 'digested' ? words.list.digestedHint : '', words.list.sort(words.list.columns[c])].filter(Boolean).join(' ');

	/** Whether a title is cut short, so its hover card gives the whole of it. */
	const cut = (el: HTMLElement) => el.scrollWidth > el.clientWidth;

	/** A file dragged from outside the browser over work `id`'s row or tab: take it on a drop. */
	function over(e: DragEvent, id: string): void {
		if (!carriesFiles(e)) return;
		e.preventDefault();
		target = id;
	}

	function dropped(e: DragEvent, id: string): void {
		e.preventDefault();
		target = null;
		void adding.drop(id, [...(e.dataTransfer?.files ?? [])]);
	}

	/** A drop no work took: its files go to the panel that adds works. */
	function droppedHere(e: DragEvent): void {
		adds = false;
		if (e.defaultPrevented) return;
		e.preventDefault();
		target = null;
		if (e.dataTransfer?.files.length) void adding.files([...e.dataTransfer.files]);
	}
</script>

<section class="library" class:adds aria-label={words.name} ondragover={(e) => ((adds = !e.defaultPrevented && carriesFiles(e)), e.preventDefault())} ondragleave={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && (adds = false)} ondrop={droppedHere} role="presentation">
	<div class="tabs" role="tablist" aria-label={words.tabs.label} use:strip={shelf.shown}>
		<button class="tab" role="tab" aria-selected={shelf.shown === null} use:hovercard={{ text: words.tabs.worksHint, delay: QUICK }} onclick={() => shelf.open(null)}>{words.tabs.works}</button>
		{#each shelf.tabs as id (id)}
			{@const w = shelf.work(id)}
			{#if w}
				<span class="tab" class:on={shelf.shown === id} class:drop={target === id} role="presentation" ondragover={(e) => over(e, id)} ondragleave={() => (target = null)} ondrop={(e) => dropped(e, id)}>
					<button role="tab" aria-selected={shelf.shown === id} use:hovercard={{ text: `${decode(w.title)}. ${short(w)}`, delay: QUICK }} onclick={() => shelf.open(id)}>{short(w)}</button>
					<button class="icon-button" aria-label={words.tabs.close(short(w))} use:hovercard={{ text: words.tabs.closeHint(listed(w)), delay: QUICK }} onclick={() => shelf.close(id)}><Icon name="close" /></button>
				</span>
			{/if}
		{/each}
	</div>
	<div class="body">
		<div class="works" class:away={shelf.shown !== null}>
			<header>
				<input type="search" placeholder={words.list.search} aria-label={words.list.search} value={shelf.query} oninput={(e) => shelf.search(e.currentTarget.value)} />
				{#if shelf.shelf?.works.length}<button class="adder" aria-expanded={adding.open} use:hovercard={{ text: words.add.buttonHint, delay: QUICK }} onclick={() => (adding.open = true)}>{words.add.button}</button>{/if}
			</header>
			{#if !shelf.shelf}
				<p class="quiet">{words.loading}</p>
			{:else if !shelf.shelf.works.length}
				<div class="none" class:away={adding.open}>
					<p>{words.list.empty}</p>
					<button class="adder" onclick={() => (adding.open = true)}>{words.add.button}</button>
				</div>
			{:else}
				<table>
					<thead>
						<tr>
							{#each COLUMNS as c (c)}
								<th class={c} aria-sort={shelf.sort.by === c ? (shelf.sort.up ? 'ascending' : 'descending') : undefined}>
									<button use:hovercard={{ text: hint(c), delay: QUICK }} onclick={() => shelf.sortBy(c)}>{words.list.columns[c]}<span class="arrow" aria-hidden="true">{shelf.sort.by === c ? (shelf.sort.up ? '↑' : '↓') : ''}</span></button>
								</th>
							{/each}
							<th class="actions" scope="col">{words.list.actions}</th>
						</tr>
					</thead>
					<tbody>
						{#each rows as w (w.id)}
							{@const name = decode(w.title) || w.key}
							<tr onclick={() => shelf.open(w.id)} class:open={shelf.tabs.includes(w.id)} class:drop={target === w.id} ondragover={(e) => over(e, w.id)} ondragleave={() => (target = null)} ondrop={(e) => dropped(e, w.id)}>
								<td class="title"><button aria-label={words.list.open(short(w))} use:hovercard={{ text: decode(w.title) || w.key, delay: QUICK, when: cut }} onclick={(e) => (e.stopPropagation(), shelf.open(w.id))}>{decode(w.title) || w.key}</button></td>
								<td class="authors">{byline(w.authors)}</td>
								<td class="year">{w.year}</td>
								<td class="holds">{words.list.holds(!!w.pdf, w.tex)}</td>
								<td class="digested"><span>{words.list.digested(w.results, w.stubs)}</span><Acts work={w} /></td>
								<td class="actions">
									<button aria-label={words.list.editLabel(name)} disabled={shelf.busy[w.id]} use:hovercard={{ text: words.acts.editHint, delay: QUICK }} onclick={(e) => (e.stopPropagation(), void details.edit(w.id, e.currentTarget))}>{words.list.edit}</button>
									<button class="delete" class:blocked={!w.removable} aria-haspopup="dialog" aria-label={words.list.deleteLabel(name)} disabled={shelf.busy[w.id] || !!details.work} use:hovercard={{ text: w.removable ? words.acts.removeHint : words.acts.blocked(w.removal_reason), delay: QUICK }} onclick={(e) => (e.stopPropagation(), (shelf.deleting = w.id))}>{words.list.delete}</button>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
				{#if !rows.length}<p class="quiet">{words.list.none}</p>{/if}
				{#if shelf.shelf.problems.length}<p class="quiet" title={shelf.shelf.problems.join('\n')}>{words.list.problems(shelf.shelf.problems.length)}</p>{/if}
				{#each shelf.shelf.rekeyed ?? [] as r (r.id)}<p class="quiet">{words.list.rekeyed(decode(shelf.work(r.id)?.title ?? ''), r.was, r.key)}</p>{/each}
			{/if}
		</div>
		{#each shelf.tabs as id (id)}
			<div class="tabbed" class:away={shelf.shown !== id} inert={shelf.shown !== id}><Work {id} /></div>
		{/each}
		{#if adding.open}<AddWorks />{/if}
		{#if details.work}<EditDetails />{/if}
		{#if deleting}<RemoveWork work={deleting} />{/if}
		{#if ui.folded}<div class="foot"><Said /></div>{/if}
	</div>
</section>

<style>
	.library {
		display: flex;
		flex-direction: column;
		height: 100%;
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
		gap: var(--gap-tight);
		padding: var(--gap) 0 var(--gap-tight);
		background: var(--paper);
	}
	input {
		flex: 0 1 340px;
		min-width: 0;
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
		white-space: nowrap;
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
	.actions {
		width: 102px;
		padding: 0 4px;
	}
	th.actions {
		padding-left: 10px;
		font-size: 11.5px;
		color: var(--ink-faint);
	}
	.actions button {
		height: 24px;
		padding: 0 6px;
		font: inherit;
		font-size: 12px;
		color: var(--ink-soft);
		background: none;
		border: 0;
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.actions button:first-child {
		color: var(--link);
	}
	.actions .blocked {
		color: var(--ink-faint);
		cursor: help;
	}
	.actions button:disabled {
		color: var(--ink-faint);
		cursor: default;
	}
	.actions button:enabled:hover {
		color: var(--link);
		background: var(--sheet);
	}
	.actions .delete:enabled:not(.blocked):hover {
		color: var(--state-incomplete);
	}
	.authors {
		width: 20%;
	}
	.year {
		width: 56px;
	}
	.holds {
		width: 76px;
	}
	td.holds {
		font-size: 11.5px;
		color: var(--ink-faint);
	}
	.digested {
		width: 200px;
	}
	td.digested {
		position: relative;
		font-size: 12px;
		overflow: visible;
	}
	td.digested > span {
		display: block;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	/* a row's digest… stands over the end of its Digested cell while the pointer or the focus is on the row, its menu is open or an act runs, so twenty rows are not twenty buttons, and no column is kept empty for it */
	td.digested :global(.acts) {
		position: absolute;
		top: 2px;
		right: 6px;
	}
	tbody tr:not(:hover):not(:focus-within) td.digested :global(.toggle[aria-expanded='false']:not(:disabled)) {
		opacity: 0;
	}
	tr.drop,
	.tab.drop {
		outline: 2px dashed var(--link);
		outline-offset: -2px;
	}
	/* a narrow pane keeps the title wide: Digested narrows first, then the year shows in a work's column instead, and narrower still what it holds and its authors */
	@container (width < 1000px) {
		.digested {
			width: 160px;
		}
	}
	@container (width < 820px) {
		.year {
			display: none;
		}
	}
	@container (width < 680px) {
		.holds,
		.authors {
			display: none;
		}
		.digested {
			width: 128px;
		}
	}
	@container (width < 420px) {
		.digested {
			width: 82px;
		}
	}
	.foot {
		position: absolute;
		left: var(--gap);
		bottom: var(--gap);
		z-index: 50;
		max-width: min(440px, calc(100% - 2 * var(--gap)));
	}
	.library.adds .body {
		outline: 2px dashed var(--link);
		outline-offset: -4px;
	}
	.none {
		max-width: 30rem;
		margin: 14vh auto 0;
		font-size: 14px;
		line-height: 1.55;
		color: var(--ink-soft);
	}
	.adder {
		flex: none;
		height: 28px;
		padding: 0 12px;
		font: inherit;
		font-size: 13px;
		white-space: nowrap;
		color: var(--link);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.adder:hover {
		border-color: var(--rule-strong);
	}
	.quiet {
		color: var(--ink-faint);
		font-size: 12.5px;
	}
</style>
