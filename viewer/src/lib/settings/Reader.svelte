<script lang="ts">
	// Settings › Reader: first how the reader opens, each changed here as View ▾ and the reader's bar change it (the marks, the zoom new tabs open at, where the review copy stands); then the leader key, recorded from the next chord pressed, with every key that may follow it. The leader's button keeps one width whatever it says, and the way back to Ctrl-l, or why a chord cannot lead, has a place of its own beside it, so nothing moves under the pointer.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { chordOf, DEFAULT_LEADER, describe, DOCS, KEYS, onlyModifier, type Command, type DocsCommand } from '../leader';
	import { ui } from '../ui.svelte';
	import { docs } from '../words/docs';
	import { frame, VIEWS, type View } from '../words/frame';
	import { settings as words } from '../words/settings';
	import { percent } from '../zoom';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	const f = frame.settings;
	/** The zoom new tabs open at, the person's setting; null fits the width. */
	const opening = $derived(ui.zoomOf(null));
	let recording = $state(false);
	let said = $state('');
	const moved = $derived(describe(ui.leader) !== describe(DEFAULT_LEADER));

	/** Every command after the leader, by its key, named as its list names it. */
	const commands = (['jump', 'view', 'tree', 'settings', ...VIEWS, ...DOCS] as Command[]).map((c) => ({
		key: KEYS[c],
		name: c === 'jump' || c === 'settings' ? frame.leader[c] : c === 'view' || c === 'tree' ? words.commands[c] : (VIEWS as readonly Command[]).includes(c) ? frame.views[c as View].name : docs.bar.leader[c as DocsCommand]
	}));

	// capture, so a chord being recorded is never also taken as the leader, ⌘K or Escape that closes the window
	function key(e: KeyboardEvent): void {
		if (!recording) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		if (e.key === 'Escape') recording = false;
		if (e.key === 'Escape' || onlyModifier(e)) return;
		const c = chordOf(e);
		if (c === 'needs-modifier') said = f.needsModifier;
		else if (c === 'taken') said = f.taken;
		else {
			ui.setLeader(c);
			recording = false;
			said = '';
		}
	}
</script>

<svelte:window onkeydowncapture={key} />

<div class="card">
	<Row name={f.marks} what={f.marksHint}>
		<Seg label={f.marks} options={{ shown: [f.shown, words.marksHints[0]], hidden: [f.hidden, words.marksHints[1]] }} current={ui.marks ? 'shown' : 'hidden'} pick={(v) => ui.showMarks(v === 'shown')} />
	</Row>
	<Row name={f.zoom} what={f.zoomHint}>
		<Seg
			label={f.zoom}
			options={{ fit: [f.fit, words.zoomHints(percent(opening ?? 1))[0]], set: [percent(opening ?? 1), words.zoomHints(percent(opening ?? 1))[1]] }}
			current={opening === null ? 'fit' : 'set'}
			pick={(v) => ui.setZoom(v === 'fit' ? null : (opening ?? 1))}
		/>
	</Row>
	<Row name={f.beside} what={f.besideHint}>
		<Seg label={f.beside} options={{ alone: [f.alone, words.besideHints[0]], beside: [f.together, words.besideHints[1]] }} current={ui.beside ? 'beside' : 'alone'} pick={(v) => ui.setBeside(v === 'beside')} />
	</Row>
</div>
<div class="card">
	<Row name={f.leader} what={f.leaderHint} stack>
		<div class="leader">
			<button class="chord" class:recording aria-label={f.leader} use:hovercard={{ text: words.recordHint, delay: QUICK }} onclick={() => ((recording = true), (said = ''))}>{recording ? f.recording : describe(ui.leader)}</button>
			{#if said}
				<span class="said" role="alert">{said}</span>
			{:else}
				<button class="reset" class:spare={recording || !moved} disabled={recording || !moved} use:hovercard={{ text: words.resetHint, delay: QUICK }} onclick={() => ui.setLeader(DEFAULT_LEADER)}>{f.reset(describe(DEFAULT_LEADER))}</button>
			{/if}
		</div>
	</Row>
	<Row name={words.keys} what={words.keysWhat} stack>
		<ul class="keys">
			{#each commands as c (c.key)}<li><kbd>{c.key}</kbd><span>{c.name}</span></li>{/each}
		</ul>
	</Row>
</div>

<style>
	/* the button and the place beside it hold their size whatever they say, so nothing below moves and nothing appears under the pointer */
	.leader {
		display: flex;
		align-items: center;
		gap: 10px;
		height: 30px;
		margin-top: 10px;
	}
	.chord,
	.reset {
		height: 28px;
		padding: 0 10px;
		font: 12.5px var(--mono);
		color: var(--ink);
		background: var(--leaf);
		border: 1px solid var(--rule);
		border-radius: 6px;
		cursor: pointer;
	}
	.chord {
		flex: none;
		width: 168px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.chord.recording {
		font-family: var(--sans);
		color: var(--ink-soft);
		border-color: var(--link);
	}
	.reset {
		font-family: var(--sans);
		color: var(--ink-soft);
		background: none;
	}
	.reset.spare {
		visibility: hidden;
	}
	.said {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 12.5px;
		color: var(--state-incomplete);
	}
	.keys {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
		gap: 5px 16px;
		margin: 10px 0 0;
		padding: 0;
		list-style: none;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	.keys li {
		display: flex;
		align-items: baseline;
		gap: 8px;
	}
</style>
