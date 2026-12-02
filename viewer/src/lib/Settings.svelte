<script lang="ts">
	// The gear at the column's head and its panel: the leader key, recorded from the next chord pressed. The panel closes on Escape or a click outside it.
	import { chordOf, DEFAULT_LEADER, describe, onlyModifier } from './leader';
	import { ui } from './ui.svelte';
	import { frame as words } from './words/frame';

	let open = $state(false);
	let recording = $state(false);
	let said = $state('');
	let box = $state<HTMLElement | null>(null);

	function key(e: KeyboardEvent): void {
		if (!open) return;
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
		} else if (e.key === 'Escape') open = false;
	}
</script>

<!-- capture, so a chord being recorded is never also taken as the leader or ⌘K -->
<svelte:window
	onkeydowncapture={key}
	onpointerdown={(e) => {
		if (open && box && !box.contains(e.target as Node)) open = recording = false;
	}}
/>

<div class="settings" bind:this={box}>
	<button
		class="icon-button"
		title={words.settings.open}
		aria-label={words.settings.open}
		aria-expanded={open}
		onclick={() => ((open = !open), (recording = false), (said = ''))}
	>
		<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4">
			<circle cx="8" cy="8" r="2.2" />
			<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4" />
		</svg>
	</button>
	{#if open}
		<div class="panel" role="dialog" aria-label={words.settings.open}>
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
		z-index: 80;
		width: 260px;
		padding: 12px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
	}
	label {
		display: block;
		margin-bottom: 6px;
		font-weight: 500;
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
