<script lang="ts" module>
	import type { Item, Reply } from './api';

	/** The acts a row offers at its right while it waits: none on a confirmation opened, whose act is in what it opens to. */
	export function offered(item: Item, open: boolean): string[] {
		if (item.kind === 'comment') return ['resolve', 'delete'];
		if (item.kind === 'task') return ['drop'];
		if (item.kind === 'pdf') return ['copy', 'aside'];
		if (item.kind === 'work') return [...(item.held ? [] : ['add']), 'same', 'decline', ...(item.state === 'later' ? [] : ['later'])];
		if (item.kind === 'confirmation') return open ? [] : ['open'];
		if (item.kind !== 'suggestion') return [];
		return item.state === 'placed' ? ['keep', 'discard'] : item.state === 'stale' && !item.made ? ['redo', 'discard'] : ['discard'];
	}

	/** What takes each act back, by what was done. */
	const INVERSE: Record<string, string> = { added: 'undecide', same: 'undecide', declined: 'undecide', kept: 'undo', discarded: 'undo', deleted: 'undo', resolved: 'reopen', closed: 'reopen', confirmed: 'withdraw', asked: 'drop', dropped: 'redo', aside: 'unaside' };
</script>

<script lang="ts">
	// One row of Review: its kind, what it stands on and, where the quilt has more than one document, quietly which (`paper`), a gist beneath, and the acts that decide it at its right. Opened in place, the gist gives way to the whole: a comment's own words first, then what it stands on with its words marked; an edit's statement with its old words struck and its new ones after them, and the edit it replaced folded under its why (`Revised`), and, kept with the person's edit, what the agent proposed beside it; a confirmation as its statement and what it uses beside its Lean (`LeanBeside`), one gone stale after a narrative of what was confirmed and when and what changed since, part by part (`Changes`, as the card shows it), and the question; and a link that shows the PDF at that place over Review. Once acted on it stays where it stood, saying what was done, with the act that takes it back in the place of the one pressed (`pressed`, sized to it, those after it held empty, `trail`), so the pointer rests on the way back. A row the logs moved on from while the pointer rested on the list (`moved`) offers nothing and says why. A library's task names its work, as the Library does, and says what it asks of an agent; a run names the HTML file that asked for it, its words and values plain text, never set as the paper's are, and, closed, the agent's answer; a PDF found in the person's folder names its work too, with where it was found and what matched, and offers Copy and Not this. A comment's gist is its last word, a reply where it has one, and a task to answer the person's reply shows theirs; opened, a comment shows its thread under its own words, a suggestion under its why, with Reply beneath while it waits for the person, which opens a field there (`Thread`). Drop on a reply's task says what it does to a reply.
	import Changes from './Changes.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import LeanBeside from './LeanBeside.svelte';
	import { PLAIN, variantOf, vars } from './looks';
	import { shared } from './quilt.svelte';
	import { edits } from './edits.svelte';
	import { decode, short } from './library';
	import { changed, fragment, inMath, type Names } from './tex';
	import Tex from './Tex.svelte';
	import Thread from './Thread.svelte';
	import Revised from './Revised.svelte';
	import { giveNames } from './names';
	import ProposedWork from './ProposedWork.svelte';
	import { proposing } from './proposing.svelte';
	import { review as words } from './words/review';

	let {
		item,
		open = false,
		done = null,
		pressed = '',
		trail = [],
		moved = null,
		busy = false,
		refused = null,
		unkept = null,
		paper = '',
		names = {},
		ontoggle,
		onact,
		onreply,
		onfiled,
		onunreply,
		onsee
	}: {
		item: Item;
		open?: boolean;
		done?: string | null;
		pressed?: string;
		trail?: string[];
		moved?: string | null;
		busy?: boolean;
		refused?: string | null;
		/** Why the PDF of a proposed work just added was not kept, to try again. */
		unkept?: string | null;
		paper?: string;
		/** What its document's PDF prints for each label and citation key, or that it is a Markdown or Org file. */
		names?: Names;
		ontoggle: () => void;
		onact: (act: string, more?: object) => void;
		/** Reply in the row's record's thread; the reply as filed, null where refused. */
		onreply?: (text: string, key: string) => Promise<Reply | null>;
		/** A reply whose answer was lost is seen to have been filed. */
		onfiled?: () => void;
		/** Take the reply `key` of the row's record's thread back; true once loom has. */
		onunreply?: (key: string) => Promise<boolean>;
		onsee: () => void;
	} = $props();

	giveNames(() => names);
	/** What the row stands for: its kind, or, a task to answer a reply, the kind of the record replied in. */
	const about = $derived(item.asks === 'reply' ? (item.record?.startsWith('s-') ? 'suggestion' : 'comment') : item.kind);
	const edit = $derived(about === 'suggestion' || (item.kind === 'task' && !item.asks));
	/** An act's hover card; Drop on a reply's task its own. */
	const hint = (a: string) => (a === 'drop' && item.asks === 'reply' ? words.hints.dropReply : a === 'drop' && item.asks === 'run' ? words.hints.dropRun : words.hints[a]);
	/** The last reply, which a comment's gist and a reply's task show in place of their words. */
	const last = $derived(about === 'comment' || item.asks === 'reply' ? item.thread?.at(-1) : undefined);
	/** An agent's resolution, whose reason a comment under Decided shows after its words, and at the foot of what it opens to. */
	const closing = $derived(item.closing);
	const confirming = $derived(item.kind === 'confirmation' && item.state !== 'confirmed');
	/** A library's task dropped is asked again from its work in the Library, not from here. */
	const back = $derived(item.asks ? '' : (INVERSE[done ?? ''] ?? ''));
	/** What a row once acted on says; a proposed work's in words of its own. */
	const doneSaid = $derived(done === 'kept' && item.edited != null ? words.done.keptEdited : ((item.kind === 'work' ? words.work.done : words.done)[done ?? ''] ?? ''));
	const replacement = $derived(!done && (item.record ?? item.id) in edits ? edits[item.record ?? item.id] : (item.edited ?? item.new ?? ''));
	const uses = $derived(item.usage ?? []);
	/** An edit's words, set as a formula where they were cut from one; a Markdown or Org file's are never half a formula. */
	const alone = (tex: string) => fragment(tex, names.note ? false : item.span ? inMath(item.text, item.span[0]) : undefined);
	const head = $derived(item.work ? short({ ...item.work, authors: item.work.author }) : item.head || (item.gone ? words.gone(item.gone.env, item.gone.label, item.state === 'ambiguous') : ''));
	/** A found PDF as it names itself: its title, pages and arXiv version, so two files for one work read apart. */
	const file = $derived(words.pdf.file(item.heading ?? '', item.pages ?? 0, item.version ?? ''));
	/** The variant it carries, whose name opens its kind, drawn in its look. */
	const variant = $derived(variantOf(item.kind === 'comment' ? 'comment' : 'suggestion', item.kind === 'confirmation' || item.kind === 'todo' ? undefined : item.variant, shared.settings.variants));
	const said = $derived(item.kind === 'work' ? words.work.kind(item.state, item.done ?? null, uses.length) : item.kind === 'pdf' && !item.how ? words.pdf.aside : item.kind === 'pdf' ? words.pdf.kind(item.how ?? '', item.also?.length ?? 0, item.rivals ?? 0) : item.asks ? words.asks[item.asks] : words.kind(item.kind, item.state, item.by ?? '', { redoes: item.redoes, made: item.made, done, name: variant?.name, author: item.author, called: item.called, client: item.client }));
	/** A comment's or a suggestion's first word, drawn as the page draws it: its variant's name in its look, else its kind's in the plain look. */
	const chip = $derived(item.kind === 'comment' || item.kind === 'suggestion' ? { name: said.split(' · ')[0], look: variant ?? PLAIN[item.kind] } : null);
</script>

{#snippet talk()}
	{@const mine = item.kind === 'comment' || item.kind === 'suggestion'}
	<div class="talk"><Thread id={item.record ?? item.id} thread={item.thread ?? []} {busy} toggle takes={mine && (!done || done === 'closed') && !moved} closed={done === 'closed'} {onreply} {onfiled} onundo={onunreply} /></div>
{/snippet}

{#snippet undo(a: string)}
	<button use:hovercard={{ text: hint(a), delay: QUICK }} disabled={busy} onclick={() => onact(a)}><span class="sizer" aria-hidden="true">{words.acts[pressed] ?? ''}</span><span>{words.acts[a]}</span></button>
{/snippet}

<article class="item" class:open class:done={!!done && done !== 'asked' && done !== 'dropped' && done !== 'closed' && done !== 'later'} data-kind={item.kind} data-id={item.id} aria-label={head || words.kind(item.kind, item.state, item.by ?? '')}>
	<div class="row">
		<button class="icon-button" aria-expanded={open} title={open ? words.fold : words.unfold} aria-label={open ? words.fold : words.unfold} onclick={ontoggle}>
			<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 3.5 10.5 8 6 12.5" /></svg>
		</button>
		<button class="what" onclick={ontoggle} tabindex="-1">
			<span class="kind">{#if chip}<span class="look-sample look-{chip.look.style}" style={vars(chip.look)}>{chip.name}</span>{said.slice(chip.name.length)}{:else}{said}{/if}</span>
			<span class="head">{head}</span>
			{#if paper}<span class="paper" title={item.document}>{paper}</span>{/if}
		</button>
		<span class="acts">
			{#if moved}
				<span class="said" role="status">{moved}</span>
			{:else if done}
				{#if doneSaid}<span class="said">{item.decidedBy ? words.decision(doneSaid, item.decidedBy) : doneSaid}</span>{/if}
				{#if back && !(open && confirming)}{@render undo(back)}{/if}
				{#each back && !(open && confirming) ? trail : [] as t (t)}<span class="slot" aria-hidden="true">{words.acts[t]}</span>{/each}
			{:else}
				{#each offered(item, open) as a (a)}
					<button use:hovercard={{ text: hint(a), delay: QUICK }} disabled={busy} onclick={() => (a === 'open' ? ontoggle() : a === 'same' || a === 'decline' ? ((proposing.form[item.id] = a), open || ontoggle()) : onact(a))}>{words.acts[a]}</button>
				{/each}
			{/if}
		</span>
	</div>
	{#if !open}
		<div class="gist">
			{#if item.asks === 'run'}
				{#if closing}<span class="label">{words.ended[item.done ?? '']}</span> <Tex said tex={closing.body} />{:else}{item.says}{/if}
			{:else if closing}
				<Tex said tex={item.body || item.quote || ''} /><br />
				<span class="label">{words.closed(closing.called, closing.client)}</span> <Tex said tex={closing.body} />
			{:else if last}
				<span class="label">{last.closed ? words.closed(last.called, last.client) : words.replied(last.by, last.called, last.client, last.name)}</span> <Tex said tex={last.body} />
			{:else if edit}
				<Tex html={changed(alone(item.old ?? ''), alone(replacement), names, 4, 80)} />
				{#if item.edited != null}<br /><span class="label">{words.proposed}</span> <Tex html={changed(alone(item.old ?? ''), alone(item.new ?? ''), names, 4, 80)} />{/if}
			{:else if item.kind === 'work'}
				{#if item.done === 'declined'}{item.reason}{:else if item.work}{decode(item.work.title)}{:else if uses.length}<span class="label">{words.work.by(uses.at(-1)!.by, uses.at(-1)!.client, uses.at(-1)!.time)}</span> {uses.at(-1)!.why}{/if}
			{:else if item.kind === 'pdf'}
				{decode(item.work?.title ?? '')}{#if item.found}{' '}<span class="label">{words.pdf.found(item.found, file)}</span>{/if}
			{:else if item.work}
				{decode(item.work.title)}
			{:else if item.kind === 'comment'}
				<Tex said tex={item.body || item.quote || ''} />
			{:else if item.kind === 'todo'}
				<Tex tex={(item.todos ?? []).map(words.todo).join('; ')} />
			{:else if item.state === 'confirmed'}
				<Tex tex={item.text} />
			{:else}
				{item.state === 'stale' ? words.since(item.changed ?? []) : words.declared((item.lean ?? []).map((d) => d.name))}
			{/if}
		</div>
	{/if}
	{#if refused}<p class="refused" role="status">{refused}</p>{/if}
	{#if unkept !== null}<p class="refused" role="status">{words.work.unkept(unkept)} <button class="see" disabled={busy} use:hovercard={{ text: words.work.againHint, delay: QUICK }} onclick={() => onact('refetch')}>{words.work.retry}</button></p>{/if}
	{#if open}
		<div class="body">
			{#if item.asks === 'run'}
				<p class="label">{words.asksOf}</p>
				<p class="page">{item.says}</p>
				{#each Object.entries(item.values ?? {}) as [name, value] (name)}<p class="page"><span class="label">{name}</span> <code dir="ltr">{value}</code></p>{/each}
				{#if closing}<p><span class="label">{words.ended[item.done ?? '']}</span> <Tex said tex={closing.body} /></p>{/if}
			{/if}
			{#if about === 'comment'}
				<div class="said-whole"><Tex said tex={item.body || ''} /></div>
				{#if item.quote && item.quote !== item.now}<p><span class="label">{words.filedOn}</span> <Tex tex={alone(item.quote)} /></p>{/if}
				{@render talk()}
				{#if closing}<p><span class="label">{words.closed(closing.called, closing.client)}</span> <Tex said tex={closing.body} /></p>{/if}
			{/if}
			{#if confirming}
				{#if item.state === 'stale'}
					<h3>{words.story.confirmed(item.head, item.time ?? '')}</h3>
					<h3>{words.story.changed}</h3>
					<Changes parts={item.parts ?? []} />
				{/if}
				<LeanBeside statement={item.text} uses={item.uses ?? []} lean={item.lean ?? []} />
				{#if item.unready}<p class="said">{item.unready}</p>{/if}
				{#if item.state === 'stale'}<h3>{words.story.asks(item.head)}</h3>{/if}
				<div class="acts">
					{#if done === 'confirmed'}{@render undo('withdraw')}{:else if !done && !moved}<button class="primary" use:hovercard={{ text: words.hints.confirm, delay: QUICK }} disabled={busy || !!item.unready} onclick={() => onact('confirm')}>{words.acts.confirm}</button>{/if}
				</div>
			{:else if item.text}
				<div class="source" class:written={names.note}><Tex tex={item.text} span={item.span} insert={edit && item.state === 'placed' ? replacement : undefined} /></div>
				{#each item.proofs ?? [] as p, k (k)}
					{#if p}<div class="source proof"><span class="label">{words.proof}.</span> <Tex tex={p} /></div>{/if}
				{/each}
			{/if}
			{#if edit && item.edited != null}<p><span class="label">{words.proposed}</span> <Tex html={changed(alone(item.old ?? ''), alone(item.new ?? ''), names, 4, 80)} /></p>{/if}
			{#if edit && item.body}<p><span class="label">{words.why}</span> <Tex said tex={item.body} /></p>{/if}
			{#if edit && item.revises}<Revised was={item.revises} note={!!names.note} />{/if}
			{#if about === 'suggestion'}{@render talk()}{/if}
			{#if item.kind === 'suggestion' && item.state !== 'placed'}<p class="said">{item.made ? words.made : item.state === 'stale' ? words.stale : item.state === 'ambiguous' ? words.ambiguous : words.removed}</p>{/if}
			{#if item.kind === 'task' && !closing}<p class="said">{item.asks ? words.asked : words.task}</p>{/if}
			{#if item.kind === 'pdf'}
				<p class="title">{decode(item.work?.title ?? '')}</p>
				<p class="found">{words.pdf.found(item.found ?? '', file)} {words.pdf.matched(item.how ?? '', item.how === 'title' ? decode(item.what ?? '') : (item.what ?? ''))}</p>
				{#if item.also?.length}<p>{words.pdf.also(item.also.map((w) => short({ ...w, authors: w.author })))}</p>{/if}
				{#if item.rivals}<p>{words.pdf.rivals(item.rivals)}</p>{/if}
				<p class="said">{words.pdf.what}</p>
			{/if}
			{#if item.kind === 'work'}<ProposedWork {item} {done} {busy} {onact} />{/if}
			{#if item.kind === 'todo'}<p class="said">{words.fill}</p>{/if}
			<p class="where">
				{#if item.lines}{words.lines(item.file, item.lines)}{/if}
				{#if item.at || (names.note && item.lines)}<button class="see" title={words.seeHint(!!names.note)} onclick={onsee}>{words.see(item.document)}</button>{/if}
			</p>
		</div>
	{/if}
</article>

<style>
	/* a Markdown or Org file's text keeps its lines, which a list or a table stands on */
	.written {
		white-space: pre-wrap;
	}
	.item {
		padding: 4px 0 6px;
		border-bottom: 1px solid var(--rule);
		scroll-margin: 56px 0 24px;
	}
	.item.done .what,
	.item.done .gist {
		opacity: 0.55;
	}
	.item:focus-within {
		background: var(--neutral-wash);
	}
	.row {
		display: flex;
		align-items: center;
		gap: 4px;
		min-height: 28px;
	}
	.icon-button svg {
		transition: transform 0.12s;
	}
	.open .icon-button svg {
		transform: rotate(90deg);
	}
	.what {
		all: unset;
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		cursor: pointer;
	}
	.kind {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.head {
		margin-left: 6px;
		font-weight: 500;
	}
	.paper {
		margin-left: 8px;
		font-size: 12px;
		color: var(--ink-faint);
	}
	.acts {
		display: flex;
		gap: 6px;
		flex: none;
		align-items: center;
	}
	.acts button {
		font: inherit;
		font-size: 12.5px;
		padding: 2px 10px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
		cursor: pointer;
	}
	/* the act that takes one back is sized to the act it replaces, and those after it hold their places, so the pointer rests on it */
	.acts button {
		display: inline-grid;
		justify-items: center;
	}
	.acts button > span {
		grid-area: 1 / 1;
	}
	.sizer,
	.slot {
		visibility: hidden;
	}
	.slot {
		padding: 2px 11px;
		font-size: 12.5px;
	}
	.acts button.primary {
		background: var(--link);
		border-color: var(--link);
		color: var(--sheet);
	}
	.acts button:disabled {
		opacity: 0.5;
		cursor: default;
	}
	.gist {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		margin: 0 0 0 32px;
		overflow: hidden;
		color: var(--ink-soft);
		font-size: 13px;
		line-height: 1.5;
	}
	.gist :global(.tex) {
		font-size: 13.5px;
	}
	.body {
		margin: 4px 0 4px 32px;
	}
	.said-whole {
		margin-bottom: 8px;
	}
	.talk {
		margin: -4px 0 8px;
	}
	h3 {
		margin: 10px 0 4px;
		font-size: 13px;
		font-weight: 600;
	}
	.source {
		max-height: 50vh;
		overflow: auto;
		padding: 8px 12px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	.proof {
		margin-top: 6px;
	}
	.body p {
		margin: 6px 0;
	}
	.page {
		overflow: hidden;
		overflow-wrap: anywhere;
		white-space: break-spaces;
		unicode-bidi: isolate;
	}
	.label,
	.where,
	.said {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.label {
		font-style: italic;
	}
	.where {
		display: flex;
		gap: 12px;
		align-items: center;
	}
	.see {
		all: unset;
		display: inline-flex;
		align-items: center;
		min-height: 28px;
		padding: 0 6px;
		margin: -4px -6px;
		color: var(--link);
		cursor: pointer;
	}
	.see:hover,
	.see:focus-visible {
		text-decoration: underline;
	}
	.body .acts {
		margin-top: 6px;
	}
	.body .found {
		overflow-wrap: anywhere;
	}
	.body .title {
		font: 15px/1.35 var(--serif);
	}
	.refused {
		margin: 4px 0 0 32px;
		color: var(--state-incomplete);
		font-size: 12px;
	}
</style>
