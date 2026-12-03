<script lang="ts">
	// One row of Review: its kind and what it stands on, the gist on a line beneath, and the acts that decide it at its right. Opened in place, it shows what it stands on, typeset from source: a note's words marked, an edit's old words struck and its new ones after them, a check's or a gap's statement and proofs. Once acted on it stays where it stood, saying what was done, with the act that takes it back.
	import type { Item } from './api';
	import Tex from './Tex.svelte';
	import { inMath } from './tex';
	import { review as words } from './words/review';

	let {
		item,
		open = false,
		done = null,
		busy = false,
		refused = null,
		ontoggle,
		onact
	}: {
		item: Item;
		open?: boolean;
		done?: string | null;
		busy?: boolean;
		refused?: string | null;
		ontoggle: () => void;
		onact: (act: string) => void;
	} = $props();

	/** The acts at the row's right: those deciding it, or the one taking back what was done. */
	const acts = $derived.by((): string[] => {
		if (done) return done === 'kept' ? ['undo'] : done === 'resolved' ? ['reopen'] : done === 'discarded' && item.kind !== 'check' ? ['undo'] : [];
		if (item.kind === 'note') return ['resolve'];
		if (item.kind === 'task') return ['drop'];
		if (item.kind === 'check' && item.state === 'lost') return ['discard'];
		if (item.kind !== 'suggestion') return [];
		return item.state === 'placed' ? ['keep', 'discard'] : item.state === 'stale' ? ['redo', 'discard'] : ['discard'];
	});
	const edit = $derived(item.kind === 'suggestion' || item.kind === 'task');
	/** Words taken from inside a formula, set as one where they show alone; with no span to judge by, words holding a sub- or superscript and no delimiter or run of words. */
	const formula = (tex: string) => (item.span ? inMath(item.text, item.span[0]) : /[_^]/.test(tex) && !/\$|\\[([]|\\begin|[A-Za-z]{2,}\s+[A-Za-z]{2,}/.test(tex));
	const alone = (tex: string) => (formula(tex) ? `\\(${tex}\\)` : tex);
</script>

<article class="item" class:open class:done={!!done} data-kind={item.kind} data-id={item.id} aria-label={item.head || words.kind(item.kind, item.state, item.by ?? '')}>
	<div class="row">
		<button class="icon-button" aria-expanded={open} title={open ? words.fold : words.unfold} aria-label={open ? words.fold : words.unfold} onclick={ontoggle}>
			<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 3.5 10.5 8 6 12.5" /></svg>
		</button>
		<button class="what" onclick={ontoggle} tabindex="-1">
			<span class="kind">{words.kind(item.kind, item.state, item.by ?? '')}</span>
			<span class="head">{item.head || (item.gone ? words.gone(item.gone.env, item.gone.label) : '')}</span>
		</button>
		<span class="acts">
			{#each acts as a (a)}
				<button title={words.hints[a]} disabled={busy} onclick={() => onact(a)}>{words.acts[a]}</button>
			{/each}
		</span>
	</div>
	<div class="gist">
		{#if done}
			<span class="said">{words.done[done]}</span>
		{:else if edit}
			<del><Tex tex={alone(item.old ?? '')} /></del> → <Tex tex={alone(item.new ?? '')} />
		{:else if item.kind === 'note'}
			<Tex tex={item.body || item.quote || ''} />
		{:else if item.kind === 'gap'}
			{(item.gaps ?? []).map(words.gap).join('; ')}
		{:else}
			{item.state === 'lost' ? words.lost : words.since(item.changed ?? [])}
		{/if}
	</div>
	{#if refused}<p class="refused" role="status">{refused}</p>{/if}
	{#if open}
		<div class="body">
			{#if item.text}
				<div class="source"><Tex tex={item.text} span={item.span} insert={edit && item.state === 'placed' ? item.new : undefined} /></div>
				{#each item.proofs ?? [] as p, k (k)}
					<div class="source proof"><span class="label">{words.proof}.</span> <Tex tex={p} /></div>
				{/each}
				{#if item.lines}<p class="where">{words.lines(item.file, item.lines)}</p>{/if}
			{/if}
			{#if item.kind === 'note' && item.quote && item.quote !== item.now}
				<p><span class="label">{words.filedOn}</span> <Tex tex={alone(item.quote)} /></p>
			{/if}
			{#if edit && item.body}<p><span class="label">{words.why}</span> <Tex tex={item.body} /></p>{/if}
			{#if item.kind === 'suggestion' && item.state !== 'placed'}<p class="said">{words.stale}</p>{/if}
			{#if item.kind === 'task'}<p class="said">{words.task}</p>{/if}
			{#if item.kind === 'gap'}<p class="said">{words.fill}</p>{/if}
			{#if item.kind === 'check' && item.state === 'stale' && !done}
				<div class="acts"><button class="primary" title={words.hints.check} disabled={busy} onclick={() => onact('check')}>{words.acts.check}</button></div>
			{/if}
		</div>
	{/if}
</article>

<style>
	.item {
		padding: 4px 0 6px;
		border-bottom: 1px solid var(--rule);
	}
	.item.done {
		opacity: 0.6;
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
		margin-left: 32px;
		overflow: hidden;
		color: var(--ink-soft);
		font-size: 13px;
		line-height: 1.5;
	}
	.gist :global(.tex) {
		font-size: 13.5px;
	}
	.gist del {
		color: var(--ink-faint);
	}
	.gist del :global(.tex) {
		text-decoration: line-through;
		text-decoration-color: var(--state-incomplete);
	}
	.body {
		margin: 6px 0 4px 32px;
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
	.label,
	.where,
	.said {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.label {
		font-style: italic;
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
