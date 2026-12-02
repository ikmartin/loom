<script lang="ts">
	// The quilt's files in Docs' column, v0.1's tree: folders fold as `▾ name`, each level ruled down its left. The document, and a `.tex` file it reads, show the document, the latter where the PDF sets it; a Markdown or Org file opens as its page, and any other `.tex` file as its source; a PDF opens in the reader in its place; a notebook, spreadsheet or office document opens in its own application on a click, never by itself; any other file is listed and opens nowhere yet. Which folders are open is the person's, kept per quilt in this browser: those holding the document start open.
	import { openInApp, type Listing } from './api';
	import { ancestors, tree, type Folder, type Row } from './tree';
	import { keep, kept, ui } from './ui.svelte';
	import { docs as words } from './words/docs';

	let { listing }: { listing: Listing } = $props();
	const KEY = 'loom.tree';
	const root = $derived(tree(listing.files));
	const starts = $derived(new Set(listing.document ? ancestors(listing.document) : []));
	const current = $derived(ui.opened ?? ui.source ?? listing.document);
	let toggled = $state<Record<string, boolean>>({});
	let refused = $state('');

	$effect(() => {
		try {
			toggled = (JSON.parse(kept(KEY) ?? '{}') as Record<string, Record<string, boolean>>)[listing.quilt] ?? {};
		} catch {
			toggled = {};
		}
	});

	const open = (path: string) => toggled[path] ?? starts.has(path);

	function toggle(path: string): void {
		toggled = { ...toggled, [path]: !open(path) };
		try {
			const all = JSON.parse(kept(KEY) ?? '{}') as Record<string, Record<string, boolean>>;
			keep(KEY, JSON.stringify({ ...all, [listing.quilt]: toggled }));
		} catch {
			keep(KEY, JSON.stringify({ [listing.quilt]: toggled }));
		}
	}

	async function choose(row: Row): Promise<void> {
		refused = '';
		if (row.opens === 'document') {
			ui.open(null);
			ui.source = row.path === listing.document ? null : row.path;
		} else if (row.opens === 'markup' || row.opens === 'source' || row.opens === 'pdf') ui.open(row.path);
		else if (row.opens === 'app') {
			const no = await openInApp(row.path);
			if (no) refused = words.tree.refused(row.name, no);
		}
	}
</script>

{#snippet level(f: Folder)}
	{#each f.folders as sub (sub.path)}
		<li>
			<button class="fold" aria-expanded={open(sub.path)} onclick={() => toggle(sub.path)}>{open(sub.path) ? '▾' : '▸'} {sub.name}</button>
			{#if open(sub.path)}<ul class="level">{@render level(sub)}</ul>{/if}
		</li>
	{/each}
	{#each f.files as row (row.path)}
		<li>
			{#if row.opens}
				<button
					class="file"
					class:document={row.path === listing.document}
					class:here={row.path === current}
					aria-current={row.path === current ? 'page' : undefined}
					data-opens={row.opens}
					title={row.opens === 'app' ? words.tree.inApp : undefined}
					onclick={() => choose(row)}>{row.name}{#if row.opens === 'app'}<span class="away" aria-hidden="true">↗</span>{/if}</button
				>
			{:else}
				<span class="file inert">{row.name}</span>
			{/if}
		</li>
	{/each}
{/snippet}

<section class="files" aria-label={words.tree.head}>
	<h2>{words.tree.head}</h2>
	<ul class="tree">{@render level(root)}</ul>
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
		padding: 3px 2px 2px 4px;
		font-size: 12px;
		font-weight: 500;
		border-bottom: 1px solid var(--rule);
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
		line-height: 1.4;
		padding: 1px 0;
	}
	button {
		all: unset;
		box-sizing: border-box;
		display: block;
		max-width: 100%;
		overflow-wrap: anywhere;
		cursor: pointer;
	}
	button:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 1px;
		border-radius: 2px;
	}
	.fold,
	.file {
		color: var(--ink-soft);
	}
	.fold:hover,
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
		display: block;
		color: var(--ink-faint);
		cursor: default;
		overflow-wrap: anywhere;
	}
	.away {
		margin-left: 4px;
		color: var(--ink-faint);
		opacity: 0;
	}
	.file:hover .away,
	.file:focus-visible .away {
		opacity: 1;
	}
	.refused {
		margin: 4px 4px 0;
		font-size: 11.5px;
		color: var(--state-incomplete);
	}
</style>
