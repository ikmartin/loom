<script lang="ts" module>
	/** An act the menu offers before Quote: its words, its hover card, and what it does. */
	export type Act = { label: string; hint: string; run: () => void };
</script>

<script lang="ts">
	// The one quiet button hung just below the end of selected words, on the PDF or on a file's page or source. On the PDF a click, never a hover, opens its menu: the acts filed where the words are (`acts`, Comment, Suggest and New note, once loom said where the words come from), then Quote, which copies the words with a link back and writes nothing. Where Quote is all there is (`direct`, a file's page) the button is Quote itself. Pressing the button or an item never ends the selection (the press is swallowed); Escape closes the menu and gives the focus back to the button, and Tab out of it closes it. Fixed to the window, it follows the end of the selection's last line as the page scrolls and hides while that end is out of view; on a PDF's page it takes the page's colours (`--page-*`), so it reads on a white page in the dark theme.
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
		hint,
		direct = false
	}: {
		range: Range;
		/** The words, as Quote copies them. */
		text: string;
		/** Where they are, for Quote's link. */
		at: Source;
		acts: Act[];
		/** The button's hover card: what it offers here, and why less where it offers less. */
		hint: string;
		/** The button quotes at a click, with no menu. */
		direct?: boolean;
	} = $props();

	const GAP = 6;
	/** The button's target, square. */
	const SIZE = 28;
	let open = $state(false);
	let said = $state<string | null>(null);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let moved = $state(0);
	let menu = $state<HTMLElement | null>(null);
	let opener = $state<HTMLButtonElement | null>(null);

	$effect(() => {
		const bump = () => moved++;
		window.addEventListener('scroll', bump, { capture: true, passive: true });
		window.addEventListener('resize', bump);
		return () => {
			window.removeEventListener('scroll', bump, { capture: true });
			window.removeEventListener('resize', bump);
		};
	});
	$effect(() => () => clearTimeout(timer));

	// Escape closes the menu alone, before Docs hears it, and the focus goes back to the button
	$effect(() => {
		if (!open) return;
		const key = (e: KeyboardEvent) => {
			if (e.key !== 'Escape') return;
			e.preventDefault();
			e.stopPropagation();
			close();
			opener?.focus();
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

	$effect(() => {
		const sized = new ResizeObserver(() => moved++);
		for (const c of clips) sized.observe(c);
		return () => sized.disconnect();
	});

	/** Where the button stands: just below the end of the last line, its right edge at the words' end; null while that end is out of view. */
	const place = $derived.by(() => {
		void moved;
		const end = [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0).at(-1);
		if (!end) return null;
		const x = end.right - 1;
		const y = end.top + end.height / 2;
		const holds = (r: { left: number; top: number; right: number; bottom: number }) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
		if (!holds({ left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight }) || !clips.every((c) => holds(c.getBoundingClientRect()))) return null;
		const left = Math.max(GAP, Math.min(end.right - SIZE, window.innerWidth - SIZE - GAP));
		const top = end.bottom + 1;
		return { left: Math.round(left), top: Math.round(top), up: top + 200 > window.innerHeight, flip: left + 200 > window.innerWidth };
	});

	function close(): void {
		clearTimeout(timer);
		open = false;
		said = null;
	}

	function press(e: MouseEvent): void {
		if (direct) return void quote();
		const opening = !open;
		close();
		open = opening;
		// opened from the keyboard, the first item takes the focus; a click leaves it where it was
		if (open && e.detail === 0) queueMicrotask(() => menu?.querySelector('button')?.focus());
	}

	function act(a: Act): void {
		close();
		a.run();
	}

	async function quote(): Promise<void> {
		clearTimeout(timer);
		said = (await copyQuote(text, at)) ? words.copied : words.refused;
		timer = setTimeout(close, 1400);
	}

	/** Up and Down step through the items. */
	function step(e: KeyboardEvent): void {
		if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
		e.preventDefault();
		const items = [...(menu?.querySelectorAll('button') ?? [])];
		const i = items.indexOf(document.activeElement as HTMLButtonElement);
		items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length]?.focus();
	}

	/** The focus leaving the menu closes it, as Tab out of it does. */
	function blurred(e: FocusEvent): void {
		const to = e.relatedTarget as Node | null;
		if (!to || !menu?.contains(to)) close();
	}
</script>

{#if place}
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div class="at-selection" style:left="{place.left}px" style:top="{place.top}px" onmousedown={(e) => e.preventDefault()}>
		<button type="button" class="opener" class:open bind:this={opener} aria-haspopup={direct ? undefined : 'menu'} aria-expanded={direct ? undefined : open} aria-label={direct ? words.quoteLabel : words.label} use:hovercard={{ text: hint, delay: QUICK }} onclick={press}><span class="pill"><Icon name="more" /></span></button>
		{#if said}
			<p class="menu said" class:up={place.up} class:flip={place.flip} role="status">{said}</p>
		{:else if open}
			<div class="menu" class:up={place.up} class:flip={place.flip} role="menu" tabindex="-1" aria-label={words.menu} bind:this={menu} onkeydown={step} onfocusout={blurred}>
				{#each acts as a (a.label)}
					<button type="button" role="menuitem" use:hovercard={{ text: a.hint, place: 'beside', delay: QUICK }} onclick={() => act(a)}>{a.label}</button>
				{/each}
				<button type="button" role="menuitem" use:hovercard={{ text: words.quoteHint(at.link, at.name), place: 'beside', delay: QUICK }} onclick={() => void quote()}>{words.quote}</button>
			</div>
		{/if}
	</div>
{/if}

<style>
	.at-selection {
		position: fixed;
		z-index: 35;
	}
	/* a 28-pixel target, its top holding a small pill, so the button hangs under the words' line without covering it */
	.opener {
		display: flex;
		align-items: flex-start;
		justify-content: flex-end;
		width: 28px;
		height: 28px;
		padding: 0;
		background: none;
		border: 0;
		cursor: pointer;
	}
	/* quiet: the viewer's icon control on the ground it stands on, a PDF's page or a sheet */
	.pill {
		display: flex;
		align-items: center;
		justify-content: center;
		width: 24px;
		height: 14px;
		color: var(--page-ink-faint, var(--ink-faint));
		background: var(--page, var(--sheet));
		border: 1px solid var(--page-rule, var(--rule));
		border-radius: 7px;
	}
	/* hovered or open, the wash laid over the ground rather than in place of it */
	.opener:hover .pill,
	.opener:focus-visible .pill,
	.opener.open .pill {
		color: var(--page-ink, var(--ink));
		border-color: var(--page-rule-strong, var(--rule-strong));
		box-shadow: inset 0 0 0 12px var(--page-wash, var(--neutral-wash));
	}
	.menu {
		position: absolute;
		top: calc(100% + 2px);
		left: 0;
		display: flex;
		flex-direction: column;
		min-width: 132px;
		margin: 0;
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
	.said {
		height: 28px;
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
	.said {
		height: auto;
		padding: 4px 10px;
		color: var(--ink-soft);
	}
</style>
