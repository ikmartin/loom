<script lang="ts">
	// One row of Review: its kind and what it stands on, a gist beneath, and the acts that decide it at its right. Opened in place, the gist gives way to the whole: a note's own words first, then what it stands on with its words marked; an edit's statement with its old words struck and its new ones after them; a stale check as a narrative, what was checked and when, what changed since part by part, and the question; and a link that shows the PDF at that place over Review. Once acted on it stays where it stood, saying what was done, with the act that takes it back.
	import type { Item } from './api';
	import { changed, fragment, inMath } from './tex';
	import Tex from './Tex.svelte';
	import { ui } from './ui.svelte';
	import { review as words } from './words/review';

	let {
		item,
		open = false,
		done = null,
		busy = false,
		refused = null,
		document = '',
		ontoggle,
		onact,
		onsee
	}: {
		item: Item;
		open?: boolean;
		done?: string | null;
		busy?: boolean;
		refused?: string | null;
		document?: string;
		ontoggle: () => void;
		onact: (act: string) => void;
		onsee: () => void;
	} = $props();

	const edit = $derived(item.kind === 'suggestion' || item.kind === 'task');
	const checked = $derived(item.kind === 'check' && item.state === 'stale');
	/** The acts at the row's right: those deciding it, or the one taking back what was done. */
	const acts = $derived.by((): string[] => {
		if (done) return { kept: ['undo'], resolved: ['reopen'], checked: ['withdraw'], discarded: item.kind === 'check' ? [] : ['undo'] }[done] ?? [];
		if (item.kind === 'note') return ['resolve'];
		if (item.kind === 'task') return ['drop'];
		if (item.kind === 'check') return item.state === 'lost' ? ['discard'] : ['open'];
		if (item.kind !== 'suggestion') return [];
		return item.state === 'placed' ? ['keep', 'discard'] : item.state === 'stale' && !item.made ? ['redo', 'discard'] : ['discard'];
	});
	/** An edit's words, set as a formula where they were cut from one. */
	const alone = (tex: string) => fragment(tex, item.span ? inMath(item.text, item.span[0]) : undefined);
	const head = $derived(item.head ? (item.state === 'lost' ? words.was(item.head) : item.head) : item.gone ? words.gone(item.gone.env, item.gone.label) : '');
</script>

<article class="item" class:open class:done={!!done} data-kind={item.kind} data-id={item.id} aria-label={head || words.kind(item.kind, item.state, item.by ?? '')}>
	<div class="row">
		<button class="icon-button" aria-expanded={open} title={open ? words.fold : words.unfold} aria-label={open ? words.fold : words.unfold} onclick={ontoggle}>
			<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 3.5 10.5 8 6 12.5" /></svg>
		</button>
		<button class="what" onclick={ontoggle} tabindex="-1">
			<span class="kind">{words.kind(item.kind, item.state, item.by ?? '', { redoes: item.redoes, made: item.made, done })}</span>
			<span class="head">{head}</span>
		</button>
		<span class="acts">
			{#if done}<span class="said">{words.done[done]}</span>{/if}
			{#each acts as a (a)}
				<button title={words.hints[a]} disabled={busy} onclick={() => (a === 'open' ? !open && ontoggle() : onact(a))}>{words.acts[a]}</button>
			{/each}
		</span>
	</div>
	{#if !open}
		<div class="gist">
			{#if edit}
				<Tex html={changed(alone(item.old ?? ''), alone(item.new ?? ''), ui.names, 4)} />
			{:else if item.kind === 'note'}
				<Tex tex={item.body || item.quote || ''} />
			{:else if item.kind === 'gap'}
				{(item.gaps ?? []).map(words.gap).join('; ')}
			{:else if item.state === 'checked'}
				<Tex tex={item.text} />
			{:else}
				{item.state === 'lost' ? words.lost : words.since(item.changed ?? [])}
			{/if}
		</div>
	{/if}
	{#if refused}<p class="refused" role="status">{refused}</p>{/if}
	{#if open}
		<div class="body">
			{#if item.kind === 'note'}
				<div class="said-whole"><Tex tex={item.body || ''} /></div>
				{#if item.quote && item.quote !== item.now}<p><span class="label">{words.filedOn}</span> <Tex tex={alone(item.quote)} /></p>{/if}
			{/if}
			{#if checked}
				<h3>{words.story.checked(item.head, item.time ?? '')}</h3>
				<h3>{words.story.changed}</h3>
				{#each item.parts ?? [] as p, k (k)}
					<p class="label">{words.story.part(p.part)}</p>
					<div class="source">
						{#if p.was === null}{words.story.unkept}{:else if !p.now}{words.story.gone}{:else}<Tex html={changed(p.was, p.now, ui.names)} />{/if}
					</div>
				{/each}
				<details>
					<summary>{words.story.now(item.head)}</summary>
					<div class="source"><Tex tex={item.text} /></div>
					{#each item.proofs ?? [] as p, k (k)}<div class="source proof"><span class="label">{words.proof}.</span> <Tex tex={p} /></div>{/each}
				</details>
				<h3>{words.story.asks(item.head)}</h3>
				{#if !done}
					<div class="acts"><button class="primary" title={words.hints.check} disabled={busy} onclick={() => onact('check')}>{words.acts.check}</button></div>
				{/if}
			{:else if item.text}
				<div class="source"><Tex tex={item.text} span={item.span} insert={edit && item.state === 'placed' ? item.new : undefined} /></div>
				{#each item.proofs ?? [] as p, k (k)}
					{#if p}<div class="source proof"><span class="label">{words.proof}.</span> <Tex tex={p} /></div>{/if}
				{/each}
			{/if}
			{#if edit && item.body}<p><span class="label">{words.why}</span> <Tex tex={item.body} /></p>{/if}
			{#if item.kind === 'suggestion' && item.state !== 'placed'}<p class="said">{item.made ? words.made : words.stale}</p>{/if}
			{#if item.kind === 'task'}<p class="said">{words.task}</p>{/if}
			{#if item.kind === 'gap'}<p class="said">{words.fill}</p>{/if}
			{#if item.state === 'lost'}<p class="said">{words.lost}</p>{/if}
			<p class="where">
				{#if item.lines}{words.lines(item.file, item.lines)}{/if}
				{#if item.at && document}<button class="see" title={words.seeHint} onclick={onsee}>{words.see(document)}</button>{/if}
			</p>
		</div>
	{/if}
</article>

<style>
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
	details {
		margin-top: 8px;
	}
	summary {
		cursor: pointer;
		color: var(--ink-soft);
		font-size: 12.5px;
	}
	.body p {
		margin: 6px 0;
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
	.refused {
		margin: 4px 0 0 32px;
		color: var(--state-incomplete);
		font-size: 12px;
	}
</style>
