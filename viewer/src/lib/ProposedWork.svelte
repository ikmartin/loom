<script lang="ts">
	// A proposed work's card in Review, opened: the entry the add panel would keep, looked up at arXiv or doi.org when the card first opens and as the agents gave it where the person's switches are off or the service gave nothing (which it says, with try again), its BibTeX to correct, which PDF comes with it, and every use with its why, what was read, where and for what in the quilt; then the form Same as or Decline opened: the works of the library, likeliest first and filtered as typed, or a field for the reason. Decided, what was decided.
	import type { Item } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { decode, found, listed, short, surnames } from './library';
	import { proposing } from './proposing.svelte';
	import { shelf } from './shelf.svelte';
	import { library } from './words/library';
	import { review } from './words/review';

	let { item, done = null, busy = false, onact }: { item: Item; done?: string | null; busy?: boolean; onact: (act: string, more?: object) => void } = $props();
	const words = review.work;
	const add = library.add;
	let query = $state('');
	let reason = $state('');
	let bibtex = $state(false);

	const deciding = $derived(!!item.done);
	const row = $derived(proposing.shown(item));
	const looked = $derived(proposing.looked[item.id]);
	const kind = $derived(item.lookup?.[0]);
	const form = $derived(done || deciding ? '' : (proposing.form[item.id] ?? ''));
	const likely = $derived((item.likely ?? []).map((w) => ({ ...w, authors: w.author })));
	const choices = $derived(query.trim() ? found((shelf.shelf?.works ?? []).filter(listed), query).slice(0, 8) : likely);
	const note = $derived(looked?.state === 'looking' ? add.looking[kind!] : looked && looked.state !== 'found' ? add.note(looked.state, kind, !!row?.untitled, row?.from === 'pdf') : !looked && !item.lookup && (row?.untitled || row?.from === 'pdf') ? add.note('', undefined, !!row?.untitled, row?.from === 'pdf') : '');

	$effect(() => {
		if (!deciding) void proposing.look(item);
	});
	$effect(() => {
		if (form === 'same' && !shelf.shelf) void shelf.load();
	});
	const focus = (el: HTMLElement) => el.focus();
	const close = () => (proposing.form[item.id] = '');
</script>

{#if deciding}
	<p>{words.decided(item.done ?? '', item.work?.key ?? '', item.reason ?? '')}</p>
{:else}
	<div class="details">
		<p class="title" class:none={!row?.title}>{decode(row?.title ?? '') || words.untitled}</p>
		<p class="meta">{[surnames(row?.authors ?? '').join(', '), row?.year, !row?.untitled && row?.key && add.key(row.key), looked?.state !== 'looking' && add.from[row?.from as keyof typeof add.from]].filter(Boolean).join(' · ')}</p>
		{#if note}<p class="note">{note}{#if looked?.state === 'unanswered' || looked?.state === 'serve'}{' '}<button class="link" use:hovercard={{ text: add.againHint, delay: QUICK }} onclick={() => proposing.look(item, true)}>{add.again}</button>{/if}</p>{/if}
		{#if item.held && likely[0]}<p class="note">{words.held(short(likely[0]))}</p>{/if}
		{#if !done && looked?.state !== 'looking'}
			<button class="link" aria-expanded={bibtex || !!row?.untitled} use:hovercard={{ text: add.bibtexHint, delay: QUICK }} onclick={() => (bibtex = !(bibtex || !!row?.untitled))}>{bibtex || row?.untitled ? add.hide : add.bibtex}</button>
			{#if bibtex || row?.untitled}<textarea class="entry" rows={Math.min(12, proposing.draft(item).trimEnd().split('\n').length + 1)} value={proposing.draft(item)} aria-label={add.entryOf(decode(row?.title ?? '') || item.head)} spellcheck="false" oninput={(e) => (proposing.drafts[item.id] = e.currentTarget.value)}></textarea>{/if}
		{/if}
	</div>
	{#if !done}<p class="said">{words.gets(item.gets ?? 'none', item.pdf_file ?? '')}</p>{/if}
	{#if item.again}<p class="said">{words.again(item.again)}</p>{/if}
	<h3>{words.uses(item.usage?.length ?? 0)}</h3>
	<ul class="uses">
		{#each item.usage ?? [] as u, k (k)}
			<li><span class="label">{words.by(u.by, u.client, u.time)}</span> {u.why}{#if words.more(u)}<br /><span class="said">{words.more(u)}</span>{/if}</li>
		{/each}
	</ul>
	{#if form === 'same'}
		<div class="form" role="group" aria-label={words.pick}>
			<input bind:value={query} placeholder={words.filter} aria-label={words.filter} use:focus onkeydown={(e) => e.key === 'Escape' && close()} />
			<ul class="choices">
				{#each choices as w (w.id)}
					<li><button disabled={busy} onclick={() => onact('same', { work: w.id })}><span class="who">{short(w)}</span> {decode(w.title)}</button></li>
				{:else}
					<li class="said">{query.trim() ? words.none : words.nothing}</li>
				{/each}
			</ul>
			<button class="link" use:hovercard={{ text: words.cancelHint, delay: QUICK }} onclick={close}>{words.cancel}</button>
		</div>
	{:else if form === 'decline'}
		<form class="form" onsubmit={(e) => (e.preventDefault(), reason.trim() && onact('decline', { reason }))}>
			<input bind:value={reason} placeholder={words.reason} aria-label={words.reason} use:focus onkeydown={(e) => e.key === 'Escape' && close()} />
			<button type="submit" disabled={busy || !reason.trim()}>{words.decline}</button>
			<button type="button" class="link" use:hovercard={{ text: words.cancelHint, delay: QUICK }} onclick={close}>{words.cancel}</button>
		</form>
	{/if}
{/if}

<style>
	p {
		margin: 6px 0;
	}
	.title {
		font: 15px/1.35 var(--serif);
	}
	.title.none {
		color: var(--ink-faint);
	}
	.meta,
	.note,
	.said,
	.label {
		color: var(--ink-soft);
		font-size: 12px;
	}
	.label {
		font-style: italic;
	}
	h3 {
		margin: 10px 0 4px;
		font-size: 13px;
		font-weight: 600;
	}
	ul {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.uses li {
		margin: 4px 0;
		font-size: 13px;
	}
	.link {
		all: unset;
		color: var(--link);
		font-size: 12px;
		cursor: pointer;
	}
	.link:hover,
	.link:focus-visible {
		text-decoration: underline;
	}
	.entry {
		display: block;
		box-sizing: border-box;
		width: 100%;
		margin-top: 4px;
		font: 12px/1.45 var(--mono);
	}
	.form {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		align-items: center;
		margin-top: 8px;
	}
	.form input {
		flex: 1;
		min-width: 12rem;
		padding: 3px 8px;
		font: inherit;
		font-size: 13px;
	}
	.form > button:not(.link) {
		font-size: 12.5px;
		padding: 2px 10px;
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-pill);
		background: var(--sheet);
		color: var(--ink);
		cursor: pointer;
	}
	.choices {
		flex-basis: 100%;
	}
	.choices button {
		all: unset;
		display: block;
		width: 100%;
		padding: 3px 6px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 13px;
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	.choices button:hover,
	.choices button:focus-visible {
		background: var(--neutral-wash);
	}
	.who {
		font-weight: 500;
	}
</style>
