<script lang="ts">
	// A result's page, a card over the page beside its place: its name, its work and page and how loom came by it; its statement rendered, its formulas set with its own paper's macros and each pointer as the paper prints it, or plain, each pointer named for the result it names and no id shown; for a node an agent transcribed, whether it matches the paper, and its Lean where the person confirmed one; then what it uses and what uses it, each opening in place, in this card, with the way back at its head and a way to its own place on the page; and where the document cites it, its file and line and the result or proof there, as text, since going there would leave the Library. A result not read yet says so, with what reads it; that act's message is the column's.
	import { send } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { definitions, expand, markOf, pageOf, restsOf, short, type Brief, type Opened, type Page, type Rest } from './library';
	import { shelf } from './shelf.svelte';
	import { pieces, prose } from './tex';
	import Tex from './Tex.svelte';
	import { library as words } from './words/library';

	let { node, work, style, onclose, ongo, onheight }: { node: string; work: Opened; style: string; onclose: () => void; ongo: (to: Brief) => void; onheight: (px: number) => void } = $props();
	/** The results opened in this card, the one it was opened on first, and the name of each left behind, for the way back. */
	let stack = $state<string[]>([]);
	let left = $state<string[]>([]);
	let page = $state.raw<Page | null>(null);
	let plain = $state(false);
	let busy = $state(false);
	let refused = $state('');
	let height = $state(0);
	let box = $state<HTMLElement>();
	/** Where the document cites the result on screen, read with it. */
	let cited = $state.raw<Rest[]>([]);

	$effect(() => {
		stack = [node];
		left = [];
	});
	const current = $derived(stack.at(-1) ?? node);
	// read afresh when another result is opened, and whenever the library is read again, as after a confirmation
	$effect(() => {
		const id = current;
		void shelf.shelf;
		void pageOf(id).then((p) => current === id && (page = p), () => {});
		void restsOf().then((r) => current === id && (cited = r.filter((x) => x.id === id)), () => {});
	});
	// its whole height, scrolled part and all, once its result is read, so it is placed where all of it fits
	$effect(() => {
		void height;
		if (page && box) onheight(box.scrollHeight);
	});

	const nameOf = (p: Page) => [p.header.taxon.replace(/-/g, ' ').replace(/^./, (c) => c.toUpperCase()), p.header.number].filter(Boolean).join(' ');
	/** How each pointer of its body is named: a result of this work by its number, one of another work by its head, an anchor by the number its paper prints, a work by its key. */
	const names = $derived.by(() => {
		const refs: Record<string, string> = { ...(page?.header.anchors ?? {}) };
		const cites: Record<string, string> = {};
		for (const b of page?.neighbours.uses ?? []) {
			if (b.id.endsWith('-ref')) cites[b.id] = named(b);
			else refs[b.id] = b.work === page?.header.source && b.number ? b.number : named(b);
		}
		return { refs, cites };
	});

	/** A neighbour as this card names it: a result of this work by its own name, one of another work with that work's name as the list gives it, a work by that name. */
	function named(b: Brief): string {
		const w = shelf.work(b.id.endsWith('-ref') ? b.id : b.work);
		if (!w) return b.head;
		return b.id.endsWith('-ref') ? short(w) : b.head.replace(` of ${w.key}`, b.work === work.id ? '' : ` of ${short(w)}`);
	}
	/** A formula drawing a diagram, which MathJax cannot draw: said in words in its place, the page beside it and Plain showing it. */
	const DIAGRAM = /\\xymatrix|\\xy\b|\\begin\{(?:tikzcd|tikzpicture)\}/;
	const rendered = $derived.by(() => {
		if (!page) return '';
		// outside formulas, a diagram stands aside as one mark and a line break `\\` as another, and a control space `\ ` is the space after it
		const tex = pieces(expand(page.body, definitions(page.macros?.body ?? '')))
			.map((p) => (DIAGRAM.test(p) ? '' : /^\\\(|^\\\[|^\$|^\\begin/.test(p) ? p : p.replace(/\\\\(?:\[[^\]]*\])?/g, '').replace(/(?<!\\)\\$/, '')))
			.join('');
		return prose(tex, names).replaceAll('', `<span class="diagram">${escaped(words.page.diagram)}</span>`).replaceAll('', '<br>');
	});
	const escaped = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
	const plainHtml = $derived(page ? escaped(page.body).replace(/[A-Za-z0-9]+-[0-9A-Z]{4}(?:-(?:ref|eq[0-9A-Z]{2}|it[0-9A-Z]{2}|proof[0-9A-Z]{2}))?/g, (id) => `<span class="pointer">${escaped(names.refs[id] ?? names.cites[id] ?? id)}</span>`) : '');
	const usedBy = $derived(page?.neighbours['used by'] ?? []);
	const matches = $derived(page?.confirmations.matches);
	const lean = $derived(page?.confirmations.lean);
	const ownWork = $derived(page?.header.source === work.id);
	const row = $derived(work.nodes.find((n) => n.id === current));

	async function post(path: string, body: object): Promise<void> {
		busy = true;
		const answer = await send(path, body);
		busy = false;
		refused = answer.ok ? '' : words.refused(answer.body.error, answer.status);
		await shelf.load();
	}

	function open(b: Brief): void {
		if (b.id.endsWith('-ref')) return shelf.open(b.id);
		left = [...left, page ? nameOf(page) : ''];
		stack = [...stack, b.id];
	}

	function back(): void {
		stack = stack.slice(0, -1);
		left = left.slice(0, -1);
	}
</script>

{#snippet uses(head: string, list: Brief[])}
	{#if list.length}
		<h4>{head}</h4>
		<ul>
			{#each list as b (b.id)}
				<li><button onclick={() => open(b)}>{#if b.stub}<span class="status-mark stub" aria-hidden="true"></span>{/if}{named(b)}</button></li>
			{/each}
		</ul>
	{/if}
{/snippet}

<article class="node-card" {style} bind:this={box} bind:clientHeight={height} aria-label={page ? nameOf(page) : ''}>
	<header>
		{#if stack.length > 1}
			<button class="back" onclick={back}>‹ {words.page.back(left.at(-1) ?? '')}</button>
		{/if}
		<h3>{page ? nameOf(page) : ''}{#if page?.header.title}{' '}<span class="title">{page.header.title}</span>{/if}</h3>
		<button class="icon-button" aria-label={words.page.close} use:hovercard={{ text: words.page.closeHint, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
	{#if page}
		{@const mark = markOf({ stub: page.stub, matches: matches?.state })}
		<p class="line">
			<span class="status-mark {mark}" aria-hidden="true"></span>
			{[shelf.work(page.header.source ?? '') ? short(shelf.work(page.header.source ?? '')!) : '', page.header.pages ? words.page.page(page.header.pages) : '', page.stub ? words.page.made.stub : (words.page.made[page.made] ?? '')].filter(Boolean).join(' · ')}
		</p>
		{#if current !== node}
			{@const at = ownWork ? row : null}
			{#if !ownWork || at?.start}
				<button class="link" use:hovercard={{ text: ownWork ? words.page.goHint : words.page.elsewhereHint, delay: QUICK }} onclick={() => ongo(page as Page)}>{ownWork ? words.page.go : words.page.elsewhere(short(shelf.work(page.header.source ?? '') ?? work))}</button>
			{/if}
		{/if}
		{#if page.stub}
			{@const w = shelf.work(page.header.source ?? '')}
			<p>{words.page.notRead(!!w?.tex)}</p>
			{#if w}
				{@const readable = shelf.readable(w)}
				<button class="act" disabled={!!shelf.busy[w.id]} use:hovercard={{ text: readable ? words.page.digestHint : words.acts.askHint, delay: QUICK }} onclick={() => shelf.act(w.id, readable ? 'one' : 'stubs', current)}>{readable ? words.page.digestIt : words.page.askIt}</button>
			{/if}
		{:else}
			<div class="seg" role="group">
				<button aria-pressed={!plain} use:hovercard={{ text: words.page.renderedHint, delay: QUICK }} onclick={() => (plain = false)}>{words.page.rendered}</button>
				<button aria-pressed={plain} use:hovercard={{ text: words.page.plainHint, delay: QUICK }} onclick={() => (plain = true)}>{words.page.plain}</button>
			</div>
			{#if plain}
				<pre class="statement">{@html plainHtml}</pre>
			{:else}
				<div class="statement"><Tex html={rendered} /></div>
			{/if}
			{#if matches && matches.state !== 'extracted'}
				<div class="confirm">
					{#if matches.state === 'unconfirmed'}
						<p>{words.page.matches.asks}</p>
						<button class="act" disabled={busy} use:hovercard={{ text: words.page.matches.yesHint, delay: QUICK }} onclick={() => post('/api/library/confirm', { node: current, kind: 'matches' })}>{words.page.matches.yes}</button>
					{:else}
						<p>{matches.state === 'stale' ? words.page.matches.stale : words.page.matches.confirmed(matches.time ?? '')}</p>
						{#if matches.state === 'stale'}<button class="act" disabled={busy} use:hovercard={{ text: words.page.matches.againHint, delay: QUICK }} onclick={() => post('/api/library/confirm', { node: current, kind: 'matches' })}>{words.page.matches.again}</button>{/if}
						<button class="act" disabled={busy} use:hovercard={{ text: words.page.withdrawHint, delay: QUICK }} onclick={() => post('/api/library/withdraw', { id: matches.id })}>{words.page.withdraw}</button>
					{/if}
				</div>
			{/if}
			{#if lean && (lean.state === 'confirmed' || lean.state === 'stale')}
				<div class="confirm">
					<p>{lean.state === 'stale' ? words.page.lean.stale(lean.changed) : words.page.lean.confirmed(lean.lean, lean.time ?? '')}</p>
					{#if lean.state === 'stale'}<button class="act" disabled={busy} use:hovercard={{ text: words.page.lean.againHint, delay: QUICK }} onclick={() => post('/api/library/confirm', { node: current, kind: 'lean', lean: lean.lean })}>{words.page.lean.again}</button>{/if}
					<button class="act" disabled={busy} use:hovercard={{ text: words.page.withdrawHint, delay: QUICK }} onclick={() => post('/api/library/withdraw', { id: lean.id })}>{words.page.withdraw}</button>
				</div>
			{/if}
			{#if refused}<p class="said" role="status">{refused}</p>{/if}
		{/if}
		{@render uses(words.page.uses, page.neighbours.uses)}
		{@render uses(words.page.usedBy, usedBy)}
		{#if cited.length}
			<h4>{words.page.usedHere}</h4>
			<ul class="cited">
				{#each cited as c, i (i)}<li><Tex tex={words.page.citedAt(c.file, c.line, c.within, cited.some((x) => x.document !== c.document && x.file === c.file) ? c.document : '')} /></li>{/each}
			</ul>
		{/if}
	{/if}
</article>

<style>
	.node-card {
		position: absolute;
		z-index: 30;
		max-height: 70vh;
		overflow: auto;
		padding: 10px 14px 12px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
		font-size: 13px;
	}
	header {
		display: flex;
		align-items: center;
		gap: 6px;
		flex-wrap: wrap;
	}
	h3 {
		flex: 1;
		min-width: 0;
		margin: 0;
		font: 600 15px var(--text-face);
	}
	.title {
		font-weight: 400;
		color: var(--ink-soft);
	}
	.link {
		display: block;
		margin: 0 0 8px;
	}
	.back,
	.link {
		flex-basis: 100%;
		padding: 0;
		font: inherit;
		font-size: 12px;
		text-align: left;
		color: var(--link);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.line {
		margin: 2px 0 8px;
		font-size: 12px;
		color: var(--ink-soft);
	}
	.status-mark {
		margin-right: 6px;
	}
	.seg {
		display: inline-flex;
		margin-bottom: 8px;
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
	}
	.seg button {
		padding: 2px 10px;
		font: inherit;
		font-size: 12px;
		color: var(--ink-soft);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.seg button[aria-pressed='true'] {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	.statement {
		margin: 0 0 10px;
		padding-left: 10px;
		border-left: 2px solid var(--rule);
	}
	pre.statement {
		white-space: pre-wrap;
		font: 12px/1.5 var(--mono);
	}
	.statement :global(.diagram) {
		display: block;
		margin: 4px 0;
		font: 12px var(--sans);
		color: var(--ink-faint);
	}
	.statement :global(.pointer) {
		padding: 0 4px;
		font-family: var(--sans);
		color: var(--link);
		background: var(--link-wash);
		border-radius: var(--rad-pill);
	}
	.confirm p,
	.said {
		margin: 8px 0 6px;
	}
	.said {
		font-size: 12px;
		color: var(--ink-soft);
	}
	.act {
		margin-right: 6px;
		padding: 3px 10px;
		font: inherit;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	.act:hover:not(:disabled) {
		border-color: var(--rule-strong);
	}
	h4 {
		margin: 12px 0 2px;
		font-size: 11.5px;
		font-weight: 500;
		color: var(--ink-faint);
	}
	ul {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.cited li {
		padding: 2px 4px;
		color: var(--ink-soft);
	}
	li button {
		width: 100%;
		min-height: 24px;
		padding: 2px 4px;
		font: inherit;
		text-align: left;
		color: var(--link);
		background: none;
		border: 0;
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	li button:hover {
		background: var(--neutral-wash);
	}
</style>
