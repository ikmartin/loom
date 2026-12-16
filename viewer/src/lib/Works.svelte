<script lang="ts">
	// The library's works over Docs, which Library in Docs' column opens: a search by title, author or key over a row for each work, its title, authors and year and whether loom keeps a PDF of it, by title. The search keeps the keyboard: the arrows choose, Enter opens the work chosen, as a click on its row does, and Tab goes nowhere; scrolled, the list chooses a row in view. The works are read again as it opens. Escape, wherever the focus is, a click elsewhere or the focus going elsewhere closes the list, which leaves Docs as it was, a click on Docs doing nothing else.
	import { onMount } from 'svelte';
	import { hovercard, hovercards, QUICK } from './hovercards.svelte';
	import { byline, decode, found, short, type Work } from './library';
	import { shelf } from './shelf.svelte';
	import { docs as words } from './words/docs';
	import { library } from './words/library';

	let { onopen, onclose }: { onopen: (w: Work) => void; onclose: () => void } = $props();
	let query = $state('');
	let chosen = $state(0);
	let card: HTMLDivElement;
	let input: HTMLInputElement;
	let list: HTMLDivElement;
	const works = $derived(found(shelf.shelf?.works ?? [], query));
	/** Whether Escape closed the list, which gives the focus back to what had it, without that one's hover card. */
	let escaped = false;

	onMount(() => {
		const before = document.activeElement as HTMLElement | null;
		input.focus();
		void shelf.list();
		return () => escaped && queueMicrotask(() => (before?.focus(), hovercards.disarm()));
	});

	/** Whether `t` is the column's button, whose own click closes the list. */
	const opener = (t: EventTarget | null) => !!(t as Element | null)?.closest?.('[aria-controls="docs-works"]');
	const cut = (row: HTMLElement) => row.firstElementChild!.scrollWidth > row.firstElementChild!.clientWidth;

	/** The list's keys, taken before the page's own: those pressed in it, those pressed where nothing has the focus, and Escape anywhere. */
	function key(e: KeyboardEvent): void {
		if (e.key !== 'Escape' && e.target !== document.body && !card.contains(e.target as Node)) return;
		const by = { ArrowDown: 1, ArrowUp: -1 }[e.key];
		if (by) {
			e.preventDefault();
			chosen = Math.max(0, Math.min(works.length - 1, chosen + by));
			list.children[chosen]?.scrollIntoView({ block: 'nearest' });
		} else if (e.key === 'Escape') {
			// a card held open on the page stays
			e.stopPropagation();
			escaped = true;
			onclose();
		} else if (e.key === 'Tab') e.preventDefault();
		else if (e.key === 'Enter' && works[chosen]) {
			e.preventDefault();
			onopen(works[chosen]);
		} else input.focus();
	}

	/** Keep the row chosen among those wholly in view, to a pixel, as the list is scrolled. */
	function scrolled(): void {
		const height = (list.firstElementChild as HTMLElement | null)?.offsetHeight;
		if (!height) return;
		const first = Math.ceil((list.scrollTop - 1) / height);
		const last = Math.floor((list.scrollTop + list.clientHeight + 1) / height) - 1;
		chosen = Math.max(first, Math.min(last, chosen));
	}
</script>

<svelte:window onkeydowncapture={key} onpointerdown={(e) => !opener(e.target) && onclose()} />

<!-- over the whole of Docs, so a press outside the list reaches nothing under it -->
<div class="over" role="presentation" onpointerdown={(e) => e.stopPropagation()} onclick={(e) => e.target === e.currentTarget && onclose()}>
	<div
		class="works"
		id="docs-works"
		role="dialog"
		aria-label={words.works.label}
		tabindex="-1"
		bind:this={card}
		onfocusout={(e) => e.relatedTarget && !card.contains(e.relatedTarget as Node) && !opener(e.relatedTarget) && onclose()}
	>
		<input
			bind:this={input}
			bind:value={query}
			oninput={() => ((chosen = 0), (list.scrollTop = 0))}
			role="combobox"
			aria-expanded="true"
			aria-controls="docs-works-list"
			aria-activedescendant={works[chosen] ? `docs-work-${chosen}` : undefined}
			aria-label={words.works.search}
			placeholder={words.works.search}
			spellcheck="false"
			autocomplete="off"
		/>
		<div class="list" id="docs-works-list" role="listbox" aria-label={words.works.label} bind:this={list} onscroll={scrolled}>
			{#each works as w, i (w.id)}
				<button
					id={`docs-work-${i}`}
					role="option"
					aria-selected={i === chosen}
					tabindex="-1"
					onmousedown={(e) => e.preventDefault()}
					onpointermove={(e) => (e.movementX || e.movementY) && (chosen = i)}
					use:hovercard={{ text: decode(w.title), delay: QUICK, when: cut }}
					onclick={() => onopen(w)}
				>
					<span class="title">{decode(w.title) || short(w)}</span><span class="authors">{byline(w.authors)}</span><span class="year">{w.year}</span><span class="pdf" class:lacks={!w.pdf}>{words.works.pdf(!!w.pdf)}</span>
				</button>
			{/each}
		</div>
		{#if !works.length}<p>{shelf.shelf ? words.works.none : library.loading}</p>{/if}
	</div>
</div>

<style>
	.over {
		position: absolute;
		inset: 0;
		z-index: 60;
	}
	.works {
		position: absolute;
		top: 84px;
		left: 50%;
		transform: translateX(-50%);
		display: flex;
		flex-direction: column;
		width: min(760px, calc(100% - 32px));
		max-height: min(640px, calc(100% - 120px));
		overflow: hidden;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
		outline: none;
	}
	input {
		flex: none;
		padding: 10px 12px;
		font: inherit;
		font-size: 15px;
		color: var(--ink);
		background: none;
		border: 0;
		border-bottom: 1px solid var(--rule);
		outline: none;
	}
	.list {
		min-height: 0;
		overflow-y: auto;
	}
	button {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 24%) 36px 48px;
		align-items: baseline;
		gap: 12px;
		width: 100%;
		height: 28px;
		padding: 4px 12px;
		font: inherit;
		font-size: 12.5px;
		text-align: left;
		color: var(--ink-soft);
		background: none;
		border: 0;
		cursor: pointer;
	}
	button[aria-selected='true'] {
		background: var(--link-wash);
	}
	.title,
	.authors {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.title {
		font: 14px var(--serif);
		color: var(--ink);
	}
	.year {
		font-variant-numeric: tabular-nums;
	}
	.pdf {
		font-size: 11.5px;
		text-align: right;
	}
	.lacks,
	p {
		color: var(--ink-faint);
	}
	p {
		margin: 0;
		padding: 8px 12px;
		font-size: 12.5px;
	}
</style>
