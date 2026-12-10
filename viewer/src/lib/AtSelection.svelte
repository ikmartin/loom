<script lang="ts" module>
	/** An act the menu offers before Quote: its words, its hover card, and what it does. */
	export type Act = { label: string; hint: string; run: () => void };
</script>

<script lang="ts">
	// The one quiet button at the end of selected words, on the PDF or on a file's page or source. A click, never a hover, opens its menu: the acts filed where the words are (`acts`, Comment, Suggest and New note on the PDF), then Quote, which copies the words with a link back and writes nothing. Pressing the button or an item never ends the selection (the press is swallowed), and Escape closes the menu before anything else hears it. Fixed to the window, it follows the end of the selection's last line as the page scrolls and hides while that end is out of view.
	import Icon from './Icon.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { copyQuote, type Source } from './quote';
	import { docs } from './words/docs';

	const words = docs.selection;

	let {
		range,
		text,
		at,
		acts,
		hint
	}: {
		range: Range;
		/** The words, as Quote copies them. */
		text: string;
		/** Where they are, for Quote's link. */
		at: Source;
		acts: Act[];
		/** The button's hover card: what the menu offers here, and why less where it offers less. */
		hint: string;
	} = $props();

	const GAP = 6;
	let open = $state(false);
	let said = $state<string | null>(null);
	let moved = $state(0);
	let menu = $state<HTMLElement | null>(null);

	$effect(() => {
		const bump = () => moved++;
		window.addEventListener('scroll', bump, { capture: true, passive: true });
		window.addEventListener('resize', bump);
		return () => {
			window.removeEventListener('scroll', bump, { capture: true });
			window.removeEventListener('resize', bump);
		};
	});

	// Escape closes the menu alone, before Docs hears it
	$effect(() => {
		if (!open) return;
		const key = (e: KeyboardEvent) => {
			if (e.key !== 'Escape') return;
			e.preventDefault();
			e.stopPropagation();
			open = false;
		};
		document.addEventListener('keydown', key, true);
		return () => document.removeEventListener('keydown', key, true);
	});

	/** Every scrolling ancestor of the selection's end, whose box must hold it for the button to show. */
	const clips = $derived.by<Element[]>(() => {
		const out: Element[] = [];
		const from = range.endContainer;
		for (let n = from instanceof Element ? from : from.parentElement; n && n !== document.body; n = n.parentElement) {
			const s = getComputedStyle(n);
			if (/auto|scroll/.test(`${s.overflowX} ${s.overflowY}`)) out.push(n);
		}
		return out;
	});

	/** Where the button stands, beside the end of the last line, or under it near the window's right edge; null while that end is out of view. */
	const place = $derived.by(() => {
		void moved;
		const end = [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0).at(-1);
		if (!end) return null;
		const x = end.right - 1;
		const y = end.top + end.height / 2;
		const holds = (r: { left: number; top: number; right: number; bottom: number }) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
		if (!holds({ left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight }) || !clips.every((c) => holds(c.getBoundingClientRect()))) return null;
		const left = end.right + GAP + 28 > window.innerWidth - GAP ? end.right - 28 : end.right + GAP;
		const top = left < end.right ? end.bottom + GAP : y - 14;
		return { left: Math.round(left), top: Math.round(top), up: top + 200 > window.innerHeight, flip: left + 200 > window.innerWidth };
	});

	function toggle(e: MouseEvent): void {
		open = !open;
		said = null;
		// opened from the keyboard, the first item takes the focus; a click leaves it where it was
		if (open && e.detail === 0) queueMicrotask(() => menu?.querySelector('button')?.focus());
	}

	function act(a: Act): void {
		open = false;
		a.run();
	}

	async function quote(): Promise<void> {
		said = (await copyQuote(text, at)) ? words.copied : words.refused;
		setTimeout(() => ((open = false), (said = null)), 1400);
	}

	/** Up and Down step through the items. */
	function step(e: KeyboardEvent): void {
		if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
		e.preventDefault();
		const items = [...(menu?.querySelectorAll('button') ?? [])];
		const i = items.indexOf(document.activeElement as HTMLButtonElement);
		items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length]?.focus();
	}
</script>

{#if place}
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div class="at-selection" style:left="{place.left}px" style:top="{place.top}px" onmousedown={(e) => e.preventDefault()}>
		<button type="button" class="icon-button opener" class:open aria-haspopup="menu" aria-expanded={open} aria-label={words.label} use:hovercard={{ text: hint, delay: QUICK }} onclick={toggle}><Icon name="more" /></button>
		{#if open}
			<div class="menu" class:up={place.up} class:flip={place.flip} role="menu" tabindex="-1" aria-label={words.menu} bind:this={menu} onkeydown={step}>
				{#if said}
					<p role="status">{said}</p>
				{:else}
					{#each acts as a (a.label)}
						<button type="button" role="menuitem" use:hovercard={{ text: a.hint, place: 'beside', delay: QUICK }} onclick={() => act(a)}>{a.label}</button>
					{/each}
					<button type="button" role="menuitem" use:hovercard={{ text: words.quoteHint, place: 'beside', delay: QUICK }} onclick={() => void quote()}>{words.quote}</button>
				{/if}
			</div>
		{/if}
	</div>
{/if}

<style>
	.at-selection {
		position: fixed;
		z-index: 35;
	}
	/* quiet: the viewer's icon control on the ground it stands on, a PDF's page or a sheet, so it reads over ink */
	.opener {
		background: var(--page, var(--sheet));
		border: 1px solid var(--rule);
	}
	.opener.open {
		color: var(--ink);
		border-color: var(--rule-strong);
	}
	.menu {
		position: absolute;
		top: calc(100% + 4px);
		left: 0;
		display: flex;
		flex-direction: column;
		min-width: 132px;
		padding: 4px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	.menu.up {
		top: auto;
		bottom: calc(100% + 4px);
	}
	.menu.flip {
		left: auto;
		right: 0;
	}
	.menu button,
	.menu p {
		height: 28px;
		margin: 0;
		padding: 0 10px;
		font: 13px/28px var(--sans);
		color: var(--ink);
		text-align: left;
		white-space: nowrap;
	}
	.menu button {
		background: none;
		border: 0;
		border-radius: 6px;
		cursor: pointer;
	}
	.menu button:hover,
	.menu button:focus-visible {
		background: var(--neutral-wash);
	}
	.menu p {
		color: var(--ink-soft);
	}
</style>
