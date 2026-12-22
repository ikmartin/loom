<script module lang="ts">
	import type { Section } from '../words/settings';

	/** The section last open, which the window opens on again during this visit. */
	let last: Section = 'profile';
</script>

<script lang="ts">
	// Settings, v0.1's window over the page: its sections down the left under their group, Loom's then the Quilt's, each name with a hover card, and the open section's page, its title and, under it, where its settings are kept. Escape, a click outside it or its × closes it. Every setting is changed at once and saved as it is made: Loom's in the person's own file (`mine.svelte.ts`), the Quilt's in its `quilt.toml` (`quilt.svelte.ts`); what loom passed over in that file, or a change it did not write, is said above the page. In a narrow window the sections are a row above the page, wrapping, so every one stays in reach.
	import { onMount } from 'svelte';
	import { restartServer, type Listing, type State } from '../api';
	import { hovercard, hovercards, QUICK } from '../hovercards.svelte';
	import Icon from '../Icon.svelte';
	import { mine } from '../mine.svelte';
	import { shared } from '../quilt.svelte';
	import { arrives, ui } from '../ui.svelte';
	import { QUILT_SECTIONS, SECTIONS, settings as words } from '../words/settings';
	import Agents from './Agents.svelte';
	import Appearance from './Appearance.svelte';
	import Documents from './Documents.svelte';
	import Files from './Files.svelte';
	import GitHub from './GitHub.svelte';
	import Library from './Library.svelte';
	import Notes from './Notes.svelte';
	import Profile from './Profile.svelte';
	import Reader from './Reader.svelte';
	import Updates from './Updates.svelte';
	import Variants from './Variants.svelte';
	import Web from './Web.svelte';

	let { listing = null, now = null }: { listing?: Listing | null; now?: State | null } = $props();

	/** Each section's glyph, stroked on a 24-unit square: a person, a sun, a folder, an open book, books on a shelf, a note with its lines; a page, v0.1's agent, and a highlighted line. */
	const ICONS: Record<Section, string> = {
		updates: 'M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
		github: 'M6 8v8m3 2a3 3 0 1 1-6 0a3 3 0 1 1 6 0M9 5a3 3 0 1 1-6 0a3 3 0 1 1 6 0M21 5a3 3 0 1 1-6 0a3 3 0 1 1 6 0M18 8c0 7-12 2-12 7',
		profile: 'M12 4a4 4 0 1 0 0 8a4 4 0 1 0 0-8M4 21a8 8 0 0 1 16 0',
		appearance: 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
		files: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
		reader: 'M2 5h6a4 4 0 0 1 4 4v11a3 3 0 0 0-3-3H2zM22 5h-6a4 4 0 0 0-4 4v11a3 3 0 0 1 3-3h7z',
		library: 'M4 4h4v16H4zM10 4h4v16h-4zM15.5 5.2l3.8-1 4 15.4-3.8 1zM2 20h20',
		widgets: 'M4 5h16v14H4zM4 9h16M7 7h.01M10 7h.01',
		notes: 'M5 3h10l4 4v14H5zM9 10h6M9 14h6M9 18h3',
		documents: 'M7 3h7l5 5v13H7zM14 3v5h5',
		agents: 'M7 7h10a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-6a3 3 0 0 1 3-3M12 3v4M9 13h.01M15 13h.01',
		variants: 'M4 6h16M4 12h10M4 18h16M16 10h4v4h-4z'
	};

	/** The tables of the file each section shows, whose problems it says. */
	const TABLES: Record<Section, string> = { updates: '', github: '', profile: 'author', appearance: 'appearance', files: 'files', reader: 'reader', library: 'library', widgets: 'library', notes: 'notes', documents: 'tex viewer', agents: 'agents', variants: 'variants' };

	let shown = $state<Section>(last);
	const guest = $derived(now?.account?.owner === false);
	const personal = $derived(SECTIONS.filter((s) => s === 'updates' ? !guest && !!now?.release : !guest || s === 'profile' || s === 'reader' || s === 'appearance'));
	const sections = $derived(guest ? [] : QUILT_SECTIONS.filter((s) => s !== 'github' || now?.history));
	$effect(() => { if (![...personal, ...sections].includes(shown)) shown = 'profile'; });
	const quilt = $derived((QUILT_SECTIONS as readonly Section[]).includes(shown));
	// Notes and Web connections hold a quilt setting beside the person's own, so each says the quilt file's problems with its table too
	const problems = $derived([...(quilt ? shared.problems : mine.problems).filter((p) => !p.table || TABLES[shown].split(' ').includes(p.table)), ...(shown === 'notes' || shown === 'widgets' ? shared.problems.filter((p) => p.table === shown) : [])]);
	const refused = $derived(quilt ? shared.refused : mine.refused);
	let box = $state<HTMLElement>();
	let width = $state(globalThis.innerWidth ?? 1440);
	/** Where a section name's hover card stands: beside the column of names, or below a name where they are a row. */
	const place = $derived(width > 720 ? 'beside' : 'below');

	$effect(() => {
		last = shown;
	});
	// the window takes the focus, and gives it back to what had it once the frame is no longer inert, without that one's hover card; once, untracked, since the blur it causes runs the hover cards' handlers
	onMount(() => {
		const before = document.activeElement as HTMLElement | null;
		box?.focus();
		void shared.load();
		return () => queueMicrotask(() => (before?.focus(), hovercards.disarm()));
	});

	let confirming = $state('');
	let restarting = $state(false);
	let failure = $state('');
	function close() {
		if (!restarting) ui.settings = false;
	}

	async function restart() {
		if (restarting || !now?.restartable || !now.run || confirming !== now.run) return;
		confirming = '';
		restarting = true;
		ui.remember();
		const result = await restartServer(now.quilt, now.run);
		if (typeof result === 'string') {
			failure = words.restart[result];
			restarting = false;
			return;
		}
		if (!ui.parent) arrives(result.run);
		location.reload();
	}
</script>

<svelte:window bind:innerWidth={width} onkeydown={(e) => e.key === 'Escape' && close()} />

{#snippet section(s: Section)}
	<button class:on={shown === s} aria-current={shown === s ? 'page' : undefined} use:hovercard={{ text: words.sections[s].hint, place, delay: QUICK }} onclick={() => (shown = s)}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[s]} /></svg>{words.sections[s].name}
	</button>
{/snippet}

<div class="backdrop" role="presentation" onpointerdown={close}></div>
<div class="win" role="dialog" aria-modal="true" aria-label={words.title} tabindex="-1" bind:this={box}>
	<nav aria-label={words.title} inert={restarting}>
		<h2>{words.title}</h2>
		<div class="group" use:hovercard={{ text: words.loomHint, place, delay: QUICK }}>{words.loom}</div>
		{#each personal as s (s)}{@render section(s)}{/each}
		{#if sections.length}
		<div class="group" use:hovercard={{ text: words.quiltHint, place, delay: QUICK }}>{words.quilt}</div>
		{#each sections as s (s)}{@render section(s)}{/each}
		{/if}
	</nav>
	<section class="main" aria-label={words.sections[shown].name}>
		<header>
			<div>
				<h2>{words.sections[shown].name}</h2>
				<p class="where">{shown === 'updates' ? words.updates.where : shown === 'profile' && now?.account ? words.signedIn : shown === 'github' ? words.github.where : quilt ? words.whereQuilt(shared.where) : words.where(mine.where || '~/.config/loom/config.toml')}</p>
			</div>
			<button class="icon-button" disabled={restarting} aria-label={words.close} use:hovercard={{ text: words.closeHint, delay: QUICK }} onclick={close}><Icon name="close" /></button>
		</header>
		<div class="body" inert={restarting}>
			{#if shown === 'updates' && now?.release && !guest}<Updates release={now.release} />{:else if shown === 'github' && now?.history}<GitHub />{:else}
			{#if refused}<p class="note refused" role="alert">{refused}</p>{/if}
			{#if problems.length}
				<div class="note" role="note">{words.problems}<ul>{#each problems as p (p.said)}<li>{p.said}</li>{/each}</ul></div>
			{/if}
			{#if shown === 'profile' && now?.account}
				<div class="card identity">
					<strong>{now.account.name}</strong>
					<span>{now.account.owner ? words.owner : words.coauthor}</span>
				</div>
			{:else if shown === 'profile'}<Profile />{:else if shown === 'appearance'}<Appearance />{:else if shown === 'files'}<Files />{:else if shown === 'reader'}<Reader />{:else if shown === 'library'}<Library />{:else if shown === 'widgets'}<Web />{:else if shown === 'notes'}<Notes />{:else if shown === 'documents'}<Documents {listing} />{:else if shown === 'variants'}<Variants />{:else}<Agents />{/if}
			{/if}
		</div>
		{#if restarting || (now?.restartable && now.run)}
			<footer>
				{#if restarting}
					<span role="status">{words.restart.waiting}</span>
				{:else if confirming && confirming === now?.run}
					<span role="alert">{words.restart.warning}</span>
					<button onclick={() => (confirming = '')}>{words.restart.cancel}</button>
					<button class="confirm" onclick={restart}>{words.restart.confirm}</button>
				{:else}
					{#if failure}<span role="alert">{failure}</span>{/if}
					<button use:hovercard={{ text: words.restart.hint, delay: QUICK }} onclick={() => { failure = ''; confirming = now?.run ?? ''; }}>
						<Icon name="again" />{words.restart.button}
					</button>
				{/if}
			</footer>
		{/if}
	</section>
</div>

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		z-index: 84;
		background: rgb(0 0 0 / 18%);
	}
	/* the window: a column of sections beside the open one's page */
	.win {
		position: fixed;
		top: 50%;
		left: 50%;
		z-index: 85;
		transform: translate(-50%, -50%);
		display: grid;
		grid-template-columns: 208px minmax(0, 1fr);
		width: min(900px, calc(100vw - 2 * var(--gap)));
		height: min(640px, calc(100dvh - 2 * var(--gap)));
		overflow: hidden;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
		outline: none;
	}
	nav {
		padding: 16px 10px;
		overflow-y: auto;
		background: var(--leaf);
		border-right: 1px solid var(--rule);
	}
	nav h2 {
		margin: 2px 8px 12px;
		font-size: 15px;
		font-weight: 600;
	}
	.group {
		margin: 14px 10px 4px;
		font-size: 10.5px;
		font-weight: 600;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--ink-faint);
	}
	nav button {
		display: flex;
		align-items: center;
		gap: 9px;
		width: 100%;
		min-height: 30px;
		padding: 6px 10px;
		font: inherit;
		font-size: 13.5px;
		text-align: left;
		color: var(--ink-soft);
		background: none;
		border: 0;
		border-radius: 8px;
		cursor: pointer;
	}
	nav button:hover {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	nav button.on {
		color: var(--ink);
		font-weight: 500;
		background: var(--sheet);
		box-shadow: 0 0 0 1px var(--rule);
	}
	nav svg {
		flex: none;
		width: 16px;
		height: 16px;
		fill: none;
		stroke: currentColor;
		stroke-width: 1.6;
		stroke-linecap: round;
		stroke-linejoin: round;
	}
	.main {
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
	}
	header {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 12px;
		padding: 22px 20px 10px 28px;
	}
	header h2 {
		margin: 0;
		font-size: 19px;
		font-weight: 600;
	}
	.where {
		margin: 4px 0 0;
		font-size: 12px;
		color: var(--ink-faint);
	}
	.body {
		flex: 1;
		overflow-y: auto;
		padding: 4px 28px 28px;
	}
	.identity {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 16px;
		font-size: 14px;
	}
	.identity span {
		color: var(--ink-soft);
		background: var(--leaf);
		padding: 4px 10px;
		border-radius: 10px;
		font-size: 12px;
	}
	footer {
		display: flex;
		align-items: center;
		justify-content: flex-end;
		flex-wrap: wrap;
		gap: 8px;
		padding: 10px 16px;
		border-top: 1px solid var(--rule);
		color: var(--ink-soft);
		font-size: 13px;
	}
	footer span {
		flex: 1 1 16rem;
		line-height: 1.4;
	}
	footer button {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 6px 10px;
		font: inherit;
		color: inherit;
		background: none;
		border: 1px solid var(--rule);
		border-radius: 8px;
		cursor: pointer;
	}
	footer button:hover {
		background: var(--neutral-wash);
		color: var(--ink);
	}
	footer .confirm {
		color: var(--state-incomplete);
		background: var(--state-incomplete-wash);
	}
	.note {
		margin: 12px 0;
		padding: 10px 12px;
		font-size: 12.5px;
		line-height: 1.45;
		color: var(--ink-soft);
		background: var(--leaf);
		border-radius: 10px;
	}
	.note ul {
		margin: 4px 0 0;
		padding-left: 18px;
	}
	.note.refused {
		color: var(--state-incomplete);
		background: var(--state-incomplete-wash);
	}
	/* what every page is made of: cards of rows, and a text field */
	.body :global(.card) {
		margin: 14px 0;
		border: 1px solid var(--rule);
		border-radius: 12px;
	}
	.body :global(input.text) {
		width: 15rem;
		max-width: 100%;
		padding: 6px 10px;
		font: inherit;
		font-size: 13px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: 8px;
	}
	/* a narrow window: the sections in a row above the page */
	@media (max-width: 720px) {
		.win {
			grid-template-columns: minmax(0, 1fr);
			grid-template-rows: auto minmax(0, 1fr);
		}
		nav {
			display: flex;
			align-items: center;
			gap: 4px;
			flex-wrap: wrap;
			padding: 8px;
			border-right: 0;
			border-bottom: 1px solid var(--rule);
		}
		nav h2 {
			display: none;
		}
		/* each group's name stands before its sections in the row */
		.group {
			flex: none;
			margin: 0 2px 0 8px;
		}
		nav button {
			flex: none;
			width: auto;
			white-space: nowrap;
		}
		header {
			padding: 14px 12px 6px 16px;
		}
		.body {
			padding: 4px 16px 20px;
		}
	}
</style>
