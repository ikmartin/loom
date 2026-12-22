<script lang="ts">
	// loom's viewer: the column (the quilt's name, the four views, Docs' file tree, the dot) beside the view on screen. Docs holds the readers of what is open, kept at their places while another view shows, as the Library keeps its tabs once shown; Review lists what waits for the person; the Web says what it will hold. ⌘K goes to a result in Docs; what is open there is kept for the quilt and told to the server, which compiles those documents alone; the leader (Ctrl-l unless changed in Settings) then one key runs a command, and the list of those keys shows a moment after the leader, as Doom Emacs's which-key does. The person's own settings are read before the frame is drawn, so it draws once in their theme and at their zoom, and again whenever their file changes; Settings' window, and a suggestion's comparison, stand over the frame, which takes nothing while one is open. A file dropped where nothing takes it is ignored, so the browser never leaves the page for it.
	import '$lib/theme.css';
	import { onMount, untrack } from 'svelte';
	import { follow, listing as listFiles, type Listing, type State } from '$lib/api';
	import Column from '$lib/Column.svelte';
	import Docs from '$lib/Docs.svelte';
	import Empty from '$lib/Empty.svelte';
	import HoverCard from '$lib/HoverCard.svelte';
	import Library from '$lib/Library.svelte';
	import { mine } from '$lib/mine.svelte';
	import { shelf } from '$lib/shelf.svelte';
	import { shared } from '$lib/quilt.svelte';
	import Review from '$lib/Review.svelte';
	import Window from '$lib/settings/Window.svelte';
	import WhichKey from '$lib/WhichKey.svelte';
	import { commandKey, describe, DOCS, isJump, KEYS, matches, onlyModifier, type Command, type DocsCommand } from '$lib/leader';
	import { carriesFiles } from '$lib/library';
	import { narrowAt, ui } from '$lib/ui.svelte';
	import { docs as docsWords } from '$lib/words/docs';
	import { frame as words, VIEWS } from '$lib/words/frame';

	/** Milliseconds after the leader before its list shows, so a command typed at once never flashes it. */
	const WHICH_KEY_DELAY = 250;
	/** Milliseconds loom serve goes unanswering before the page says so. */
	const OFFLINE_AFTER = 1500;

	let now = $state<State | null>(null);
	let connected = $state(true);
	/** Whether the band saying loom serve does not answer shows: once it has not answered for `OFFLINE_AFTER` ms, so a server started again in that time never flashes it. */
	let offline = $state(false);
	let listing = $state<Listing | null>(null);
	let leading = $state(false);
	let listShown = $state(false);
	let asked = '';
	/** The quilt whose tabs are read, and the one whose tabs were set against its files. */
	let kept = $state('');
	let settled = '';
	let heard = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	/** Says to the server which documents are open and which are on screen. */
	let attend = $state.raw<ReturnType<typeof follow> | null>(null);
	const open = $derived(ui.documents.join('\n'));
	/** The document in the pane in use, and the file beside it, a document or another, '' for none. */
	const front = $derived(ui.tab?.document ? ui.tab.path : '');
	const beside = $derived(ui.other?.work ? docsWords.works.here(ui.other.work.name, ui.other.work.id) : (ui.other?.path ?? ''));
	const away = $derived(ui.view === 'docs' ? null : ui.view);
	/** Whether the Library has been shown, after which it stays laid out under another view, so its works keep their tabs and places. */
	let read = $state(false);
	$effect(() => {
		if (ui.view === 'library') read = true;
	});

	onMount(() => {
		void mine.load();
		void shared.load();
		const stop = new AbortController();
		attend = follow((next) => {
			connected = next !== null;
			if (next) now = next;
		}, stop.signal);
		return () => stop.abort();
	});

	$effect(() => mine.apply());

	$effect(() => {
		if (connected) {
			offline = false;
			return;
		}
		const t = setTimeout(() => (offline = true), OFFLINE_AFTER);
		return () => clearTimeout(t);
	});

	// the person's settings and the quilt's, read again when either file changes after the page read it
	$effect(() => {
		const v = now?.settings ?? 0;
		if (heard && v !== heard) void Promise.all([mine.load(), shared.load()]);
		heard = v;
	});

	// the tabs kept for the quilt, read once it is known which one this is, and again where another is served in its place
	$effect(() => {
		const quilt = connected && now?.quilt;
		if (!quilt) return;
		const run = now?.run;
		void untrack(() => ui.load(quilt, fetch, run, !!(location.search || location.hash))).then(() => (kept = quilt), () => (kept = ''));
	});

	// the documents open and those on screen, said as either changes
	$effect(() => {
		if (!kept || !attend) return;
		attend(open.split('\n').filter(Boolean), front ? [front] : [], beside ? [beside] : []);
	});

	// the quilt's files, read again when their list changes or a new PDF does, since a compile changes which .tex files a document reads, and when the person's settings change what is listed; the tabs are set against the first list after they were read, and the file the quilt opens on put in front
	const compiled = $derived(Object.entries(now?.docs ?? {}).map(([d, s]) => `${d} ${s.pdf}`).join('\n'));
	$effect(() => {
		const key = connected && now && kept === now.quilt ? `${now.quilt}/${now.files ?? 0}/${compiled}/${now.settings ?? 0}` : '';
		if (!key) asked = '';
		if (!key || key === asked) return;
		asked = key;
		const quilt = kept;
		listFiles()
			.then((l) => {
				if (ui.parent) l.files = l.files.filter((f) => f.opens !== 'widget');
				listing = l;
				shared.denied = null;
				if (settled === quilt) ui.began(l.files);
				else {
					ui.settle(l.files, l.open_on, new URLSearchParams(location.search));
					if (ui.parent) window.parent.postMessage({ type: 'loom.ready', version: 1, opened: !!ui.tab }, ui.parent);
				}
				settled = quilt;
			})
			.catch(() => (asked = ''));
	});

	// the library's works, which Docs lists and reads too, read again as they change, until the Library shows, which then reads them itself
	const works = $derived(connected && now && kept === now.quilt ? `${now.quilt}/${now.library ?? 0}` : '');
	$effect(() => {
		if (works && !read) void shelf.list();
	});

	// ⌘K's box and the list of works belong to Docs, and close when another view shows
	$effect(() => {
		if (away) ui.jumping = ui.picking = false;
	});

	/** The commands the leader offers in this view, with the key that runs each; going to a result, switching Rendered and Verbatim where what is open has both, and the reader's own commands where it offers them, are Docs' alone. */
	const entries = $derived(
		(['jump', 'view', 'tree', 'settings', ...VIEWS, ...DOCS] as Command[])
			.filter((c) => (c !== 'jump' || !away) && (c !== 'view' || (!away && ui.front?.forms)) && (!isDocs(c) || (!away && !!ui.commands[c])))
			.map((c) => ({ c, key: KEYS[c], name: nameOf(c), here: c === ui.view }))
	);

	function isDocs(c: Command): c is DocsCommand {
		return (DOCS as Command[]).includes(c);
	}

	function nameOf(c: Command): string {
		if (c === 'jump') return words.leader.jump;
		if (c === 'marks') return ui.marks ? docsWords.bar.leader.hideMarks : docsWords.bar.leader.showMarks;
		if (isDocs(c)) return docsWords.bar.leader[c];
		if (c === 'view') return !ui.verbatim ? docsWords.view.showSource : ui.front?.forms === 'pdf' ? docsWords.view.showPdf : docsWords.view.showPage;
		if (c === 'settings') return words.leader.settings;
		if (c !== 'tree') return words.views[c].name;
		return ui.folded ? words.leader.showColumn : words.leader.hideColumn;
	}

	function run(c: Command): void {
		if (c === 'jump') ui.jumping = true;
		else if (c === 'view') ui.front?.toggle();
		else if (c === 'tree') ui.fold(!ui.folded);
		else if (c === 'settings') ui.settings = !ui.settings;
		else if (isDocs(c)) ui.commands[c]?.();
		else ui.view = c;
	}

	function lead(on: boolean): void {
		clearTimeout(timer);
		leading = on;
		listShown = false;
		if (on) timer = setTimeout(() => (listShown = true), WHICH_KEY_DELAY);
	}

	/** A file dragged or dropped where nothing took it: refused, with the cursor that says so, for the browser would open it in the page's place. */
	function refuse(e: DragEvent): void {
		if (e.defaultPrevented || !carriesFiles(e)) return;
		e.preventDefault();
		e.dataTransfer!.dropEffect = 'none';
	}

	function keydown(e: KeyboardEvent): void {
		if (leading) {
			if (onlyModifier(e)) return;
			e.preventDefault();
			lead(false);
			const hit = entries.find((x) => x.key === commandKey(e));
			if (hit && !matches(e, ui.leader)) run(hit.c);
		} else if (matches(e, ui.leader)) {
			e.preventDefault();
			ui.jumping = false;
			lead(true);
		} else if (isJump(e) && !away) {
			e.preventDefault();
			ui.jumping = !ui.jumping;
		}
	}
</script>

<svelte:head>
	<title>{listing?.quilt ?? words.column.unnamed}</title>
</svelte:head>

<svelte:window ondragover={refuse} ondrop={refuse} onkeydown={keydown} onpointerdown={() => leading && lead(false)} onresize={() => (ui.narrow = narrowAt(window.innerWidth))} />

{#if mine.loaded}
<div class="frame" inert={ui.settings || ui.comparing}>
	<Column {listing} />
	<main>
		{#if offline}<p class="offline" role="alert"><strong>{words.offline.head}</strong> {words.offline.body}</p>{/if}
		{#if ui.missing !== null}
			<p class="offline" role="alert">{words.missing(ui.missing)} <button onclick={() => (ui.missing = null)}>{words.dismiss}</button></p>
		{/if}
		<div class="views">
			<div class="docs" class:away inert={!!away}>
				<Docs {now} {connected} {listing} />
			</div>
			{#if read}
				<div class="docs" class:away={away !== 'library'} inert={away !== 'library'}><Library {now} {connected} {listing} /></div>
			{/if}
			{#if away === 'review'}<Review {now} {connected} />{:else if away === 'web'}<Empty view={away} />{/if}
			{#if leading && listShown}<WhichKey leader={describe(ui.leader)} {entries} />{/if}
		</div>
	</main>
</div>
{#if ui.settings}<Window {listing} {now} />{/if}
{/if}
<HoverCard />

<style>
	.frame {
		display: flex;
		height: 100vh;
	}
	main {
		flex: 1;
		display: flex;
		flex-direction: column;
		min-width: 0;
	}
	.views {
		flex: 1;
		position: relative;
		min-height: 0;
	}
	/* loom serve not answering: across the panes, above them, never over them */
	.offline {
		margin: 0;
		padding: 8px 16px;
		font-size: 13px;
		color: var(--state-incomplete);
		background: var(--state-incomplete-wash);
		border-bottom: 1px solid var(--state-incomplete);
	}
	.docs {
		position: absolute;
		inset: 0;
	}
	/* Docs stays laid out under another view, so its document keeps its place */
	.docs.away {
		visibility: hidden;
	}
</style>
