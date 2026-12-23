<script lang="ts">
	// A work's digest menu, on its row in the list and in its tab's head: `digest…`, then what loom does itself from the work's TeX source (the results the document cites and has not read, the whole work, the source fetched from arXiv), then what is left for an agent, each item greyed with its reason where it cannot be done, then its PDF, chosen among the quilt's own (`give it its PDF…`), then its entry, corrected in a form (`EditDetails.svelte`), copied as BibTeX, or taken out where it was added by hand and nothing rests on it, and a line at its foot saying who does the work. Each act completes in place: the menu closes, the button waits while it runs, and the column's message says what it did (`shelf.act`).
	import { details } from './details.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { listed, short, type Work } from './library';
	import { mine } from './mine.svelte';
	import { shelf, type Act } from './shelf.svelte';
	import { library as words } from './words/library';

	let { work }: { work: Work } = $props();
	let open = $state(false);
	/** Whether the quilt's PDFs are listed in the menu, to give the work one. */
	let giving = $state(false);
	/** Whether the menu opens upward, where below its button the window has too little room for it. */
	let up = $state(false);
	let box = $state<HTMLElement>();

	const fetchable = $derived(!work.tex && !!work.arxiv && mine.settings.library.fetch);
	const readable = $derived(shelf.readable(work));
	const foot = $derived(work.tex ? words.acts.foot.tex : fetchable ? words.acts.foot.arxiv(work.arxiv) : work.arxiv ? words.acts.foot.off : words.acts.foot.none);
	const busy = $derived(shelf.busy[work.id]);
	/** Each item: its act, its words, why it cannot be done now ('' where it can), and its hover card. */
	const items = $derived([
		{ act: 'used', said: words.acts.used(work.cited_unread), why: !readable ? foot : work.cited_unread ? '' : words.acts.noneUsed, hint: words.acts.usedHint },
		{ act: 'all', said: words.acts.all, why: !readable ? foot : work.whole && !work.stubs ? words.acts.allRead : '', hint: words.acts.allHint },
		...(!work.tex && work.arxiv ? [{ act: 'fetch', said: words.acts.fetch, why: mine.settings.library.fetch ? '' : words.acts.foot.off, hint: words.acts.fetchHint }] : [])
	] as { act: Act; said: string; why: string; hint: string }[]);
	const asks = $derived([
		{ act: 'digest', said: words.acts.askDigest, why: shelf.asking(work.id, 'digest') ? words.acts.asked : '', hint: words.acts.askHint },
		...(work.stubs ? [{ act: 'stubs', said: words.acts.askStubs(work.stubs), why: shelf.asking(work.id, 'stubs') ? words.acts.asked : '', hint: words.acts.askHint }] : [])
	] as { act: Act; said: string; why: string; hint: string }[]);

	/** Whether the menu fits better above `button` than below it, as by the window's foot. */
	function roomAbove(button: HTMLElement): boolean {
		const r = button.getBoundingClientRect();
		return innerHeight - r.bottom < 430 && r.top > innerHeight - r.bottom;
	}

	function run(a: Act): void {
		open = false;
		void shelf.act(work.id, a);
	}

	function give(path: string): void {
		open = giving = false;
		void shelf.give(work.id, path);
	}
</script>

<svelte:window onpointerdown={(e) => open && !box?.contains(e.target as Node) && (open = false)} onkeydown={(e) => open && e.key === 'Escape' && (open = false)} />

{#snippet item(x: { act: Act; said: string; why: string; hint: string })}
	<button role="menuitem" aria-disabled={!!x.why} use:hovercard={{ text: x.why || x.hint, place: 'beside', delay: QUICK }} onclick={() => !x.why && run(x.act)}>{x.said}</button>
{/snippet}

<span class="acts" bind:this={box}>
	<button class="toggle" aria-haspopup="menu" aria-expanded={open} disabled={busy} use:hovercard={{ text: words.acts.buttonHint(short(work)), delay: QUICK }} onclick={(e) => ((up = roomAbove(e.currentTarget)), (giving = false), (open = !open), e.stopPropagation())}>{words.acts.button}</button>
	{#if open}
		<div class="menu" class:up role="menu" aria-label={words.acts.button} tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={() => {}}>
			<h3>{words.acts.loom}</h3>
			{#each items as x (x.act)}{@render item(x)}{/each}
			<h3>{words.acts.agent}</h3>
			{#each asks as x (x.act)}{@render item(x)}{/each}
			<h3>{words.acts.pdf}</h3>
			<button role="menuitem" aria-expanded={giving} use:hovercard={{ text: shelf.pdfs.length ? words.acts.giveHint(!!work.pdf, listed(work)) : words.acts.noPdfs(listed(work)), place: 'beside', delay: QUICK }} onclick={() => (giving = !giving)}>{words.acts.give(!!work.pdf)}</button>
			{#if giving}
				<div class="pdfs">
					{#each shelf.pdfs as path (path)}<button role="menuitem" onclick={() => give(path)}>{path}</button>{:else}<span>{words.acts.noPdfs(listed(work))}</span>{/each}
				</div>
			{/if}
			<h3>{words.acts.entry}</h3>
			<button role="menuitem" use:hovercard={{ text: words.acts.editHint, place: 'beside', delay: QUICK }} onclick={() => ((open = false), void details.edit(work.id, box?.querySelector<HTMLElement>('.toggle')))}>{words.acts.edit}</button>
			<button role="menuitem" use:hovercard={{ text: words.acts.copyHint, place: 'beside', delay: QUICK }} onclick={() => ((open = false), void shelf.copy(work.id))}>{words.acts.copy}</button>
			{#if work.removable && !details.work}<button role="menuitem" use:hovercard={{ text: words.acts.removeHint, place: 'beside', delay: QUICK }} onclick={() => ((open = false), box?.querySelector<HTMLElement>('.toggle')?.focus(), (shelf.deleting = work.id))}>{words.acts.remove}</button>{/if}
			<p>{foot}</p>
		</div>
	{/if}
</span>

<style>
	.acts {
		position: relative;
		display: inline-flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.toggle {
		flex: none;
		height: 24px;
		padding: 0 8px;
		font: inherit;
		font-size: 12.5px;
		color: var(--ink-soft);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	.toggle:hover:not(:disabled),
	.toggle[aria-expanded='true'] {
		color: var(--ink);
		border-color: var(--rule-strong);
	}
	.toggle:disabled {
		cursor: default;
		color: var(--ink-faint);
	}
	/* its words wrap within it, wherever it opens: a row of the list sets its own on one line */
	.menu {
		white-space: normal;
		position: absolute;
		top: calc(100% + 4px);
		right: 0;
		z-index: 60;
		display: flex;
		flex-direction: column;
		width: 300px;
		padding: 4px;
		text-align: left;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	.menu.up {
		top: auto;
		bottom: calc(100% + 4px);
	}
	h3 {
		margin: 6px 8px 2px;
		font-size: 11.5px;
		font-weight: 500;
		color: var(--ink-faint);
	}
	.menu button {
		padding: 5px 8px;
		font: inherit;
		font-size: 13px;
		text-align: left;
		color: var(--ink);
		background: none;
		border: 0;
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	.menu button:hover:not([aria-disabled='true']) {
		background: var(--neutral-wash);
	}
	.menu button[aria-disabled='true'] {
		color: var(--ink-faint);
		cursor: default;
	}
	.pdfs {
		display: flex;
		flex-direction: column;
		max-height: 160px;
		overflow-y: auto;
		margin-left: 10px;
		border-left: 1px solid var(--rule);
	}
	.pdfs button {
		overflow-wrap: anywhere;
		font-size: 12.5px;
	}
	.pdfs span {
		padding: 4px 8px;
		font-size: 12px;
		color: var(--ink-faint);
	}
	p {
		margin: 4px 0 0;
		padding: 6px 8px 4px;
		font-size: 12px;
		color: var(--ink-soft);
		border-top: 1px solid var(--rule);
	}
</style>
