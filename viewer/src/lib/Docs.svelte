<script lang="ts">
	// Docs: a strip of tabs, as the Library's, over the reader of the one shown (`Reader`). Each document of the quilt and each other file chosen in the file tree has a tab, a file already open shown rather than opened twice, and so has each work of the library chosen in the list that Library in the column opens over Docs (`Works`); each is dragged to another place, or moved there by the leader's < and >, and closes by its × or the leader's x; with none open the pane points to the file tree. Each keeps its own place, zoom and Rendered or Verbatim (`ui.svelte.ts`), and the tabs and the one shown are kept for the quilt. A document's reader is made once its tab first shows and stays from then on, past its tab's close while something is being written on it; a Markdown or Org file's only while it shows or something is being written on it, any other file's only while it shows, and an HTML file (`Widget`) runs only while it is on screen. Where the quilt was to open on a file no tab shows, a line at the pane's foot says which and why, once, until dismissed. ⌘K goes to a result or another label of the document on screen, or, from another file, of the one last on screen, or the only one open.
	import { onMount } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { back, leave, tell } from './here';
	import Jump from './Jump.svelte';
	import { describe, KEYS } from './leader';
	import { decode, short } from './library';
	import { noted } from './notes.svelte';
	import Reader from './Reader.svelte';
	import { isNote } from './documents';
	import { shelf } from './shelf.svelte';
	import { reorder, strip } from './tabstrip';
	import { isWidget, ui, type DocsTab } from './ui.svelte';
	import Widget from './Widget.svelte';
	import Works from './Works.svelte';
	import { docs as words } from './words/docs';

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	let readers = $state<Record<string, Reader | null>>({});
	/** The documents whose readers are made, each with the quilt it is of, and the one last on screen. */
	let made = $state.raw<{ quilt: string; tab: DocsTab }[]>([]);
	/** Those kept: of each document's tab open, of a Markdown or Org file's on screen, and, out of sight, of any whose tab closed, or a note's whose tab was left, while a comment, a suggestion or a note was being written on it, which shows again where it was once the file opens. */
	const keeping = $derived(made.filter((m) => m.quilt === ui.quilt && (ui.tabs.some((t) => t.path === m.tab.path && (t.document || t === ui.tab)) || readers[m.tab.path]?.writing())));
	let last = $state<string | null>(null);
	const documents = $derived(ui.documents);
	const target = $derived(ui.document ?? (last && documents.includes(last) ? last : documents.length === 1 ? documents[0] : null));
	const widget = $derived(ui.tab && isWidget(ui.tab.path) ? ui.tab : null);
	const others = $derived(ui.tab && !ui.tab.document && !widget && !isNote(ui.tab.path) ? [ui.tab] : []);

	$effect(() => {
		const shown = ui.document;
		if (shown) last = shown;
		const wanted = shown ?? (ui.jumping ? target : null);
		const tab = wanted === null && ui.tab && isNote(ui.tab.path) ? ui.tab : ui.tabs.find((t) => t.document && t.path === wanted);
		if (tab && !keeping.some((m) => m.tab === tab)) made = [...keeping.filter((m) => m.tab.path !== tab.path), { quilt: ui.quilt, tab }];
		else if (keeping.length < made.length) made = keeping;
	});

	// the notes that link to results, read again as the quilt's notes change
	$effect(() => {
		void [now?.pages, now?.files];
		void noted.load();
	});

	// where the person reads is the reader's to say, or here that a widget is open, or nothing
	$effect(() => {
		if (ui.tab && !widget) return;
		ui.front = null;
		if (ui.ready) tell({ view: ui.view, opened: widget?.path ?? null, verbatim: false, v: null, top: null, bottom: null, selection: null, passage: null });
	});

	onMount(() => {
		const going = () => (ui.front?.remember(), ui.keepTabs(true), leave());
		const came = (e: PageTransitionEvent) => e.persisted && back();
		window.addEventListener('pagehide', going);
		window.addEventListener('pageshow', came);
		return () => {
			window.removeEventListener('pagehide', going);
			window.removeEventListener('pageshow', came);
		};
	});
</script>

<div class="docs">
	<div class="tabs" role="tablist" aria-label={words.tabs.label} use:strip={`${ui.tab?.path} ${ui.moves}`} use:reorder={(from, gap) => ui.move(from, gap)}>
		{#each ui.tabs as t, i (t.path)}
			{@const w = t.work && shelf.work(t.work.id)}
			{@const name = w ? short(w) : (t.work?.name ?? ui.titles[t.path])}
			<span class="tab" class:on={ui.shown === i}>
				<button role="tab" aria-selected={ui.shown === i} use:hovercard={{ text: w ? `${decode(w.title)}. ${name}` : t.work ? name : t.path, delay: QUICK }} onclick={() => ui.show(i)}>{name}</button>
				<button class="icon-button" aria-label={words.pane.close(t.work ? name : t.path)} use:hovercard={{ text: words.tabs.closeHint(name, `${describe(ui.leader)} ${KEYS.close}`, !!t.work), delay: QUICK }} onclick={() => ui.close(i)}><Icon name="close" /></button>
			</span>
		{/each}
	</div>
	<div class="readers">
		{#each keeping as { quilt, tab: t } (`${quilt} ${t.path}`)}
			<Reader bind:this={readers[t.path]} tab={t} on={ui.tab === t} {now} {connected} {listing} />
		{/each}
		{#each others as t (t.path)}
			<Reader tab={t} on {now} {connected} {listing} />
		{/each}
		{#if widget && ui.view === 'docs'}{#key widget.path}<Widget tab={widget} {now} {listing} />{/key}{/if}
		{#if !ui.tab}<p class="waiting">{ui.ready ? words.tabs.empty(ui.folded, ui.files, shelf.holds, `${describe(ui.leader)} ${KEYS.tree}`) : words.compile.connecting}</p>{/if}
		{#if ui.unopened && listing?.open_on?.why}
			<p class="unopened" role="status"><span>{words.tabs.unopened(listing.open_on.path, listing.open_on.why)}</span><button class="icon-button" aria-label={words.page.dismiss} onclick={() => (ui.unopened = null)}><Icon name="close" /></button></p>
		{/if}
		{#if ui.jumping}
			<Jump
				results={target ? (readers[target]?.found()?.results ?? []) : null}
				labels={(target && readers[target]?.found()?.labels) || []}
				of={documents.length > 1 && target ? ui.titles[target] : ''}
				onjump={(r) => {
					ui.jumping = false;
					if (!target) return;
					ui.open(target, true);
					ui.goal = 'id' in r ? { document: target, result: r.id } : { document: target, label: r.labels[0] };
				}}
				onclose={() => (ui.jumping = false)}
			/>
		{/if}
	</div>
	{#if ui.picking}
		<Works onopen={(w) => ((ui.picking = false), ui.openWork(w.id, short(w)))} onclose={() => (ui.picking = false)} />
	{/if}
</div>

<style>
	.docs {
		position: relative;
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	.readers {
		flex: 1;
		position: relative;
		min-height: 0;
		background: var(--leaf);
	}
	.waiting {
		position: absolute;
		top: 30%;
		width: 100%;
		margin: 0;
		padding: 0 var(--gap-wide);
		text-align: center;
		color: var(--ink-soft);
	}
	.unopened {
		position: absolute;
		bottom: 0;
		left: 0;
		right: 0;
		z-index: 5;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--gap);
		margin: 0;
		padding: 4px var(--gap) 4px var(--gap-wide);
		font-size: 12.5px;
		color: var(--ink);
		background: var(--sheet);
		border-top: 1px solid var(--rule);
		overflow-wrap: anywhere;
	}
</style>
