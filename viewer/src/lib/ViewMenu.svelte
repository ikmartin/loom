<script lang="ts">
	// The view menu in Docs' head: Rendered (the PDF, or the note's page) or Verbatim (the file as written), the one shown checked; beneath them, where the paper or a note is on screen, Hide marks or Show marks, by what it will do. Every item is one row, ending in the leader's keys that reach it where it has them: the switch's on the choice it would switch to. Rendered is greyed, with its reason, where a file has none. In a work's tab in the Library it holds one item instead, Show or Hide digest marks (`digest`).
	import { hovercard, QUICK } from './hovercards.svelte';
	import { ui } from './ui.svelte';
	import { docs as words } from './words/docs';
	import { library } from './words/library';

	let {
		verbatim = false,
		rendered = '',
		keys = '',
		marks = null,
		note = false,
		digest = null,
		onchoose = () => {}
	}: {
		verbatim?: boolean;
		rendered?: string;
		keys?: string;
		/** The leader's keys that hide or show the marks, where what is on screen has them; null leaves their item out. */
		marks?: string | null;
		/** Whether a Markdown or Org file is on screen, which has no glyphs in its margin. */
		note?: boolean;
		/** The Library's digest marks, whether they show and what turns them; null for Docs' menu. */
		digest?: { on: boolean; set: (on: boolean) => void } | null;
		onchoose?: (verbatim: boolean) => void;
	} = $props();
	let open = $state(false);
	let menu = $state<HTMLDivElement>();

	function choose(v: boolean): void {
		open = false;
		if (v !== verbatim) onchoose(v);
	}
</script>

<svelte:window
	onpointerdown={(e) => open && !menu?.contains(e.target as Node) && (open = false)}
	onkeydown={(e) => open && e.key === 'Escape' && (open = false)}
/>

<!-- every item one row: whether it is chosen, its words, and the leader's keys that reach it, on the choice they would switch to -->
{#snippet item(chosen: boolean, said: string, key: string | null)}<span class="check">{chosen ? '✓' : ''}</span><span class="said">{said}</span>{#if key}<kbd>{key}</kbd>{/if}{/snippet}

<div class="view-menu" bind:this={menu}>
	<button class="toggle" aria-haspopup="menu" aria-expanded={open} use:hovercard={{ text: digest ? library.view.hover : words.view.hover(keys, marks), delay: QUICK }} onclick={() => (open = !open)}>{words.view.menu} <span aria-hidden="true">▾</span></button>
	{#if open && digest}
		<div class="items" role="menu" aria-label={words.view.menu}>
			<button role="menuitem" use:hovercard={{ text: digest.on ? library.view.hideHint : library.view.showHint, delay: QUICK }} onclick={() => ((open = false), digest.set(!digest.on))}
				>{@render item(false, digest.on ? library.view.hide : library.view.show, null)}</button
			>
		</div>
	{:else if open}
		<div class="items" role="menu" aria-label={words.view.menu}>
			<button role="menuitemradio" aria-checked={!verbatim} disabled={!!rendered} title={rendered || words.view.renderedHint} onclick={() => choose(false)}
				>{@render item(!verbatim, words.view.rendered, verbatim && !rendered ? keys : null)}</button
			>
			<button role="menuitemradio" aria-checked={verbatim} title={words.view.verbatimHint} onclick={() => choose(true)}>{@render item(verbatim, words.view.verbatim, verbatim ? null : keys)}</button>
			{#if marks}
				<hr />
				<button
					role="menuitem"
					use:hovercard={{ text: ui.marks ? words.view.hideMarksHint(marks, note) : words.view.showMarksHint(marks, note), delay: QUICK }}
					onclick={() => ((open = false), ui.showMarks(!ui.marks))}>{@render item(false, ui.marks ? words.view.hideMarks : words.view.showMarks, marks)}</button
				>
			{/if}
		</div>
	{/if}
</div>

<style>
	.view-menu {
		position: relative;
	}
	.toggle {
		padding: 2px 8px;
		font: inherit;
		font-size: 12.5px;
		color: var(--ink-soft);
		background: none;
		border: 1px solid transparent;
		border-radius: var(--rad-pill);
		cursor: pointer;
		white-space: nowrap;
	}
	.toggle:hover,
	.toggle[aria-expanded='true'] {
		color: var(--ink);
		border-color: var(--rule);
	}
	.items {
		position: absolute;
		right: 0;
		top: calc(100% + 4px);
		z-index: 60;
		display: flex;
		flex-direction: column;
		min-width: 160px;
		padding: 4px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	.items button {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 5px 8px;
		font: inherit;
		font-size: 13px;
		text-align: left;
		white-space: nowrap;
		color: var(--ink);
		background: none;
		border: 0;
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	.items button:hover:not(:disabled) {
		background: var(--neutral-wash);
	}
	.items button:disabled {
		color: var(--ink-faint);
		cursor: default;
	}
	.check {
		width: 1em;
	}
	.said {
		margin-right: 12px;
	}
	kbd {
		margin-left: auto;
		font: 11px var(--mono);
		color: var(--ink-faint);
	}
	hr {
		width: 100%;
		margin: 4px 0;
		border: 0;
		border-top: 1px solid var(--rule);
	}
</style>
