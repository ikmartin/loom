<script lang="ts">
	// The quilt's files in Docs' column, v0.1's tree: folders fold as `▾ name`, each level ruled down its left; one with nothing to open has no `▾` and says beside its name that it is empty, or that nothing in it is shown. A `.tex` file that begins a document opens as its PDF; one a document reads, where that PDF sets it, in the document the person has open or the only one that reads it, and else as its source; a Markdown or Org file opens as its page, an HTML file running, and any other `.tex` file as its source; a PDF opens in the reader; each in a tab of its own; a notebook, spreadsheet or office document opens in its own application on a click, never by itself; an image opens as itself, and any other file as its source, where it is text: loom serve says which are not (`unshown`) of the folders open, so that the list of files waits on reading none, and those are greyed, their hover card saying why. Which folders are open, and whether the tree is, is the person's, kept per quilt in this browser: the tree starts open, and so do the folders holding a document. `Files` over it folds it; folded, it counts the files, and the pointer on it, or the keyboard's focus, draws the tree down a little to show its first row's top edge. At each row's end, v0.1's AI mark says whether agents may write it: struck through where `quilt.toml` keeps them out, and shown only under the pointer where it does not; a click on it keeps them out or lets them back, written at once with Claude Code's permission file, where the entry keeping them out names nothing else. Its hover card says which. Every row is one line of one height; a name too long for the column is cut, its hover card giving it whole.
	import { openOutside, unshown, type Listing, type Mark } from './api';
	import { tick } from 'svelte';
	import { hovercard, hovercards, QUICK } from './hovercards.svelte';
	import { shared } from './quilt.svelte';
	import { ancestors, tree, type Folder, type Row } from './tree';
	import { ui } from './ui.svelte';
	import { docs as words } from './words/docs';

	let { listing }: { listing: Listing } = $props();
	const root = $derived(tree(listing.files, listing.folders));
	const starts = $derived(new Set(listing.files.filter((f) => f.opens === 'document').flatMap((f) => ancestors(f.path))));
	const current = $derived(ui.tab ? (ui.tab.source ?? ui.tab.path) : null);
	const marks = $derived<Record<string, Mark>>(shared.denied ?? listing.denied ?? {});
	let refused = $state('');

	const open = (path: string) => ui.tree[path] ?? starts.has(path);
	const toggle = (path: string) => ui.turn(path, !open(path));
	/** The folders open in `f`, itself among them, with a file whose content says whether it opens; and the files loom serve said do not. */
	const within = (f: Folder): string[] => [...(f.files.some((r) => r.opens === 'text') ? [f.path] : []), ...f.folders.filter((s) => open(s.path)).flatMap(within)];
	const asked = $derived(ui.files ? within(root) : []);
	let binary = $state.raw(new Set<string>());
	$effect(() => {
		if (!asked.length) return;
		let gone = false;
		void unshown(asked).then((got) => !gone && (binary = new Set(got)));
		return () => (gone = true);
	});
	const first = $derived({ ...root, folders: root.folders.slice(0, 1), files: root.folders.length ? [] : root.files.slice(0, 1) });

	/** Whether a row's name is cut short, so its hover card gives it whole. */
	function cut(row: HTMLElement): boolean {
		const name = row.querySelector('.name') ?? row;
		return name.scrollWidth > name.clientWidth;
	}

	/** What a row's mark says under the pointer. */
	function hint(m: Mark | undefined, name: string, folder: boolean): string {
		if (!m) return words.tree.agentsMay(name, folder);
		if (m.partial) return words.tree.agentsPartly(name, m.partial);
		if (m.always) return words.tree.always;
		return m.own ? words.tree.agentsMayNot(name, folder) : words.tree.keptBy(name, m.by);
	}

	/** Keep agents out of `path` or let them back, then show its mark's card again, in its new words, while the pointer is still on it. */
	async function flip(mark: HTMLElement, path: string, folder: boolean): Promise<void> {
		await shared.toggle(path, folder);
		await tick();
		if (mark.isConnected && mark.matches(':hover')) hovercards.arm(mark, mark.getAttribute('aria-description') ?? '', 'beside', 0);
	}

	async function choose(row: Row): Promise<void> {
		refused = '';
		if (row.opens !== 'app') return ui.choose(row);
		const no = await openOutside(row.path);
		if (no) refused = words.tree.refused(row.name, no);
	}
</script>

{#snippet agents(path: string, name: string, folder: boolean)}
	{@const m = marks[path]}
	{@const toggles = !m || m.own}
	<button
		class="ai"
		class:off={!!m && !m.partial}
		class:part={!!m?.partial}
		class:fixed={!toggles}
		aria-label={words.tree.mark}
		aria-pressed={m?.partial ? 'mixed' : !!m}
		aria-disabled={!toggles}
		data-path={path}
		use:hovercard={{ text: hint(m, name, folder), place: 'beside', delay: QUICK }}
		onclick={(e) => toggles && void flip(e.currentTarget, path, folder)}><span>{words.tree.glyph}</span></button
	>
{/snippet}

{#snippet level(f: Folder)}
	{#each f.folders as sub (sub.path)}
		<li>
			<div class="row">
				{#if sub.folders.length || sub.files.length}
					<button class="fold" aria-expanded={open(sub.path)} use:hovercard={{ text: sub.name, place: 'beside', delay: QUICK, when: cut }} onclick={() => toggle(sub.path)}>{open(sub.path) ? '▾' : '▸'} {sub.name}</button>
				{:else}
					<span class="fold bare" use:hovercard={{ text: sub.empty ? sub.name : words.tree.unshown(sub.name), place: 'beside', delay: QUICK, when: (el) => !sub.empty || cut(el) }}
						><span class="name"><span class="blank" aria-hidden="true">▸</span> {sub.name}</span><span class="none">{sub.empty ? words.tree.empty : words.tree.nothingShown}</span></span
					>
				{/if}
				{@render agents(sub.path, sub.name, true)}
			</div>
			{#if open(sub.path)}<ul class="level">{@render level(sub)}</ul>{/if}
		</li>
	{/each}
	{#each f.files as row (row.path)}
		<li class="row">
			{#if !binary.has(row.path)}
				<button
					class="file"
					class:document={row.opens === 'document'}
					class:here={row.path === current}
					aria-current={row.path === current ? 'page' : undefined}
					data-opens={row.opens}
					use:hovercard={{ text: row.opens === 'app' ? words.tree.inApp(row.name) : row.name, place: 'beside', delay: QUICK, when: (el) => row.opens === 'app' || cut(el) }}
					onclick={() => choose(row)}><span class="name">{row.name}</span>{#if row.opens === 'app'}<span class="away" aria-hidden="true">↗</span>{/if}</button
				>
			{:else}
				<span class="file inert" use:hovercard={{ text: words.tree.notText(row.name), place: 'beside', delay: QUICK }}><span class="name">{row.name}</span></span>
			{/if}
			{@render agents(row.path, row.name, false)}
		</li>
	{/each}
{/snippet}

<section class="files" aria-label={words.tree.head}>
	<h2>
		<button aria-expanded={ui.files} use:hovercard={{ text: ui.files ? words.tree.fold : words.tree.unfold, place: 'beside', delay: QUICK }} onclick={() => ui.turn('', !ui.files)}
			>{words.tree.head}{#if !ui.files}<span class="count">{listing.files.length}</span>{/if}</button
		>
	</h2>
	{#if ui.files}
		<ul class="tree">{@render level(root)}</ul>
	{:else}
		<!-- a hint for the eye, whose click does what the head's does -->
		<div class="drawer" role="presentation" onclick={() => ui.turn('', !ui.files)}>
			<ul class="tree" aria-hidden="true" inert>{@render level(first)}</ul>
		</div>
	{/if}
	{#if refused}<p class="refused" role="status">{refused}</p>{/if}
</section>

<style>
	.files {
		min-height: 0;
		overflow: auto;
		margin-right: -5px;
		padding-right: 5px;
	}
	h2 {
		margin: 0 0 4px;
		font-size: 12px;
		font-weight: 500;
		border-bottom: 1px solid var(--rule);
	}
	h2 button {
		display: flex;
		align-items: center;
		justify-content: space-between;
		width: 100%;
		padding: 3px 2px 2px 4px;
	}
	.count {
		margin-right: 6px;
		font-size: 11px;
		font-weight: 400;
		font-variant-numeric: tabular-nums;
		color: var(--ink-faint);
	}
	/* under the folded head: shut, and drawn down 12 px under the pointer or the keyboard's focus; it reaches up over the head's margin, so the pointer crosses no gap between the two */
	.drawer {
		height: 4px;
		margin-top: -4px;
		padding-top: 4px;
		overflow: hidden;
		cursor: pointer;
		transition: height 180ms ease;
		mask-image: linear-gradient(to bottom, #000 45%, transparent);
	}
	h2:hover + .drawer,
	h2:has(:focus-visible) + .drawer,
	.drawer:hover {
		height: 16px;
	}
	@media (prefers-reduced-motion: reduce) {
		.drawer {
			transition: none;
		}
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.tree {
		padding: 0 2px 6px 4px;
	}
	.level {
		margin-left: 0.55rem;
		padding-left: 0.5rem;
		border-left: 1px solid var(--rule);
	}
	li {
		font-size: 12px;
		line-height: 20px;
	}
	/* a row, 20 px: its name on one line, then the mark's target at its end, 28 px wide and as tall as the row */
	.row {
		display: flex;
		height: 20px;
	}
	.row > .fold,
	.row > .file {
		flex: 1;
		min-width: 0;
	}
	button {
		all: unset;
		box-sizing: border-box;
		display: block;
		cursor: pointer;
	}
	button:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 1px;
		border-radius: 2px;
	}
	/* within the head, as the column cuts what leaves it */
	h2 button:focus-visible {
		outline-offset: -2px;
	}
	.fold,
	.file {
		color: var(--ink-soft);
	}
	.fold,
	.name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.bare,
	.file {
		display: flex;
	}
	.blank {
		visibility: hidden;
	}
	.none {
		flex: none;
		margin: 0 4px;
		font-style: italic;
		color: var(--ink-faint);
	}
	button.fold:hover,
	.file:hover {
		color: var(--ink);
	}
	.file.document {
		color: var(--link);
	}
	.file.here {
		color: var(--ink);
		font-weight: 600;
	}
	.file.inert {
		color: var(--ink-faint);
		cursor: default;
	}
	.away {
		flex: none;
		margin-left: 4px;
		color: var(--ink-faint);
		opacity: 0;
	}
	.file:hover .away,
	.file:focus-visible .away {
		opacity: 1;
	}
	/* the AI mark: shown where agents may not write, struck through, and elsewhere only under the pointer; its glyph about 16 px */
	.ai {
		flex: none;
		display: grid;
		place-items: center;
		width: 28px;
		height: 20px;
		border-radius: 6px;
		opacity: 0;
	}
	.row:hover > .ai,
	.ai:focus-visible,
	.ai.off,
	.ai.part {
		opacity: 1;
	}
	.ai:not(.fixed):hover {
		background: var(--neutral-wash);
	}
	.ai.fixed {
		cursor: default;
	}
	.ai span {
		width: 16px;
		font-family: var(--sans);
		font-size: 10.5px;
		font-weight: 600;
		line-height: 14px;
		letter-spacing: 0.02em;
		text-align: center;
		color: var(--ink-faint);
	}
	.ai.off span {
		color: var(--ink-soft);
		background: linear-gradient(to top right, transparent calc(50% - 0.7px), currentColor calc(50% - 0.7px), currentColor calc(50% + 0.7px), transparent calc(50% + 0.7px)) center / 80% 90% no-repeat;
	}
	/* a folder agents may write that holds what they may not: faint, the full mark's stroke drawn only its first half, from the top left to the middle */
	.ai.part span {
		color: var(--ink-faint);
		background: linear-gradient(to top right, transparent calc(50% - 0.7px), currentColor calc(50% - 0.7px), currentColor calc(50% + 0.7px), transparent calc(50% + 0.7px)) 16.7% 9.1% / 40% 45% no-repeat;
	}
	.ai.off.fixed span {
		color: var(--ink-faint);
	}
	.refused {
		margin: 4px 4px 0;
		font-size: 11.5px;
		color: var(--state-incomplete);
	}
</style>
