<script lang="ts">
	// One pane (plan 0.13.3 W1, W10–W11): its tab strip, its toolbar beneath (ItemToolbar, drawn by the kind's controls), and the active item's renderer in a body that scrolls. Neither pane is primary; both hold every kind and behave alike, and each draws its own toolbar, the unfocused one's dimmer, as its tabs are.
	//
	// **Focus is taken by any interaction** — a press on its text, a wheel over it, a tab into it — in the capture phase, so whatever acts on the focused pane reads the new value in the same frame. A pane scrolling itself (a paper sent to its page) is not an interaction, which is why the scroll event is not what is listened for. **The focused pane is marked** by its shadow while both are open, and the other is not dimmed: making a document harder to read to say it is not the current one is the wrong trade in a reading tool.
	import PageNote from '$lib/shell/PageNote.svelte';
	import { onDestroy, tick, untrack } from 'svelte';
	import CompareLayer from './CompareLayer.svelte';
	import ItemSlot from './ItemSlot.svelte';
	import PaneHead from './PaneHead.svelte';
	import { itemKey } from './item';
	import { drawnKeys } from './slots';
	import { store } from '$lib/manifest/client.svelte';
	import { kinds, nameOf } from './registry';
	import { setPane } from './state.svelte';
	import { workspace, type Place } from './store.svelte';
	import { here } from '$lib/here.svelte';
	import { keyOf } from '$lib/fragments/quote';

	let { index, style = '', head = true }: { index: number; style?: string; head?: boolean } = $props();

	let frame = $state<HTMLElement | null>(null);
	let body = $state<HTMLElement | null>(null);
	setPane({
		get index() {
			return index;
		},
		scroller: () => body,
		frame: () => frame,
		look: () => {
			if (key && shown === key) read(key);
		}
	});

	const item = $derived(workspace.active(index));
	const key = $derived(item ? itemKey(item) : '');
	const focused = $derived(workspace.panes.length === 2 && workspace.focus === index);
	const dim = $derived(workspace.panes.length === 2 && workspace.focus !== index);
	const Controls = $derived(item ? kinds[item.kind].controls : undefined);
	const name = $derived(item && store.manifest ? nameOf(item, store.manifest) : '');

	/** The items drawn in the body (`slots.ts`): the front tab, and the document shown before it, kept laid out behind it. */
	let drawnBefore: string[] = [];
	const drawn = $derived.by(() => {
		const p = workspace.panes[index];
		const keys = p && key ? drawnKeys(p.items, key, (k) => workspace.shownAt(k), drawnBefore, !workspace.comparing) : [];
		drawnBefore = keys;
		return keys.flatMap((k) => {
			const it = k === key ? item : p?.items.find((i) => itemKey(i) === k);
			return it ? [{ key: k, item: it }] : [];
		});
	});
	/** The element an item is drawn in, in the body: what is read of the reader's place is read in it alone, since a kept document stands beside the front tab. */
	const slotOf = (k: string): HTMLElement | null => body?.querySelector<HTMLElement>(`:scope > [data-item-key="${CSS.escape(k)}"]`) ?? null;

	// a wheel takes focus without ever being cancelled, so it is listened for passively: a listener that could cancel it makes the browser wait for the page's thread before every step of a scroll, and a long document's typesetting or a new manifest then stalls the scroll itself
	$effect(() => {
		const el = frame;
		if (!el) return;
		el.addEventListener('wheel', take, { capture: true, passive: true });
		return () => el.removeEventListener('wheel', take, { capture: true });
	});

	/** The body's width when the divider was taken, kept while it moves, the pane clipping it or leaving room beside it, so the item is laid out once at the drop. Laid out at every width, a long paper's frame cost 50–60 ms of layout and pre-paint, and the divider trailed the pointer at about 20 frames a second. */
	let held = $state<number | null>(null);
	$effect(() => {
		const resizing = workspace.resizing;
		untrack(() => (held = resizing && body ? body.getBoundingClientRect().width : null));
	});

	// Where each item was scrolled to, so a tab brought back to the front, or the whole workspace brought back from another page, is where it was left. What is kept is the block at the top of the pane, since the content arrives after the pane does -- fetched, then typeset, formulas changing height as they are set -- and a pixel offset would land on other words. The place is taken again each time the page grows, until it settles or the reader scrolls themselves.
	let shown = '';
	let restoring = false;
	$effect(() => {
		const k = key;
		if (k === shown) return;
		shown = k;
		void tick().then(() => {
			if (body && shown === k) restore(body, k, workspace.scrolls.get(k));
		});
	});

	/** How long a scroll runs between two readings of the place: each is a hit test, a few milliseconds in a typeset paper, too much for every frame. The last movement is always read, since it falls inside a wait already begun, and a wait still running when the pane's item changes is cut short and read then. */
	const EVERY = 120;
	let pending: { timer: ReturnType<typeof setTimeout>; el: HTMLElement; key: string } | null = null;
	function remember(): void {
		const el = body;
		const k = key;
		if (!el || !k || restoring || pending !== null) return;
		pending = { timer: setTimeout(settle, EVERY), el, key: k };
	}

	/** Read the place a wait was begun for, now, and end the wait. */
	function settle(): void {
		if (pending === null) return;
		const { timer, el, key: k } = pending;
		clearTimeout(timer);
		pending = null;
		// the place of another item shown here since is not this one's; nor, in `read`, is a pane taken down, which loses its content first
		if (shown !== k) return;
		const at = read(k);
		if (at) workspace.scrolls.set(k, { top: el.scrollTop, src: at.block?.dataset.src ?? null, below: at.block ? at.block.getBoundingClientRect().top - at.r.top : 0 });
	}

	/**
	 * Read where the reader is in the pane, now, into `here`: the block at its top, for `loom here`, and the results on screen, for Ask your agent. Null for a pane with nothing laid out in it.
	 *
	 * Read at each pause in a scroll and again as Ask your agent is pressed (`look`): the page lays itself out after a scroll, fetched, typeset, its fonts arriving, and a page never scrolled has no pause to be read at.
	 */
	function read(k: string): { block: HTMLElement | null; r: DOMRect } | null {
		const el = body;
		const at = slotOf(k);
		if (!el || !at || !el.isConnected || !workspace.onScreen || !at.querySelector('[data-src]')) return null;
		const r = el.getBoundingClientRect();
		// a point in the text column just below the pane's top, clear of the toolbar at its right
		const hit = document.elementFromPoint(r.left + r.width * 0.3, r.top + 48)?.closest<HTMLElement>('[data-src]');
		const block = hit && at.contains(hit) ? hit : null;
		// the block by the key it belongs to
		const belongs = block ? keyOf(block, '') : '';
		here.setBlock(k, block?.dataset.src && belongs ? { src: block.dataset.src, key: belongs } : null);
		here.setSeen(k, onScreen(at, r));
		return { block, r };
	}

	/** The results and proofs on screen in the pane, top to bottom, each once: half of one in view, or enough to fill a third of the pane, so the tail of one scrolled past is not offered. */
	function onScreen(el: HTMLElement, r: DOMRect): string[] {
		const keys: string[] = [];
		for (const at of el.querySelectorAll<HTMLElement>('div.env[data-key], details.env-proof[data-key]')) {
			const b = at.getBoundingClientRect();
			const shown = Math.min(b.bottom, r.bottom) - Math.max(b.top, r.top);
			if (!b.height || shown <= 0 || (shown < b.height / 2 && shown < r.height / 3)) continue;
			const key = at.dataset.key;
			if (key && !keys.includes(key)) keys.push(key);
		}
		return keys;
	}

	// before the pane's content changes to another item, while the one left is still in it
	$effect.pre(() => {
		void key;
		untrack(settle);
	});

	function restore(el: HTMLElement, k: string, place: Place | undefined): void {
		if (!place || (!place.top && !place.src)) {
			el.scrollTop = 0;
			return;
		}
		restoring = true;
		const watch = new ResizeObserver(attempt);
		const quit = setTimeout(stop, 6000);
		const events = ['wheel', 'pointerdown', 'keydown', 'touchstart'] as const;
		function stop(): void {
			restoring = false;
			watch.disconnect();
			clearTimeout(quit);
			for (const e of events) el.removeEventListener(e, stop);
			el.removeEventListener('arrive', stop);
		}
		function attempt(): void {
			if (shown !== k) return stop();
			const block = place!.src ? slotOf(k)?.querySelector<HTMLElement>(`[data-src="${CSS.escape(place!.src)}"]`) : null;
			if (block) el.scrollTop += block.getBoundingClientRect().top - el.getBoundingClientRect().top - place!.below;
			else if (el.scrollHeight - el.clientHeight >= place!.top - 1) el.scrollTop = place!.top;
		}
		for (const e of events) el.addEventListener(e, stop, { passive: true });
		// a document sent somewhere goes there, and the place it was left at gives way
		el.addEventListener('arrive', stop);
		// a document's box, else what is drawn without one
		const at = slotOf(k);
		for (const child of at ? [at, ...at.children] : el.children) watch.observe(child);
		attempt();
	}

	onDestroy(() => {
		if (pending !== null) clearTimeout(pending.timer);
	});

	const take = () => workspace.focusOn(index);
</script>

<section
	class="pane"
	class:focused
	class:headless={!head}
	class:dim
	class:holding={held !== null}
	data-pane={index}
	data-testid="pane-{index}"
	aria-label="pane {index + 1}"
	bind:this={frame}
	{style}
	onpointerdowncapture={take}
	onfocusincapture={take}
>
	{#if head}<PaneHead {index} />{/if}
	{#if item && Controls}
		{#key key}<Controls {item} {name} />{/key}
	{/if}
	<div class="body" bind:this={body} style:width={held === null ? null : `${held}px`} onscroll={remember}>
		{#if index === 0}<PageNote />{/if}
		{#each drawn as d (d.key)}
			<ItemSlot item={d.item} key={d.key} shown={d.key === key} />
		{/each}
		{#if workspace.comparing && head}<CompareLayer {index} body={() => body} />{/if}
	</div>
</section>

<style>
	/* above the divider, so a box opened over the text is drawn over it; the focused pane above the other, for its lift */
	.pane {
		position: relative;
		z-index: 1;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
		container: pane / inline-size;
		/* every toolbar's height */
		--toolbar-h: 32px;
	}
	/* the unfocused pane's toolbar is quieter, as its tabs are */
	.pane.dim :global(.toolbar),
	.pane.dim :global(.tools-row) {
		opacity: 0.72;
	}
	.pane.holding {
		overflow: clip;
	}
	.body {
		flex: 1 1 auto;
		min-height: 0;
		overflow: auto;
		position: relative;
	}
	/* The focused pane, while two are open (W11): a lift and a white head, and nothing drawn on it. A line on the head reads as a property of the tabs, and a coloured one asks what it means. */
	.pane.focused {
		box-shadow:
			0 0 0 1px var(--rule),
			0 6px 26px rgb(0 0 0 / 11%);
		z-index: 2;
	}
	.pane.focused :global(.head) {
		background: var(--sheet);
	}
</style>
