<script lang="ts">
	// A work's digest menu, on its row in the list and in its tab's head: `digest…`, then what loom does itself from the work's TeX source (what the document uses, the whole work, the source fetched from arXiv), then what is left for an agent, each item greyed with its reason where it cannot be done, and a line at its foot saying who does the work. Each act completes in place: the menu closes and the button's slot says it runs, then what it did (`shelf.act`), in a slot of fixed width so nothing beside it moves.
	import { hovercard, QUICK } from './hovercards.svelte';
	import { short, type Work } from './library';
	import { mine } from './mine.svelte';
	import { shelf, type Act } from './shelf.svelte';
	import { library as words } from './words/library';

	let { work, said = true }: { work: Work; said?: boolean } = $props();
	let open = $state(false);
	/** Whether the menu opens upward, where below its button the window has too little room for it. */
	let up = $state(false);
	let box = $state<HTMLElement>();

	const fetchable = $derived(!work.tex && !!work.arxiv && mine.settings.library.fetch);
	const readable = $derived(shelf.readable(work));
	const foot = $derived(work.tex ? words.acts.foot.tex : fetchable ? words.acts.foot.arxiv(work.arxiv) : work.arxiv ? words.acts.foot.off : words.acts.foot.none);
	const busy = $derived(shelf.busy[work.id]);
	/** Each item: its act, its words, why it cannot be done now ('' where it can), and its hover card. */
	const items = $derived([
		{ act: 'used', said: words.acts.used(work.stubs), why: !readable ? foot : work.stubs ? '' : words.acts.noneUsed, hint: words.acts.usedHint },
		{ act: 'all', said: words.acts.all, why: readable ? '' : foot, hint: words.acts.allHint },
		...(!work.tex && work.arxiv ? [{ act: 'fetch', said: words.acts.fetch, why: mine.settings.library.fetch ? '' : words.acts.foot.off, hint: words.acts.fetchHint }] : [])
	] as { act: Act; said: string; why: string; hint: string }[]);
	const asks = $derived([
		{ act: 'digest', said: words.acts.askDigest, why: shelf.asking(work.id, 'digest') ? words.acts.asked : '', hint: words.acts.askHint },
		...(work.stubs ? [{ act: 'stubs', said: words.acts.askStubs(work.stubs), why: shelf.asking(work.id, 'stubs') ? words.acts.asked : '', hint: words.acts.askHint }] : [])
	] as { act: Act; said: string; why: string; hint: string }[]);

	/** Whether the menu fits better above `button` than below it, as by the window's foot. */
	function roomAbove(button: HTMLElement): boolean {
		const r = button.getBoundingClientRect();
		return innerHeight - r.bottom < 300 && r.top > innerHeight - r.bottom;
	}

	function run(a: Act): void {
		open = false;
		void shelf.act(work.id, a);
	}
</script>

<svelte:window onpointerdown={(e) => open && !box?.contains(e.target as Node) && (open = false)} onkeydown={(e) => open && e.key === 'Escape' && (open = false)} />

{#snippet item(x: { act: Act; said: string; why: string; hint: string })}
	<button role="menuitem" aria-disabled={!!x.why} use:hovercard={{ text: x.why || x.hint, place: 'beside', delay: QUICK }} onclick={() => !x.why && run(x.act)}>{x.said}</button>
{/snippet}

<span class="acts" bind:this={box}>
	<button class="toggle" aria-haspopup="menu" aria-expanded={open} disabled={!!busy} use:hovercard={{ text: busy || shelf.said[work.id] || words.acts.buttonHint(short(work)), delay: QUICK }} onclick={(e) => ((up = roomAbove(e.currentTarget)), (open = !open), e.stopPropagation())}>{words.acts.button}</button>
	{#if said}<span class="said" role="status" title={busy || shelf.said[work.id] || undefined}>{busy || shelf.said[work.id] || ''}</span>{/if}
	{#if open}
		<div class="menu" class:up role="menu" aria-label={words.acts.button} tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={() => {}}>
			<h3>{words.acts.loom}</h3>
			{#each items as x (x.act)}{@render item(x)}{/each}
			<h3>{words.acts.agent}</h3>
			{#each asks as x (x.act)}{@render item(x)}{/each}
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
	/* what runs or was done, in a slot that never pushes what stands beside it */
	.said {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 12px;
		color: var(--ink-soft);
	}
	.menu {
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
	p {
		margin: 4px 0 0;
		padding: 6px 8px 4px;
		font-size: 12px;
		color: var(--ink-soft);
		border-top: 1px solid var(--rule);
	}
</style>
