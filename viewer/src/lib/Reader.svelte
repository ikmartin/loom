<script lang="ts">
	// The reader of one of Docs' tabs (`tab`), under the strip that holds them (`Docs`): a document as its PDF, followed as `loom serve` compiles it, or another file of the quilt, a PDF in the same reader, as is a work of the library (`tab.work`), a Markdown or Org file as its page, an image as itself, and a `.tex` file that is no document's, or a file of any other kind, as its source. A document's reader, once shown, stays laid out while another tab is on screen (`on`), so it keeps its place and its marks without being drawn again. Of two on screen side by side, the one in the pane in use (`used`) answers the leader, Escape and a link's goal, and says where the person reads; a card held and a box being written in stay in the other. A new PDF replaces the old at the same place, a save that did not compile shows TeX's message under the last good PDF, and a document deleted, renamed or no longer beginning one says so over that PDF. It goes to a result ⌘K or a note's link names, its outline flashing (`ui.goal`). No result is outlined at rest: its outline shows only then and while its Lean's card is open. Selected words on the document, in a result, a proof or the prose between them, file a comment or a suggestion, kept as the LaTeX they came from. A Markdown or Org file takes them too, on its page and its source, kept as the file's own text: its page is marked as a PDF of one page whose points are pixels, each mark placed by what the page says of where its words come from (`passages.ts`), over the page and never in it, so nothing filed there draws it again. Nothing stands in a column beside the page: each comment and each pending suggestion marks its words, a stale suggestion a tab beside its statement, and hovering a mark shows its card over the page, by the words and never on them; a click holds it until ×, Escape or a click elsewhere, and the bar's arrows hold each in turn. A glyph by the first line of a result whose \lean names its Lean, in the right margin or else the left, wherever the paper leaves it clear of ink, says how the person's confirmation that the Lean states what it states stands, with Lean's verdict (◐ confirmed while Lean has not accepted its proof, ✓ confirmed and accepted, ↻ stale, ! blocked by a \todo in its statement), and opens the statement beside its Lean the same way, where Confirm is; one not yet confirmed a faint ○, a confirmation waiting. A result naming no Lean has the mark of the person's own notes there instead, a small page, shown where a note links to it and faint while the pointer is over it otherwise, which opens its card the same way: the notes that link to it, each opening in a tab of its own, New note, and, for a result with no label, Add a label, filed as the person's suggestion; a result naming its Lean shows the same at the foot of its Lean's card. Selected words show one quiet button at their end (`AtSelection`), whose menu opens the box that files on them, a comment, a suggestion or a new note chosen, or quotes them; on a file's page or source it offers Quote alone, comments and suggestions being a document's. View ▾ hides or shows the marks and the glyphs. Open in (an arrow icon), beside it on every file of the quilt, opens the file on screen outside loom (`OpenIn`): a text file, a document's source too, in the person's editor, a PDF or an image in its own application. The PDF's links are followed by a click or Enter (`pdf.ts`), a link to a file of the quilt opening it as a note's link does. The bar in the pane's head pages, zooms and fits the PDF on screen, and puts the review copy (the paper compiled once with each pending suggestion in red) in place of the paper at the same place, or beside it where the pane is wide enough; that one copy, asked for once a suggestion's card shows, also gives each suggestion's comparison, opened by its card's Preview over the frame (`Compare`): the passage cropped from the paper beside it cropped from the copy, or its source as a diff. A note's page lists the notes that link to it, and its links to results show them in the paper, the one the person has open where several hold the label, else the one they choose there. The view menu, or the leader's v, switches a document or a note between Rendered (the PDF, the page) and Verbatim (its source) at the same place: a note's by the line each block begins on, the PDF's through SyncTeX, which may show the source of a .tex file the document reads. Where the person reads, the view's edges and any selected words with them, or the words selected on a file's page or source with their lines, is told to the server for an agent to ask (`here.ts`).
	import type { PDFDocumentProxy } from 'pdfjs-dist';
	import { onMount, tick, untrack } from 'svelte';
	import {
		fileUrl,
		openOutside,
		pdfAt,
		records as recordsOf,
		report,
		review,
		send,
		sourceAt,
		about,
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
	import NoPdf from './NoPdf.svelte';
	import Noted from './Noted.svelte';
	import { noted, type Made } from './notes.svelte';
	import ResultCard from './ResultCard.svelte';
	import Composer from './Composer.svelte';
	import AtSelection, { type Act } from './AtSelection.svelte';
	import { unhyphenated } from './quote';
	import { float, rectOf, type Rect, type Spot } from './float';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { tell, type Selected } from './here';
	import { pdfUrl } from './library';
	import { selectedIn, type Passage } from './lines';
	import { boxesOf, pieces, reveal, written } from './passages';
	import { describe, KEYS } from './leader';
	import Jump from './Jump.svelte';
	import { anchorOf, classes, HEAD, marksOf, ordered, PAD, type Mark } from './marks';
	import { vars } from './looks';
	import { boxes } from './outline';
	import Page from './Page.svelte';
	import { fileOf } from './links';
	import type { FileLink, Geometry, PdfPages, Reading } from './pdf';
	import Compare from './Compare.svelte';
	import ReaderBar from './ReaderBar.svelte';
	import RecordCard from './RecordCard.svelte';
	import { edits } from './edits.svelte';
	import ReviewBand, { type Named } from './ReviewBand.svelte';
	import Said from './Said.svelte';
	import { shelf } from './shelf.svelte';
	import Source from './Source.svelte';
	import { statusOf, stoppedAt } from './status';
	import { told } from './tex';
	import Tex from './Tex.svelte';
	import { CARD as CARDS, mine } from './mine.svelte';
	import { shared } from './quilt.svelte';
	import { ui, type DocsTab, type Front } from './ui.svelte';
	import { isImage, isNote, settled } from './documents';
	import { giveNames } from './names';
	import { macrosOf } from './macros.svelte';
	import OpenIn from './OpenIn.svelte';
	import ViewMenu from './ViewMenu.svelte';
	import { docs as words } from './words/docs';
	import { preload } from './mathjax';
	import { stepZoom } from './zoom';

	/** Milliseconds the pointer rests on a mark before its card shows (on a Lean glyph, which it crosses on its way to the scrollbar, `NAMED`), and is away from both before it goes; away from a result before its faint notes' mark goes, `GRACE` too. */
	const DWELL = 80;
	const NAMED = 300;
	const GRACE = 300;
	/** A card's widest, in pixels, as rendered text's width in Settings sets it; a result's Lean beside its statement widens to the text block at the page's scale, as far as the view allows. */
	const CARD = $derived(CARDS[mine.settings.appearance.width]);
	/** Characters of a suggestion past which its card takes the text block's width. */
	const LONG = 400;
	/** The share of the view's height a card may take before its text scrolls. */
	const MOST = 0.85;
	/** Milliseconds after which a request for the review copy still unanswered is taken for lost, and a press asks again. */
	const STALLED = 45_000;
	/** Milliseconds a scroll rests before the tab's place is kept for a reload. */
	const REST = 150;
	/** The narrowest pane, in pixels, the review copy stands beside the paper in. */
	const BESIDE = 900;

	type Done = 'kept' | 'discarded' | 'resolved' | 'deleted' | 'undone' | 'closed';

	let { tab, on, now, connected, listing = null }: { tab: DocsTab; on: boolean; now: State | null; connected: boolean; listing?: Listing | null } = $props();
	/** Whether this is the reader in use, on screen in the pane the person last used. */
	const used = $derived(on && ui.tab === tab);
	/** The anchor the link that opened this tab names, until another file is opened. */
	const anchor = $derived(ui.anchor?.tab === tab ? ui.anchor : null);
	/** How the document stands, as `loom serve` says it; null before it has, and for any other file. */
	const doc = $derived(tab.document ? (now?.docs[tab.path] ?? null) : null);
	let shown = $state<number | null>(null);
	let results = $state<Result[]>([]);
	let outlined = $state.raw<Report | null>(null);
	let geometry = $state.raw<Geometry | null>(null);
	let recs = $state.raw<Records | null>(null);
	/** Selected words on the PDF or a note: what they map to, or why they map to nothing (`why`), their page, their lines' boxes in the column's pixels, the words as the server is told of them (`sel`), and, on a note, as Quote copies them (`as`) and the characters `at` of the text of digest `text` they are written as. */
	type Words = { v: number | string; picked: Picked | null; why?: string; as?: string; at?: [number, number]; text?: string; page: number; top: number; bottom: number; lines: Line[]; sel: Selected };
	type Line = { left: number; top: number; width: number; height: number };
	/** The selection offered its button and menu (`AtSelection`), until an act is chosen or the selection goes; `v` the PDF it was made on, and `picked` null until loom says where the words come from. */
	let offered = $state.raw<(Words & { range: Range }) | null>(null);
	/** The selection being filed on, as the act chosen from its menu. */
	let composing = $state.raw<(Words & { picked: Picked; kind: 'comment' | 'suggestion' | 'note' }) | null>(null);
	/** The lines of the words being filed on, kept marked while the box has the focus, and how far down the column it stands under them; on a note they follow the words, whose characters in the text last drawn are `stood`. */
	let filing = $state.raw<{ lines: Line[]; foot: number }>({ lines: [], foot: 0 });
	/** The layout of the pages `filing` is measured on. */
	let layout: Geometry | null = null;
	let stood = $state.raw<{ at: [number, number] | null; text: string } | null>(null);
	/** Words selected on a `.tex` file's source, offered Quote alone: as quoted, and as selected (`raw`). */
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
	/** A record acted on from its card while the card stays: what was done, the record as it was, its marks then, which place the card, and the PDF it was done on (`on`); none of these is drawn on the page, so an undone Keep shows nothing until the compile after it, or a note's page drawn after it, places it again. */
	let decided = $state.raw(new Map<string, { done: Done; comment?: Comment; suggestion?: Suggestion; marks: Mark[]; on: number | null; closing?: Reply }>());
	/** The suggestion compared in a window over the frame, opened by its card's Preview. */
	let comparing = $state<string | null>(null);
	let busy = $state<string | null>(null);
	let refusals = $state.raw<Record<string, string>>({});
	let confirmRefused = $state<string | null>(null);
	/** Where the card on screen stands, placed for its `height`: when it shows, when the pages are laid out anew, once its height is first known (`settled` after), and again whenever a new height no longer fits the view where it stands; `room` is how wide the view lets it grow, `tall` how tall (MOST of the view), `up` whether it stands above its words. */
	let cardAt = $state<{ id: string; left: number; top: number; room: number; tall: number; height: number; settled: boolean; up: boolean } | null>(null);
	let pages = $state.raw<PdfPages | null>(null);
	let reader = $state.raw<typeof PdfPages | null>(null);
	let file = $state.raw<PdfPages | null>(null);
	let docView = $state<Reading | null>(null);
	let fileView = $state<Reading | null>(null);
	let unreadable = $state(false);
	/** Whether a PDF of the quilt is drawn, at its tab's place. */
	let drawnFile = $state(false);
	let unrendered = $state<Rendered | null>(null);
	/** The review copy, asked for once a suggestion's card shows or the person asks to see it, and held only here for the source and suggestions it stands for: what each preview crops and what the bar puts on screen while `showing`; `copying` while it compiles, `failed` why there is none, `reviewSaid` why it closed. */
	let copy = $state.raw<{ pdf: Uint8Array; said: Reviewed; doc: Promise<PDFDocumentProxy>; drop: () => void; edits: string } | null>(null);
	let copying = $state(false);
	/** Why the last request for the copy brought none, for the source and suggestions it asked about; one loom serve answered (`answered`, a compile that failed) is not asked again until they change, one that got no answer is asked again at the next press. */
	let failed = $state<{ basis: number | undefined; message: string; answered: boolean; edits: string } | null>(null);
	/** The person's edits of this document's suggestions that differ from the agent's text, by id, which the review copy is compiled with, and as one key. */
	const editing = $derived(Object.fromEntries(Object.entries(edits).filter(([id, text]) => recs?.suggestions.some((s) => s.id === id && s.new !== text))));
	const edited = $derived(JSON.stringify(editing));
	/** The request under way, and when it was made, so a press long after it, which may never be answered, asks again. */
	let asking: { stop: AbortController; since: number } | null = null;
	let showing = $state(false);
	let reviewSaid = $state<string | null>(null);
	let paneWidth = $state(0);
	let pageView = $state<Page>();
	/** The words selected on a file's page or source, with the lines they stand on. */
	let passage = $state.raw<Passage | null>(null);
	let root: HTMLDivElement;
	let sourceView = $state<Source>();
	/** How much of a file too long to show whole is shown, '' for all of it. */
	let cut = $state('');
	let bar = $state<ReaderBar>();
	/** The document's pages with what stands over them, for a document alone, and the layer of a PDF of the quilt or the review copy, while one is on screen. */
	let scroller: HTMLDivElement = $state()!;
	let overlay: HTMLDivElement = $state()!;
	let layer = $state<HTMLDivElement>();
	let asked: number | null = null;
	const status = $derived(statusOf(now !== null && connected, doc, shown !== null, outlined?.provided));
	/** What the head says under the file's name of how its compile stands. */
	const said = $derived(status.words);
	const broken = $derived(doc?.last && !doc.last.ok ? doc.last : null);
	/** What is on screen: the document, its review copy, a PDF, a note, an image, or any other file as its source. */
	const kind = $derived(tab.document ? (showing && copy ? 'review' : 'document') : /\.pdf$/i.test(tab.path) ? 'pdf' : isNote(tab.path) ? 'markup' : isImage(tab.path) ? 'image' : 'source');
	/** The work of the library this tab holds, undefined once it is there no longer; and where the PDF of a tab that holds one is, '' for a work with none. */
	const work = $derived(tab.work && shelf.work(tab.work.id));
	const pdfAtUrl = $derived(!tab.work ? fileUrl(tab.path) : work?.pdf ? pdfUrl(work) : '');
	const verbatim = $derived(kind === 'source' || (kind === 'markup' && (tab.verbatim || !!unrendered)) || (kind === 'document' && tab.verbatim));
	const sourceFile = $derived(kind === 'document' ? (tab.source ?? tab.path) : tab.path);
	const paper = $derived(kind === 'document' && !verbatim);
	/** Whether this is a Markdown or Org file, marked on its page and its source alike; the records last read of it, not laid out yet where the text on screen is not theirs; and the digest of the text its page and its source each show. */
	const note = untrack(() => !tab.document) && untrack(() => kind === 'markup');
	let fetched = $state.raw<Records | null>(null);
	let drawing = $state<{ page?: string; source?: string }>({});
	const together = $derived(kind === 'review' && ui.beside && paneWidth >= BESIDE);
	const pending = $derived(!!recs?.suggestions.some((s) => s.state === 'placed' || s.state === 'stale'));
	const marks = $derived(marksOf(recs, outlined));
	/** Whether marks stand on what is on screen now. */
	const marked = $derived(paper || together || note);
	/** The document's place as it was kept, gone to once its first PDF is drawn. */
	let resume = untrack(() => (tab.document ? tab.at : null) ?? null);
	/** The documents open in tabs, with the version of each one's PDF, a change of which may change what a note's links to results say. */
	const open = $derived(ui.documents.join('\n'));
	const printed = $derived(ui.documents.map((d) => `${d} ${now?.docs[d]?.pdf ?? ''}`).join('\n'));
	/** A note's link to a result that several documents hold and nothing settles: its label, and each of them with the head it prints there, to choose from. */
	let choosing = $state.raw<{ label: string; holders: [string, string][] } | null>(null);
	giveNames(() => (note ? { note } : { ...outlined?.printed, macros: tab.document ? macrosOf(tab.path, shown) : undefined, nodes: recs?.nodes, go: (label) => (ui.goal = { document: tab.path, label }) }));
	/** Whether the stepper takes the comments for agents too; how many of them are marked; and the records it steps through. */
	let every = $state(false);
	const agents = $derived(ordered(marks.filter((m) => m.quiet)).length);
	const order = $derived(ordered(marks.filter((m) => every || !m.quiet)));

	// leaving the tab puts the paper back on screen
	$effect(() => {
		if (!on) showing = false;
	});

	// the review copy is dropped once the source or the suggestions it was made from change, or the server is gone, and said to be where it was on screen
	$effect(() => {
		const was = copy;
		if (!was || (connected && doc?.review === was.said.basis)) return;
		copy = null;
		was.drop();
		if (untrack(() => showing)) reviewSaid = connected ? words.review.dropped : null;
		showing = false;
	});

	/** Ask for the review copy once for the source and suggestions as they stand, unless it is here, on its way, or failed for them. */
	async function ensureCopy(): Promise<void> {
		const basis = doc?.review;
		const [mine, key] = [editing, edited];
		if ((copy?.said.basis === basis && copy?.edits === key) || (failed?.answered && failed.basis === basis && failed.edits === key)) return;
		if (asking && Date.now() - asking.since < STALLED) return;
		asking?.stop.abort();
		const ask = (asking = { stop: new AbortController(), since: Date.now() });
		copying = true;
		failed = null;
		const got = await review(tab.path, ask.stop.signal, fetch, mine);
		if (asking !== ask) return;
		asking = null;
		copying = false;
		if ('error' in got) {
			failed = { basis, message: got.error, answered: got.answered, edits: key };
			if (showing) reviewSaid = words.review.failed(got.error);
			showing = false;
		} else if (got.said.basis === doc?.review) {
			const task = import('./pdf').then(({ openPdf }) => openPdf(got.pdf));
			copy?.drop();
			copy = { ...got, doc: task.then((t) => t.promise), drop: () => void task.then((t) => t.destroy()), edits: key };
		}
		else if (showing) {
			reviewSaid = words.review.dropped;
			showing = false;
		}
	}

	/** The review copy on screen in place of the paper, or the paper again at the place the copy was read to; one that failed for the source as it stands says why. */
	function toggleCopy(): void {
		if (showing) return paperAgain();
		reviewSaid = failed?.answered && failed.basis === doc?.review && failed.edits === edited ? words.review.failed(failed.message) : null;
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


	// once its PDF is on screen, the document goes where it was asked to: where it sets the first line of a .tex file it reads, or to a result or another label
	$effect(() => {
		const goal = ui.goal;
		if (!used || goal?.document !== tab.path || (shown === null && !(goal.file && tab.verbatim))) return;
		untrack(() => {
			ui.goal = resume = reviewSaid = null;
			if (goal.file) {
				if (!tab.verbatim) void pdfAt(tab.path, goal.file, 1).then((at) => at && !tab.verbatim && pages?.goTo(at.page, at.y));
				return;
			}
			const r = results.find((x) => (goal.label === undefined ? x.id === goal.result : x.labels.includes(goal.label)));
			tab.verbatim = showing = false;
			ui.keepTabs();
			const spot = outlined?.labels?.find((x) => goal.label !== undefined && x.labels.includes(goal.label));
			if (r) void tick().then(() => pages?.reveal(r.id));
			else if (spot) void tick().then(() => pages?.goTo(spot.start.page, spot.start.y));
			else reviewSaid = words.notes.unfound(goal.label ?? '', tab.path);
		});
	});

	/** Switch between Rendered and Verbatim at the same place: a note by its lines, the document through SyncTeX. */
	async function toggle(to = !tab.verbatim): Promise<void> {
		if (to === tab.verbatim || !forms) return;
		if (kind === 'document') {
			if (to) {
				const here = pages?.here();
				const at = here ? await sourceAt(tab.path, here.page, here.y) : null;
				tab.source = at && at.file !== tab.path ? at.file : null;
				tab.verbatim = true;
				await tick();
				sourceView?.show(at?.line ?? 1);
			} else {
				const line = sourceView?.top() ?? 1;
				tab.verbatim = false;
				const at = await pdfAt(tab.path, tab.source ?? tab.path, Math.round(line));
				if (at) pages?.goTo(at.page, at.y);
			}
		} else {
			const line = (tab.verbatim ? sourceView : pageView)?.top() ?? 1;
			close();
			tab.verbatim = to;
			await tick();
			(to ? sourceView : pageView)?.show(line);
		}
		ui.keepTabs();
	}

	/** Open a file a note links to, as the file tree would. */
	function follow(path: string, anchor: string | null): void {
		const f = listing?.files.find((x) => x.path === path);
		if (f?.opens === 'app') void openOutside(path);
		else if (f?.opens) ui.choose(f, anchor, tab);
	}
	/** A link on the PDF to a file: a path from the PDF's folder, else the quilt's top, opened as a note's link opens it; one the quilt does not hold says so and opens nothing, as does any on a work of the library, whose paths are its authors'. */
	const toFile: FileLink = (raw) => {
		if (tab.work) return { says: words.links.unopened(raw), open: null };
		const got = fileOf(raw, tab.path.includes('/') ? tab.path.replace(/\/[^/]*$/, '') : '', (p) => !!listing?.files.some((f) => f.path === p));
		return 'path' in got ? { says: got.path, open: () => follow(got.path, got.anchor) } : { says: words.links.outside(got.outside), open: null };
	};
	const saved = $derived(now?.pages ?? 0);
	/** Another after each save of the text file or image shown, and once loom is started again, which follows only what it served. */
	const texts = $derived(`${now?.run}.${now?.texts?.[tab.path] ?? 0}`);

	/** Record on the tab where it is read: a PDF's page and height, else the line at the view's place. */
	function remember(): void {
		if (verbatim || kind === 'markup') tab.line = (verbatim ? sourceView : pageView)?.top() ?? tab.line;
		else if (kind === 'pdf') tab.at = file?.here() ?? tab.at;
		else if (kind === 'document') tab.at = pages?.here() ?? tab.at;
	}

	/** Keep the tab shown's place for a reload once a scroll has rested a moment, as well as when the page goes, which a browser may not say. */
	let resting: ReturnType<typeof setTimeout> | undefined;
	function kept(): void {
		clearTimeout(resting);
		resting = setTimeout(() => (remember(), ui.keepTabs()), REST);
	}

	onMount(() => {
		// a page or a source returns to its line, a PDF to its place as it is drawn
		if (tab.line && (verbatim || kind === 'markup')) void tick().then(() => (verbatim ? sourceView : pageView)?.show(tab.line ?? 1));
		let gone = false;
		void import('./pdf').then(({ PdfPages }) => {
			if (gone) return;
			reader = PdfPages;
			if (!tab.document) return;
			pages = new PdfPages(
				scroller,
				(version, got) => {
					if (version !== shown && held?.startsWith('lean:')) held = null;
					shown = version;
					results = got?.results ?? [];
					outlined = got;
					geometry = pages?.geometry() ?? null;
					void refresh(version);
				},
				{ selectable: true, overlay, onreading: (v) => (docView = v), links: toFile }
			);
			pages.setZoom(untrack(() => ui.zoomOf(tab)));
		});
		return () => {
			gone = true;
			clearTimeout(resting);
			pages?.destroy();
		};
	});

	// a source goes to the line a link names (`#L12`)
	$effect(() => {
		const line = kind === 'source' && /^L?(\d+)\b/.exec(anchor?.to ?? '')?.[1];
		if (line) void tick().then(() => sourceView?.show(Number(line), true));
	});

	$effect(() => {
		ui.places.set(tab, remember);
		const was = tab;
		return () => void (ui.places.get(was) === remember && ui.places.delete(was));
	});

	// each new PDF of the document, asked for once with its report; a server started again numbers its PDFs afresh, and one refused as replaced is asked for again with the next state
	$effect(() => {
		const v = doc?.pdf ?? null;
		if (!connected) asked = null;
		if (!pages || !connected || v === null || v === asked) return;
		asked = v;
		pages.show(`/api/pdf?${about(tab.path, { v })}`, v, report(tab.path, v)).then(
			() => {
				if (resume && ui.goal?.document !== tab.path) pages?.goTo(resume.page, resume.y);
				resume = null;
			},
			() => {
				if (asked === v) asked = null;
			}
		);
	});

	// each reader at its tab's zoom
	$effect(() => {
		const zoom = ui.zoomOf(tab);
		pages?.setZoom(zoom);
		file?.setZoom(zoom);
	});

	// a save asks for the records again, so a confirmation reads stale or blocked as the source stands even while the PDF does not change or the save does not compile; so does any change to the logs, an act in Review or an agent's note
	$effect(() => {
		void [saved, now?.records];
		untrack(() => void refresh());
	});

	// a PDF of the quilt opens where its tab was last read, else at its first page; the review copy opens where the document stands, and beside it scrolls with it
	$effect(() => {
		const copied = kind === 'review' ? copy : null;
		// an image's own events say whether it reads, which may come before the reader of PDFs does
		if (kind !== 'image') unreadable = false;
		const on = layer;
		if (!reader || !on || !(copied || (kind === 'pdf' && pdfAtUrl))) return;
		const opened = new reader(on, () => {}, { onreading: (v) => (fileView = v), links: toFile });
		opened.setZoom(untrack(() => ui.zoomOf(tab)));
		file = opened;
		const at = untrack(() => (copied ? pages?.here() : tab.at));
		opened.show(copied ? copied.pdf : pdfAtUrl, 1).then(
			() => {
				if (at) opened.goTo(at.page, at.y);
				drawnFile = file === opened;
			},
			() => {
				if (file === opened) unreadable = true;
			}
		);
		const stop = copied ? alongside(opened, on) : () => {};
		return () => {
			stop();
			opened.destroy();
			file = null;
			fileView = null;
			drawnFile = false;
			on.replaceChildren();
		};
	});

	// and goes to the page a link names, on screen already or not
	$effect(() => {
		const page = used && kind === 'pdf' && drawnFile && ui.goal?.document === tab.path && ui.goal.page;
		if (!page) return;
		ui.goal = null;
		untrack(() => file)?.goToPage(page);
	});

	/** Keep the review copy at the paper's place while the two stand side by side, whichever is scrolled; what stops it. */
	function alongside(copied: PdfPages, layer: HTMLElement): () => void {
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

	/** Keep the card held open on a comment an agent resolved, as `got` says, so that what the person was reading or writing on it stays, with who resolved it and why; and let it go once `got` has the comment open again, as after a reply whose answer was lost. */
	function closedUnder(got: Records): void {
		const back = [...decided].filter(([d, x]) => x.done === 'closed' && got.comments.some((n) => n.id === d)).map(([d]) => d);
		if (back.length) decided = new Map([...decided].filter(([d]) => !back.includes(d)));
		const id = held;
		const closing = id && got.closed?.[id];
		const comment = closing && !decided.has(id) ? recs?.comments.find((n) => n.id === id) : undefined;
		if (id && closing && comment) decided = new Map(decided).set(id, { done: 'closed', comment, marks: marks.filter((m) => m.id === id), on: shown, closing });
	}

	/** The records of the PDF on screen, marked on it. */
	async function refresh(version = shown): Promise<void> {
		if (note) {
			fetched = (await recordsOf(tab.path).catch(() => null)) ?? fetched;
			if (fetched?.comments.length || fetched?.suggestions.length) preload();
			return;
		}
		// a PDF the server has replaced is not asked about: the records come with the new one, once it is drawn
		if (version === null || (doc?.pdf != null && version !== doc.pdf)) return;
		const got = await recordsOf(tab.path, version).catch(() => null);
		if (!got || version !== shown) return;
		closedUnder(got);
		recs = got;
		if (got.comments.length || got.suggestions.length) preload();
		// an undone Keep is placed again by the compile after it: from then on its card is the edit as it stands
		const placed = [...decided].filter(([, d]) => d.done === 'undone' && d.on !== null && version > d.on);
		if (placed.length) decided = new Map([...decided].filter(([id]) => !placed.some(([p]) => p === id)));
	}

	// a note's records are laid over its page or its source as either is drawn, typeset, resized or moved sideways, by the width around it or in a block that scrolls; before its first paint, so no mark is seen where its words no longer are
	$effect(() => {
		const at = note ? overlay?.parentElement : null;
		if (!at) return;
		scroller = at as HTMLDivElement;
		const sheet = at.querySelector<HTMLElement>('.body, pre');
		const text = verbatim ? drawing.source : drawing.page;
		const got = fetched?.digest === text ? fetched : null;
		const words = stood?.text === text ? stood?.at : null;
		if (!sheet || !(got || words)) return;
		const again = () => {
			if (got) lay(sheet, got);
			if (words) filing = linesOf(words, untrack(() => filing.foot));
		};
		const watch = new ResizeObserver(() => (again(), reveals()));
		watch.observe(sheet);
		watch.observe(at);
		sheet.addEventListener('scroll', again, { capture: true, passive: true });
		return () => {
			watch.disconnect();
			sheet.removeEventListener('scroll', again, { capture: true });
		};
	});

	// the words being filed on are found again in each text of the note drawn since they were chosen, and unmarked until they are
	$effect(() => {
		const [words, text] = [note ? composing : null, verbatim ? drawing.source : drawing.page];
		if (!words?.at || !text) return void (stood = null);
		if (words.text === text) return void (stood = { at: words.at, text });
		let past = false;
		filing = { lines: [], foot: untrack(() => filing.foot) };
		void send('/api/selection', { document: tab.path, digest: text, chosen: words.picked.chosen }).then((got) => {
			if (!past) stood = { at: got.ok ? (got.body.at as [number, number]) : null, text };
		});
		return () => (past = true);
	});

	// on a document they, and the box under them, follow the pages as these are laid out anew, for another zoom or another width
	$effect(() => {
		const [now, page] = [geometry, (composing?.page ?? 0) - 1];
		const [a, b] = [layout?.pages[page], now?.pages[page]];
		if (note || !a || !b || now === layout) return;
		const by = now!.scale / layout!.scale;
		const down = (y: number) => b.top + (y - a.top) * by;
		const was = untrack(() => filing);
		filing = { lines: was.lines.map((q) => ({ left: b.left + (q.left - a.left) * by, top: down(q.top), width: q.width * by, height: q.height * by })), foot: down(was.foot) };
		layout = now;
		reveals();
	});

	/** Bring the box being written in back into view where a new width took it out. */
	function reveals(): void {
		if (untrack(() => composing)) void tick().then(() => overlay.querySelector('.composer')?.scrollIntoView({ block: 'nearest' }));
	}

	/** The lines on which characters `at` of a note stand, and the foot of the last, `foot` where none shows. */
	function linesOf(at: [number, number], foot: number): typeof filing {
		const lines = boxesOf(pieces(scroller), at, scroller).map((q) => ({ left: q.left, top: q.top, width: q.right - q.left, height: q.bottom - q.top }));
		const last = lines.at(-1);
		return { lines, foot: last ? last.top + last.height : foot };
	}

	/** Lay the records `got` of a note over its `sheet`, as one page whose points are pixels, measured down from the top: each one's words, or the first line of the block it stands on. */
	function lay(sheet: HTMLElement, got: Records): void {
		const all = pieces(sheet);
		const spot = <T extends Comment | Suggestion>(r: T): T => {
			const head = r.block ? boxesOf(all, r.block, scroller)[0] : undefined;
			const words = r.place ? boxesOf(all, r.place, scroller) : [];
			return { ...r, boxes: (words.length || !r.place || !head ? words : [head]).map((q) => [1, q.left, -q.bottom, q.right, -q.top]), at: head ? { page: 1, y: -head.bottom + HEAD.below + 1 } : null };
		};
		closedUnder(got);
		recs = { ...got, comments: got.comments.map(spot), suggestions: got.suggestions.map(spot) };
		const [view, box, column] = [scroller.getBoundingClientRect(), sheet.getBoundingClientRect(), sheet.querySelector('.line > [data-at]') ?? sheet];
		const [inner, pad] = [column.getBoundingClientRect(), Number.parseFloat(getComputedStyle(column).paddingLeft)];
		outlined = { block: { paper: 0, left: inner.left - view.left + pad, width: inner.width - 2 * pad, top: 0, height: box.height }, results: [] };
		geometry = { version: 0, scale: 1, pages: [{ top: 0, left: box.left - view.left, width: box.width, height: box.height, points: [box.width, 0] }] };
		const back = [...decided].filter(([id, d]) => d.done === 'undone' && got.suggestions.some((x) => x.id === id)).map(([id]) => id);
		if (back.length) decided = new Map([...decided].filter(([id]) => !back.includes(id)));
	}

	/** The records drawn on the page: all but those acted on from a card still on screen. */
	const drawn = $derived(recs && { ...recs, comments: recs.comments.filter((n) => !decided.has(n.id)), suggestions: recs.suggestions.filter((x) => !decided.has(x.id)) });
	/** What the bar says of a note's records with no mark on what is on screen: those Verbatim shows, and those whose words are gone from the file, which Review lists but for a comment only the person has written in. */
	const unshown = $derived.by(() => {
		const marked = new Set(marks.map((m) => m.id));
		const left = note && drawn ? [...drawn.comments, ...drawn.suggestions].filter((r) => r.state !== 'kept' && !marked.has(r.id)) : [];
		const own = left.filter((r): r is Comment => !r.block && 'quote' in r && [r, ...(r.thread ?? [])].every((x) => x.by === 'person'));
		const verbatim = left.filter((r) => r.block).length;
		return left.length ? words.unshown(verbatim, left.length - verbatim - own.length, own.map((r) => r.body || r.quote)) : null;
	});
	/** How many of the person's notes link to each result, by its id, read again as the quilt's notes change. */
	const linked = $derived(new Map(results.map((r) => [r.id, noted.linking(r.labels).length] as const).filter(([, n]) => n)));
	$effect(() => pages?.mark(drawn, shared.settings.variants, linked));

	/** The card on screen: the one the pointer rests on, else the one held; a record as the last records give it, or as it was when an act on its card was done. */
	const card = $derived.by(() => {
		const id = hovered ?? held;
		if (!id) return null;
		if (id.startsWith('lean:')) return { id, confirming: Number(id.slice(5)) };
		const was = decided.get(id);
		if (was) return { id, comment: was.comment ?? null, suggestion: was.suggestion ?? null, done: was.done, closing: was.closing };
		const comment = recs?.comments.find((n) => n.id === id);
		const suggestion = recs?.suggestions.find((s) => s.id === id && (s.state === 'placed' || s.state === 'stale'));
		return comment || suggestion ? { id, comment: comment ?? null, suggestion: suggestion ?? null, done: null } : null;
	});

	/** Where a card's words stand on the pages, in their pixels: a record's marks, or a result's statement on its head's page. */
	function rectFor(id: string): Spot | null {
		if (id.startsWith('lean:')) {
			const r = results.find((x) => x.id === Number(id.slice(5)));
			return r && outlined?.block ? rectOf(boxes(r, outlined.block), geometry) : null;
		}
		return rectOf(decided.get(id)?.marks ?? marks.filter((m) => m.id === id), geometry);
	}

	/** Place card `id`, `height` pixels tall, by its words within the view as it stands; null where its words are not on the pages. */
	function place(id: string, height: number): typeof cardAt {
		const at = rectFor(id);
		if (!at) return null;
		// within the view, and never past the page's right edge
		const edge = Math.max(...(geometry?.pages ?? []).map((p) => p.left + p.width));
		const view = { left: scroller.scrollLeft, top: scroller.scrollTop, right: Math.min(scroller.scrollLeft + scroller.clientWidth, edge), bottom: scroller.scrollTop + scroller.clientHeight };
		const tall = Math.round(MOST * scroller.clientHeight);
		const where = float(at, { width: Math.min(CARD, scroller.clientWidth - 24), height }, view);
		return { id, left: where.left, top: where.top, room: view.right - 8 - where.left, tall, height, settled: false, up: where.top < at.top };
	}

	// a card is placed when it shows and when the pages are laid out anew, at the height the card on screen last had, which a card drawn anew measures again; it does not follow a scroll
	$effect(() => {
		const id = card?.id;
		void geometry;
		cardAt = id ? untrack(() => place(id, cardAt?.height ?? 120)) : null;
	});

	/** The card's height, first known, places it; changed after that (an act, a reply box, a thread), the card keeps its top while it still fits the view there, so nothing moves under the pointer, a record's card above its words its foot, so it stays clear of them, and is placed again where neither fits. */
	function measured(px: number): void {
		if (!px || !cardAt || px === cardAt.height) return;
		const top = cardAt.up && !cardAt.id.startsWith('lean:') ? cardAt.top + cardAt.height - px : cardAt.top;
		const fits = cardAt.settled && top >= scroller.scrollTop + 8 && top + px <= scroller.scrollTop + scroller.clientHeight - 8;
		const again = fits ? null : place(cardAt.id, px);
		cardAt = again ? { ...again, settled: true } : { ...cardAt, top, height: px, settled: true };
	}

	/** The card's width: its own, or, a result's Lean beside its statement, the text block at the page's scale, as far as the view lets it grow. */
	const cardWidth = $derived.by(() => {
		if (!cardAt) return CARD;
		const base = cardBase;
		const block = outlined?.block;
		const lean = cardAt.id.startsWith('lean:') && !!recs?.confirmations?.some((x) => `lean:${x.result}` === cardAt?.id);
		return lean && block && geometry ? Math.max(base, Math.min(cardAt.room, (block.width + 12) * geometry.scale + 22)) : base;
	});

	/** The card's width before a Lean beside its statement widens it: its own, or, for a suggestion longer than LONG characters, the text block's at the page's scale (1.6 cards where unknown), as far as the view lets it grow. */
	const cardBase = $derived.by(() => {
		if (!cardAt) return CARD;
		const s = card?.suggestion;
		if (!s || s.old.length + s.new.length + (s.body?.length ?? 0) < LONG) return Math.min(CARD, cardAt.room);
		const block = outlined?.block;
		const wide = block && geometry ? (block.width + 12) * geometry.scale + 22 : CARD * 1.6;
		return Math.min(Math.max(CARD, wide), cardAt.room);
	});

	// a suggestion's card asks for the review copy its comparison crops, so a press of Preview compiles nothing
	$effect(() => {
		if (tab.document && card?.suggestion?.state === 'placed' && !card.done && connected) untrack(() => void ensureCopy());
	});

	/** The smallest of the elements `selector` finds on the pointer's page that the pointer is in, hidden ones aside; a comment for agents only where nothing else is, so it never keeps the person from one of theirs. */
	function under(e: PointerEvent, selector: string): HTMLElement | null {
		const hits = [...((note ? scroller : (e.target as HTMLElement).closest('.page'))?.querySelectorAll<HTMLElement>(selector) ?? [])]
			.map((el) => ({ el, r: el.getBoundingClientRect() }))
			.filter(({ r }) => r.width > 0 && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom);
		const quiet = (x: { el: HTMLElement }) => Number(x.el.classList.contains('quiet'));
		hits.sort((a, b) => quiet(a) - quiet(b) || a.r.width * a.r.height - b.r.width * b.r.height);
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
		if (!tab.document) return;
		for (const el of scroller.querySelectorAll<HTMLElement>('.outline')) el.classList.toggle('open', Number(el.dataset.result) === open);
		for (const el of scroller.querySelectorAll<HTMLElement>('.glyph')) el.classList.toggle('over', [open, over].includes(Number(el.dataset.result)));
	});

	/** Where the filing box stands: under the selection's last line, within its page. */
	function composerStyle(c: NonNullable<typeof composing>): string {
		const p = geometry?.pages[c.page - 1];
		const width = Math.min(440, (p?.width ?? 480) - 48);
		return `left:${(p?.left ?? 0) + 24}px; top:${filing.foot + 8}px; width:${width}px`;
	}

	/** A selection on the document's text, or a note's, once the pointer is up or the selection settles: offered the button at once, then what loom says of where it came from in the source, which adds the acts that file on it. */
	async function selected(e?: PointerEvent): Promise<void> {
		if (e && overlay.contains(e.target as Node)) return;
		await new Promise((done) => setTimeout(done));
		const sel = window.getSelection();
		const text = sel?.toString() ?? '';
		const v = shown;
		if (!sel || sel.isCollapsed || !text.trim()) return;
		const range = sel.getRangeAt(0);
		const view = scroller.getBoundingClientRect();
		const dx = scroller.scrollLeft - view.left;
		const dy = scroller.scrollTop - view.top;
		const r = range.getBoundingClientRect();
		const lines = [...range.getClientRects()].filter((q) => q.width > 1).map((q) => ({ left: q.left + dx, top: q.top + dy, width: q.width, height: q.height }));
		const stands = { range, picked: null, top: r.top + dy, bottom: r.bottom + dy, lines };
		if (note) {
			const got = selectedIn(scroller);
			const at = got && written(scroller, range);
			if (!got) return;
			held = hovered = composing = null;
			const asked = (offered = { ...stands, ...(Array.isArray(at) ? { lines: linesOf(at, 0).lines, at, text: verbatim ? drawing.source : drawing.page } : {}), v: '', page: 1, as: got.text, sel: { page: 1, x: 0, y: 0, text, box: [0, 0, 0, 0] }, ...(at === 'away' || !at ? { why: at ?? 'no-place' } : {}) });
			if (asked.why) return;
			const answer = await send('/api/selection', { document: tab.path, digest: asked.text ?? '', at });
			const picked = answer.ok ? (answer.body as unknown as Picked) : null;
			if (offered === asked) offered = { ...asked, v: picked?.v ?? '', picked, ...(picked ? {} : { why: answer.body.error ?? '' }) };
			return;
		}
		if (v === null || !geometry) return;
		const page = range.startContainer.parentElement?.closest<HTMLElement>('.page');
		if (!page || !scroller.contains(page) || !page.querySelector('.textLayer')?.contains(range.startContainer)) return;
		const n = Number(page.dataset.page);
		const at = page.getBoundingClientRect();
		const scale = geometry.scale;
		const x = ((r.left + r.right) / 2 - at.left) / scale;
		const y = geometry.pages[n - 1].points[1] - ((r.top + r.bottom) / 2 - at.top) / scale;
		const foot = geometry.pages[n - 1].points[1];
		const box: Selected['box'] = [(r.left - at.left) / scale, foot - (r.bottom - at.top) / scale, (r.right - at.left) / scale, foot - (r.top - at.top) / scale];
		held = hovered = null;
		composing = null;
		const asked = (offered = { ...stands, v, page: n, sel: { page: n, x, y, text, box: box.map((v) => Math.round(v * 10) / 10) as Selected['box'] } });
		const answer = await send('/api/selection', { document: tab.path, v, page: n, x, y, text });
		if (answer.ok && v === shown && offered === asked) offered = { ...asked, picked: answer.body as unknown as Picked };
	}

	/** Words selected on a `.tex` file's source (`within`, of `file`), once the pointer is up, are offered Quote. */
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
			if (!used || pressed || !sel || sel.isCollapsed || composing || offered?.sel.text === t || quoting?.raw === t) return;
			const node = sel.getRangeAt(0).commonAncestorContainer;
			const text = (node instanceof Element ? node : node.parentElement)?.closest<HTMLElement>('.text');
			if (scroller?.contains(node)) void selected();
			else if (text && root.contains(text)) selectedOn(text, sourceFile);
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
		if (composing) [filing, layout] = [{ lines: composing.lines, foot: composing.bottom }, geometry];
		offered = null;
	}

	/** What the menu at words on the PDF or a note offers before Quote, where they are, and its button's hover card. */
	const offer = $derived.by(() => {
		const p = offered?.picked;
		const r = results.find((x) => x.id === p?.result);
		const head = p?.head || r?.printed || '';
		const at = r?.labels.length ? { link: `loom:${r.labels[0]}`, name: head } : { link: `/${tab.path}`, name: head || tab.path };
		// the words as their LaTeX where loom mapped them, else as the PDF prints them
		const text = p?.quote || offered?.as || unhyphenated(offered?.sel.text ?? '');
		if (note) at.name = tab.path.split('/').pop() ?? tab.path;
		if (!p) return { acts: [], at, text, hint: offered?.why === undefined ? words.selection.unmapped : words.selection.nowhere(offered.why) };
		if (p.result === null && p.paragraph == null) return { acts: [], at, text, hint: words.selection.noSource };
		const acts: Act[] = [
			{ label: words.records.comment, hint: words.records.commentHint, run: () => compose('comment') },
			...(p.quote ? [{ label: words.selection.suggest, hint: words.records.suggestHint, run: () => compose('suggestion') }] : []),
			{ label: words.notes.newNote, hint: words.notes.hint, run: () => compose('note') }
		];
		return { acts, at, text, hint: p.quote ? words.selection.onPdf : words.selection.noWords };
	});

	// where the person reads, told to the server for an agent to ask: the view, the file of the tab shown, its source or its PDF, the edges of the view and the selected words
	$effect(() => {
		void scrolled;
		if (!used) return;
		const edges = kind === 'document' && !verbatim && ui.view === 'docs' ? untrack(() => pages?.view()) : null;
		const selected = ui.view === 'docs' && passage && passage.file === (verbatim ? sourceFile : tab.path) ? passage : null;
		tell({ view: ui.view, opened: tab.work ? words.works.here(tab.work.name, tab.work.id) : tab.path, verbatim, v: shown, top: edges?.top ?? null, bottom: edges?.bottom ?? null, selection: edges ? ((composing ?? offered)?.sel ?? null) : null, passage: selected });
	});

	/** A click on a mark, or on a Lean glyph in the margin, holds its card; a click elsewhere on the pages lets it go, as does one on a link, which `pdf.ts` follows even where a mark lies on its words. */
	function clicked(e: MouseEvent): void {
		if (e.defaultPrevented) {
			// a link followed: no card held, nor one the pointer's rest on it was about to show
			clearTimeout(hovering);
			held = hovered = null;
			return;
		}
		if (overlay.contains(e.target as Node) || !window.getSelection()?.isCollapsed || (note && (e.target as Element).closest('a, input, button'))) return;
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
			const here = note ? { page: 1, y: -scroller.scrollTop } : (pages?.here() ?? { page: 1, y: Infinity });
			const firsts = order.map((id) => marks.find((m) => m.id === id)!);
			const below = firsts.findIndex((m) => m.page > here.page || (m.page === here.page && m.top <= here.y));
			i = by > 0 ? (below < 0 ? order.length : below) - 1 : below < 0 ? order.length : below;
		}
		const id = order[(i + by + order.length) % order.length];
		const record = recs?.comments.find((n) => n.id === id) ?? recs?.suggestions.find((s) => s.id === id);
		const at = record && anchorOf(record, outlined);
		if (at && note) {
			scroller.scrollTop = -at.y - 40;
			if (record.place) reveal(scroller, record.place);
		} else if (at) pages?.goTo(at.page, at.y + 40);
		hovered = null;
		held = id;
	}

	/** What a request says of the words `p`, selected on the PDF, or the text of a note, `v`: what they stand in there, and what finds them again in a PDF that replaced it (`chosen`). */
	function chosenOn(v: number | string, p: Picked): object {
		return { document: tab.path, v, result: p.result, proof: p.proof ?? null, paragraph: p.paragraph ?? null, chosen: p.chosen };
	}

	async function fileOn(kind: 'comment' | 'suggestion', text: string, why: string, variant: string): Promise<string | null> {
		const p = composing?.picked;
		if (!composing || !p || (p.result === null && p.paragraph == null)) return null;
		const at = { ...chosenOn(composing.v, p), span: p.quote ? p.span : null, ...(variant ? { variant } : {}) };
		const answer =
			kind === 'comment'
				? await send('/api/comments', { ...at, quote: p.quote, body: text })
				: await send('/api/suggestions', { ...at, old: p.quote, new: text, body: why });
		if (!answer.ok) return words.records.refused(answer.body.error, answer.body.message);
		composing = null;
		window.getSelection()?.removeAllRanges();
		await refresh();
		return null;
	}

	/** Do an act from a record's card: POST it, then mark the card done (`done`), or no longer done (null) once the records say how it stands again. */
	async function act(id: string, path: string, done: Done | null): Promise<void> {
		busy = id;
		const text = path === '/api/keep' && id in edits ? edits[id] : undefined;
		const answer = await send(path, { document: tab.path, id, ...(text === undefined ? {} : { new: text }) });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (!answer.ok) return;
		const was = decided.get(id);
		const next = new Map(decided);
		const s = was?.suggestion ?? recs?.suggestions.find((x) => x.id === id);
		const suggestion = s && done === 'kept' ? { ...s, edited: text === undefined || text === s.new ? null : text } : s;
		if (text !== undefined) delete edits[id];
		if (done) next.set(id, { done, comment: was?.comment ?? recs?.comments.find((n) => n.id === id), suggestion, marks: was?.marks ?? marks.filter((m) => m.id === id), on: shown });
		else next.delete(id);
		if (!done) await refresh();
		decided = next;
		if (done) await refresh();
	}

	/** Do an act from the window comparing suggestion `id`, which closes once it is done and says why where it is refused. */
	async function fromCompare(path: string, done: Done | null): Promise<void> {
		const id = comparing;
		if (!id) return;
		await act(id, path, done);
		if (comparing === id && !refusals[id]) comparing = null;
	}

	/** The suggestion compared, while it is pending or stale. */
	const compared = $derived(comparing ? (recs?.suggestions.find((s) => s.id === comparing && (s.state === 'placed' || s.state === 'stale')) ?? null) : null);

	/** Reply in record `id`'s thread from its card, as the reply `key`, reopening the comment in the same act where an agent resolved it under the person; the reply as filed, null where refused. */
	async function reply(id: string, body: string, key: string): Promise<Reply | null> {
		busy = id;
		const answer = await send('/api/reply', { id, body, reply: key, ...(decided.get(id)?.done === 'closed' ? { reopen: true } : {}) });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (answer.ok) await refresh(); // which lets go of a comment it finds open again
		return answer.ok ? (answer.body.reply as Reply) : null;
	}

	/** Take the reply `key` of record `id`'s thread back, from its card; true once done. */
	async function unreply(id: string, key: string): Promise<boolean> {
		busy = id;
		const answer = await send('/api/unreply', { id, reply: key });
		busy = null;
		refusals = { ...refusals, [id]: answer.ok ? '' : words.records.refused(answer.body.error, answer.body.message) };
		if (answer.ok) await refresh();
		return answer.ok;
	}

	/** Confirm that the Lean of the result whose card is open states what it states, as both stand. */
	async function confirm(result: number): Promise<void> {
		busy = `lean:${result}`;
		const answer = await send('/api/confirm', { document: tab.path, v: shown, result });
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
		const res = await fetch(`/api/label?${about(tab.path, { v: v ?? '', result: id })}`, { cache: 'no-store' }).catch(() => null);
		const got = res?.ok ? ((await res.json()) as { label: string }) : null;
		if (got) proposals = { ...proposals, [`${v}:${id}`]: got.label };
	}

	/** Make a new note on the result `id`, from its card, linking by `label` where it has none (the one its card shows): the note written opens in a tab of its own; what the person's command did is said on the card. */
	async function noteOn(id: number, label: string): Promise<void> {
		busy = `lean:${id}`;
		const got = await noted.make({ document: tab.path, v: shown, result: id, ...(label ? { label } : {}) }, '', '');
		busy = null;
		if (got.path) {
			close();
			ui.open(got.path, false, null, tab);
		} else madeOn = { id, made: got };
	}

	/** Make a new note on the words selected, quoting their source; null once the note written is open in a tab of its own. */
	async function noteOnWords(title: string): Promise<Made | null> {
		if (!composing) return null;
		const p = composing.picked;
		const got = await noted.make(chosenOn(composing.v, p), p.quote, title);
		if (!got.path) return got;
		composing = null;
		window.getSelection()?.removeAllRanges();
		ui.open(got.path, false, null, tab);
		return null;
	}

	/** Suggest `label` for the result `id`, as the person's suggestion, which marks the page once filed. */
	async function labelOn(id: number, label: string): Promise<void> {
		busy = `lean:${id}`;
		madeOn = { id, made: await noted.label(tab.path, shown, id, label) };
		busy = null;
		if (!madeOn.made.refused) await refresh();
	}

	/** Whether a label suggested for the result `id` waits to be kept. */
	function suggested(id: number): boolean {
		return !!recs?.suggestions.some((x) => x.result === id && x.state === 'placed' && x.new.includes('\\label{') && !x.old.includes('\\label{'));
	}

	/** Show the result a note links to by `label` in the paper, as ⌘K does: in the one of its `holders` the person has open, or the only one; else ask which. */
	function toResult(label: string, holders: [string, string][]): void {
		if (!holders.length) return;
		const document = settled(holders.map(([d]) => d), ui.documents, ui.document);
		choosing = document ? null : { label, holders };
		if (document) show(document, label);
	}

	/** Take the keyboard's focus as it is drawn, where `first`. */
	function focused(el: HTMLElement, first: boolean): void {
		if (first) el.focus();
	}

	function show(document: string, label: string): void {
		choosing = null;
		ui.open(document, true, null, tab);
		ui.goal = { document, label };
	}

	/** A held card's place as its style, with the width it had before a Lean beside its statement widened it (`--base`), which all but that keep, so its buttons do not move, and its tallest (`--tall`). */
	function placed(at: { left: number; top: number; tall: number }, width: number, base: number): string {
		return `left:${at.left}px; top:${at.top}px; width:${width}px; --base:${base}px; --tall:${at.tall}px`;
	}

	/** Whether a press at `t` is elsewhere than the pages, the reader's bar, the other pane and a hover card, so lets a held card go; one on the pages is the click's to judge. */
	function away(t: Element): boolean {
		const pane = t.closest?.('[data-tab]');
		return !scroller.contains(t) && !(pane && pane !== root) && !t.closest?.('[role="toolbar"], .hovercard, .compare');
	}

	/** Close the card on screen, forgetting what was done on it. */
	function close(): void {
		const id = hovered ?? held;
		if (id && decided.has(id)) {
			const next = new Map(decided);
			next.delete(id);
			decided = next;
		}
		held = hovered = comparing = null;
	}

	/** The reader on screen, the paper or the PDF over it, and where it is; `reading` changes only when another reader is on screen, or none. */
	const onScreen = $derived(paper ? { pdf: pages, view: docView } : (kind === 'pdf' && pdfAtUrl) || kind === 'review' ? { pdf: file, view: fileView } : null);
	const reading = $derived(onScreen?.view ? onScreen.pdf : null);
	/** What the bar shows of where the reader is: the reader on screen's, or, while another is laid out in its place, the last one's, so the bar keeps its controls through the change. */
	let lastView: Reading | null = null;
	const barView = $derived.by(() => {
		if (!onScreen) return (lastView = null);
		return (lastView = onScreen.view ?? lastView);
	});

	/** Why the file shows its source and not its page, '' where it has one. */
	const why = $derived(!unrendered ? '' : unrendered.why === 'failed' ? words.page.failed(unrendered.message) : words.page.noEmacs);
	const forms = $derived(kind === 'document' ? 'pdf' : kind === 'markup' && !unrendered ? 'page' : null);
	// what the frame and the tabs ask of the reader in use, the leader's commands for what it shows now among them; each coming into use puts its own in place of the last's, and Docs takes them away with no tab open
	$effect(() => {
		if (!used) return;
		const at = reading;
		const view = () => untrack(() => onScreen?.view);
		const page = (by: number) => view() && at?.goToPage(view()!.page + by);
		const zoom = (by: 1 | -1) => view() && ui.setZoom(stepZoom(view()!.scale, by));
		const front: Front = {
			forms,
			toggle: (to) => void toggle(to),
			commands: {
				...(at ? { pageUp: () => page(-1), pageDown: () => page(1), page: () => bar?.focusPage(), zoomIn: () => zoom(1), zoomOut: () => zoom(-1), fit: () => ui.setZoom(null) } : {}),
				...(marked ? { marks: () => ui.showMarks(!ui.marks), next: () => step(1), previous: () => step(-1) } : {}),
				...((paper && pending) || kind === 'review' ? { copy: toggleCopy } : {}),
				...(kind === 'review' && paneWidth >= BESIDE ? { beside: () => ui.setBeside(!ui.beside) } : {})
			}
		};
		ui.front = front;
	});

	/** What TeX reported of the PDF on screen, its results and its other labels, for ⌘K. */
	export function found(): Report | null {
		return outlined;
	}

	/** Whether a comment, a suggestion or a note is being written on the document. */
	export function writing(): boolean {
		return composing !== null;
	}
</script>

<svelte:window
	onkeydown={(e) => {
		if (e.key !== 'Escape' || !used || comparing) return;
		composing = offered = quoting = choosing = null;
		close();
	}}
	onpointerdown={(e) => held && away(e.target as Element) && close()}
/>

<!-- what stands over the pages, scrolling with them: the card on screen, the filing box, and the button at selected words -->
{#snippet standing()}
	<div
		class="cards"
		class:comparing={!!comparing}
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
					ui.open(path, false, null, tab);
				}}
			/>
		{/snippet}
		{#if card && cardAt}
			{@const style = placed(cardAt, cardWidth, cardBase)}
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
					closing={card.closing}
					busy={busy === id}
					refused={refusals[id] || null}
					{style}
					place={cardAt.up ? 'above' : 'below'}
					onheight={measured}
					onkeep={() => act(id, '/api/keep', 'kept')}
					onedit={() => ((held = id), (hovered = null))}
					onundo={() => act(id, '/api/undo', 'undone')}
					ondiscard={() => act(id, '/api/discard', 'discarded')}
					onresolve={() => act(id, '/api/resolve', 'resolved')}
					ondelete={() => act(id, '/api/delete', 'deleted')}
					onreopen={() => act(id, '/api/reopen', null)}
					onredo={() => act(id, '/api/redo', null)}
					onreply={(text, key) => reply(id, text, key)}
					onfiled={() => (refusals = { ...refusals, [id]: '' })}
					onunreply={(key) => unreply(id, key)}
					{note}
					onpreview={() => {
						comparing = id;
						if (card.suggestion?.state === 'placed') void ensureCopy();
					}}
					onclose={close}
					onpointerenter={stay}
					onpointerleave={leave}
				/>
			{/if}
		{/if}
		{#if composing}
			{#each filing.lines as q, i (i)}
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
{/snippet}

<!-- a note's marks, under what stands over it -->
{#snippet laid()}
	<div class="laid">
		{#each marksOf(drawn, outlined, shared.settings.variants) as m, i (i)}
			<!-- nothing where the block its words stand in is scrolled off them -->
			{#if m.right - m.left > 2 * PAD}<div class={classes(m)} data-record={m.id} style={`${vars(m.look)}; left:${m.left}px; top:${-m.top}px; width:${m.right - m.left}px; height:${m.top - m.bottom}px`}></div>{/if}
		{/each}
	</div>
	{@render standing()}
{/snippet}

<div class="one" class:off={!on} inert={!on} data-tab={tab.path} bind:this={root}>
	<header>
		<span class="what" class:note={note || (verbatim && cut)}>
			<!-- the file's name only where it is not the tab's: the review copy, or a .tex file the document reads shown as its source -->
			{#if kind === 'review' || (kind === 'document' && verbatim && sourceFile !== tab.path)}<span class="name">{kind === 'review' ? words.review.name(tab.path) : sourceFile}</span>{/if}
			{#if (kind === 'document' || kind === 'review') && (said || (showing && copying))}<span class="status" data-tone={status.tone} title={said || undefined}>{showing && copying ? words.review.building : said}</span>{/if}
			{#if verbatim && cut}<span class="status">{cut}</span>{/if}
			{#if unshown}<span class="status" title={unshown.whole}>{unshown.short}</span>{/if}
		</span>
		<ReaderBar
			bind:this={bar}
			view={barView}
			steps={marked || kind === 'review' ? { at: held ? order.indexOf(held) + 1 : 0, count: order.length, agents, every, off: !marked } : null}
			onevery={() => (every = !every)}
			copy={kind === 'review' ? 'on' : paper ? (showing ? 'busy' : pending ? 'off' : 'none') : null}
			beside={(paper || kind === 'review') && paneWidth >= BESIDE ? kind === 'review' : null}
			onpage={(n) => onScreen?.pdf?.goToPage(n)}
			onstep={step}
			oncopy={toggleCopy}
		/>
		{#if !tab.work}<OpenIn path={verbatim && kind === 'document' ? sourceFile : tab.path} to={kind === 'pdf' || (kind === 'image' && !/\.svg$/i.test(tab.path)) ? 'app' : 'editor'} />{/if}
		{#if kind === 'document' || kind === 'markup' || kind === 'source' || kind === 'review'}
			<ViewMenu
				{verbatim}
				rendered={kind !== 'source' ? why : /\.tex$/i.test(tab.path) ? words.view.sourceOnly : words.view.textOnly}
				keys={`${describe(ui.leader)} ${KEYS.view}`}
				{note}
				marks={marked ? `${describe(ui.leader)} ${KEYS.marks}` : null}
				onchoose={(v) => {
					paperAgain();
					void tick().then(() => toggle(v));
				}}
			/>
		{/if}
	</header>
	{#if kind === 'markup' && unrendered}
		<p class="unrendered" role="note">{why}</p>
	{/if}
	<div class="view" class:review={kind === 'review'} class:together bind:clientWidth={paneWidth} onscrollcapture={kept}>
		<!-- over the top of the pages, so the paper and its review copy stand at the same place, and what the band opens opens over them -->
		{#if choosing}
			<div class="over unrendered which" role="group" aria-label={words.notes.whichLabel}>
				<span>{words.notes.which(choosing.label)}</span>
				{#each choosing.holders as [document, head], i (document)}
					<button class="choose" use:focused={i === 0} onclick={() => choosing && show(document, choosing.label)}><Tex html={told(words.notes.whichOne(head || choosing.label, document))} instead={words.notes.whichOne(choosing.label, document)} /></button>
				{/each}
				<button class="icon-button" aria-label={words.page.dismiss} onclick={() => (choosing = null)}><Icon name="close" /></button>
			</div>
		{:else if doc?.gone}
			<p class="over unrendered" role="note">{words.tabs.gone(tab.path, doc.gone, shown !== null)}</p>
		{:else if copy && kind === 'review'}
			<div class="over"><ReviewBand said={copy.said} {named} onback={paperAgain} /></div>
		{:else if reviewSaid && kind === 'document'}
			<p class="over unrendered" role="note">{reviewSaid}</p>
		{/if}
		{#if tab.document}
		<div class="reader pages" class:under={!(paper || together)} class:unmarked={!ui.marks} bind:this={scroller} onpointerup={(e) => void selected(e)} onclick={clicked} onpointermove={pointed} onpointerleave={leave} onscroll={() => scrolled++} role="presentation">
			{@render standing()}
		</div>
		{/if}
		{#if kind === 'pdf' || kind === 'review'}<div class="reader file" data-file={kind === 'pdf' ? tab.path : ''} bind:this={layer}></div>{/if}
		{#if kind === 'image'}<div class="reader image"><img class:under={unreadable} src={`${fileUrl(tab.path)}&v=${texts}`} alt={tab.path} onload={() => (unreadable = false)} onerror={() => (unreadable = true)} /></div>{/if}
		{#if kind === 'markup'}
				<div class="reader text" class:under={verbatim} class:unmarked={!ui.marks} role="presentation" onpointerup={(e) => void selected(e)} onclick={clicked} onpointermove={pointed} onpointerleave={leave}>
					<Page
						bind:this={pageView}
						path={tab.path}
						version={now?.pages ?? 0}
						open={open.split('\n').filter(Boolean)}
						{printed}
						{anchor}
						onread={(p) => (unrendered = p && p.html === null ? p : null)}
						onfollow={follow}
						onresult={toResult}
						onselect={(p) => (passage = p)}
						ondrawn={(page) => (drawing = { ...drawing, page })}
						linked={noted.linkedFrom(tab.path)}
					>
						{#if !verbatim}{@render laid()}{/if}
					</Page>
				</div>
		{/if}
		{#if verbatim}
			{#key sourceFile}
				<div class="reader text" class:unmarked={!ui.marks} role="presentation" onpointerup={(e) => (note ? void selected(e) : selectedOn(e.currentTarget, sourceFile))} onclick={(e) => note && clicked(e)} onpointermove={(e) => note && pointed(e)} onpointerleave={() => note && leave()}>
					<Source bind:this={sourceView} path={sourceFile} version={`${saved} ${texts}`} oncut={(said) => (cut = said)} onselect={(p) => (passage = p)} ondrawn={(source) => (drawing = { ...drawing, source })}>
						{#if note}{@render laid()}{/if}
					</Source>
				</div>
			{/key}
		{/if}
		{#if tab.work && shelf.shelf && !pdfAtUrl}
			{#if work}
				<div class="lacking">
					<NoPdf id={work.id} pdfs={(listing?.files ?? []).filter((f) => f.opens === 'pdf').map((f) => f.path)} hint={words.works.giveHint} ondropped={(files) => files[0] && void shelf.give(tab.work!.id, files[0])} />
					{#if shelf.said?.work === work.id}<div class="told"><Said /></div>{/if}
				</div>
			{:else}
				<p class="waiting">{words.works.gone(tab.work.name)}</p>
			{/if}
		{:else if (kind === 'pdf' || kind === 'review' || kind === 'image') && unreadable}
			<p class="waiting">{kind === 'image' ? words.pane.undrawn : words.pane.unreadable}</p>
		{:else if paper && shown === null && !broken && !doc?.gone}
			<p class="waiting">{status.words || words.pane.opening}</p>
		{/if}
	</div>
	{#if quoting}
		<AtSelection range={quoting.range} text={quoting.text} at={{ link: `/${quoting.file}`, name: quoting.file.split('/').pop() ?? quoting.file }} acts={[]} hint={words.selection.onFile} direct />
	{/if}
	{#if broken}
		<section class="failed" aria-label={words.pane.error}>
			{#if broken.file}<h2>{stoppedAt(broken.file, broken.line)}</h2>{/if}
			<pre>{broken.message}</pre>
		</section>
	{/if}
	{#if compared}
		<Compare
			suggestion={compared}
			printed={results.find((r) => r.id === compared.result)?.printed ?? ''}
			paper={() => pages?.pdf() ?? null}
			version={shown}
			copy={copy && copy.said.basis === doc?.review && copy.edits === edited ? copy : null}
			draft={compared.id in edits ? edits[compared.id] : undefined}
			busy={copying}
			failed={failed && failed.basis === doc?.review && failed.edits === edited ? failed.message : null}
			block={outlined?.block ?? null}
			acting={busy === compared.id}
			refused={refusals[compared.id] || null}
			onkeep={() => fromCompare('/api/keep', 'kept')}
			ondiscard={() => fromCompare('/api/discard', 'discarded')}
			onredo={() => fromCompare('/api/redo', null)}
			onclose={() => (comparing = null)}
		/>
	{/if}
</div>

<style>
	.one {
		position: absolute;
		inset: 0;
		display: flex;
		flex-direction: column;
	}
	/* laid out under the tab on screen, so it keeps its place */
	.one.off {
		visibility: hidden;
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
	/* a note has no compile to speak of: what is said there takes the room it needs */
	.what.note {
		flex-shrink: 1;
		width: auto;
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
	.image {
		display: grid;
		place-items: center;
		padding: var(--gap-wide);
	}
	/* fitted to the pane and never drawn larger than it is, on white as on paper, since most that are see-through are drawn for it */
	.image img {
		max-width: 100%;
		max-height: 100%;
		min-height: 0;
		background: #fff;
	}
	.image img.under,
	.reader.under {
		visibility: hidden;
	}
	.laid {
		position: absolute;
		top: 0;
		left: 0;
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
	.reader :global(.mark.whole:not(.quiet)) {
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
	/* the card stays laid out under the window comparing its suggestion, which holds its acts meanwhile */
	.cards.comparing :global(.card) {
		visibility: hidden;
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
	/* which document a note's link means, over the page */
	.which {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 4px 8px;
	}
	.which .icon-button {
		margin-left: auto;
	}
	.choose {
		min-height: 28px;
		padding: 3px 12px;
		font: inherit;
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
	.lacking {
		position: absolute;
		inset: 0;
	}
	.told {
		position: absolute;
		left: var(--gap);
		bottom: var(--gap);
		max-width: min(440px, calc(100% - 2 * var(--gap)));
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

