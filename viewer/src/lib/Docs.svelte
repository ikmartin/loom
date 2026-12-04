<script lang="ts">
	// Docs' pane: the quilt's document as its PDF, followed as `loom serve` compiles it, each result TeX reported outlined on it; a new PDF replaces the old at the same place, a save that did not compile shows TeX's message under the last good PDF, and ⌘K goes to a result. Selected words on the document, in a result, a proof or the prose between them, file a note or a suggested edit, kept as the LaTeX they came from; at rest each note marks its words and each pending suggestion its card beside the page, and a note opens beside the page, never on its words. A result's name in the margin says how the person's check of it stands, where it has one or a gap, and opens its check beside the page, where Check records one. Where suggestions wait, the pane's head asks for the review copy, the paper compiled with each applied in red, which opens over the document where it stands, framed and banded as not the paper, until the person goes back to the paper or the source or the suggestions change. A file chosen in the file tree opens over the document, which keeps its place beneath until the file is closed: a PDF in the same reader, a Markdown or Org file as its page. The view menu, or the leader's v, switches the document or a note between Rendered (the PDF, the page) and Verbatim (its source) at the same place: a note's by the line each block begins on, the PDF's through SyncTeX, which may show the source of a .tex file the document reads. Where the person reads, the view's edges and any selected words with them, is told to the server for an agent to ask (`here.ts`).
	import { onMount, tick, untrack } from 'svelte';
	import {
		fileUrl,
		openInApp,
		pdfAt,
		records as recordsOf,
		report,
		review,
		send,
		sourceAt,
		type Listing,
		type Page as Rendered,
		type Picked,
		type Records,
		type Report,
		type Result,
		type Reviewed,
		type State,
		type Suggestion
	} from './api';
	import CheckCard from './CheckCard.svelte';
	import Composer from './Composer.svelte';
	import { tell, type Selected } from './here';
	import { describe } from './leader';
	import Jump from './Jump.svelte';
	import { anchorOf, stack } from './marks';
	import Page from './Page.svelte';
	import type { Geometry, PdfPages } from './pdf';
	import RecordCard from './RecordCard.svelte';
	import ReviewBand from './ReviewBand.svelte';
	import Source from './Source.svelte';
	import { statusOf, stoppedAt } from './status';
	import { ui } from './ui.svelte';
	import ViewMenu from './ViewMenu.svelte';
	import { docs as words } from './words/docs';

	/** Pixels kept beside the pages for cards while the document has any. */
	const GUTTER = 300;
	/** Pixels between the pages and the cards, and the cards' width. */
	const CARD_GAP = 16;
	const CARD = GUTTER - 2 * CARD_GAP;

	type Anchor = { page: number; y: number };
	type Card = { id: string; anchor: number; suggestion?: Suggestion; note?: Records['notes'][number]; kept?: boolean; check?: number };

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	let shown = $state<number | null>(null);
	let results = $state<Result[]>([]);
	let outlined = $state.raw<Report | null>(null);
	let geometry = $state.raw<Geometry | null>(null);
	let recs = $state.raw<Records | null>(null);
	/** The selection being filed on: what it maps to, its page, its lines' boxes in the column's pixels, kept marked while the box that files it has the focus, and the words as the server is told of them (`sel`). */
	let composing = $state.raw<{ picked: Picked; page: number; top: number; bottom: number; lines: { left: number; top: number; width: number; height: number }[]; sel: Selected } | null>(null);
	/** Raised as the document scrolls, so where the person reads is told again. */
	let scrolled = $state(0);
	let opened = $state<string | null>(null);
	/** The result, by its id in the report, whose check is open beside the page; closed by a new PDF, whose ids may name other results. */
	let checking = $state<number | null>(null);
	let kept = $state.raw(new Map<string, { suggestion: Suggestion; anchor: Anchor }>());
	let busy = $state<string | null>(null);
	let refusals = $state.raw<Record<string, string>>({});
	let checkRefused = $state<string | null>(null);
	let heights = $state<Record<string, number>>({});
	let pages = $state.raw<PdfPages | null>(null);
	let reader = $state.raw<typeof PdfPages | null>(null);
	let unreadable = $state(false);
	let unrendered = $state<Rendered | null>(null);
	/** The review copy on screen over the document, asked for by the person and held only here; `reviewing` while it compiles, `reviewSaid` why there is none. */
	let reviewed = $state.raw<{ pdf: Uint8Array; said: Reviewed } | null>(null);
	let reviewing = $state(false);
	let reviewSaid = $state<string | null>(null);
	let pageView = $state<Page>();
	let sourceView = $state<Source>();
	let scroller: HTMLDivElement;
	let overlay: HTMLDivElement;
	let layer: HTMLDivElement;
	let asked: number | null = null;
	const status = $derived(statusOf(now, shown !== null, outlined?.provided));
	const failed = $derived(now?.last && !now.last.ok ? now.last : null);
	/** What is on screen: the document, its review copy, no document at all, or a PDF, a note or a `.tex` file opened over it. */
	const kind = $derived(
		ui.opened === null
			? reviewed
				? 'review'
				: now === null || now.document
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

	// a note that does not render says why; another note is asked afresh; a file opened closes the review copy
	$effect(() => {
		void ui.opened;
		unrendered = null;
		reviewed = null;
	});

	// the review copy is dropped once the source or the suggestions it was made from change, or the server is gone
	$effect(() => {
		if (!reviewed || (connected && now?.review === reviewed.said.basis)) return;
		reviewed = null;
		reviewSaid = connected ? words.review.dropped : null;
	});

	/** Ask for the review copy and show it over the document, or say why there is none. */
	async function askReview(): Promise<void> {
		reviewing = true;
		reviewSaid = null;
		const got = await review();
		reviewing = false;
		if ('error' in got) reviewSaid = words.review.failed(got.error);
		else if (got.said.basis === now?.review) reviewed = got;
		else reviewSaid = words.review.dropped;
	}

	/** A suggestion as the review's band names it: its statement's printed name and its words. */
	function named(id: string): string {
		const s = recs?.suggestions.find((x) => x.id === id);
		const cut = (t: string) => (t.length > 60 ? `${t.slice(0, 59)}…` : t);
		return s ? words.review.named(results.find((r) => r.id === s.result)?.printed ?? '', cut(s.old), cut(s.new)) : id;
	}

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
	const carded = $derived(!!recs && (recs.notes.length > 0 || recs.suggestions.some((s) => s.state === 'placed' || s.state === 'stale')));
	const gutter = $derived(carded || kept.size > 0 || checking !== null ? GUTTER : 0);
	const saved = $derived(now?.pages ?? 0);

	onMount(() => {
		ui.toggle = (to) => void toggle(to);
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			reader = PdfPages;
			pages = new PdfPages(
				scroller,
				(version, got) => {
					if (version !== shown) checking = null;
					shown = version;
					results = got?.results ?? [];
					outlined = got;
					ui.names = got?.printed ?? {};
					geometry = pages?.geometry() ?? null;
					void refresh(version);
				},
				{ selectable: true, overlay }
			);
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

	$effect(() => pages?.setGutter(gutter));

	// a save asks for the records again, so a check reads stale or blocked as the source stands even while the PDF does not change or the save does not compile; so does any change to the logs, an act in Review or an agent's note
	$effect(() => {
		void [saved, now?.records];
		untrack(() => void refresh());
	});

	// a PDF of the quilt over the document, each in a reader of its own, so it opens at its first page; the review copy opens where the document stands
	$effect(() => {
		const path = ui.opened;
		const copy = kind === 'review' ? reviewed : null;
		unreadable = false;
		if (!reader || !(copy || (path && kind === 'pdf'))) return;
		const file = new reader(layer);
		const at = copy ? untrack(() => pages?.here()) : null;
		file.show(copy ? copy.pdf : fileUrl(path ?? ''), 1).then(
			() => at && file.goTo(at.page, at.y),
			() => {
				if (ui.opened === path) unreadable = true;
			}
		);
		return () => {
			file.destroy();
			layer.replaceChildren();
		};
	});

	/** The records of the PDF on screen, marked on it. */
	async function refresh(version = shown): Promise<void> {
		// a PDF the server has replaced is not asked about: the records come with the new one, once it is drawn
		if (version === null || (now?.pdf != null && version !== now.pdf)) return;
		const got = await recordsOf(version).catch(() => null);
		if (got && version === shown) {
			recs = got;
			pages?.mark(got);
		}
	}

	/** Pixels down the column of an anchor on the PDF. */
	function down(a: Anchor | null): number | null {
		const p = a && geometry?.pages[a.page - 1];
		return p && geometry ? p.top + (p.points[1] - a.y) * geometry.scale : null;
	}

	const cards = $derived.by(() => {
		const out: Card[] = [];
		const add = (card: Omit<Card, 'anchor'>, a: Anchor | null) => {
			const y = down(a);
			if (y !== null) out.push({ ...card, anchor: y });
		};
		for (const s of recs?.suggestions ?? []) if ((s.state === 'placed' || s.state === 'stale') && !kept.has(s.id)) add({ id: s.id, suggestion: s }, anchorOf(s, outlined));
		for (const [id, k] of kept) add({ id, suggestion: k.suggestion, kept: true }, k.anchor);
		const note = recs?.notes.find((n) => n.id === opened);
		if (note) add({ id: note.id, note }, anchorOf(note, outlined));
		if (checking !== null) add({ id: `check:${checking}`, check: checking }, anchorOf({ boxes: [], result: checking }, outlined));
		return out;
	});
	const tops = $derived(stack(cards.map((c) => ({ id: c.id, anchor: c.anchor, height: heights[c.id] ?? 80 }))));
	const beside = $derived(geometry ? Math.max(...geometry.pages.map((p) => p.left + p.width)) + CARD_GAP : 0);

	/** Where the filing box stands: beside the pages at the selection where cards have their column, else under the selection's last line. */
	function composerStyle(c: NonNullable<typeof composing>): string {
		if (gutter) return `left:${beside}px; top:${c.top}px; width:${CARD}px`;
		const p = geometry?.pages[c.page - 1];
		const width = Math.min(440, (p?.width ?? 480) - 48);
		return `left:${(p?.left ?? 0) + 24}px; top:${c.bottom + 8}px; width:${width}px`;
	}

	/** A selection on the document's text, once the pointer is up: where it came from in the source, and the box that files on it. */
	async function selected(e: PointerEvent): Promise<void> {
		if (overlay.contains(e.target as Node)) return;
		await new Promise((done) => setTimeout(done));
		const sel = window.getSelection();
		const text = sel?.toString() ?? '';
		const v = shown;
		if (!sel || sel.isCollapsed || !text.trim() || v === null || !geometry) return;
		const range = sel.getRangeAt(0);
		const page = range.startContainer.parentElement?.closest<HTMLElement>('.page');
		if (!page || !scroller.contains(page) || !page.querySelector('.textLayer')?.contains(range.startContainer)) return;
		const n = Number(page.dataset.page);
		const at = page.getBoundingClientRect();
		const r = range.getBoundingClientRect();
		const scale = geometry.scale;
		const x = ((r.left + r.right) / 2 - at.left) / scale;
		const y = geometry.pages[n - 1].points[1] - ((r.top + r.bottom) / 2 - at.top) / scale;
		const answer = await send('/api/selection', { v, page: n, x, y, text });
		if (!answer.ok || v !== shown) return;
		const view = scroller.getBoundingClientRect();
		const dx = scroller.scrollLeft - view.left;
		const dy = scroller.scrollTop - view.top;
		const lines = [...range.getClientRects()].filter((q) => q.width > 1).map((q) => ({ left: q.left + dx, top: q.top + dy, width: q.width, height: q.height }));
		const foot = geometry.pages[n - 1].points[1];
		const box: Selected['box'] = [(r.left - at.left) / scale, foot - (r.bottom - at.top) / scale, (r.right - at.left) / scale, foot - (r.top - at.top) / scale];
		opened = null;
		composing = { picked: answer.body as unknown as Picked, page: n, top: r.top + dy, bottom: r.bottom + dy, lines, sel: { page: n, x, y, text, box: box.map((v) => Math.round(v * 10) / 10) as Selected['box'] } };
	}

	// where the person reads, told to the server for an agent to ask: the view, a file open over the document, its source or its PDF, the edges of the view and the selected words
	$effect(() => {
		void scrolled;
		const edges = kind === 'document' && !verbatim && ui.view === 'docs' ? untrack(() => pages?.view()) : null;
		tell({ view: ui.view, opened: ui.opened, verbatim, v: shown, top: edges?.top ?? null, bottom: edges?.bottom ?? null, selection: edges ? (composing?.sel ?? null) : null });
	});

	/** A click on a note's words, or on the tab beside a result a note stands on whole, opens it, and one on a result's name in the margin opens its check; a click elsewhere on the pages closes them. */
	function clicked(e: MouseEvent): void {
		if (overlay.contains(e.target as Node) || !window.getSelection()?.isCollapsed) return;
		const name = (e.target as HTMLElement).closest<HTMLElement>('.outline .name');
		checking = name ? Number(name.dataset.result) : null;
		checkRefused = null;
		if (name) return void (opened = null);
		const page = (e.target as HTMLElement).closest('.page');
		const hit = [...(page?.querySelectorAll<HTMLElement>('.mark.note, .mark.whole') ?? [])].find((m) => {
			const r = m.getBoundingClientRect();
			return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
		});
		opened = hit?.dataset.record ?? null;
	}

	async function file(kind: 'note' | 'suggestion', text: string, why: string): Promise<string | null> {
		const p = composing?.picked;
		if (!p || (p.result === null && p.paragraph == null)) return null;
		const on = { v: shown, result: p.result, proof: p.proof ?? null, paragraph: p.paragraph ?? null };
		const answer =
			kind === 'note'
				? await send('/api/notes', { ...on, quote: p.quote, span: p.quote ? p.span : null, body: text })
				: await send('/api/suggestions', { ...on, old: p.quote, new: text, at: p.span?.[0], body: why });
		if (!answer.ok) return words.records.refused(answer.body.error, answer.body.message);
		composing = null;
		window.getSelection()?.removeAllRanges();
		await refresh();
		return null;
	}

	async function act(s: Suggestion, undo: boolean | 'redo' | 'discard'): Promise<void> {
		busy = s.id;
		const answer = await send(typeof undo === 'string' ? `/api/${undo}` : undo ? '/api/undo' : '/api/keep', { id: s.id });
		if (typeof undo === 'string') {
			busy = null;
			refusals = { ...refusals, [s.id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
			return void (answer.ok && (await refresh()));
		}
		busy = null;
		refusals = { ...refusals, [s.id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (!answer.ok) return;
		const next = new Map(kept);
		const anchor = anchorOf(s, outlined);
		if (undo) next.delete(s.id);
		else if (anchor) next.set(s.id, { suggestion: s, anchor });
		kept = next;
		await refresh();
	}

	/** Check the result whose check is open, as its source stands. */
	async function check(result: number): Promise<void> {
		busy = `check:${result}`;
		const answer = await send('/api/checks', { v: shown, result });
		busy = null;
		checkRefused = answer.ok ? null : words.checks.refused(answer.body.error, answer.body.message);
		if (answer.ok) await refresh();
	}

	function dismiss(id: string): void {
		const next = new Map(kept);
		next.delete(id);
		kept = next;
		if (opened === id) opened = null;
	}
</script>

<svelte:window
	onkeydown={(e) => {
		if (e.key !== 'Escape') return;
		composing = null;
		opened = null;
		checking = null;
	}}
/>

<div class="docs">
	<header>
		<span class="name">{(kind === 'review' ? words.review.name(now?.document ?? '') : kind === 'document' && verbatim ? sourceFile : (ui.opened ?? now?.document)) ?? ''}</span>
		{#if kind === 'document'}<span class="status" data-tone={status.tone} title={status.words || undefined}>{status.words}</span>{/if}
		{#if kind === 'document' && !verbatim && recs?.suggestions.some((s) => s.state !== 'kept')}
			<button class="ask" title={words.review.askHint} disabled={reviewing} onclick={() => void askReview()}>{reviewing ? words.review.building : words.review.ask}</button>
		{/if}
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
	{#if reviewed && kind === 'review'}
		<ReviewBand said={reviewed.said} {named} onback={() => (reviewed = null)} />
	{:else if reviewSaid && kind === 'document'}
		<p class="unrendered" role="note">{reviewSaid}</p>
	{/if}
	<div class="view" class:review={kind === 'review'}>
		<div class="reader pages" class:under={kind !== 'document' || verbatim} bind:this={scroller} onpointerup={selected} onclick={clicked} onscroll={() => scrolled++} role="presentation">
			<div class="cards" bind:this={overlay}>
				{#each cards as c (c.id + (c.kept ? ':kept' : ''))}
					{#if c.check !== undefined}
						{@const id = c.check}
						<CheckCard
							printed={results.find((r) => r.id === id)?.printed ?? ''}
							checked={recs?.checks?.find((x) => x.result === id) ?? null}
							lean={recs?.lean?.find((x) => x.result === id)?.said ?? []}
							busy={busy === c.id}
							refused={checkRefused}
							style={`left:${beside}px; top:${tops.get(c.id) ?? c.anchor}px; width:${CARD}px`}
							onheight={(px) => (heights[c.id] = px)}
							oncheck={() => check(id)}
							onclose={() => (checking = null)}
						/>
					{:else}
						<RecordCard
							note={c.note ?? null}
							suggestion={c.suggestion ?? null}
							kept={c.kept}
							busy={busy === c.id}
							refused={refusals[c.id] || null}
							style={`left:${beside}px; top:${tops.get(c.id) ?? c.anchor}px; width:${CARD}px`}
							onheight={(px) => (heights[c.id] = px)}
							onkeep={() => c.suggestion && act(c.suggestion, false)}
							onundo={() => c.suggestion && act(c.suggestion, true)}
							ondiscard={() => c.suggestion && act(c.suggestion, 'discard')}
							onredo={() => c.suggestion && act(c.suggestion, 'redo')}
							onclose={() => dismiss(c.id)}
						/>
					{/if}
				{/each}
				{#if composing}
					{#each composing.lines as q, i (i)}
						<div class="picked" style={`left:${q.left}px; top:${q.top}px; width:${q.width}px; height:${q.height}px`}></div>
					{/each}
					{#key composing}
						<Composer
							picked={composing.picked}
							printed={results.find((r) => r.id === composing?.picked.result)?.printed ?? ''}
							style={composerStyle(composing)}
							onfile={file}
							onclose={() => (composing = null)}
						/>
					{/key}
				{/if}
			</div>
		</div>
		<div class="reader file" class:under={kind !== 'pdf' && kind !== 'review'} data-file={kind === 'pdf' ? ui.opened : ''} bind:this={layer}></div>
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
		{#if (kind === 'pdf' || kind === 'review') && unreadable}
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
					reviewed = null;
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
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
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
	.ask {
		padding: 3px 10px;
		font: inherit;
		font-size: 12.5px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
		cursor: pointer;
		white-space: nowrap;
	}
	.ask:disabled {
		color: var(--ink-soft);
		cursor: progress;
	}
	.view {
		flex: 1;
		position: relative;
		min-height: 0;
		background: var(--leaf);
	}
	/* the review copy is framed in the colour of its band, so it is never taken for the paper */
	.view.review {
		background: var(--state-incomplete-wash);
		box-shadow: inset 0 0 0 3px var(--state-incomplete);
	}
	.reader {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.reader.under {
		visibility: hidden;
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
	/* a result's name in the right margin, over the page's text so a click reaches it; after it, quietly, how its check stands */
	.reader :global(.outline .name) {
		position: absolute;
		left: calc(100% + 2px);
		top: -3px;
		z-index: 2;
		padding: 3px 4px;
		border: 0;
		border-radius: 3px;
		background: none;
		font: inherit;
		font-size: 10px;
		line-height: 1.2;
		color: var(--outline-name);
		white-space: nowrap;
		pointer-events: auto;
		cursor: pointer;
	}
	.reader :global(.outline .name:hover) {
		background: var(--outline-found-wash);
	}
	.reader :global(.outline .name[data-check='current'] span) {
		color: var(--state-accepted);
	}
	.reader :global(.outline .name[data-check='stale'] span) {
		color: var(--state-stale);
	}
	.reader :global(.outline .name[data-check='blocked'] span) {
		color: var(--state-incomplete);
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
	/* PDF.js's text over each page: transparent glyphs placed on the drawn ones, so a drag selects the words it crosses */
	.reader :global(.textLayer) {
		position: absolute;
		inset: 0;
		overflow: clip;
		line-height: 1;
		text-align: initial;
		text-size-adjust: none;
		forced-color-adjust: none;
		transform-origin: 0 0;
		z-index: 1;
		--min-font-size: 1;
		--text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
		--min-font-size-inv: calc(1 / var(--min-font-size));
	}
	.reader :global(.textLayer :is(span, br)) {
		color: transparent;
		position: absolute;
		white-space: pre;
		cursor: text;
		transform-origin: 0% 0%;
	}
	.reader :global(.textLayer > :not(.markedContent)),
	.reader :global(.textLayer .markedContent span:not(.markedContent)) {
		z-index: 1;
		--font-height: 0;
		font-size: calc(var(--text-scale-factor) * var(--font-height));
		--scale-x: 1;
		--rotate: 0deg;
		transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
	}
	.reader :global(.textLayer .markedContent) {
		display: contents;
	}
	.reader :global(.textLayer ::selection) {
		background: var(--selection);
	}
	.reader :global(.textLayer br::selection) {
		background: transparent;
	}
	.reader :global(.textLayer .endOfContent) {
		display: block;
		position: absolute;
		inset: 100% 0 0;
		z-index: 0;
		cursor: default;
		user-select: none;
	}
	.reader :global(.textLayer.selecting .endOfContent) {
		top: 0;
	}
	/* a record at rest: a note's words washed, a pending suggestion's underlined, a note on a result whole a tab beside its head */
	.reader :global(.mark) {
		position: absolute;
		pointer-events: none;
		border-radius: 2px;
		mix-blend-mode: multiply;
	}
	.reader :global(.mark.note) {
		background: var(--mark-note);
	}
	.reader :global(.mark.suggestion) {
		background: var(--mark-suggestion);
		border-bottom: 2px solid var(--mark-suggestion-line);
	}
	.reader :global(.mark.whole) {
		background: var(--mark-note-strong);
		pointer-events: auto;
		cursor: pointer;
		z-index: 2;
	}
	.cards {
		position: absolute;
		top: 0;
		left: 0;
		width: 100%;
		height: 0;
		z-index: 3;
	}
	.picked {
		position: absolute;
		background: var(--selection);
		pointer-events: none;
	}
	.cards :global(.card) {
		position: absolute;
		padding: 8px 10px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
		font-size: 13px;
	}
	.cards :global(.card .actions) {
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: var(--gap-tight);
		margin-top: 6px;
	}
	.cards :global(.card button:not(.icon-button)) {
		font: inherit;
		padding: 3px 10px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--paper);
		color: var(--ink);
		cursor: pointer;
	}
	.cards :global(.card button.primary) {
		background: var(--link);
		border-color: var(--link);
		color: var(--sheet);
	}
	.cards :global(.card button:disabled) {
		opacity: 0.5;
		cursor: default;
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
