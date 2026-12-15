<script lang="ts">
	// Docs' pane: the quilt's document as its PDF, followed as `loom serve` compiles it; a new PDF replaces the old at the same place, a save that did not compile shows TeX's message under the last good PDF, and ⌘K goes to a result, its outline flashing. No result is outlined at rest: its outline shows only after ⌘K and while its Lean's card is open. Selected words on the document, in a result, a proof or the prose between them, file a comment or a suggestion, kept as the LaTeX they came from. Nothing stands in a column beside the page: each comment and each pending suggestion marks its words, a stale suggestion a tab beside its statement, and hovering a mark shows its card over the page, by the words and never on them; a click holds it until ×, Escape or a click elsewhere, and the bar's arrows hold each in turn. A glyph by the first line of a result whose \lean names its Lean, in the right margin or else the left, wherever the paper leaves it clear of ink, says how the person's confirmation that the Lean states what it states stands, with Lean's verdict (◐ confirmed while Lean has not accepted its proof, ✓ confirmed and accepted, ↻ stale, ! blocked by a \todo in its statement), and opens the statement beside its Lean the same way, where Confirm is; one not yet confirmed a faint ○, a confirmation waiting. A result naming no Lean has the mark of the person's own notes there instead, a small page, shown where a note links to it and faint while the pointer is over it otherwise, which opens its card the same way: the notes that link to it, each opening in a tab of its own, New note, and, for a result with no label, Add a label, filed as the person's suggestion; a result naming its Lean shows the same at the foot of its Lean's card. Selected words show one quiet button at their end (`AtSelection`), whose menu opens the box that files on them, a comment, a suggestion or a new note chosen, or quotes them; on a file's page or source it offers Quote alone, comments and suggestions being the document's. View ▾ hides or shows the marks and the glyphs. The bar in the pane's head pages, zooms and fits the PDF on screen, and puts the review copy (the paper compiled once with each pending suggestion in red) in place of the paper at the same place, or beside it where the pane is wide enough; that one copy, asked for once a suggestion's card shows, also gives each suggestion's preview, cropped at its place. The pane holds tabs, as the Library does: the main document's first, where the quilt has one, then one for each file chosen in the file tree, a file already open shown rather than opened twice, each dragged to another place, or moved there by the leader's < and >; each closes by its × or the leader's x, the main document's too, which the file tree opens again, and a pane with none open points to the file tree. A PDF opens in the same reader as the document, a Markdown or Org file as its page, which lists the notes that link to it, and whose links to results show them in the paper. Each tab keeps its own place, zoom and Rendered or Verbatim (`ui.svelte.ts`), and the tabs and the one shown are kept for a reload; the document's pages stay laid out under the others, so it keeps its place without being drawn again. The view menu, or the leader's v, switches the document or a note between Rendered (the PDF, the page) and Verbatim (its source) at the same place: a note's by the line each block begins on, the PDF's through SyncTeX, which may show the source of a .tex file the document reads. Where the person reads, the view's edges and any selected words with them, or the words selected on a file's page or source with their lines, is told to the server for an agent to ask (`here.ts`).
	import type { PDFDocumentProxy } from 'pdfjs-dist';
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
		type Comment,
		type Page as Rendered,
		type Picked,
		type Records,
		type Report,
		type Result,
		type Reply,
		type Reviewed,
		type State,
		type Suggestion
	} from './api';
	import ConfirmCard from './ConfirmCard.svelte';
	import Noted from './Noted.svelte';
	import { noted, type Made } from './notes.svelte';
	import ResultCard from './ResultCard.svelte';
	import Composer from './Composer.svelte';
	import AtSelection, { type Act } from './AtSelection.svelte';
	import { unhyphenated } from './quote';
	import { float, rectOf, type Rect } from './float';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { tell, type Selected } from './here';
	import { selectedIn, type Passage } from './lines';
	import { describe, KEYS } from './leader';
	import Jump from './Jump.svelte';
	import { anchorOf, marksOf, ordered, type Mark } from './marks';
	import { boxes } from './outline';
	import Page from './Page.svelte';
	import type { Geometry, PdfPages, Reading } from './pdf';
	import Preview from './Preview.svelte';
	import ReaderBar from './ReaderBar.svelte';
	import RecordCard from './RecordCard.svelte';
	import ReviewBand, { type Named } from './ReviewBand.svelte';
	import Source from './Source.svelte';
	import { statusOf, stoppedAt } from './status';
	import { CARD as CARDS, mine } from './mine.svelte';
	import { shared } from './quilt.svelte';
	import { ui, type DocsTab } from './ui.svelte';
	import { reorder, strip } from './tabstrip';
	import ViewMenu from './ViewMenu.svelte';
	import { docs as words } from './words/docs';
	import { preload } from './mathjax';
	import { stepZoom } from './zoom';

	/** Milliseconds the pointer rests on a mark before its card shows (on a Lean glyph, which it crosses on its way to the scrollbar, `NAMED`), and is away from both before it goes; away from a result before its faint notes' mark goes, `GRACE` too. */
	const DWELL = 80;
	const NAMED = 300;
	const GRACE = 300;
	/** A card's widest, in pixels, as rendered text's width in Settings sets it; one showing its preview, or a result's Lean beside its statement, widens to the text block at the page's scale, as far as the view allows. */
	const CARD = $derived(CARDS[mine.settings.appearance.width]);
	/** Milliseconds after which a request for the review copy still unanswered is taken for lost, and a press asks again. */
	const STALLED = 45_000;
	/** Milliseconds a scroll rests before the tab's place is kept for a reload. */
	const REST = 150;
	/** The narrowest pane, in pixels, the review copy stands beside the paper in. */
	const BESIDE = 900;

	type Done = 'kept' | 'discarded' | 'resolved' | 'deleted' | 'undone';

	let { now, connected, listing = null }: { now: State | null; connected: boolean; listing?: Listing | null } = $props();
	let shown = $state<number | null>(null);
	let results = $state<Result[]>([]);
	let outlined = $state.raw<Report | null>(null);
	let geometry = $state.raw<Geometry | null>(null);
	let recs = $state.raw<Records | null>(null);
	/** Selected words on the PDF: what they map to, their page, their lines' boxes in the column's pixels, kept marked while the box that files on them has the focus, and the words as the server is told of them (`sel`). */
	type Words = { picked: Picked | null; page: number; top: number; bottom: number; lines: { left: number; top: number; width: number; height: number }[]; sel: Selected };
	/** The selection offered its button and menu (`AtSelection`), until an act is chosen or the selection goes; `picked` null until loom says where the words come from. */
	let offered = $state.raw<(Words & { range: Range }) | null>(null);
	/** The selection being filed on, as the act chosen from its menu. */
	let composing = $state.raw<(Words & { picked: Picked; kind: 'comment' | 'suggestion' | 'note' }) | null>(null);
	/** Words selected on a file's page or source, offered Quote alone: as quoted, and as selected (`raw`). */
	let quoting = $state.raw<{ range: Range; text: string; raw: string; file: string } | null>(null);
	/** Raised as the document scrolls, so where the person reads is told again. */
	let scrolled = $state(0);
	/** The card held open (a record's id, or `lean:` and a result's id in the report), and the one the pointer rests on, which shows in its place while it does. */
	let held = $state<string | null>(null);
	let hovered = $state<string | null>(null);
	let hovering: ReturnType<typeof setTimeout> | undefined;
	/** The result the pointer is over, whose notes' mark shows faint where no note links to it; it goes only `GRACE` after the pointer left (`leaving`), so it does not flicker between the result's lines or on the way to the mark. */
	let over = $state<number | null>(null);
	let leaving: ReturnType<typeof setTimeout> | undefined;
	/** A record acted on from its card while the card stays: what was done, the record as it was, its marks then, which place the card, and the PDF it was done on (`on`); none of these is drawn on the page, so an undone Keep shows nothing until the compile after it places it again. */
	let decided = $state.raw(new Map<string, { done: Done; comment?: Comment; suggestion?: Suggestion; marks: Mark[]; on: number | null }>());
	let previewing = $state<string | null>(null);
	let busy = $state<string | null>(null);
	let refusals = $state.raw<Record<string, string>>({});
	let confirmRefused = $state<string | null>(null);
	/** Where the card on screen stands: placed when it shows, again once its height is first known, then fixed at its top left, growing down; `room` is how wide the view lets it grow, `tall` how tall, within the view and off its words, `up` whether it stands above its words. */
	let cardAt = $state<{ id: string; left: number; top: number; room: number; tall: number; settled: boolean; up: boolean } | null>(null);
	let pages = $state.raw<PdfPages | null>(null);
	let reader = $state.raw<typeof PdfPages | null>(null);
	let file = $state.raw<PdfPages | null>(null);
	let docView = $state<Reading | null>(null);
	let fileView = $state<Reading | null>(null);
	let unreadable = $state(false);
	let unrendered = $state<Rendered | null>(null);
	/** The review copy, asked for once a suggestion's card shows or the person asks to see it, and held only here for the source and suggestions it stands for: what each preview crops and what the bar puts on screen while `showing`; `copying` while it compiles, `failed` why there is none, `reviewSaid` why it closed. */
	let copy = $state.raw<{ pdf: Uint8Array; said: Reviewed; doc: Promise<PDFDocumentProxy>; drop: () => void } | null>(null);
	let copying = $state(false);
	/** Why the last request for the copy brought none, for the source and suggestions it asked about; one loom serve answered (`answered`, a compile that failed) is not asked again until they change, one that got no answer is asked again at the next press. */
	let failed = $state<{ basis: number | undefined; message: string; answered: boolean } | null>(null);
	/** The request under way, and when it was made, so a press long after it, which may never be answered, asks again. */
	let asking: { stop: AbortController; since: number } | null = null;
	let showing = $state(false);
	let reviewSaid = $state<string | null>(null);
	let paneWidth = $state(0);
	let pageView = $state<Page>();
	/** The words selected on a file's page or source, with the lines they stand on. */
	let passage = $state.raw<Passage | null>(null);
	let sourceView = $state<Source>();
	let bar = $state<ReaderBar>();
	let scroller: HTMLDivElement;
	let overlay: HTMLDivElement;
	let layer: HTMLDivElement;
	let asked: number | null = null;
	const status = $derived(statusOf(now, shown !== null, outlined?.provided));
	/** What the head says under the file's name of how its compile stands. */
	const said = $derived(status.words);
	const broken = $derived(now?.last && !now.last.ok ? now.last : null);
	/** What is on screen: the document, its review copy, a PDF, a note or a `.tex` file in a tab of its own, or no tab. */
	const kind = $derived(
		!ui.tab || (ui.opened === null && now && !now.document)
			? 'empty'
			: ui.opened === null
			? showing && copy
				? 'review'
				: 'document'
			: /\.pdf$/i.test(ui.opened)
				? 'pdf'
				: /\.tex$/i.test(ui.opened)
					? 'source'
					: 'markup'
	);
	const verbatim = $derived(kind === 'source' || (kind === 'markup' && (ui.verbatim || !!unrendered)) || (kind === 'document' && ui.verbatim));
	const sourceFile = $derived(kind === 'document' ? (ui.source ?? now?.document ?? null) : ui.opened);
	const paper = $derived(kind === 'document' && !verbatim);
	const together = $derived(kind === 'review' && ui.beside && paneWidth >= BESIDE);
	const pending = $derived(!!recs?.suggestions.some((s) => s.state === 'placed' || s.state === 'stale'));
	const marks = $derived(marksOf(recs, outlined));
	/** The main document's tab, its zoom, and the `.tex` file its Verbatim shows; the document's pages keep that zoom while another tab shows. */
	const docTab = $derived(ui.tabs.find((t) => t.path === null) ?? null);
	const docZoom = $derived(ui.zoomOf(docTab));
	const docSource = $derived(docTab?.source ?? null);
	/** The main document's place as this browser kept it, gone to once its first PDF is drawn. */
	let resume = untrack(() => docTab?.at ?? null);
	/** The tab whose place was last put back, so a tab is put back only as it comes on screen. */
	let applied: DocsTab | null = null;
	const order = $derived(ordered(marks));

	$effect(() => {
		ui.forms = kind === 'document' ? 'pdf' : kind === 'markup' && !unrendered ? 'page' : null;
	});

	// a note that does not render says why; another note is asked afresh; a file opened puts the paper back on screen
	$effect(() => {
		void ui.opened;
		unrendered = null;
		showing = false;
	});

	// the review copy is dropped once the source or the suggestions it was made from change, or the server is gone, and said to be where it was on screen
	$effect(() => {
		const was = copy;
		if (!was || (connected && now?.review === was.said.basis)) return;
		copy = null;
		was.drop();
		if (untrack(() => showing)) reviewSaid = connected ? words.review.dropped : null;
		showing = false;
	});

	/** Ask for the review copy once for the source and suggestions as they stand, unless it is here, on its way, or failed for them. */
	async function ensureCopy(): Promise<void> {
		const basis = now?.review;
		if (copy?.said.basis === basis || (failed?.answered && failed.basis === basis)) return;
		if (asking && Date.now() - asking.since < STALLED) return;
		asking?.stop.abort();
		const mine = (asking = { stop: new AbortController(), since: Date.now() });
		copying = true;
		failed = null;
		const got = await review(mine.stop.signal);
		if (asking !== mine) return;
		asking = null;
		copying = false;
		if ('error' in got) {
			failed = { basis, message: got.error, answered: got.answered };
			if (showing) reviewSaid = words.review.failed(got.error);
			showing = false;
		} else if (got.said.basis === now?.review) {
			const task = import('./pdf').then(({ openPdf }) => openPdf(got.pdf));
			copy = { ...got, doc: task.then((t) => t.promise), drop: () => void task.then((t) => t.destroy()) };
		}
		else if (showing) {
			reviewSaid = words.review.dropped;
			showing = false;
		}
	}

	/** The review copy on screen in place of the paper, or the paper again at the place the copy was read to; one that failed for the source as it stands says why. */
	function toggleCopy(): void {
		if (showing) return paperAgain();
		reviewSaid = failed?.answered && failed.basis === now?.review ? words.review.failed(failed.message) : null;
		showing = !reviewSaid;
		if (showing) void ensureCopy();
	}

	/** The paper on screen again, at the place the review copy stood. */
	function paperAgain(): void {
		const at = kind === 'review' ? file?.here() : null;
		showing = false;
		if (at) pages?.goTo(at.page, at.y);
	}

	/** A suggestion as the review's band names it: the head of what it stands on, and its words. */
	function named(id: string): Named | null {
		const s = recs?.suggestions.find((x) => x.id === id);
		return s ? { head: results.find((r) => r.id === s.result)?.printed ?? '', old: s.old, new: s.new } : null;
	}


	// a .tex file the document reads, chosen in the file tree, is shown where the PDF sets its first line
	$effect(() => {
		const file = docSource;
		if (!file || untrack(() => ui.verbatim || ui.opened !== null || !ui.tab)) return;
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
	const saved = $derived(now?.pages ?? 0);

	/** Record on the tab shown where it is read: a PDF's page and height, else the line at the view's place. */
	function remember(): void {
		const t = ui.tab;
		if (!t) return;
		if (verbatim || kind === 'markup') t.line = (verbatim ? sourceView : pageView)?.top() ?? t.line;
		else if (kind === 'pdf') t.at = file?.here() ?? t.at;
		else if (kind === 'document') t.at = pages?.here() ?? t.at;
	}

	// a tab coming on screen returns to its place: a page or a source by its line, a PDF of the quilt as its reader opens it, the document's pages where they stand
	$effect(() => {
		const t = ui.tab;
		if (t === applied) return;
		applied = t;
		const line = t && untrack(() => (verbatim || kind === 'markup' ? t.line : null));
		if (line) void tick().then(() => (untrack(() => verbatim) ? sourceView : pageView)?.show(line));
	});

	// the tabs of files the quilt no longer lists close, once, as its files are first listed
	let pruned = false;
	$effect(() => {
		if (!listing?.files.length || pruned) return;
		pruned = true;
		untrack(() => ui.prune(new Set(listing.files.map((f) => f.path))));
	});

	// a quilt with no document has no tab for one; one named later, as in Settings, opens
	$effect(() => {
		const document = now?.document;
		if (document !== undefined) untrack(() => ui.follow(document));
	});

	/** Keep the tab shown's place for a reload once a scroll has rested a moment, as well as when the page goes, which a browser may not say. */
	let resting: ReturnType<typeof setTimeout> | undefined;
	function kept(): void {
		clearTimeout(resting);
		resting = setTimeout(() => (remember(), ui.keepTabs()), REST);
	}

	onMount(() => {
		ui.toggle = (to) => void toggle(to);
		ui.remember = remember;
		const going = () => (remember(), ui.keepTabs());
		window.addEventListener('pagehide', going);
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			reader = PdfPages;
			pages = new PdfPages(
				scroller,
				(version, got) => {
					if (version !== shown && held?.startsWith('lean:')) held = null;
					shown = version;
					results = got?.results ?? [];
					outlined = got;
					ui.names = got?.printed ?? {};
					geometry = pages?.geometry() ?? null;
					void refresh(version);
				},
				{ selectable: true, overlay, onreading: (v) => (docView = v) }
			);
			pages.setZoom(untrack(() => docZoom));
		});
		return () => {
			gone = true;
			window.removeEventListener('pagehide', going);
			ui.remember = () => {};
			pages?.destroy();
			ui.commands = {};
		};
	});

	// each new PDF of the document, asked for once with its report; a server started again numbers its PDFs afresh, and one refused as replaced is asked for again with the next state
	$effect(() => {
		const v = now?.pdf ?? null;
		if (!connected) asked = null;
		if (!pages || !connected || v === null || v === asked) return;
		asked = v;
		pages.show(`/api/pdf?v=${v}`, v, report(v)).then(
			() => {
				if (resume) pages?.goTo(resume.page, resume.y);
				resume = null;
			},
			() => {
				if (asked === v) asked = null;
			}
		);
	});

	// each reader at its tab's zoom: the document's pages at its tab's, a PDF of the quilt and the review copy at the tab shown's
	$effect(() => {
		pages?.setZoom(docZoom);
	});
	$effect(() => {
		file?.setZoom(ui.zoom);
	});

	// a save asks for the records again, so a confirmation reads stale or blocked as the source stands even while the PDF does not change or the save does not compile; so does any change to the logs, an act in Review or an agent's note
	$effect(() => {
		void [saved, now?.records];
		untrack(() => void refresh());
	});

	// a PDF of the quilt in its tab, each in a reader of its own, opening where its tab was last read, else at its first page; the review copy opens where the document stands, and beside it scrolls with it
	$effect(() => {
		const path = ui.opened;
		const on = kind === 'review' ? copy : null;
		unreadable = false;
		if (!reader || !(on || (path && kind === 'pdf'))) return;
		const opened = new reader(layer, () => {}, { onreading: (v) => (fileView = v) });
		opened.setZoom(untrack(() => ui.zoom));
		file = opened;
		const at = on ? untrack(() => pages?.here()) : untrack(() => ui.tab?.at);
		opened.show(on ? on.pdf : fileUrl(path ?? ''), 1).then(
			() => at && opened.goTo(at.page, at.y),
			() => {
				if (ui.opened === path) unreadable = true;
			}
		);
		const stop = on ? alongside(opened) : () => {};
		return () => {
			stop();
			opened.destroy();
			file = null;
			fileView = null;
			layer.replaceChildren();
		};
	});

	/** Keep the review copy at the paper's place while the two stand side by side, whichever is scrolled; what stops it. */
	function alongside(copied: PdfPages): () => void {
		let lead: HTMLElement | null = null;
		let quiet: ReturnType<typeof setTimeout> | undefined;
		const follow = (from: HTMLElement, a: () => PdfPages | null, b: () => PdfPages | null) => () => {
			if (!untrack(() => together) || (lead && lead !== from)) return;
			lead = from;
			const at = a()?.here();
			if (at) b()?.goTo(at.page, at.y);
			clearTimeout(quiet);
			quiet = setTimeout(() => (lead = null), 150);
		};
		const one = follow(scroller, () => pages, () => copied);
		const two = follow(layer, () => copied, () => pages);
		scroller.addEventListener('scroll', one, { passive: true });
		layer.addEventListener('scroll', two, { passive: true });
		return () => {
			scroller.removeEventListener('scroll', one);
			layer.removeEventListener('scroll', two);
		};
	}

	/** The records of the PDF on screen, marked on it. */
	async function refresh(version = shown): Promise<void> {
		// a PDF the server has replaced is not asked about: the records come with the new one, once it is drawn
		if (version === null || (now?.pdf != null && version !== now.pdf)) return;
		const got = await recordsOf(version).catch(() => null);
		if (!got || version !== shown) return;
		recs = got;
		if (got.comments.length || got.suggestions.length) preload();
		// an undone Keep is placed again by the compile after it: from then on its card is the edit as it stands
		const placed = [...decided].filter(([, d]) => d.done === 'undone' && d.on !== null && version > d.on);
		if (placed.length) decided = new Map([...decided].filter(([id]) => !placed.some(([p]) => p === id)));
	}

	/** The records drawn on the page: all but those acted on from a card still on screen. */
	const drawn = $derived(recs && { ...recs, comments: recs.comments.filter((n) => !decided.has(n.id)), suggestions: recs.suggestions.filter((x) => !decided.has(x.id)) });
	/** How many of the person's notes link to each result, by its id, read again as the quilt's notes change. */
	const linked = $derived(new Map(results.map((r) => [r.id, noted.linking(r.labels).length] as const).filter(([, n]) => n)));
	$effect(() => pages?.mark(drawn, shared.settings.variants, linked));
	$effect(() => {
		void [now?.pages, now?.files];
		untrack(() => void noted.load());
	});

	/** The card on screen: the one the pointer rests on, else the one held; a record as the last records give it, or as it was when an act on its card was done. */
	const card = $derived.by(() => {
		const id = hovered ?? held;
		if (!id) return null;
		if (id.startsWith('lean:')) return { id, confirming: Number(id.slice(5)) };
		const was = decided.get(id);
		if (was) return { id, comment: was.comment ?? null, suggestion: was.suggestion ?? null, done: was.done };
		const comment = recs?.comments.find((n) => n.id === id);
		const suggestion = recs?.suggestions.find((s) => s.id === id && (s.state === 'placed' || s.state === 'stale'));
		return comment || suggestion ? { id, comment: comment ?? null, suggestion: suggestion ?? null, done: null } : null;
	});

	/** Where a card's words stand on the pages, in their pixels: a record's marks, or a result's statement on its head's page. */
	function rectFor(id: string): Rect | null {
		if (id.startsWith('lean:')) {
			const r = results.find((x) => x.id === Number(id.slice(5)));
			return r && outlined?.block ? rectOf(boxes(r, outlined.block), geometry) : null;
		}
		return rectOf(decided.get(id)?.marks ?? marks.filter((m) => m.id === id), geometry);
	}

	/** Place card `id`, `height` pixels tall, by its words within the view as it stands; null where its words are not on the pages. */
	function place(id: string, height: number, settled: boolean): typeof cardAt {
		const at = rectFor(id);
		if (!at) return null;
		// within the view, and never past the page's right edge
		const edge = Math.max(...(geometry?.pages ?? []).map((p) => p.left + p.width));
		const view = { left: scroller.scrollLeft, top: scroller.scrollTop, right: Math.min(scroller.scrollLeft + scroller.clientWidth, edge), bottom: scroller.scrollTop + scroller.clientHeight };
		const where = float(at, { width: Math.min(CARD, scroller.clientWidth - 24), height }, view);
		return { id, left: where.left, top: where.top, room: view.right - 8 - where.left, tall: where.room, settled, up: where.top < at.top };
	}

	// a card is placed when it shows and when the pages are laid out anew; it does not follow a scroll, and an act on it, a preview or its height changing never moves it
	$effect(() => {
		const id = card?.id;
		void geometry;
		cardAt = id ? untrack(() => place(id, 120, false)) : null;
	});

	/** The card's height, once first known, places it where that height fits; after that it grows down from where it stands. */
	function measured(px: number): void {
		if (px && cardAt && !cardAt.settled) cardAt = place(cardAt.id, px, true);
	}

	/** The card's width: its own, or, previewing or a result's Lean beside its statement, the text block at the page's scale, as far as the view lets it grow. */
	const cardWidth = $derived.by(() => {
		if (!cardAt) return CARD;
		const base = Math.min(CARD, cardAt.room);
		const block = outlined?.block;
		const lean = cardAt.id.startsWith('lean:') && !!recs?.confirmations?.some((x) => `lean:${x.result}` === cardAt?.id);
		return (previewing === cardAt.id || lean) && block && geometry ? Math.max(base, Math.min(cardAt.room, (block.width + 12) * geometry.scale + 22)) : base;
	});

	// a suggestion's card asks for the review copy its preview crops, so a press of Preview compiles nothing
	$effect(() => {
		if (card?.suggestion?.state === 'placed' && !card.done && connected) untrack(() => void ensureCopy());
	});

	/** The smallest of the elements `selector` finds on the pointer's page that the pointer is in, hidden ones aside. */
	function under(e: PointerEvent, selector: string): HTMLElement | null {
		const hits = [...((e.target as HTMLElement).closest('.page')?.querySelectorAll<HTMLElement>(selector) ?? [])]
			.map((el) => ({ el, r: el.getBoundingClientRect() }))
			.filter(({ r }) => r.width > 0 && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom);
		hits.sort((a, b) => a.r.width * a.r.height - b.r.width * b.r.height);
		return hits[0]?.el ?? null;
	}

	/** The record or result under the pointer: the glyph it is on, or whose cell it is in while the marks show (a faint notes' mark is drawn only once the pointer is there, so it never received the pointer itself), else the smallest mark it is in; null for none. */
	function pointedAt(e: PointerEvent): string | null {
		const glyph = (e.target as HTMLElement).closest<HTMLElement>('.glyph') ?? (ui.marks ? under(e, '.glyph') : null);
		return glyph ? `lean:${glyph.dataset.result}` : under(e, '.mark')?.dataset.record || null;
	}

	/** The result the pointer is over: the smallest whose glyph's cell, shown or not, or whose outline taken whole, the band between its pieces across a page break with it, holds the pointer; null for none. */
	function resultAt(e: PointerEvent): number | null {
		const whole = new Map<number, Rect>();
		for (const el of scroller.querySelectorAll<HTMLElement>('.outline')) {
			const [id, r, w] = [Number(el.dataset.result), el.getBoundingClientRect(), whole.get(Number(el.dataset.result))];
			whole.set(id, w ? { left: Math.min(w.left, r.left), top: Math.min(w.top, r.top), right: Math.max(w.right, r.right), bottom: Math.max(w.bottom, r.bottom) } : r);
		}
		const cells = [...scroller.querySelectorAll<HTMLElement>('.glyph')].map((el) => [Number(el.dataset.result), el.getBoundingClientRect()] as const);
		const hits = [...cells, ...whole].filter(([, r]) => e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom);
		hits.sort(([, a], [, b]) => (a.right - a.left) * (a.bottom - a.top) - (b.right - b.left) * (b.bottom - b.top));
		return hits[0]?.[0] ?? null;
	}

	/** Take `id` as the result the pointer is over at once, and none only `GRACE` after it left one. */
	function overResult(id: number | null): void {
		if (id !== null) {
			clearTimeout(leaving);
			leaving = undefined;
			over = id;
		} else if (over !== null && leaving === undefined) leaving = setTimeout(() => ((over = null), (leaving = undefined)), GRACE);
	}

	/** Show the card of what the pointer rests on, after `DWELL`, and let it go `GRACE` after the pointer leaves it and its card; and, the marks shown, the faint notes' mark of the result it is over. */
	function pointed(e: PointerEvent): void {
		if (e.buttons || overlay.contains(e.target as Node)) return;
		overResult(ui.marks ? resultAt(e) : null);
		const hit = pointedAt(e);
		if (hit === hovered) return void clearTimeout(hovering);
		clearTimeout(hovering);
		hovering = setTimeout(() => (hovered = hit), hit ? (hit.startsWith('lean:') ? NAMED : DWELL) : GRACE);
	}

	function stay(): void {
		clearTimeout(hovering);
	}

	function leave(): void {
		clearTimeout(hovering);
		hovering = setTimeout(() => (hovered = null), GRACE);
		overResult(null);
	}

	// a result's outline shows while its Lean's card is open, its faint notes' mark while the pointer is over it or its card is open; again on each new layout of the pages
	$effect(() => {
		void geometry;
		const open = card?.confirming ?? null;
		for (const el of scroller.querySelectorAll<HTMLElement>('.outline')) el.classList.toggle('open', Number(el.dataset.result) === open);
		for (const el of scroller.querySelectorAll<HTMLElement>('.glyph')) el.classList.toggle('over', [open, over].includes(Number(el.dataset.result)));
	});

	/** Where the filing box stands: under the selection's last line, within its page. */
	function composerStyle(c: NonNullable<typeof composing>): string {
		const p = geometry?.pages[c.page - 1];
		const width = Math.min(440, (p?.width ?? 480) - 48);
		return `left:${(p?.left ?? 0) + 24}px; top:${c.bottom + 8}px; width:${width}px`;
	}

	/** A selection on the document's text, once the pointer is up or the selection settles: offered the button at once, then what loom says of where it came from in the source, which adds the acts that file on it. */
	async function selected(e?: PointerEvent): Promise<void> {
		if (e && overlay.contains(e.target as Node)) return;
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
		const view = scroller.getBoundingClientRect();
		const dx = scroller.scrollLeft - view.left;
		const dy = scroller.scrollTop - view.top;
		const lines = [...range.getClientRects()].filter((q) => q.width > 1).map((q) => ({ left: q.left + dx, top: q.top + dy, width: q.width, height: q.height }));
		const foot = geometry.pages[n - 1].points[1];
		const box: Selected['box'] = [(r.left - at.left) / scale, foot - (r.bottom - at.top) / scale, (r.right - at.left) / scale, foot - (r.top - at.top) / scale];
		held = hovered = null;
		composing = null;
		const asked = (offered = { range, picked: null, page: n, top: r.top + dy, bottom: r.bottom + dy, lines, sel: { page: n, x, y, text, box: box.map((v) => Math.round(v * 10) / 10) as Selected['box'] } });
		const answer = await send('/api/selection', { v, page: n, x, y, text });
		if (answer.ok && v === shown && offered === asked) offered = { ...asked, picked: answer.body as unknown as Picked };
	}

	/** Words selected on a file's page or source (`within`, of `file`), once the pointer is up, are offered Quote. */
	function selectedOn(within: HTMLElement, file: string | null): void {
		setTimeout(() => {
			const got = selectedIn(within);
			const sel = getSelection()!;
			quoting = got && file ? { range: sel.getRangeAt(0), text: got.text, raw: sel.toString(), file } : null;
		});
	}

	// the button goes with its selection once the words selected change, and comes to a selection made from the keyboard once it settles
	$effect(() => {
		let pressed = false;
		let settling: ReturnType<typeof setTimeout> | undefined;
		const down = () => (pressed = true);
		const up = () => (pressed = false);
		const settled = () => {
			const sel = getSelection();
			const t = sel?.toString() ?? '';
			if (pressed || !sel || sel.isCollapsed || composing || offered?.sel.text === t || quoting?.raw === t) return;
			const node = sel.getRangeAt(0).commonAncestorContainer;
			const text = (node instanceof Element ? node : node.parentElement)?.closest<HTMLElement>('.text');
			if (scroller.contains(node)) void selected();
			else if (text) selectedOn(text, text.querySelector('.source') ? sourceFile : ui.opened);
		};
		const changed = () => {
			const t = getSelection()?.toString() ?? '';
			if (offered && t !== offered.sel.text) offered = null;
			if (quoting && t !== quoting.raw) quoting = null;
			clearTimeout(settling);
			settling = setTimeout(settled, 300);
		};
		document.addEventListener('selectionchange', changed);
		window.addEventListener('pointerdown', down, true);
		window.addEventListener('pointerup', up, true);
		return () => {
			clearTimeout(settling);
			document.removeEventListener('selectionchange', changed);
			window.removeEventListener('pointerdown', down, true);
			window.removeEventListener('pointerup', up, true);
		};
	});
	$effect(() => {
		if (!passage) quoting = null;
	});

	/** Open the box on the words offered, to file or make `kind`. */
	function compose(kind: 'comment' | 'suggestion' | 'note'): void {
		if (offered?.picked) composing = { ...offered, picked: offered.picked, kind };
		offered = null;
	}

	/** What the menu at words on the PDF offers before Quote, where they are, and its button's hover card. */
	const offer = $derived.by(() => {
		const p = offered?.picked;
		const r = results.find((x) => x.id === p?.result);
		const head = p?.head || r?.printed || '';
		const doc = listing?.document ?? now?.document ?? '';
		const at = r?.labels.length ? { link: `loom:${r.labels[0]}`, name: head } : { link: `/${doc}`, name: head || doc };
		// the words as their LaTeX where loom mapped them, else as the PDF prints them
		const text = p?.quote || unhyphenated(offered?.sel.text ?? '');
		if (!p) return { acts: [], at, text, hint: words.selection.unmapped };
		if (p.result === null && p.paragraph == null) return { acts: [], at, text, hint: words.selection.noSource };
		const acts: Act[] = [
			{ label: words.records.comment, hint: words.records.commentHint, run: () => compose('comment') },
			...(p.quote ? [{ label: words.selection.suggest, hint: words.records.suggestHint, run: () => compose('suggestion') }] : []),
			{ label: words.notes.newNote, hint: words.notes.hint, run: () => compose('note') }
		];
		return { acts, at, text, hint: p.quote ? words.selection.onPdf : words.selection.noWords };
	});

	// where the person reads, told to the server for an agent to ask: the view, the file of the tab shown or none open, its source or its PDF, the edges of the view and the selected words
	$effect(() => {
		void scrolled;
		const edges = kind === 'document' && !verbatim && ui.view === 'docs' ? untrack(() => pages?.view()) : null;
		const marked = ui.view === 'docs' && passage && passage.file === (verbatim ? sourceFile : ui.opened) ? passage : null;
		tell({ view: ui.view, opened: ui.opened, verbatim, empty: kind === 'empty', v: shown, top: edges?.top ?? null, bottom: edges?.bottom ?? null, selection: edges ? ((composing ?? offered)?.sel ?? null) : null, passage: marked });
	});

	/** A click on a mark, or on a Lean glyph in the margin, holds its card; a click elsewhere on the pages lets it go. */
	function clicked(e: MouseEvent): void {
		if (overlay.contains(e.target as Node) || !window.getSelection()?.isCollapsed) return;
		clearTimeout(hovering);
		held = pointedAt(e as PointerEvent);
		hovered = null;
		confirmRefused = null;
	}

	/** The record last held, which the arrows step from while its words are in view, its card closed or not. */
	let cursor: string | null = null;
	$effect(() => {
		if (held && !held.startsWith('lean:')) cursor = held;
	});

	/** Hold the next or the previous record's card, in the paper's order, scrolled to its words: from the one held, or last held while its words are in view, else from the place the reader is at. */
	function step(by: 1 | -1): void {
		if (!order.length) return;
		const from = held ?? cursor;
		const r = from ? rectFor(from) : null;
		const seen = r && r.bottom > scroller.scrollTop && r.top < scroller.scrollTop + scroller.clientHeight;
		let i = from && (held || seen) ? order.indexOf(from) : -1;
		if (i < 0) {
			const here = pages?.here() ?? { page: 1, y: Infinity };
			const firsts = order.map((id) => marks.find((m) => m.id === id)!);
			const below = firsts.findIndex((m) => m.page > here.page || (m.page === here.page && m.top <= here.y));
			i = by > 0 ? (below < 0 ? order.length : below) - 1 : below < 0 ? order.length : below;
		}
		const id = order[(i + by + order.length) % order.length];
		const record = recs?.comments.find((n) => n.id === id) ?? recs?.suggestions.find((s) => s.id === id);
		const at = record && anchorOf(record, outlined);
		if (at) pages?.goTo(at.page, at.y + 40);
		hovered = null;
		held = id;
	}

	async function fileOn(kind: 'comment' | 'suggestion', text: string, why: string, variant: string): Promise<string | null> {
		const p = composing?.picked;
		if (!p || (p.result === null && p.paragraph == null)) return null;
		const on = { v: shown, result: p.result, proof: p.proof ?? null, paragraph: p.paragraph ?? null, ...(variant ? { variant } : {}) };
		const answer =
			kind === 'comment'
				? await send('/api/comments', { ...on, quote: p.quote, span: p.quote ? p.span : null, body: text })
				: await send('/api/suggestions', { ...on, old: p.quote, new: text, at: p.span?.[0], body: why });
		if (!answer.ok) return words.records.refused(answer.body.error, answer.body.message);
		composing = null;
		window.getSelection()?.removeAllRanges();
		await refresh();
		return null;
	}

	/** Do an act from a record's card: POST it, then mark the card done (`done`), or no longer done (null) once the records say how it stands again. */
	async function act(id: string, path: string, done: Done | null): Promise<void> {
		busy = id;
		const answer = await send(path, { id });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (!answer.ok) return;
		const was = decided.get(id);
		const next = new Map(decided);
		if (done) next.set(id, { done, comment: was?.comment ?? recs?.comments.find((n) => n.id === id), suggestion: was?.suggestion ?? recs?.suggestions.find((s) => s.id === id), marks: was?.marks ?? marks.filter((m) => m.id === id), on: shown });
		else next.delete(id);
		if (!done) await refresh();
		decided = next;
		if (done) await refresh();
		if (previewing === id) previewing = null;
	}

	/** Reply in record `id`'s thread from its card; the reply as filed, null where refused. */
	async function reply(id: string, body: string): Promise<Reply | null> {
		busy = id;
		const answer = await send('/api/reply', { id, body });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (answer.ok) await refresh();
		return answer.ok ? (answer.body.reply as Reply) : null;
	}

	/** Take reply `n` of record `id`'s thread back, from its card; true once done. */
	async function unreply(id: string, n: number): Promise<boolean> {
		busy = id;
		const answer = await send('/api/unreply', { id, reply: n });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (answer.ok) await refresh();
		return answer.ok;
	}

	/** Confirm that the Lean of the result whose card is open states what it states, as both stand. */
	async function confirm(result: number): Promise<void> {
		busy = `lean:${result}`;
		const answer = await send('/api/confirm', { v: shown, result });
		busy = null;
		confirmRefused = answer.ok ? null : words.confirmations.refused(answer.body.error, answer.body.message);
		if (answer.ok) await refresh();
	}

	/** Withdraw the confirmation `id` of the result whose card is open, made by mistake; the one before it, if any, stands again. */
	async function withdraw(result: number, id: string): Promise<void> {
		busy = `lean:${result}`;
		const answer = await send('/api/withdraw', { id });
		busy = null;
		confirmRefused = answer.ok ? null : words.confirmations.refused(answer.body.error, answer.body.message);
		if (answer.ok) await refresh();
	}

	/** What New note or Add a label last said on the card of the result `id`, until another card shows; and the label proposed for each result without one, by its id. */
	let madeOn = $state<{ id: number; made: Made } | null>(null);
	let proposals = $state<Record<string, string>>({});
	const cardId = $derived(card?.id ?? null);
	$effect(() => {
		void cardId;
		madeOn = null;
		const id = untrack(() => card?.confirming);
		const r = id === undefined ? null : untrack(() => results.find((x) => x.id === id));
		if (r && !r.labels.length && untrack(() => proposals[`${shown}:${r.id}`]) === undefined) void propose(r.id, untrack(() => shown));
	});

	async function propose(id: number, v: number | null): Promise<void> {
		const res = await fetch(`/api/label?v=${v}&result=${id}`, { cache: 'no-store' }).catch(() => null);
		const got = res?.ok ? ((await res.json()) as { label: string }) : null;
		if (got) proposals = { ...proposals, [`${v}:${id}`]: got.label };
	}

	/** Make a new note on the result `id`, from its card, linking by `label` where it has none (the one its card shows): the note written opens in a tab of its own; what the person's command did is said on the card. */
	async function noteOn(id: number, label: string): Promise<void> {
		busy = `lean:${id}`;
		const got = await noted.make({ v: shown, result: id, ...(label ? { label } : {}) }, '', '');
		busy = null;
		if (got.path) {
			close();
			ui.open(got.path);
		} else madeOn = { id, made: got };
	}

	/** Make a new note on the words selected, quoting their source; null once the note written is open in a tab of its own. */
	async function noteOnWords(title: string): Promise<Made | null> {
		const p = composing?.picked;
		if (!p) return null;
		const got = await noted.make({ v: shown, result: p.result, proof: p.proof ?? null, paragraph: p.paragraph ?? null }, p.quote, title);
		if (!got.path) return got;
		composing = null;
		window.getSelection()?.removeAllRanges();
		ui.open(got.path);
		return null;
	}

	/** Suggest `label` for the result `id`, as the person's suggestion, which marks the page once filed. */
	async function labelOn(id: number, label: string): Promise<void> {
		busy = `lean:${id}`;
		madeOn = { id, made: await noted.label(shown, id, label) };
		busy = null;
		if (!madeOn.made.refused) await refresh();
	}

	/** Whether a label suggested for the result `id` waits to be kept. */
	function suggested(id: number): boolean {
		return !!recs?.suggestions.some((x) => x.result === id && x.state === 'placed' && x.new.includes('\\label{') && !x.old.includes('\\label{'));
	}

	/** Show the result a note links to by `label` in the paper, as ⌘K does. */
	function toResult(label: string): void {
		const r = results.find((x) => x.labels.includes(label));
		if (!r) return;
		ui.open(null);
		ui.verbatim = false;
		showing = false;
		void tick().then(() => pages?.reveal(r.id));
	}

	/** A held card's place as its style, with the width it had before a preview widened it (`--base`), which all but the preview keep, so its buttons do not move. */
	function placed(at: { left: number; top: number; room: number; tall: number; settled: boolean }, width: number): string {
		return `left:${at.left}px; top:${at.top}px; width:${width}px; --base:${Math.min(CARD, at.room)}px` + (at.settled ? `; --tall:${at.tall}px` : '');
	}

	/** Whether a press at `t` is elsewhere than the pages, the reader's bar and a hover card, so lets a held card go; one on the pages is the click's to judge. */
	function away(t: Element): boolean {
		return !scroller.contains(t) && !t.closest?.('[role="toolbar"], .hovercard');
	}

	/** Close the card on screen, forgetting what was done on it. */
	function close(): void {
		const id = hovered ?? held;
		if (id && decided.has(id)) {
			const next = new Map(decided);
			next.delete(id);
			decided = next;
		}
		held = hovered = previewing = null;
	}

	/** The reader on screen, the paper or the PDF over it, and where it is; `reading` changes only when another reader is on screen, or none. */
	const onScreen = $derived(paper ? { pdf: pages, view: docView } : kind === 'pdf' || kind === 'review' ? { pdf: file, view: fileView } : null);
	const reading = $derived(onScreen?.view ? onScreen.pdf : null);
	/** What the bar shows of where the reader is: the reader on screen's, or, while another is laid out in its place, the last one's, so the bar keeps its controls through the change. */
	let lastView: Reading | null = null;
	const barView = $derived.by(() => {
		if (!onScreen) return (lastView = null);
		return (lastView = onScreen.view ?? lastView);
	});

	// the leader's commands for what Docs shows now
	$effect(() => {
		const at = reading;
		const view = () => untrack(() => onScreen?.view);
		const page = (by: number) => view() && at?.goToPage(view()!.page + by);
		const zoom = (by: 1 | -1) => view() && ui.setZoom(stepZoom(view()!.scale, by));
		ui.commands = {
			...(at ? { pageUp: () => page(-1), pageDown: () => page(1), page: () => bar?.focusPage(), zoomIn: () => zoom(1), zoomOut: () => zoom(-1), fit: () => ui.setZoom(null) } : {}),
			...(paper || together ? { marks: () => ui.showMarks(!ui.marks), next: () => step(1), previous: () => step(-1) } : {}),
			...((paper && pending) || kind === 'review' ? { copy: toggleCopy } : {}),
			...(kind === 'review' && paneWidth >= BESIDE ? { beside: () => ui.setBeside(!ui.beside) } : {}),
			...(ui.shown > 0 ? { moveLeft: () => ui.move(ui.shown, ui.shown - 1) } : {}),
			...(ui.tab && ui.shown < ui.tabs.length - 1 ? { moveRight: () => ui.move(ui.shown, ui.shown + 2) } : {}),
			...(ui.tab ? { close: () => ui.close(ui.shown) } : {})
		};
	});
</script>

<svelte:window
	onkeydown={(e) => {
		if (e.key !== 'Escape') return;
		composing = offered = quoting = null;
		close();
	}}
	onpointerdown={(e) => held && away(e.target as Element) && close()}
/>

<div class="docs">
	<div class="tabs" role="tablist" aria-label={words.tabs.label} use:strip={`${ui.shown} ${ui.tabs.length}`} use:reorder={(from, gap) => ui.move(from, gap)}>
		{#each ui.tabs as t, i (t.path ?? '')}
			{@const path = t.path ?? now?.document ?? listing?.document ?? null}
			{@const name = path?.split('/').pop() ?? ''}
			<!-- the document's, before loom serve has named it, keeps its place unseen -->
			<span class="tab" class:on={ui.shown === i} class:unnamed={!path}>
				<button role="tab" aria-selected={ui.shown === i} use:hovercard={{ text: t.path ?? words.tabs.main(path ?? ''), delay: QUICK }} onclick={() => ui.show(i)}>{name}</button>
				<button class="icon-button" aria-label={words.pane.close(path ?? name)} use:hovercard={{ text: words.tabs.closeHint(name, `${describe(ui.leader)} ${KEYS.close}`), delay: QUICK }} onclick={() => ui.close(i)}><Icon name="close" /></button>
			</span>
		{/each}
	</div>
	{#if kind !== 'empty'}
	<header>
		<span class="what">
			<!-- the file's name only where it is not the tab's: the review copy, or a .tex file the document reads shown as its source -->
			{#if kind === 'review' || (kind === 'document' && verbatim && sourceFile !== now?.document)}<span class="name">{kind === 'review' ? words.review.name(now?.document ?? '') : sourceFile}</span>{/if}
			{#if (kind === 'document' || kind === 'review') && (said || (showing && copying))}<span class="status" data-tone={status.tone} title={said || undefined}>{showing && copying ? words.review.building : said}</span>{/if}
		</span>
		<ReaderBar
			bind:this={bar}
			view={barView}
			steps={paper || kind === 'review' ? { at: held ? order.indexOf(held) + 1 : 0, count: order.length, off: !paper && !together } : null}
			copy={kind === 'review' ? 'on' : paper ? (showing ? 'busy' : pending ? 'off' : 'none') : null}
			beside={(paper || kind === 'review') && paneWidth >= BESIDE ? kind === 'review' : null}
			onpage={(n) => onScreen?.pdf?.goToPage(n)}
			onstep={step}
			oncopy={toggleCopy}
		/>
		{#if kind === 'document' || kind === 'markup' || kind === 'source' || kind === 'review'}
			<ViewMenu
				{verbatim}
				rendered={kind === 'source' ? words.view.sourceOnly : unrendered ? words.page.noEmacs : ''}
				keys={`${describe(ui.leader)} ${KEYS.view}`}
				marks={paper || together ? `${describe(ui.leader)} ${KEYS.marks}` : null}
				onchoose={(v) => {
					paperAgain();
					void tick().then(() => toggle(v));
				}}
			/>
		{/if}
	</header>
	{/if}
	{#if kind === 'markup' && unrendered}
		<p class="unrendered" role="note">{unrendered.why === 'failed' ? words.page.failed(unrendered.message) : words.page.noEmacs}</p>
	{/if}
	<div class="view" class:review={kind === 'review'} class:together bind:clientWidth={paneWidth} onscrollcapture={kept}>
		<!-- over the top of the pages, so the paper and its review copy stand at the same place, and what the band opens opens over them -->
		{#if copy && kind === 'review'}
			<div class="over"><ReviewBand said={copy.said} {named} onback={paperAgain} /></div>
		{:else if reviewSaid && kind === 'document'}
			<p class="over unrendered" role="note">{reviewSaid}</p>
		{/if}
		<div class="reader pages" class:under={!(paper || together)} class:unmarked={!ui.marks} bind:this={scroller} onpointerup={(e) => void selected(e)} onclick={clicked} onpointermove={pointed} onpointerleave={leave} onscroll={() => scrolled++} role="presentation">
			<div
				class="cards"
				bind:this={overlay}
				role="presentation"
				onpointerdown={(e) => {
					if (card && !(e.target as Element).closest('.composer')) held = card.id;
				}}
			>
				{#snippet notesOn(id: number)}
					{@const r = results.find((x) => x.id === id)}
					<Noted
						printed={r?.printed ?? ''}
						labels={r?.labels ?? []}
						proposed={proposals[`${shown}:${id}`] ?? ''}
						linking={noted.linking(r?.labels ?? [])}
						folder={noted.folder}
						command={!!mine.settings.notes.command}
						busy={busy === `lean:${id}`}
						made={madeOn?.id === id ? madeOn.made : null}
						suggested={suggested(id)}
						place={cardAt?.up ? 'above' : 'below'}
						onnote={(label) => noteOn(id, label)}
						onlabel={(label) => labelOn(id, label)}
						onopen={(path) => {
							close();
							ui.open(path);
						}}
					/>
				{/snippet}
				{#if card && cardAt}
					{@const style = placed(cardAt, cardWidth)}
					{#if card.confirming !== undefined}
						{@const id = card.confirming}
						{@const confirmation = recs?.confirmations?.find((x) => x.result === id)}
						{#if !confirmation}
							<ResultCard printed={results.find((r) => r.id === id)?.printed ?? ''} {style} place={cardAt.up ? 'above' : 'below'} onheight={measured} onclose={close} onpointerenter={stay} onpointerleave={leave}>
								{@render notesOn(id)}
							</ResultCard>
						{:else}
							<ConfirmCard
								printed={results.find((r) => r.id === id)?.printed ?? ''}
								{confirmation}
								busy={busy === card.id}
								refused={confirmRefused}
								{style}
								place={cardAt.up ? 'above' : 'below'}
								onheight={measured}
								onconfirm={() => confirm(id)}
								onwithdraw={() => withdraw(id, confirmation.id ?? '')}
								onclose={close}
								onpointerenter={stay}
								onpointerleave={leave}
							>
								{@render notesOn(id)}
							</ConfirmCard>
						{/if}
					{:else}
						{@const id = card.id}
						<RecordCard
							comment={card.comment}
							suggestion={card.suggestion}
							done={card.done}
							busy={busy === id}
							refused={refusals[id] || null}
							previewing={previewing === id}
							{style}
							place={cardAt.up ? 'above' : 'below'}
							onheight={measured}
							onkeep={() => act(id, '/api/keep', 'kept')}
							onundo={() => act(id, '/api/undo', 'undone')}
							ondiscard={() => act(id, '/api/discard', 'discarded')}
							onresolve={() => act(id, '/api/resolve', 'resolved')}
							ondelete={() => act(id, '/api/delete', 'deleted')}
							onreopen={() => act(id, '/api/reopen', null)}
							onredo={() => act(id, '/api/redo', null)}
							onreply={(text) => reply(id, text)}
							onunreply={(n) => unreply(id, n)}
							onpreview={() => {
								previewing = previewing === id ? null : id;
								if (previewing) void ensureCopy();
							}}
							onclose={close}
							onpointerenter={stay}
							onpointerleave={leave}
						>
							{#snippet preview()}
								<Preview {id} copy={copy && copy.said.basis === now?.review ? copy : null} busy={copying} failed={failed && failed.basis === now?.review ? failed.message : null} block={outlined?.block ?? null} scale={geometry?.scale ?? 1} />
							{/snippet}
						</RecordCard>
					{/if}
				{/if}
				{#if composing}
					{#each composing.lines as q, i (i)}
						<div class="picked" style={`left:${q.left}px; top:${q.top}px; width:${q.width}px; height:${q.height}px`}></div>
					{/each}
					{#key composing}
						<Composer
							picked={composing.picked}
							kind={composing.kind}
							printed={results.find((r) => r.id === composing?.picked.result)?.printed ?? ''}
							selected={composing.sel.text}
							unlabelled={results.find((r) => r.id === composing?.picked.result)?.labels.length === 0}
							style={composerStyle(composing)}
							onfile={fileOn}
							onnote={noteOnWords}
							onclose={() => (composing = null)}
						/>
					{/key}
				{/if}
				<!-- among the pages, so its button takes their ground -->
				{#if offered}<AtSelection range={offered.range} text={offer.text} at={offer.at} acts={offer.acts} hint={offer.hint} />{/if}
			</div>
		</div>
		<div class="reader file" class:under={kind !== 'pdf' && kind !== 'review'} data-file={kind === 'pdf' ? ui.opened : ''} bind:this={layer}></div>
		{#if kind === 'markup' && ui.opened}
			{#key ui.opened}
				<div class="text" class:under={verbatim} role="presentation" onpointerup={(e) => selectedOn(e.currentTarget, ui.opened)}>
					<Page
						bind:this={pageView}
						path={ui.opened}
						version={now?.pages ?? 0}
						printed={now?.pdf ?? 0}
						anchor={ui.anchor}
						onread={(p) => (unrendered = p && p.html === null ? p : null)}
						onfollow={follow}
						onresult={toResult}
						onselect={(p) => (passage = p)}
						linked={noted.linkedFrom(ui.opened ?? '')}
					/>
				</div>
			{/key}
		{/if}
		{#if verbatim && sourceFile}
			{#key sourceFile}
				<div class="text" role="presentation" onpointerup={(e) => selectedOn(e.currentTarget, sourceFile)}><Source bind:this={sourceView} path={sourceFile} version={now?.pages ?? 0} onselect={(p) => (passage = p)} /></div>
			{/key}
		{/if}
		{#if (kind === 'pdf' || kind === 'review') && unreadable}
			<p class="waiting">{words.pane.unreadable}</p>
		{:else if kind === 'empty' && now && !now.document && shared.documents.length > 1}
			<!-- several drafts and none named: the person names the main one here, as Settings › Documents does -->
			<div class="waiting">
				<p>{words.tree.several(shared.documents.length)}</p>
				{#each shared.documents as path (path)}<button class="choose" use:hovercard={{ text: words.tree.choose(path), delay: QUICK }} onclick={() => void shared.set('tex', 'main', path)}>{path}</button>{/each}
			</div>
		{:else if kind === 'empty'}
			<p class="waiting">{words.tabs.empty(ui.folded, `${describe(ui.leader)} ${KEYS.tree}`)}</p>
		{:else if kind === 'document' && !verbatim && shown === null && !broken}
			<p class="waiting">{status.words || words.pane.opening}</p>
		{/if}
		{#if ui.jumping}
			<Jump
				{results}
				onjump={(r) => {
					ui.jumping = false;
					ui.open(null);
					ui.verbatim = false;
					showing = false;
					pages?.reveal(r.id);
				}}
				onclose={() => (ui.jumping = false)}
			/>
		{/if}
	</div>
	{#if quoting}
		<AtSelection range={quoting.range} text={quoting.text} at={{ link: `/${quoting.file}`, name: quoting.file.split('/').pop() ?? quoting.file }} acts={[]} hint={words.selection.onFile} direct />
	{/if}
	{#if broken && kind !== 'empty' && !ui.opened}
		<section class="failed" aria-label={words.pane.error}>
			{#if broken.file}<h2>{stoppedAt(broken.file, broken.line)}</h2>{/if}
			<pre>{broken.message}</pre>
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
	.unnamed {
		visibility: hidden;
	}
	/* the file's name, and under it how its compile stands, in a slot of its own width, so nothing said there moves the bar */
	.what {
		flex: 0 0 auto;
		display: flex;
		flex-direction: column;
		justify-content: center;
		width: clamp(48px, 15%, 240px);
		min-width: 0;
		line-height: 1.25;
	}
	.name,
	.status {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.status {
		font-size: 11px;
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
	.view {
		flex: 1;
		position: relative;
		min-height: 0;
		background: var(--leaf);
	}
	.over {
		position: absolute;
		top: 0;
		left: 0;
		right: 0;
		z-index: 5;
		background: var(--paper);
		box-shadow: var(--float-shadow);
	}
	/* the review copy is framed in the colour of its band, so it is never taken for the paper; beside the paper, it alone is */
	.view.review:not(.together),
	.together .reader.file {
		background: var(--state-incomplete-wash);
		box-shadow: inset 0 0 0 3px var(--state-incomplete);
	}
	.together .reader.pages {
		right: 50%;
	}
	.together .reader.file {
		left: 50%;
	}
	.reader {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.reader.under {
		visibility: hidden;
	}
	/* a result's outline, unseen at rest: it flashes once ⌘K lands on it (`found`), and holds that look while its Lean's card is open (`open`) */
	.reader :global(.outline) {
		position: absolute;
		border: 1px solid transparent;
		border-radius: 3px;
		pointer-events: none;
	}
	.reader :global(.outline.after) {
		border-top-style: dashed;
	}
	.reader :global(.outline.before) {
		border-bottom-style: dashed;
	}
	.reader :global(.outline.open) {
		border-color: var(--outline-found);
		box-shadow: 0 0 0 2px var(--outline);
		background: var(--outline-found-wash);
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
	/* a result's glyph in a margin, centred on its first line, over the page's text so a click reaches it: a 28-pixel target placed clear of the paper's ink (set on it as the page is drawn), on a backing of the page's colour where both margins are inked; the glyph the paper's body type at its zoom, from 12 to 20 pixels; ◐ in the page's ink; one not yet confirmed a faint ○; on a result naming no Lean, its notes' page drawn at that size, faint and only while the pointer is over it where no note links to it; none while the marks are hidden */
	.reader :global(.glyph) {
		position: absolute;
		z-index: 2;
		width: 28px;
		height: 28px;
		margin-top: -14px;
		padding: 0;
		border: 0;
		border-radius: 6px;
		background: none;
		font: 700 clamp(12px, calc(var(--total-scale-factor) * 10px), 20px) / 28px var(--sans);
		text-align: center;
		color: var(--ink-faint);
		cursor: pointer;
	}
	.reader :global(.glyph.backed) {
		background-color: var(--page);
	}
	.reader :global(.glyph:hover) {
		background-image: linear-gradient(var(--neutral-wash), var(--neutral-wash));
	}
	.reader :global(.glyph[data-state='formalized']) {
		color: var(--state-accepted);
	}
	.reader :global(.glyph[data-state='stale']) {
		color: var(--state-stale);
	}
	.reader :global(.glyph[data-state='blocked']) {
		color: var(--state-incomplete);
	}
	.reader :global(.glyph[data-state='confirmed']) {
		color: var(--ink-soft);
	}
	.reader :global(.glyph[data-state='unconfirmed']),
	.reader :global(.glyph[data-state='note']) {
		font-weight: 400;
		opacity: 0.75;
	}
	/* a result naming no Lean: its notes' page in the page's ink where a note of the person's links to it */
	.reader :global(.glyph[data-state='noted']) {
		font-weight: 400;
		color: var(--ink-soft);
	}
	.reader :global(.glyph svg) {
		display: block;
		width: 1em;
		height: 1em;
		margin: auto;
	}
	.reader :global(.glyph:not([data-state])),
	.reader :global(.glyph[data-state='none']) {
		display: none;
	}
	.reader :global(.glyph[data-state='note']:not(.over)),
	.reader.unmarked :global(.glyph) {
		visibility: hidden;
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
	/* a record at rest, in its look (theme.css): a comment's words and a pending suggestion's; a comment on its unit whole that unit's first line underlined in its look's colour, a stale suggestion's dashed; none while View ▾ hides them */
	.reader :global(.mark) {
		position: absolute;
		pointer-events: none;
		border-radius: 2px;
		mix-blend-mode: multiply;
	}
	.reader :global(.mark.whole) {
		background: linear-gradient(var(--line), var(--line)) 0 100% / 100% var(--bar) no-repeat;
	}
	.reader :global(.mark.stale) {
		background: none;
		border-bottom: 2px dashed var(--state-stale);
	}
	.reader.unmarked :global(.mark) {
		display: none;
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
		max-width: calc(var(--base, 100%) - 22px);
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
	.choose {
		min-height: 28px;
		margin: 4px;
		padding: 3px 12px;
		font-family: var(--mono);
		font-size: 12.5px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.choose:hover {
		background: var(--neutral-wash);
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

