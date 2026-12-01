<script lang="ts">
	// One pending change as a card: what it is and who made it, its words out and in (struck and underlined in teal; new words that hold an environment or a paragraph break as TeX made them, `new_html`; a Markdown file's words on both sides as its page draws them, `old_html` and `new_html`), what a suggestion's writer says of it and the annotation it answers, why it cannot be kept or discarded where it cannot, and Keep and Discard (Copy new text and Done in Overleaf in place of Keep on a document that mirrors Overleaf, `MirroredActs`), which act as its popup's do (`history.svelte.ts`). In the list beside a text a click opens it at its words; on the page of Proposed edits it names where it is, with a link there; in a row of Review's Proposed edits it is drawn bare, the row naming where it is.
	import { refusalOf } from '$lib/library/said';
	import Icon from '$lib/components/Icon.svelte';
	import Prose from '$lib/math/Prose.svelte';
	import TexProse from '$lib/math/TexProse.svelte';
	import { shortDate } from '$lib/badges';
	import { store } from '$lib/manifest/client.svelte';
	import type { PendingChange } from '$lib/manifest/types';
	import { placeUrl } from '$lib/nav';
	import { noteUrl } from './annotating.svelte';
	import { keyName, linkName } from '$lib/workspace/names';
	import { can } from '$lib/write';
	import { actSays, kindName, ready, refusal, whoMade } from './changes';
	import { changeWhy, discardChanges, keepChanges, type ChangeAnswer } from './history.svelte';
	import { say } from './toasts.svelte';
	import MirroredActs from '$lib/overleaf/MirroredActs.svelte';
	import { mirrors } from '$lib/overleaf/said';
	import { overleaf as overleafWords } from '$lib/words/overleaf';

	let {
		c,
		on = false,
		onopen,
		place = false,
		see,
		bare = false,
		onanswer
	}: {
		c: PendingChange;
		/** Whether its popup is open. */
		on?: boolean;
		/** Open it at its words; absent where the card is not in the text's list. */
		onopen?: () => void;
		/** Say where it is, with a link there, as Review does. */
		place?: boolean;
		/** In Review, how a block it names is shown: laid over Review at it (see it, given the block and the words that named it), or, with null, named in words; absent outside Review, where it is a link into its document. */
		see?: ((key: string, said: string) => void) | null;
		/** Drawn without its frame, inside a row of Review's that opened to it. */
		bare?: boolean;
		/** Told what Keep or Discard answered, in place of the toast: Review says it in the column's message, in its own words. */
		onanswer?: (how: 'keep' | 'discard', res: ChangeAnswer) => void;
	} = $props();

	const m = $derived(store.manifest);
	const says = $derived(actSays(c));
	// a change to a document that mirrors Overleaf is made there: Copy new text and Done in Overleaf stand in place of Keep
	const mirrored = $derived(mirrors(m?.overleaf, c.path));
	const why = $derived(refusal(c) || (mirrored ? overleafWords.change.why : ''));
	const answers = $derived(c.answers ? m?.annotations[c.answers] : undefined);
	const who = $derived(whoMade(m, c));
	/** Whether the change is in its block's own file, which loom keeps under the block's id and a person never named: then the block alone says where it is. */
	const ownFile = $derived(!!c.key && (c.path.split('/').pop() ?? '').replace(/\.tex$/, '') === (m?.keys?.[c.key]?.node ?? c.key));
	// a passage, not a few words: shown as TeX made it, since raw LaTeX environments read as nothing but source
	const made = $derived(!!c.new_html && /\\begin\{|\n\s*\n/.test(c.new));
	// a suggestion's words on a Markdown file are Markdown, drawn on both sides as its page draws them (loom watches no Markdown for edits made in place)
	const markdown = $derived(c.kind === 'suggested' && /\.(md|markdown)$/i.test(c.path));

	let allowed = $state({ keep: false, discard: false });
	$effect(() => {
		void can('change-keep').then((ok) => (allowed.keep = ok));
		void can('change-discard').then((ok) => (allowed.discard = ok));
	});

	async function act(how: 'keep' | 'discard', e: Event): Promise<void> {
		e.stopPropagation();
		const res = how === 'keep' ? await keepChanges({ changes: [c.id] }) : await discardChanges({ changes: [c.id] });
		if (onanswer) return onanswer(how, res);
		const no = res.refused?.find((r) => r.id === c.id);
		const refused = no ? changeWhy({ code: no.code ?? 'refused' }) : undefined;
		if (!res.ok || refused) say({ title: how === 'keep' ? 'Not kept' : 'Not discarded', lines: [refused ?? refusalOf(res.error)] });
	}
</script>

{#snippet goes(text: string, href: string, key: string)}
	{#if see === undefined}<a {href} onclick={(e) => e.stopPropagation()}>{text}</a>{:else if see}<button type="button" class="see" data-testid="change-see" onclick={(e) => { e.stopPropagation(); see(key, text); }}>{text}</button>{:else}{text}{/if}
{/snippet}

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
	class="card ccard"
	class:on
	class:bare
	class:opens={!!onopen}
	role={onopen ? 'button' : undefined}
	tabindex={onopen ? 0 : undefined}
	data-testid="change-card"
	data-change={c.id}
	data-kind={c.kind}
	onclick={() => onopen?.()}
	onkeydown={(e) => e.key === 'Enter' && e.target === e.currentTarget && onopen?.()}
>
	<div class="ch">
		<span class="ck">{kindName(c)}</span>
		{#if who}<span class="who">{who}</span>{/if}
		<span>{c.kind === 'suggested' ? shortDate(c.created ?? '') : 'since your look'}</span>
	</div>
	{#if place && m}
		<div class="where" data-testid="change-where">
			{#if c.key}{@render goes(keyName(m, c.key), placeUrl(m, c.key), c.key)}{/if}{#if !ownFile}{#if c.key} · {/if}<code>{c.path}</code>{/if}
		</div>
	{/if}
	<div class="dx" data-testid="change-words">
		{#if markdown}
			{#if c.old}<div class="del md" data-testid="change-old-drawn">{#if c.old_html}<Prose html={c.old_html} />{:else}{c.old}{/if}</div>{/if}
			{#if c.new}<div class="ins md" data-testid="change-new-drawn">{#if c.new_html}<Prose html={c.new_html} />{:else}{c.new}{/if}</div>{/if}
		{:else}
			{#if c.old}<span class="del"><TexProse text={c.old} /></span>{/if}
			{#if c.old && c.new}{' '}{/if}
			{#if made}<div class="ins made" data-testid="change-new-made"><Prose html={c.new_html ?? ''} /></div>
			{:else if c.new}<span class="ins"><TexProse text={c.new} /></span>{/if}
		{/if}
	</div>
	{#if c.comment_html}<div class="ct"><Prose html={c.comment_html} /></div>{/if}
	{#if answers && m}<div class="ct none" data-testid="change-card-answers">It answers {@render goes(linkName(m, `quilt:${answers.id}`), noteUrl(m, answers), answers.target.key)}.</div>{/if}
	{#if why}<div class="ct none" data-testid="change-card-why">{why}</div>{/if}
	<div class="acts">
		{#if mirrored}<MirroredActs {c} />{:else}<button type="button" class="btn small primary" disabled={!ready(c) || !allowed.keep} title={says.keep} data-testid="card-keep" onclick={(e) => void act('keep', e)}><Icon name="check" size={12} />Keep</button>{/if}
		<button type="button" class="btn small" disabled={!ready(c) || !allowed.discard} title={says.discard} data-testid="card-discard" onclick={(e) => void act('discard', e)}><Icon name="close" size={12} />Discard</button>
	</div>
</div>

<style>
	.ccard {
		display: grid;
		gap: 6px;
		min-width: 0;
		padding: 9px 10px;
		font-family: var(--sans);
		font-size: 12.5px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: 8px;
	}
	.ccard.bare {
		padding: 0;
		background: none;
		border: 0;
	}
	.ccard.opens {
		cursor: pointer;
	}
	.ccard.opens:hover {
		border-color: var(--rule-strong);
	}
	.ccard.on {
		border-color: var(--accent);
	}
	.ch {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
		font-size: 12px;
		color: var(--ink-faint);
	}
	.ck {
		flex: none;
		padding: 1px 7px;
		font-size: 11px;
		font-weight: 600;
		white-space: nowrap;
		color: var(--change);
		background: var(--change-wash);
		border-radius: 10px;
	}
	.who {
		color: var(--ink-soft);
		font-weight: 500;
	}
	.where {
		font-size: 12px;
		color: var(--ink-soft);
		overflow-wrap: anywhere;
	}
	.where code {
		font-family: var(--mono);
		font-size: 11.5px;
	}
	/* a long change scrolls within its card, and a formula wider than the card scrolls sideways there, since typeset math never wraps */
	.dx {
		min-width: 0;
		max-height: 14em;
		overflow: auto;
		font-family: var(--body-face);
		font-size: 13.5px;
		line-height: 1.45;
		overflow-wrap: anywhere;
	}
	.del {
		color: color-mix(in srgb, var(--change) 70%, var(--sheet));
		text-decoration: line-through;
	}
	.ins {
		color: var(--change);
		text-decoration: underline;
		text-underline-offset: 3px;
	}
	.ins.made {
		margin-top: 4px;
		padding-left: 8px;
		color: var(--ink);
		text-decoration: none;
		border-left: 2px solid var(--change);
	}
	.md :global(p) {
		margin: 0.2em 0;
	}
	.made :global(p) {
		margin: 0.3em 0;
	}
	.ct {
		line-height: 1.45;
	}
	.ct :global(p) {
		margin: 0.2em 0;
	}
	.ct.none {
		font-size: 12px;
		color: var(--ink-soft);
	}
	.acts {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
	}
	.acts :global(.btn) {
		display: inline-flex;
		align-items: center;
		gap: 4px;
	}
	.see {
		padding: 0;
		border: 0;
		background: none;
		font: inherit;
		color: var(--link);
		cursor: pointer;
	}
</style>
