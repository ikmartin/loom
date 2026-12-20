<script lang="ts">
	// A record's card over the page, headed by its variant's name drawn in its look, else its kind's in the plain look it has on the page: a comment (its words, its author, the words it was filed on where the page now differs) with Resolve and Delete, each holding its place once done with the act that takes it back, Reopen or Undo, the other held empty; or a suggestion, its changed words typeset from source, the old struck and the new marked, with Preview, Edit, Discard and Keep, and, filed to replace another, that one folded under its why (`Revised`); or, stale, saying it cannot be kept and offering Preview and to leave it for an agent to redo, or that it is left, or that its new text already stands, and Discard; Preview opens the suggestion compared in a window over the frame (`Compare`). Edit opens its new text as source in a field (`edits`), the typeset change above it following each keystroke, with Cancel and Keep, which writes the person's text; Escape or Cancel leaves the agent's. A Keep with the person's edit says so, the agent's text beside what was kept. Once an act is done the card says so and offers the act that takes it back in its place: Undo after Keep or Delete, Reopen after Discard or Resolve; an undone Keep says it is being placed again, and offers nothing until the compile has. On a Markdown or Org file (`note`) there is no Preview. Either offers a quiet Reply among its acts while no act is done on the card, which opens a field under them, and shows its thread of replies there once it has one (`Thread`). Past its tallest (`--tall`) its text and thread scroll, so its head, acts and reply field stay in view and nothing shows outside it. Each button's hover card says what it does; × closes the card.
	import type { Comment, Reply, Suggestion } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import { PLAIN, variantOf, vars } from './looks';
	import { shared } from './quilt.svelte';
	import { edits } from './edits.svelte';
	import { replies } from './replies.svelte';
	import Icon from './Icon.svelte';
	import { changed, fragment } from './tex';
	import Tex from './Tex.svelte';
	import Thread from './Thread.svelte';
	import Revised from './Revised.svelte';
	import { namesHere } from './names';
	import { docs, who } from './words/docs';

	const words = docs.records;
	const names = namesHere();

	let {
		comment = null,
		suggestion = null,
		done = null,
		closing = null,
		refused = null,
		busy = false,
		note = false,
		style,
		onheight,
		onkeep,
		onundo,
		onredo,
		ondiscard,
		onresolve,
		ondelete,
		onreopen,
		onpreview,
		onedit,
		onreply,
		onfiled,
		onunreply,
		onclose,
		onpointerenter,
		onpointerleave,
		place = 'below'
	}: {
		comment?: Comment | null;
		suggestion?: Suggestion | null;
		/** What the person did on this card, still on screen: `kept`, `discarded`, `resolved`, `deleted`, `undone` until the compile places the edit again, or `closed`, what an agent did under it: resolved the comment, as `closing` says. */
		done?: 'kept' | 'discarded' | 'resolved' | 'deleted' | 'undone' | 'closed' | null;
		closing?: Reply | null;
		refused?: string | null;
		busy?: boolean;
		/** Whether it stands on a Markdown or Org file, which has no review copy to compare it in. */
		note?: boolean;
		style: string;
		onheight: (px: number) => void;
		onkeep?: () => void;
		onundo?: () => void;
		onredo?: () => void;
		ondiscard?: () => void;
		onresolve?: () => void;
		ondelete?: () => void;
		onreopen?: () => void;
		onpreview?: () => void;
		/** Edit was pressed, so the card stays while the person writes. */
		onedit?: () => void;
		/** Send a reply in the record's thread; the reply as filed, null where refused. */
		onreply?: (text: string, key: string) => Promise<Reply | null>;
		/** A reply whose answer was lost is seen to have been filed. */
		onfiled?: () => void;
		/** Take the reply `key` of its thread back; true once loom has. */
		onunreply?: (key: string) => Promise<boolean>;
		onclose?: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** Where its buttons' hover cards open: away from the words it is about, `above` where it stands over them. */
		place?: Placement;
	} = $props();
	const cut = (tex: string) => fragment(tex, note ? false : undefined);
	let height = $state(0);
	/** Whether the pointer rests on the card, while which its thread waits. */
	let inside = $state(false);

	$effect(() => onheight(height));

	let field = $state<HTMLTextAreaElement>();
	/** The person's text in place of the agent's, while they edit it, else undefined. */
	const draft = $derived(suggestion && suggestion.id in edits ? edits[suggestion.id] : undefined);

	function edit(): void {
		if (!suggestion) return;
		edits[suggestion.id] = suggestion.new;
		onedit?.();
		queueMicrotask(() => field?.focus());
	}

	function cancel(): void {
		if (suggestion) delete edits[suggestion.id];
	}

	function typed(e: KeyboardEvent): void {
		if (e.key === 'Escape') (e.stopPropagation(), cancel());
		else if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) (e.preventDefault(), onkeep?.());
	}

	const enter = () => ((inside = true), onpointerenter?.());
	const leave = () => ((inside = false), onpointerleave?.());
</script>

{#snippet head(kind: 'comment' | 'suggestion', id: string | undefined, text: string)}
	{@const v = variantOf(kind, id, shared.settings.variants)}
	{@const look = v ?? PLAIN[kind]}
	<header>
		<span><span class="look-sample look-{look.style}" style={vars(look)}>{v ? v.name : kind === 'comment' ? words.comment : words.suggestion}</span> · {text}</span>
		<button class="icon-button" aria-label={words.close} use:hovercard={{ text: words.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
{/snippet}

{#snippet slot(sizes: string[], shown: [string, string, (() => void) | undefined] | null)}
	{#if shown}
		<button class="slot" use:hovercard={{ text: shown[1], place, delay: QUICK }} onclick={shown[2]} disabled={busy}>{#each sizes as s (s)}<span class="sizer" aria-hidden="true">{s}</span>{/each}<span>{shown[0]}</span></button>
	{:else}
		<button class="slot gone" aria-hidden="true" tabindex="-1" disabled>{#each sizes as s (s)}<span class="sizer">{s}</span>{/each}</button>
	{/if}
{/snippet}

{#snippet reply(id: string)}
	<button class="quiet" aria-pressed={!!replies.open[id]} use:hovercard={{ text: words.replyHint, place, delay: QUICK }} onclick={() => (replies.open[id] = !replies.open[id])}>{words.reply}</button>
{/snippet}

{#snippet compare()}
	{#if !note}<button class="quiet" aria-haspopup="dialog" use:hovercard={{ text: docs.preview.hint, place, delay: QUICK }} onclick={onpreview}>{docs.preview.show}</button>{/if}
{/snippet}

{#snippet talk(r: Comment | Suggestion)}
	{#key r.id}<Thread id={r.id} thread={r.thread} waiting={!!r.answering} {busy} {place} hold={inside} takes={!done || done === 'closed'} closed={done === 'closed'} {onreply} {onfiled} onundo={onunreply} />{/key}
{/snippet}

{#snippet act(label: string, hint: string, onclick: (() => void) | undefined, primary = false)}
	<button class:primary use:hovercard={{ text: hint, place, delay: QUICK }} {onclick} disabled={busy}>{label}</button>
{/snippet}

{#if comment}
	<div class="card comment" role="dialog" tabindex="-1" aria-label={words.opened} data-record={comment.id} {style} bind:clientHeight={height} onpointerenter={enter} onpointerleave={leave}>
		{@render head('comment', comment.variant, words.by(who(comment.by, comment.name, comment.called, comment.client), comment.time))}
		<div class="scroll">
			{#if comment.body}<p><Tex said tex={comment.body} /></p>{/if}
			{#if comment.agents && !done}<p class="agents">{words.forAgents}</p>{/if}
			{#if comment.quote && comment.quote !== comment.now}
				<p class="was"><span class="label">{words.originally}</span> <Tex tex={comment.quote} /></p>
			{/if}
			{#if refused}<p class="refused">{refused}</p>{/if}
		</div>
		<div class="actions">
			{#if done && done !== 'closed'}<span class="said">{done === 'deleted' ? words.deleted : words.resolved}</span>{:else}<span class="lead">{@render reply(comment.id)}</span>{/if}
			{@render slot([words.resolve, words.reopen], done === 'resolved' || done === 'closed' ? [words.reopen, comment.agents ? words.reopenMineHint : words.reopenHint, onreopen] : done ? null : [words.resolve, words.resolveHint, onresolve])}
			{@render slot([words.delete, words.undo], done === 'deleted' ? [words.undo, words.undeleteHint, onreopen] : done ? null : [words.delete, words.deleteHint, ondelete])}
		</div>
		{@render talk(comment)}
		{#if done === 'closed' && closing}<p class="agents" role="status">{words.closedBy(who(closing.by, closing.name, closing.called, closing.client))} <Tex said tex={closing.body} /></p>{/if}
	</div>
{:else if suggestion}
	{@const stale = !done && suggestion.state === 'stale'}
	<div class="card suggestion" class:stale role="dialog" tabindex="-1" aria-label={words.card} data-record={suggestion.id} {style} bind:clientHeight={height} onpointerenter={enter} onpointerleave={leave}>
		{@render head('suggestion', suggestion.variant, who(suggestion.by, suggestion.name, '', suggestion.client))}
		<div class="scroll">
			<p class="edit"><Tex html={changed(cut(suggestion.old), cut(draft ?? (done === 'kept' ? (suggestion.edited ?? suggestion.new) : suggestion.new)), names(), 6)} /></p>
			{#if draft !== undefined && !done}<textarea class="source" aria-label={note ? words.newFieldNote : words.newField} spellcheck="false" bind:this={field} bind:value={edits[suggestion.id]} onkeydown={typed} disabled={busy}></textarea>{/if}
			{#if done === 'kept' && suggestion.edited != null}<p class="proposed"><span class="label">{words.proposed}</span> <Tex html={changed(cut(suggestion.old), cut(suggestion.new), names(), 6)} /></p>{/if}
			{#if suggestion.body}<p class="why"><Tex said tex={suggestion.body} /></p>{/if}
			{#if suggestion.revises}<Revised was={suggestion.revises} {note} />{/if}
			{#if refused}<p class="refused">{refused}</p>{/if}
			{#if stale}<p class="said">{suggestion.made ? words.made : suggestion.task ? words.asked : words.stale}</p>{/if}
		</div>
		<div class="actions">
			{#if done === 'undone'}
				<span class="said">{note ? words.undoneNote : words.undone}</span>
			{:else if done}
				<span class="said">{done === 'kept' ? (suggestion.edited != null ? words.keptEdited : words.kept) : words.discarded}</span>
				{#if done === 'kept'}{@render act(words.undo, words.undoHint, onundo)}{:else}{@render act(words.reopen, words.reopenHint, onreopen)}{/if}
			{:else if stale}
				<span class="lead">{@render compare()}{@render reply(suggestion.id)}</span>
				{#if !suggestion.task && !suggestion.made}{@render act(words.redo, words.redoHint, onredo)}{/if}
				{@render act(words.discard, words.discardHint, ondiscard)}
			{:else if draft !== undefined}
				<span class="lead">{@render compare()}<button class="quiet" use:hovercard={{ text: words.cancelHint, place, delay: QUICK }} onclick={cancel}>{words.cancel}</button></span>
				{@render act(words.keep, words.keepEditedHint, onkeep, true)}
			{:else}
				<span class="lead">{@render compare()}<button class="quiet" use:hovercard={{ text: words.editHint, place, delay: QUICK }} onclick={edit}>{words.edit}</button>{@render reply(suggestion.id)}</span>
				{@render act(words.discard, words.discardHint, ondiscard)}
				{@render act(words.keep, words.keepHint, onkeep, true)}
			{/if}
		</div>
		{@render talk(suggestion)}
	</div>
{/if}

<style>
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin: -4px -6px 0 0;
		color: var(--ink-faint);
		font-size: 12px;
	}
	p {
		margin: 4px 0;
	}
	.why :global(.tex) {
		font-size: 12.5px;
	}
	.why,
	.label,
	.said {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.agents {
		color: var(--ink-soft);
		font-size: 12px;
	}
	/* a row of acts too long for the card wraps between its buttons, never inside one */
	.actions {
		flex-wrap: wrap;
		row-gap: var(--gap-hair, 4px);
	}
	.actions button {
		white-space: nowrap;
	}
	.actions .said,
	.actions .lead {
		margin-right: auto;
	}
	.lead {
		display: flex;
		gap: var(--gap-hair, 2px);
	}
	/* as tall as what it holds up to its tallest, past which its text and thread give way, each in proportion, and scroll; its head, acts and reply field never do, and nothing shows outside it */
	.card {
		display: flex;
		flex-direction: column;
		max-height: var(--tall, none);
		overflow: clip;
	}
	.card > :global(*) {
		flex: none;
	}
	.card > .scroll,
	.card > :global(.replies) {
		flex: 0 1 auto;
		min-height: 0;
		overflow-y: auto;
	}
	/* a comment's acts hold their places: each sized to the widest of its two words, the one not offered held empty */
	.slot {
		display: inline-grid;
		justify-items: center;
	}
	.slot > span {
		grid-area: 1 / 1;
	}
	.sizer,
	.gone {
		visibility: hidden;
	}
	.stale .edit {
		color: var(--ink-soft);
	}
	/* the new text as source, as tall as it is up to a third of the card's tallest */
	textarea.source {
		box-sizing: border-box;
		width: 100%;
		min-height: 3.2em;
		max-height: calc(var(--tall, 30em) / 3);
		field-sizing: content;
		margin: 2px 0 4px;
		padding: 4px 6px;
		font: 12px/1.45 var(--mono);
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		resize: none;
	}
	.proposed {
		color: var(--ink-soft);
	}
	.refused {
		color: var(--state-incomplete);
	}
	/* Preview and Reply, quiet: weighed against the cards' own buttons, so `.card` and `.lead` again */
	.card .actions .lead button.quiet {
		border-color: transparent;
		background: none;
		color: var(--ink-soft);
	}
	.card .actions .lead button.quiet[aria-pressed='true'] {
		color: var(--ink);
		background: var(--neutral-wash);
	}
</style>
