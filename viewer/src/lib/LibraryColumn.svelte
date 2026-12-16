<script lang="ts">
	// The Library's part of the column. Beside the list of works, which works it shows, each with how many and a hover card, then `add works…`, which a file dropped here opens too, and, once the person names a folder of PDFs, Find PDFs, and what a scan this page started or followed says (`scan`). Beside a work's tab, the work: its title, its authors and year and what loom holds of it, how far it is digested, then its results in the paper's order, each with its mark and number, a click bringing it into view with its page open. At its foot, the message the last act left (`Said.svelte`).
	import { adding } from './adding.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { byline, carriesFiles, decode, listed, markOf } from './library';
	import { mine } from './mine.svelte';
	import Said from './Said.svelte';
	import { scan } from './scan.svelte';
	import { FILTERS, shelf, type Filter } from './shelf.svelte';
	import { library as words } from './words/library';

	const counts = $derived.by(() => {
		const works = shelf.shelf?.works ?? [];
		const cited = new Set(shelf.shelf?.cited ?? []);
		return Object.fromEntries(Object.entries(FILTERS).map(([f, keep]) => [f, works.filter((w) => keep(w, cited)).length])) as Record<Filter, number>;
	});
	$effect(() => void scan.load());
	const work = $derived(shelf.shown ? shelf.work(shelf.shown) : undefined);
	const opened = $derived(shelf.shown ? shelf.opened[shelf.shown] : undefined);
</script>

{#if !work}
	<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
	<section
		class="part"
		aria-label={words.filters.head}
		ondragover={(e) => carriesFiles(e) && e.preventDefault()}
		ondrop={(e) => {
			e.preventDefault();
			if (e.dataTransfer?.files.length) void adding.files([...e.dataTransfer.files]);
		}}
	>
		<h2>{words.filters.head}</h2>
		{#each Object.keys(FILTERS) as Filter[] as f (f)}
			<button class:on={shelf.filter === f} aria-pressed={shelf.filter === f} use:hovercard={{ text: words.filters.hints[f], place: 'beside', delay: QUICK }} onclick={() => shelf.show(f)}>
				<span>{words.filters[f]}</span><span class="n">{counts[f]}</span>
			</button>
		{/each}
		<div class="find">
			<button class="look" aria-expanded={adding.open} use:hovercard={{ text: words.add.buttonHint, place: 'beside', delay: QUICK }} onclick={() => (shelf.open(null), (adding.open = true))}>{words.add.button}</button>
			{#if mine.settings.library.folder}
				<button class="look" disabled={scan.running} use:hovercard={{ text: words.scan.buttonHint(mine.settings.library.folder), place: 'beside', delay: QUICK }} onclick={() => void scan.start()}>{words.scan.button}</button>
				{#if scan.message}<p class="meta" role="status" aria-label={words.scan.button}>{scan.message}</p>{/if}
			{/if}
		</div>
	</section>
{:else}
	<section class="part" aria-label={decode(work.title) || work.key}>
		<h2 class="title">{decode(work.title) || work.key}</h2>
		<p class="meta">{[byline(work.authors), work.year, words.work.holds(!!work.pdf, work.tex)].filter(Boolean).join(' · ')}</p>
		<p class="meta">{words.list.digested(work.results, work.stubs)}</p>
		<h3>{words.work.results}</h3>
		<div class="results">
			{#each opened?.nodes ?? [] as r (r.id)}
				{@const mark = markOf(r)}
				<button class:on={shelf.held[work.id] === r.id} aria-current={shelf.held[work.id] === r.id ? 'true' : undefined} use:hovercard={{ text: words.work.result(r.head.replace(/ of .*$/, ''), words.marks[mark], !!r.start || !opened?.block), place: 'beside', delay: QUICK }} onclick={() => shelf.open(work.id, r.id)}>
					<span class="cell" aria-hidden="true"><span class="status-mark {mark}"></span></span><span class="number">{r.number}</span><span class="name">{r.taxon.replace(/-/g, ' ')}{r.title ? ` · ${r.title}` : ''}</span>
				</button>
			{:else}
				{#if opened}<p class="meta">{words.work.noResults(listed(work))}</p>{/if}
			{/each}
		</div>
	</section>
{/if}
<div class="said"><Said /></div>

<style>
	.said {
		margin: 0 9px 8px 0;
	}
	.part {
		flex: 1;
		display: flex;
		flex-direction: column;
		min-height: 0;
		padding-right: 9px;
	}
	h2 {
		margin: 0 0 4px;
		padding: 3px 2px 2px 4px;
		font-size: 12px;
		font-weight: 500;
		border-bottom: 1px solid var(--rule);
	}
	h2.title {
		padding: 4px 2px 2px;
		font: 15px/1.3 var(--serif);
		border: 0;
	}
	h3 {
		margin: 10px 0 2px;
		padding: 0 2px 2px;
		font-size: 12px;
		font-weight: 500;
		border-bottom: 1px solid var(--rule);
	}
	.meta {
		margin: 0 2px 2px;
		font-size: 12px;
		color: var(--ink-soft);
	}
	button {
		display: flex;
		gap: 8px;
		align-items: center;
		width: 100%;
		min-height: 26px;
		padding: 3px 6px 3px 4px;
		font: inherit;
		font-size: 12px;
		text-align: left;
		color: var(--ink-soft);
		background: none;
		border: 0;
		border-radius: 4px;
		cursor: pointer;
	}
	button:hover {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	button.on {
		color: var(--ink);
		font-weight: 600;
		background: var(--neutral-wash);
	}
	section > button {
		justify-content: space-between;
	}
	.find {
		margin-top: 10px;
		padding-top: 6px;
		border-top: 1px solid var(--rule);
	}
	button.look {
		color: var(--link);
	}
	button.look:disabled {
		color: var(--ink-faint);
		cursor: default;
	}
	.find .meta {
		margin-top: 4px;
		line-height: 1.45;
		overflow-wrap: anywhere;
	}
	.n {
		color: var(--ink-faint);
		font-variant-numeric: tabular-nums;
	}
	.results {
		flex: 1;
		min-height: 0;
		overflow-y: auto;
	}
	.cell {
		flex: none;
		width: 12px;
		text-align: center;
	}
	.number {
		flex: none;
		min-width: 2.6em;
		font-variant-numeric: tabular-nums;
	}
	.name {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.name::first-letter {
		text-transform: uppercase;
	}
</style>
