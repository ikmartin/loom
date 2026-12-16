<script lang="ts">
	// A Markdown or Org file's page (Rendered), as `loom serve` rebuilt it from its allowlist, its mathematics typeset by MathJax; each block marked with its line, so Rendered and Verbatim scroll to one place. A link into the quilt opens its file in Docs (`onfollow`), one to a result by its label (`loom:LABEL`) shows it in its document (`onresult`), its hover card naming the head printed there now, or, where several documents hold the label and the person has none of them open to settle it, each of those, one within the page scrolls to its anchor, as a link elsewhere does that names one here (`anchor`), one to the web opens in a new tab. Words selected on it are said with the lines of the file they stand on (`onselect`). Under the page stand the notes that link to it (`linked`), each opening as a link into the quilt does. A checkbox of the file is checked and unchecked by a click, which loom writes into the file at once, one click after another; one it does not write, the file having changed, says so over the page, which shows the file as it stands. Read again whenever the quilt's markup is saved (`version`) or a document is opened, closed or compiled (`open`, `printed`), keeping the line at the view's place, or, where only its boxes changed, moving nothing. What marks the page and stands over it scrolls with it (`children`), told which text is drawn (`ondrawn`). A file that does not render says why (`onread`), and Docs shows its source.
	import { tick, type Snippet } from 'svelte';
	import { page, send, type Note, type Page } from './api';
	import { settled as meant } from './documents';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { holdsLine, lineOf, MARGIN, scrollToLine, watchSelected, type Passage } from './lines';
	import { typeset } from './mathjax';
	import { docs as words } from './words/docs';

	let {
		path,
		version = 0,
		open = [],
		printed = '',
		anchor = null,
		onread = () => {},
		onfollow = () => {},
		onresult = () => {},
		onselect = () => {},
		ondrawn = () => {},
		linked = [],
		children
	}: {
		path: string;
		version?: number;
		/** The documents open in tabs, which settle a link to a result several hold. */
		open?: string[];
		/** What each open document's PDF is, a change of which reads the page again, so a link to a result shows the head it prints now. */
		printed?: string;
		anchor?: { to: string } | null;
		onread?: (p: Page | null) => void;
		onfollow?: (path: string, anchor: string | null) => void;
		/** A click on a link to a result: its label, and each document holding it with the head it prints there. */
		onresult?: (label: string, holders: [string, string][]) => void;
		/** The words selected on the page, with the lines of the file they stand on; null once none are. */
		onselect?: (p: Passage | null) => void;
		/** The digest of the text the page on screen is drawn from, each time it changes. */
		ondrawn?: (digest: string) => void;
		linked?: Note[];
		children?: Snippet;
	} = $props();
	let scroller: HTMLDivElement;
	let body: HTMLDivElement;
	let drawn = false;
	/** How many pages have been drawn, so one drawn after another is the one typeset and scrolled to its place; and whether any has been, and stands there. */
	let draws = 0;
	let placed = $state(false);
	let wanted: number | null = null;
	/** Where the page stood as it was drawn, scrolled from since by the person alone until it is typeset. */
	let still = 0;
	let refused = $state<string[]>([]);
	/** The page drawn, its boxes' checks apart (`unchecked`), and the digest of the file it was drawn from. */
	let shown = '';
	let digest = '';
	let labels: Record<string, [string, string][]> = {};
	/** The clicks on boxes being written, each after the one before, whose answer names the file it is written on; how many there have been; and why the last wrote nothing. */
	let writing: Promise<void> = Promise.resolve();
	let clicks = 0;
	let unwritten = $state('');
	/** Raised to read the page again. */
	let again = $state(0);
	/** The hover cards of the page's links to results and of the boxes no click checks, made again with each render. */
	const cards: { destroy(): void }[] = [];
	$effect(() => () => {
		for (const card of cards.splice(0)) card.destroy();
	});
	$effect(() => watchSelected(body, () => path, (p) => onselect(p)));
	$effect(() => holdsLine(scroller));
	$effect(() => {
		if (placed && anchor) reveal(anchor.to);
	});

	$effect(() => {
		const file = path;
		void [version, printed, again];
		let gone = false;
		read(file, open)
			.then(async (got) => {
				if (gone) return;
				onread(got);
				refused = got.refused;
				digest = got.digest ?? '';
				labels = got.labels ?? {};
				if (got.html === null) return;
				// the page on screen, typeset yet or not, is not drawn again, so the words selected on it stay selected
				if (drawn && unchecked(got.html) === shown) return (check(got.html), ondrawn(digest));
				const mine = ++draws;
				shown = unchecked(got.html);
				// a line asked for and not yet scrolled to, as when a save read the page again while it was first typeset, wins over the view's place, unless the person scrolled meanwhile; a page at its top stays there
				if (drawn && scroller.scrollTop !== still) wanted = null;
				const at = wanted ?? (drawn && scroller.scrollTop ? lineOf(scroller) : null);
				for (const card of cards.splice(0)) card.destroy();
				body.innerHTML = got.html;
				for (const el of body.querySelectorAll<HTMLElement>('[data-why]')) el.title = words.page.why[el.dataset.why ?? ''] ?? '';
				// a link to a label names what its document prints for it now, in loom's hover card, or the label where that holds a formula, which a card does not typeset, or the documents it could mean
				for (const el of body.querySelectorAll<HTMLElement>('a[data-label]')) {
					const said = el.getAttribute('title') || el.textContent || '';
					const head = said.includes('\\(') ? (el.dataset.label ?? '') : said;
					el.removeAttribute('title');
					const holders = (labels[el.dataset.label ?? ''] ?? []).map(([d]) => d);
					const of = meant(holders, open, null);
					cards.push(hovercard(el, { text: of || !holders.length ? words.notes.toResult(head, holders.length > 1 ? of : null) : words.notes.toWhich(el.dataset.label ?? '', holders), delay: QUICK }));
				}
				for (const box of boxes()) {
					box.setAttribute('aria-label', labelOf(box));
					box.indeterminate = 'half' in box.dataset;
					if (box.dataset.box) continue;
					box.setAttribute('aria-disabled', 'true');
					cards.push(hovercard(box, { text: box.indeterminate ? words.page.half : words.page.away, delay: QUICK }));
				}
				drawn = true;
				ondrawn(digest);
				await tick();
				// the person scrolling while the formulas are typeset keeps the place they scrolled to
				still = scroller.scrollTop;
				await typeset(body);
				if (mine !== draws || !scroller) return;
				if (scroller.scrollTop !== still) wanted = null;
				else if (at !== null) scrollToLine(scroller, at);
				wanted = null;
				placed = true;
			})
			.catch(() => {
				if (!gone) onread(null);
			});
		return () => (gone = true);
	});

	const boxes = () => [...body.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
	const unchecked = (html: string) => html.replace(/(<input type="checkbox" [^>]*?) checked>/g, '$1>');

	/** The file's page, as it stands once every click made so far is written. */
	async function read(file: string, open: string[]): Promise<Page> {
		for (;;) {
			const before = clicks;
			await writing;
			const got = await page(file, open);
			if (clicks === before) return got;
		}
	}

	/** Check the boxes on screen as `html`, the same page but for them, has them. */
	function check(html: string): void {
		const now = new DOMParser().parseFromString(html, 'text/html').querySelectorAll<HTMLInputElement>('input[type="checkbox"]');
		boxes().forEach((box, i) => (box.checked = now[i].checked));
	}

	/** What `box` stands beside, up to the list under it, which names it. */
	function labelOf(box: HTMLInputElement): string {
		let said = '';
		for (let n = box.nextSibling; n && !/^[UO]L$/.test(n.nodeName); n = n.nextSibling) said += n.textContent;
		return said.trim().replace(/\s+/g, ' ');
	}

	/** Write a click on `box` into the file, once those before it are. */
	function write(box: HTMLInputElement): void {
		const [file, line, checked] = [path, Number(box.dataset.box), box.checked];
		clicks++;
		writing = writing.then(async () => {
			const got = await send('/api/box', { path: file, digest, line, checked });
			if (got.ok) ondrawn((digest = String(got.body.digest)));
			else {
				box.checked = !checked;
				unwritten = !got.status ? words.page.boxUnanswered : got.body.error === 'changed' ? words.page.boxChanged(file) : words.page.boxRefused(got.body.message ?? '');
				again++;
			}
		});
	}

	function reveal(name: string): void {
		const el = [...body.querySelectorAll<HTMLElement>('[data-anchor]')].find((e) => e.dataset.anchor === name);
		if (el) scroller.scrollTop += el.getBoundingClientRect().top - scroller.getBoundingClientRect().top - MARGIN / 2;
	}

	function click(e: MouseEvent): void {
		if (!body.contains(e.target as Node)) return;
		if (e.target instanceof HTMLInputElement) {
			if (!e.target.dataset.box) return e.preventDefault();
			unwritten = '';
			return write(e.target);
		}
		const a = (e.target as Element).closest('a');
		if (!a || a.target === '_blank') return;
		e.preventDefault();
		if (a.dataset.label) return onresult(a.dataset.label, labels[a.dataset.label] ?? []);
		const to = a.dataset.path;
		if (to && to !== path) onfollow(to, a.dataset.state ?? a.dataset.fragment ?? null);
		else if (a.dataset.fragment) reveal(a.dataset.fragment);
	}

	/** The line at the view's place, with a fraction; before the page is drawn, the line waiting to be shown, or null. */
	export function top(): number | null {
		return drawn ? lineOf(scroller) : wanted;
	}

	/** Scroll `line` to the view's place, once the page is drawn. */
	export function show(line: number): void {
		if (drawn) scrollToLine(scroller, line);
		else wanted = line;
	}
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="rendered" bind:this={scroller} data-file={path} onclick={click}>
	{#if refused.length}<p class="refused" role="note">{words.page.refused(refused)}</p>{/if}
	<div class="body" bind:this={body}></div>
	{#if linked.length}
		<section class="linked" aria-label={words.notes.linkedFrom}>
			<h2>{words.notes.linkedFrom}</h2>
			{#each linked as n (n.path)}
				<button use:hovercard={{ text: words.notes.open(n.path), delay: QUICK }} onclick={(e) => (e.stopPropagation(), onfollow(n.path, null))}><span>{n.title}</span> <span class="path">{n.path}</span></button>
			{/each}
		</section>
	{/if}
	<div class="room"></div>
	{@render children?.()}
</div>
{#if unwritten}
	<p class="unwritten" role="alert"><span>{unwritten}</span><button class="icon-button" aria-label={words.page.dismiss} onclick={() => (unwritten = '')}><Icon name="close" /></button></p>
{/if}

<style>
	.rendered {
		position: absolute;
		inset: 0;
		overflow: auto;
		background: var(--paper);
	}
	.refused {
		max-width: var(--measure);
		margin: 12px auto 0;
		padding: 6px 12px;
		font-size: 12.5px;
		color: var(--state-stale);
		border-left: 2px solid var(--state-stale);
	}
	/* over the page's top, wherever it is scrolled to */
	.unwritten {
		position: absolute;
		top: 0;
		left: 0;
		right: 0;
		z-index: 5;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--gap);
		margin: 0;
		padding: 4px var(--gap) 4px var(--gap-wide);
		font-size: 12.5px;
		color: var(--state-stale);
		background: var(--paper);
		border-bottom: 1px solid var(--rule);
		box-shadow: var(--float-shadow);
	}
	/* the notes that link here, under the page's words; then room to scroll the last line up */
	.linked {
		max-width: var(--measure);
		margin: 24px auto 0;
		padding: 10px 32px 0;
		border-top: 1px solid var(--rule);
	}
	.room {
		height: 40vh;
	}
	.linked h2 {
		margin: 0 0 4px;
		font: 600 12px var(--sans);
		color: var(--ink-faint);
	}
	.linked button {
		display: flex;
		gap: 8px;
		align-items: baseline;
		width: 100%;
		min-height: 28px;
		padding: 3px 6px;
		font: inherit;
		text-align: left;
		color: var(--link);
		background: none;
		border: 0;
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.linked button:hover {
		background: var(--neutral-wash);
	}
	.linked .path {
		color: var(--ink-faint);
		font-size: 12px;
	}
	.body {
		max-width: var(--measure);
		margin: 0 auto;
		padding: 20px 32px 0;
		font: var(--text-size) / 1.6 var(--text-face);
		color: var(--ink);
		overflow-wrap: break-word;
	}
	.body :global(h1),
	.body :global(h2),
	.body :global(h3),
	.body :global(h4) {
		font-family: var(--text-face);
		font-weight: 600;
		line-height: 1.3;
		margin: 1.4em 0 0.5em;
	}
	.body :global(h1) {
		font-size: 1.6em;
	}
	.body :global(h2) {
		font-size: 1.3em;
	}
	.body :global(h3) {
		font-size: 1.1em;
	}
	.body :global(a) {
		color: var(--link);
		text-decoration: none;
	}
	.body :global(a:hover) {
		text-decoration: underline;
	}
	/* a checkbox hangs where its item's bullet would stand; beside a number it stands after it */
	.body :global(input[type='checkbox']) {
		width: 0.85em;
		height: 0.85em;
		margin: 0 0.2em 0 0;
		font: inherit;
		vertical-align: -0.08em;
		accent-color: var(--link);
		cursor: pointer;
	}
	.body :global(input[aria-disabled]) {
		opacity: 0.6;
		cursor: help;
	}
	.body :global(ul > li:has(> input:first-child, > p:first-child > input:first-child)) {
		list-style: none;
	}
	.body :global(ul > li > input:first-child),
	.body :global(ul > li > p:first-child > input:first-child) {
		margin-left: -1.3em;
	}
	.body :global(pre),
	.body :global(code) {
		font-family: var(--mono);
		font-size: 0.85em;
	}
	.body :global(pre) {
		padding: 10px 12px;
		overflow-x: auto;
		background: var(--leaf);
		border-radius: var(--rad-pill);
	}
	.body :global(blockquote) {
		margin-left: 0;
		padding-left: 1em;
		color: var(--ink-soft);
		border-left: 2px solid var(--rule);
	}
	.body :global(table) {
		border-collapse: collapse;
	}
	.body :global(th),
	.body :global(td) {
		padding: 3px 10px;
		border: 1px solid var(--rule);
	}
	.body :global(img) {
		max-width: 100%;
	}
	.body :global(.m-math) {
		overflow-x: auto;
	}
	.body :global(.m-env) {
		margin: 1em 0;
		padding: 2px 14px;
		border-left: 3px solid var(--outline-name);
		background: var(--outline-found-wash);
	}
	.body :global(.m-env-definition),
	.body :global(.m-env-construction) {
		border-left-color: var(--accent);
	}
	.body :global(.m-env-remark),
	.body :global(.m-env-slogan) {
		border-left-color: var(--rule-strong);
	}
	.body :global(.m-env-label) {
		margin-bottom: 0.2em;
		font: 600 0.85em var(--text-face);
		color: var(--ink-soft);
	}
	.body :global(details.m-env-proof) {
		background: none;
		border-left-color: var(--rule-strong);
	}
	.body :global(summary.m-env-label) {
		cursor: pointer;
	}
	.body :global(.m-transclusion-source) {
		margin-top: -0.4em;
		font: 12px var(--text-face);
		text-align: right;
	}
	.body :global([data-why]) {
		color: var(--ink-faint);
		text-decoration: underline dotted;
		cursor: help;
	}
</style>
