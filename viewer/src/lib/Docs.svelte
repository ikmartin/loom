<script lang="ts">
	// Docs' pane: the quilt's document as its PDF, followed as `loom serve` compiles it, each result TeX reported outlined on it; a new PDF replaces the old at the same place, a save that did not compile shows TeX's message under the last good PDF, and ⌘K goes to a result. A file chosen in the file tree opens over the document, which keeps its place beneath until the file is closed: a PDF in the same reader, a Markdown or Org file as its page. The view menu, or the leader's v, switches the document or a note between Rendered (the PDF, the page) and Verbatim (its source) at the same place: a note's by the line each block begins on, the PDF's through SyncTeX, which may show the source of a .tex file the document reads.
	import { onMount, tick, untrack } from 'svelte';
	import { fileUrl, openInApp, pdfAt, report, sourceAt, type Listing, type Page as Rendered, type Result, type State } from './api';
	import { describe } from './leader';
	import Jump from './Jump.svelte';
	import Page from './Page.svelte';
	import type { PdfPages } from './pdf';
	import Source from './Source.svelte';
	import { statusOf, stoppedAt } from './status';
	import { ui } from './ui.svelte';
	import ViewMenu from './ViewMenu.svelte';
	import { docs as words } from './words/docs';

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	let shown = $state<number | null>(null);
	let results = $state<Result[]>([]);
	let pages = $state.raw<PdfPages | null>(null);
	let reader = $state.raw<typeof PdfPages | null>(null);
	let unreadable = $state(false);
	let unrendered = $state<Rendered | null>(null);
	let pageView = $state<Page>();
	let sourceView = $state<Source>();
	let scroller: HTMLDivElement;
	let layer: HTMLDivElement;
	let asked: number | null = null;
	const status = $derived(statusOf(now, shown !== null));
	const failed = $derived(now?.last && !now.last.ok ? now.last : null);
	/** What is on screen: the document, no document at all, or a PDF, a note or a `.tex` file opened over it. */
	const kind = $derived(
		ui.opened === null
			? now === null || now.document
				? 'document'
				: 'none'
			: /\.pdf$/i.test(ui.opened)
				? 'pdf'
				: /\.tex$/i.test(ui.opened)
					? 'source'
					: 'markup'
	);
	const verbatim = $derived(kind === 'source' || (kind === 'markup' && (ui.verbatim || !!unrendered)) || (kind === 'document' && ui.verbatim));
	const sourceFile = $derived(kind === 'document' ? (ui.source ?? now?.document ?? null) : ui.opened);

	$effect(() => {
		ui.forms = kind === 'document' ? 'pdf' : kind === 'markup' && !unrendered ? 'page' : null;
	});

	// a note that does not render says why; another note is asked afresh
	$effect(() => {
		void ui.opened;
		unrendered = null;
	});

	// a .tex file the document reads, chosen in the file tree, is shown where the PDF sets its first line
	$effect(() => {
		const file = ui.source;
		if (!file || untrack(() => ui.verbatim || ui.opened !== null)) return;
		void pdfAt(file, 1).then((at) => at && !ui.verbatim && pages?.goTo(at.page, at.y));
	});

	/** Switch between Rendered and Verbatim at the same place: a note by its lines, the document through SyncTeX. */
	async function toggle(to = !ui.verbatim): Promise<void> {
		if (to === ui.verbatim || !ui.forms) return;
		const document = now?.document;
		if (kind === 'document' && document) {
			if (to) {
				const here = pages?.here();
				const at = here ? await sourceAt(here.page, here.y) : null;
				ui.source = at && at.file !== document ? at.file : null;
				ui.verbatim = true;
				await tick();
				sourceView?.show(at?.line ?? 1);
			} else {
				const line = sourceView?.top() ?? 1;
				const file = ui.source ?? document;
				ui.verbatim = false;
				const at = await pdfAt(file, Math.round(line));
				if (at) pages?.goTo(at.page, at.y);
			}
		} else if (kind === 'markup') {
			const line = (ui.verbatim ? sourceView : pageView)?.top() ?? 1;
			ui.verbatim = to;
			await tick();
			(to ? sourceView : pageView)?.show(line);
		}
	}

	/** Open a file a note links to, as the file tree would. */
	function follow(path: string, anchor: string | null): void {
		const opens = listing?.files.find((f) => f.path === path)?.opens;
		if (opens === 'markup' || opens === 'source' || opens === 'pdf') ui.open(path, anchor);
		else if (opens === 'document') {
			ui.open(null);
			ui.source = path === listing?.document ? null : path;
		} else if (opens === 'app') void openInApp(path);
	}

	onMount(() => {
		ui.toggle = (to) => void toggle(to);
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			reader = PdfPages;
			pages = new PdfPages(scroller, (version, outlined) => {
				shown = version;
				results = outlined?.results ?? [];
			});
		});
		return () => {
			gone = true;
			pages?.destroy();
		};
	});

	// each new PDF of the document, asked for once with its report; a server started again numbers its PDFs afresh, and one refused as replaced is asked for again with the next state
	$effect(() => {
		const v = now?.pdf ?? null;
		if (!connected) asked = null;
		if (!pages || !connected || v === null || v === asked) return;
		asked = v;
		pages.show(`/api/pdf?v=${v}`, v, report(v)).catch(() => {
			if (asked === v) asked = null;
		});
	});

	// a PDF of the quilt over the document, each in a reader of its own, so it opens at its first page
	$effect(() => {
		const path = ui.opened;
		unreadable = false;
		if (!reader || !path || kind !== 'pdf') return;
		const file = new reader(layer);
		file.show(fileUrl(path), 1).catch(() => {
			if (ui.opened === path) unreadable = true;
		});
		return () => {
			file.destroy();
			layer.replaceChildren();
		};
	});
</script>

<div class="docs">
	<header>
		<span class="name">{(kind === 'document' && verbatim ? sourceFile : (ui.opened ?? now?.document)) ?? ''}</span>
		{#if kind === 'document'}<span class="status" data-tone={status.tone}>{status.words}</span>{/if}
		{#if kind === 'document' || kind === 'markup' || kind === 'source'}
			<ViewMenu
				{verbatim}
				rendered={kind === 'source' ? words.view.sourceOnly : unrendered ? words.page.noEmacs : ''}
				keys={`${describe(ui.leader)} v`}
				onchoose={(v) => void toggle(v)}
			/>
		{/if}
		{#if ui.opened}
			<button class="icon-button" title={words.pane.close(ui.opened)} aria-label={words.pane.close(ui.opened)} onclick={() => ui.open(null)}>×</button>
		{/if}
	</header>
	{#if kind === 'markup' && unrendered}
		<p class="unrendered" role="note">{unrendered.why === 'failed' ? words.page.failed(unrendered.message) : words.page.noEmacs}</p>
	{/if}
	<div class="view">
		<div class="reader pages" class:under={kind !== 'document' || verbatim} bind:this={scroller}></div>
		<div class="reader file" class:under={kind !== 'pdf'} data-file={kind === 'pdf' ? ui.opened : ''} bind:this={layer}></div>
		{#if kind === 'markup' && ui.opened}
			{#key ui.opened}
				<div class="text" class:under={verbatim}>
					<Page
						bind:this={pageView}
						path={ui.opened}
						version={now?.pages ?? 0}
						anchor={ui.anchor}
						onread={(p) => (unrendered = p && p.html === null ? p : null)}
						onfollow={follow}
					/>
				</div>
			{/key}
		{/if}
		{#if verbatim && sourceFile}
			{#key sourceFile}
				<div class="text"><Source bind:this={sourceView} path={sourceFile} version={now?.pages ?? 0} /></div>
			{/key}
		{/if}
		{#if kind === 'pdf' && unreadable}
			<p class="waiting">{words.pane.unreadable}</p>
		{:else if kind === 'none'}
			<p class="waiting">{words.page.noDocument}</p>
		{:else if kind === 'document' && !verbatim && shown === null && !failed}
			<p class="waiting">{status.words || words.pane.opening}</p>
		{/if}
		{#if ui.jumping}
			<Jump
				{results}
				onjump={(r) => {
					ui.jumping = false;
					ui.open(null);
					ui.verbatim = false;
					pages?.reveal(r.id);
				}}
				onclose={() => (ui.jumping = false)}
			/>
		{/if}
	</div>
	{#if failed && !ui.opened}
		<section class="failed" aria-label={words.pane.error}>
			{#if failed.file}<h2>{stoppedAt(failed.file, failed.line)}</h2>{/if}
			<pre>{failed.message}</pre>
		</section>
	{/if}
</div>

<style>
	.docs {
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	header {
		display: flex;
		align-items: center;
		gap: var(--gap-tight);
		height: 36px;
		padding: 0 var(--gap) 0 var(--gap-wide);
		border-bottom: 1px solid var(--rule);
		background: var(--paper);
	}
	.name {
		min-width: 0;
		margin-right: auto;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.status {
		color: var(--ink-soft);
	}
	.unrendered {
		margin: 0;
		padding: 6px var(--gap-wide);
		font-size: 12.5px;
		color: var(--state-stale);
		background: var(--paper);
		border-bottom: 1px solid var(--rule);
	}
	.text {
		position: absolute;
		inset: 0;
	}
	.text.under {
		visibility: hidden;
	}
	.status[data-tone='failed'] {
		color: var(--state-incomplete);
	}
	header .icon-button {
		font-size: 18px;
		line-height: 1;
	}
	.view {
		flex: 1;
		position: relative;
		min-height: 0;
		background: var(--leaf);
	}
	.reader {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.reader.under {
		visibility: hidden;
	}
	.reader :global(.sheet) {
		position: relative;
	}
	.reader :global(.page) {
		position: absolute;
		left: 50%;
		transform: translateX(-50%);
		background: white;
		box-shadow: 0 1px 3px rgb(0 0 0 / 20%);
	}
	.reader :global(.page > div:first-child),
	.reader :global(.page canvas) {
		display: block;
		width: 100%;
		height: 100%;
	}
	.reader :global(.outline) {
		position: absolute;
		border: 1px solid var(--outline);
		border-radius: 3px;
		pointer-events: none;
	}
	.reader :global(.outline.after) {
		border-top-style: dashed;
	}
	.reader :global(.outline.before) {
		border-bottom-style: dashed;
	}
	.reader :global(.outline span) {
		position: absolute;
		left: calc(100% + 4px);
		top: 0;
		font-size: 10px;
		line-height: 1.2;
		color: var(--outline-name);
		white-space: nowrap;
	}
	.reader :global(.outline.found) {
		animation: found 2.5s ease-out forwards;
	}
	@keyframes found {
		from {
			border-color: var(--outline-found);
			box-shadow: 0 0 0 2px var(--outline);
			background: var(--outline-found-wash);
		}
	}
	.waiting {
		position: absolute;
		top: 30%;
		width: 100%;
		margin: 0;
		padding: 0 var(--gap-wide);
		text-align: center;
		color: var(--ink-soft);
	}
	.failed {
		max-height: 35vh;
		overflow: auto;
		padding: 8px 16px;
		background: var(--state-incomplete-wash);
		border-top: 2px solid var(--state-incomplete);
	}
	.failed h2 {
		margin: 0 0 4px;
		font-size: 13px;
		font-weight: 600;
	}
	.failed pre {
		margin: 0;
		font: 12px/1.4 var(--mono);
		white-space: pre-wrap;
	}
</style>
