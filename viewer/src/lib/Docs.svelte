<script lang="ts">
	// Docs: a strip of tabs, as the Library's, over the reader of the one shown (`Reader`), in one pane or in two side by side, each with its own strip. Each document of the quilt and each other file chosen in the file tree has a tab, a file already open shown rather than opened twice, and so has each work of the library chosen in the list that Library in the column opens over Docs (`Works`); each is dragged to another place, or moved there by the leader's < and >, and closes by its × or the leader's x; with none open the pane points to the file tree. A tab goes to a second pane, or to the other, by the button at its strip's end, the leader's | or a drag to the page's side, where dashed frames stand while a tab is dragged and the one under the pointer fills the half it opens; the leader's \ opens its file in both. The pane last clicked in, or opened in, is in use, the tab it shows under a line: what is opened opens there, and the leader acts there. The line between the panes is dragged; a window too narrow for both shows the one in use, and the button then the other.
	// Each tab keeps its own place, zoom and Rendered or Verbatim (`ui.svelte.ts`), and the panes are kept for the quilt. Every reader stands in one layer, placed over its pane, so a tab moved between panes, or a pane drawn wider, makes none anew and no HTML file loads again. A document's reader is made once its tab first shows and stays from then on, past its tab's close while something is being written on it; a Markdown or Org file's only while it shows or something is being written on it, any other file's only while it shows, and an HTML file (`Widget`) runs only while it is on screen. Where the quilt was to open on a file no tab shows, a line at the pane's foot says which and why, once, until dismissed. ⌘K goes to a result or another label of the document on screen, the pane in use's before the other's, or, with none there, of the one last on screen, or the only one open.
	import { onMount, tick, untrack } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { back, leave, tell } from './here';
	import Jump from './Jump.svelte';
	import { describe, KEYS } from './leader';
	import { decode, short } from './library';
	import { noted } from './notes.svelte';
	import Reader from './Reader.svelte';
	import { shelf } from './shelf.svelte';
	import { bar, gapAt, parted, reorder, strip, type Drag } from './tabstrip';
	import { isWidget, LEAST, ui, type DocsTab } from './ui.svelte';
	import Widget from './Widget.svelte';
	import Works from './Works.svelte';
	import { docs as words } from './words/docs';

	/** Pixels under the strips in which a tab dragged is still in them; and the part of one pane's width, at either side, that opens a second. */
	const SLACK = 16;
	const SIDE = 1 / 3;

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	let readers = $state<Record<number, Reader | null>>({});
	/** Each tab's reader, made once and never moved in the page, and the quilt it is of. */
	let made = $state.raw<{ key: number; quilt: string; tab: DocsTab }[]>([]);
	let count = 0;
	const open = $derived(new Set(ui.all));
	const shown = $derived([ui.tab, ui.other]);
	/** Whether tab `t`'s reader stands while nothing is being written on it: a document's from its first showing, any other's on screen, and an HTML file's only in Docs. */
	const stands = (t: DocsTab) => open.has(t) && (t.document || (shown.includes(t) && (ui.view === 'docs' || !isWidget(t.path))));
	/** Those kept: these, and, out of sight, any whose tab closed, or a note's whose tab was left, while a comment, a suggestion or a note was being written on it, which shows again where it was once the file opens. */
	const keeping = $derived(made.filter((m) => m.quilt === ui.quilt && (stands(m.tab) || readers[m.key]?.writing())));
	let last = $state<string | null>(null);
	const documents = $derived(ui.documents);
	const target = $derived(ui.document ?? (last && documents.includes(last) ? last : documents.length === 1 ? documents[0] : null));
	/** What TeX reported of the document ⌘K searches. */
	const found = $derived.by(() => {
		const all = keeping.filter((m) => m.tab.path === target);
		const m = all.find((m) => shown.includes(m.tab)) ?? all[0];
		return m && readers[m.key]?.found();
	});

	$effect(() => {
		if (ui.document) last = ui.document;
		const next = [...keeping];
		for (const tab of [...shown, ui.jumping ? ui.all.find((t) => t.document && t.path === target) : null]) {
			if (!tab || (ui.view !== 'docs' && isWidget(tab.path))) continue;
			const own = next.findIndex((m) => m.tab === tab);
			// what was being written on a tab closed goes on in the file's other tab, or in the next one opened
			const draft = next.findIndex((m) => m.tab.path === tab.path && !open.has(m.tab));
			if (draft < 0 ? own >= 0 : own >= 0 && readers[next[own].key]?.writing()) continue;
			if (draft < 0) next.push({ key: count++, quilt: ui.quilt, tab });
			else {
				next[draft] = { ...next[draft], tab };
				if (tab.document) tab.verbatim = false;
				if (own >= 0) next.splice(own, 1);
			}
		}
		if (next.length !== made.length || next.some((m, i) => m !== made[i])) made = next;
	});

	// the notes that link to results, read again as the quilt's notes change
	$effect(() => {
		void [now?.pages, now?.files];
		void noted.load();
	});

	// where the person reads is the reader's to say, or here that a widget is open, or nothing
	$effect(() => {
		if (ui.tab && !isWidget(ui.tab.path)) return;
		ui.front = null;
		if (ui.ready) tell({ view: ui.view, opened: ui.tab?.path ?? null, verbatim: false, v: null, top: null, bottom: null, selection: null, passage: null });
	});

	onMount(() => {
		const going = () => (ui.remember(), ui.keepTabs(true), leave());
		const came = (e: PageTransitionEvent) => e.persisted && back();
		window.addEventListener('pagehide', going);
		window.addEventListener('pageshow', came);
		return () => {
			window.removeEventListener('pagehide', going);
			window.removeEventListener('pageshow', came);
		};
	});

	let layer = $state<HTMLDivElement>();
	const strips = $state<HTMLElement[]>([]);
	/** The left pane's width, where two stand, and where pane `p` then stands across Docs. */
	const left = $derived(Math.max(LEAST, Math.min(ui.room - LEAST, Math.round(ui.split * ui.room))));
	const across = (p: number) => (ui.two ? (p ? `left:${left + 1}px` : `right:${ui.room - left}px`) : '');
	const keys = (k: keyof typeof KEYS) => `${describe(ui.leader)} ${KEYS[k]}`;

	function nameOf(t: DocsTab): string {
		const w = t.work && shelf.work(t.work.id);
		return w ? short(w) : (t.work?.name ?? ui.titles[t.path]);
	}

	/** A press, or the keyboard's focus coming, in a pane makes it the one in use; a page taking the keyboard by itself does not (`Widget`). */
	function used(e: Event): void {
		const at = e.target as Element;
		const pane = at.tagName !== 'IFRAME' && at.closest<HTMLElement>('[data-pane]');
		if (pane) ui.use(Number(pane.dataset.pane));
	}

	// the leader's other pane takes the keyboard from the one left, so nothing more is typed there and the arrows scroll what is read
	$effect(() => {
		if (!ui.hops) return;
		const at = untrack(() => ui.at);
		void tick().then(() => {
			(document.activeElement as HTMLElement | null)?.blur();
			const view = layer?.querySelector<HTMLElement>(`[data-pane="${at}"] > .one:not(.off) :is(.source, .text:not(.under) .rendered, .reader.file, .reader.pages:not(.under))`);
			if (view) view.tabIndex = -1;
			view?.focus({ preventScroll: true });
		});
	});

	/** Whether the line between the panes is dragged; and the tab dragged, with whether it left its strip (`past`) and the side it would go to, null for none. */
	let sizing = $state(false);
	let drag = $state.raw<{ name: string; x: number; y: number; past: boolean; to: 'left' | 'right' | null } | null>(null);

	/** The sides a tab dragged, which is of the pane in use, can go to. */
	const sides = $derived<('left' | 'right')[]>(ui.two ? [ui.at ? 'left' : 'right'] : ['left', 'right']);

	function size(x: number): void {
		const own = layer!.getBoundingClientRect();
		ui.split = Math.max(LEAST, Math.min(own.width - LEAST, x - own.left)) / own.width;
	}

	/** Take a tab dragged from pane `p` past its strip: into a gap of the other strip, to the other pane, or, of one pane, to the side it is over. */
	function past(p: number, at: Drag | null, dropped = false): boolean {
		const other = ui.two ? strips[1 - p] : null;
		const own = layer!.getBoundingClientRect();
		const x = (at?.x ?? 0) - own.left;
		const below = !!at && at.y > own.top + SLACK;
		const elsewhere = x >= 0 && x <= own.width && !!other && (x < left ? 0 : 1) !== p;
		const gap = at && other && !below && elsewhere ? gapAt(other, at.x) : null;
		if (other) bar(other, gap);
		if (!at) return ((drag = null), false);
		let to: 'left' | 'right' | null = null;
		if (below && ui.roomy && at.y <= own.bottom) {
			if (other) to = !elsewhere ? null : p ? 'left' : 'right';
			else if (x >= 0 && x <= own.width) to = x < own.width * SIDE ? 'left' : x > own.width * (1 - SIDE) ? 'right' : null;
		}
		drag = { name: nameOf(ui.panes[p].tabs[at.from]), x: at.x, y: at.y, past: below || gap !== null, to };
		if (dropped && (to || gap !== null)) ui.send(at.from, p, { gap: gap ?? undefined, left: to === 'left' });
		return drag.past;
	}
</script>

<div class="docs" bind:clientWidth={ui.room} onpointerdowncapture={used} onfocusincapture={used}>
	<div class="strips">
		{#each ui.panes as pane, p (p)}
			{#if ui.two || p === ui.at}
				{@const on = ui.shownIn(p)}
				<div class="strip" class:used={ui.two && p === ui.at} data-pane={p} style={ui.two && !p ? `flex:0 0 ${left}px` : 'flex:1'}>
					<div class="tabs" role="tablist" aria-label={ui.two ? words.tabs.sides[p] : words.tabs.label} bind:this={strips[p]} use:strip={`${pane.tabs[on]?.path} ${ui.moves}`} use:reorder={{ move: (from, gap) => ui.move(from, gap, p), past: (at, dropped) => past(p, at, dropped) }}>
						{#each pane.tabs as t, i (t.path)}
							{@const w = t.work && shelf.work(t.work.id)}
							{@const name = nameOf(t)}
							{@const [lead, tells] = parted(name, pane.tabs.map(nameOf))}
							<span class="tab" class:on={on === i}>
								<button role="tab" aria-label={name} aria-selected={on === i} use:hovercard={{ text: w ? `${decode(w.title)}. ${name}` : t.work ? name : t.path, delay: QUICK }} onclick={() => ui.show(i, p)}><span class="lead" style={`--tells:${tells}ch`}>{lead}</span>{name.slice(lead.length)}</button>
								<button class="icon-button" aria-label={words.pane.close(t.work ? name : t.path)} use:hovercard={{ text: words.tabs.closeHint(name, keys('close'), !!t.work), delay: QUICK }} onclick={() => ui.close(i, p)}><Icon name="close" /></button>
							</span>
						{/each}
					</div>
					{#if pane.tabs[on] && ui.roomy}
						<button class="icon-button" aria-label={words.tabs.across} use:hovercard={{ text: words.tabs.acrossHint(ui.two, ui.all.length < 2, keys('across'), keys('both')), delay: QUICK }} onclick={() => ui.send(on, p)}><Icon name="split" /></button>
					{:else if ui.panes.length > 1}
						{@const away = ui.panes[1 - p]}
						<button class="icon-button" aria-label={words.tabs.hidden} use:hovercard={{ text: words.tabs.hiddenHint(nameOf(away.tabs[away.shown]), keys('otherPane')), delay: QUICK }} onclick={() => ui.use(1 - p)}><Icon name="split" /></button>
					{/if}
				</div>
			{/if}
		{/each}
	</div>
	<div class="readers" bind:this={layer}>
		{#each keeping as m (m.key)}
			{@const p = Math.max(0, ui.panes.findIndex((x) => x.tabs.includes(m.tab)))}
			<div class="held" data-pane={p} style={across(p)}>
				{#if isWidget(m.tab.path)}<Widget tab={m.tab} {now} {listing} onuse={() => ui.use(p)} />{:else}<Reader bind:this={readers[m.key]} tab={m.tab} on={shown.includes(m.tab)} {now} {connected} {listing} />{/if}
			</div>
		{/each}
		{#if ui.two}
			<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
			<div
				class="divider"
				class:sizing
				style={`left:${left}px`}
				role="separator"
				tabindex="0"
				aria-label={words.tabs.divider}
				aria-orientation="vertical"
				aria-valuenow={Math.round((100 * left) / ui.room)}
				use:hovercard={{ text: words.tabs.dividerHint, when: () => !sizing }}
				onpointerdown={(e) => (e.preventDefault(), e.currentTarget.setPointerCapture(e.pointerId), (sizing = true))}
				onpointermove={(e) => sizing && size(e.clientX)}
				onlostpointercapture={() => ((sizing = false), ui.keepTabs())}
				ondblclick={() => ((ui.split = 0.5), ui.keepTabs())}
				onkeydown={(e) => {
					const by = { ArrowLeft: -24, ArrowRight: 24 }[e.key];
					if (by) (size(layer!.getBoundingClientRect().left + left + by), ui.keepTabs());
				}}
			></div>
		{/if}
		<!-- over the pages while something is dragged, which what drags it captures, so that none of them answers the pointer in any browser -->
		{#if sizing || drag}
			<div class="cover" class:sizing>
				{#if drag && ui.roomy}
					{#each sides as side (side)}
						<div class="side" class:over={drag.to === side} data-side={side} style={ui.two ? across(side === 'left' ? 0 : 1) : `${side === 'left' ? 'right' : 'left'}:${drag.to === side ? 50 : 100 * (1 - SIDE)}%`}><span></span></div>
					{/each}
				{/if}
			</div>
		{/if}
		{#if drag?.past}<div class="carried" style={`left:${drag.x + 12}px; top:${drag.y + 12}px`}>{drag.name}</div>{/if}
		{#if !ui.tab}<p class="waiting">{ui.ready ? words.tabs.empty(ui.folded, ui.files, shelf.holds, keys('tree')) : words.compile.connecting}</p>{/if}
		{#if ui.unopened && listing?.open_on?.why}
			<p class="unopened" role="status"><span>{words.tabs.unopened(listing.open_on.path, listing.open_on.why)}</span><button class="icon-button" aria-label={words.page.dismiss} onclick={() => (ui.unopened = null)}><Icon name="close" /></button></p>
		{/if}
		{#if ui.jumping}
			<Jump
				results={target ? (found?.results ?? []) : null}
				labels={(target && found?.labels) || []}
				of={documents.length > 1 && target ? ui.titles[target] : ''}
				onjump={(r) => {
					ui.jumping = false;
					if (!target) return;
					ui.open(target, true, null, ui.tab);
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
	.strips {
		display: flex;
	}
	/* the strip's line runs on under the button at its end */
	.strip {
		display: flex;
		align-items: center;
		box-sizing: border-box;
		min-width: 0;
		background: var(--leaf);
		box-shadow: inset 0 -1px var(--rule);
	}
	.strip .tabs {
		flex: 1;
		min-width: 0;
	}
	.strip > .icon-button {
		margin: 0 6px;
	}
	.strip + .strip {
		border-left: 1px solid var(--rule);
	}
	/* of two panes, the one in use: a line over the tab it shows */
	.strip.used .tab.on {
		box-shadow: inset 0 2px var(--link);
	}
	/* one whose reader is out of sight takes no press over the one on screen */
	.held {
		position: absolute;
		inset: 0;
		pointer-events: none;
	}
	.held > :global(.one) {
		pointer-events: auto;
	}
	.held :global([tabindex='-1']:focus) {
		outline: none;
	}
	.divider {
		position: absolute;
		top: 0;
		bottom: 0;
		z-index: 6;
		width: 9px;
		margin-left: -4px;
		background: linear-gradient(var(--rule), var(--rule)) 50% 0 / 1px 100% no-repeat;
		outline: none;
		cursor: col-resize;
		touch-action: none;
	}
	.divider:is(:hover, :focus-visible, .sizing) {
		background-image: linear-gradient(var(--link), var(--link));
		background-size: 3px 100%;
	}
	.cover {
		position: absolute;
		inset: 0;
		z-index: 7;
	}
	.cover.sizing {
		cursor: col-resize;
	}
	/* where a tab dragged can go: a dashed frame, filled once the pointer is over it, as wide then as the pane it opens */
	.side {
		position: absolute;
		inset: 0;
		box-sizing: border-box;
		padding: 8px;
	}
	.side span {
		display: block;
		box-sizing: border-box;
		height: 100%;
		border: 1px dashed var(--rule-strong);
		border-radius: var(--rad-card);
	}
	.side.over span {
		border: 1px solid var(--link);
		background: color-mix(in srgb, var(--link) 14%, transparent);
	}
	.carried {
		position: fixed;
		z-index: 80;
		max-width: 220px;
		padding: 4px 10px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 12.5px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
		pointer-events: none;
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
