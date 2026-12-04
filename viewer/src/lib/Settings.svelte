<script lang="ts">
	// The gear at the column's head and its panel: the leader key, recorded from the next chord pressed, and what the reader keeps (whether the marks show, as View ▾ sets it; the zoom and the review copy's place, as the bar does), each changed here as there. The panel closes on Escape or a click outside it.
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { chordOf, DEFAULT_LEADER, describe, KEYS, onlyModifier } from './leader';
	import { ui } from './ui.svelte';
	import { frame as words } from './words/frame';
	import { percent } from './zoom';

	/** Where its hover card and panel stand: under the gear in the open column, beside it in the folded strip. */
	let { place = 'below' }: { place?: Placement } = $props();
	let recording = $state(false);
	let said = $state('');
	let box = $state<HTMLElement | null>(null);

	function key(e: KeyboardEvent): void {
		if (!ui.settings) return;
		if (recording) {
			e.preventDefault();
			e.stopImmediatePropagation();
			if (e.key === 'Escape') recording = false;
			if (e.key === 'Escape' || onlyModifier(e)) return;
			const c = chordOf(e);
			if (c === 'needs-modifier') said = words.settings.needsModifier;
			else if (c === 'taken') said = words.settings.taken;
			else {
				ui.setLeader(c);
				recording = false;
				said = '';
			}
		} else if (e.key === 'Escape') ui.settings = false;
	}
</script>

<!-- capture, so a chord being recorded is never also taken as the leader or ⌘K -->
<svelte:window
	onkeydowncapture={key}
	onpointerdown={(e) => {
		if (ui.settings && box && !box.contains(e.target as Node)) ui.settings = recording = false;
	}}
/>

{#snippet choice(label: string, options: string[], on: number, onpick: (i: number) => void, hint: string)}
	<div class="choice" role="radiogroup" aria-label={label}>
		<span class="label">{label}</span>
		<div class="row">
			{#each options as o, i (i)}
				<button class="chord" role="radio" aria-checked={i === on} onclick={() => onpick(i)}>{o}</button>
			{/each}
		</div>
		<p class="hint">{hint}</p>
	</div>
{/snippet}

<div class="settings" bind:this={box}>
	<button
		class="icon-button"
		aria-label={words.settings.open}
		aria-expanded={ui.settings}
		use:hovercard={{ text: words.settings.hover(`${describe(ui.leader)} ${KEYS.settings}`), place, delay: QUICK }}
		onclick={() => ((ui.settings = !ui.settings), (recording = false), (said = ''))}
	>
		<Icon name="gear" />
	</button>
	{#if ui.settings}
		<div class="panel" class:beside={place === 'beside'} role="dialog" aria-label={words.settings.open}>
			<label for="leader">{words.settings.leader}</label>
			<div class="row">
				<button id="leader" class="chord" class:recording onclick={() => ((recording = true), (said = ''))}>
					{recording ? words.settings.recording : describe(ui.leader)}
				</button>
				{#if describe(ui.leader) !== describe(DEFAULT_LEADER)}
					<button class="reset" onclick={() => ui.setLeader(DEFAULT_LEADER)}>{words.settings.reset(describe(DEFAULT_LEADER))}</button>
				{/if}
			</div>
			<p class={said ? 'said' : 'hint'}>{said || words.settings.leaderHint}</p>
			{@render choice(words.settings.marks, [words.settings.shown, words.settings.hidden], ui.marks ? 0 : 1, (i) => ui.showMarks(i === 0), words.settings.marksHint)}
			{@render choice(words.settings.zoom, [words.settings.fit, percent(ui.zoom ?? 1)], ui.zoom === null ? 0 : 1, (i) => ui.setZoom(i === 0 ? null : (ui.zoom ?? 1)), words.settings.zoomHint)}
			{@render choice(words.settings.beside, [words.settings.alone, words.settings.together], ui.beside ? 1 : 0, (i) => ui.setBeside(i === 1), words.settings.besideHint)}
		</div>
	{/if}
</div>

<style>
	.settings {
		position: relative;
	}
	.settings > :global(.icon-button[aria-expanded='true']) {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	.panel {
		position: absolute;
		top: 32px;
		left: 0;
	}
	.panel.beside {
		top: 0;
		left: 36px;
	}
	.panel {
		z-index: 80;
		width: 300px;
		padding: 12px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	label,
	.label {
		display: block;
		margin-bottom: 6px;
		font-weight: 500;
	}
	.choice {
		margin-top: 14px;
		padding-top: 12px;
		border-top: 1px solid var(--rule);
	}
	.choice .chord {
		font-family: var(--sans);
	}
	.choice .chord[aria-checked='true'] {
		border-color: var(--link);
		background: var(--link-wash);
	}
	.row {
		display: flex;
		gap: 8px;
		align-items: center;
	}
	.chord,
	.reset {
		min-height: 28px;
		padding: 2px 10px;
		font: inherit;
		color: var(--ink);
		background: var(--leaf);
		border: 1px solid var(--rule);
		border-radius: 6px;
		cursor: pointer;
	}
	.chord {
		font-family: var(--mono);
	}
	.chord.recording {
		border-color: var(--link);
		font-family: var(--sans);
		color: var(--ink-soft);
	}
	.reset {
		background: none;
		color: var(--ink-soft);
	}
	p {
		margin: 8px 0 0;
		font-size: 12px;
		line-height: 1.45;
		color: var(--ink-soft);
	}
	.said {
		color: var(--state-incomplete);
	}
</style>
