<script lang="ts">
	// One review of an agent's copy (plan 0.25.2), its words Review's (`words/review.ts`, `contribution`): every change it makes, named as the person reads it and grouped by section in the list the counter opens (`ChangeList`), decided one at a time in a bar that never moves, the two texts compared across the page's full width. Take it and Leave it are saved at once and step to the next change to decide; Apply writes what was taken into the paper in one press, keeping the paper as it was first and accepting the blocks the person marked as checked. Whatever loom answers, done or refused, is said in the bar beside the controls that asked, in the viewer's words and never loom's message.
	import ActionBar from './ActionBar.svelte';
	import AppliedUndo from './AppliedUndo.svelte';
	import { undoOf, type Answer } from './applied';
	import Said from './Said.svelte';
	import ChangeList from './ChangeList.svelte';
	import Fragment from '$lib/fragments/Fragment.svelte';
	import { store } from '$lib/manifest/client.svelte';
	import { landed } from '$lib/manifest/updating.svelte';
	import type { AdoptionReview, IncorporationMathReview, IncorporationOutcome } from '$lib/manifest/types';
	import { masterUrl, placeUrl } from '$lib/nav';
	import { can, write } from '$lib/write';
	import { onMount } from 'svelte';
	import { acceptFor, decision, itemsOf, stateOf, takeAll, tally, type Decision, type Item } from './contribution';
	import { keyName } from '$lib/workspace/names';
	import { said } from '$lib/library/said';
	import type { ApiError } from '$lib/library/api';
	import { review } from '$lib/words/review';

	const words = review.contribution;
	/** A refusal of loom's in the viewer's words: one for the step where loom refused the copy, else the frame's sentence for its code. */
	const refusal = (e: ApiError | undefined, step: keyof typeof words.refused): string => (!e || e.code === 'adoption-refused' ? words.refused[step] : said(e));

	let { contribution: c, onanswer, onundone }: { contribution: AdoptionReview; onanswer?: (a: Answer | null) => void; onundone?: (a: Answer) => void } = $props();
	// the last answer, said in the bar and handed to the page, which keeps saying it once this contribution is gone
	let answer = $state<Answer | null>(null);
	function say(a: Answer | null): void {
		answer = a;
		onanswer?.(a);
	}
	/** What the bar's Undo says: the page's to say where it listens (`onundone`), since the copy may leave while loom answers and come back as a new review; else the bar's. */
	function undone(a: Answer): void {
		if (!onundone) return say(a);
		say(null);
		onundone(a);
	}

	const m = $derived(store.manifest!);
	const items = $derived(itemsOf(m, c));
	const n = $derived(tally(c, items));
	const reviewer = $derived(m.reviewer?.name ?? '');
	let writable = $state(false);
	let active = $state('');
	let busy = $state('');
	/** Apply's step under way, said on its button. */
	let step = $state<'prepare' | 'write' | 'publish'>('prepare');
	let checked = $state<string[]>([]);
	onMount(() => {
		void can('adopt-decision').then((yes) => (writable = yes));
	});
	const acts = $derived(writable && !!reviewer && !c.issues.length);
	const file = (path: string) => path.split('/').pop()?.replace(/\.tex$/, '') ?? path;
	const index = $derived(Math.max(0, items.findIndex((i) => i.key === active)));
	const current = $derived<Item | undefined>(items[index]);
	const standing = $derived(current ? stateOf(c, current) : 'undecided');
	const says = (i: Item) => (i.can ? words.says[stateOf(c, i)] : words.cannot) + (i.change?.class === 'merged' ? words.merged : '');
	const listed = $derived(items.map((i) => ({ key: i.key, name: i.name, says: says(i), state: i.can ? stateOf(c, i) : 'clash', section: i.section, also: i.detail })));

	function go(to: number): void {
		const next = items[Math.min(items.length - 1, Math.max(0, to))];
		if (next) active = next.key;
	}
	/** The next change after `from` still to decide, else `from` itself. */
	function onward(from: string): void {
		const at = items.findIndex((i) => i.key === from);
		const next = [...items.slice(at + 1), ...items.slice(0, at)].find((i) => i.can && stateOf(c, i) === 'undecided');
		if (next) active = next.key;
	}
	async function save(d: Decision, from?: string): Promise<void> {
		busy = 'decide';
		const { copy, fingerprint } = c;
		const done = await write('adopt-decision', { copy, fingerprint, revision: c.choices?.revision ?? 0, ...d });
		if (done.ok) {
			store.setAdoption(copy, fingerprint, done.result as unknown as AdoptionReview['choices']);
			say(null);
			if (from) onward(from);
		} else {
			say({ text: refusal(done.error, 'decide'), refused: true });
			await landed();
		}
		busy = '';
	}
	function choose(item: Item, take: boolean): void {
		if (!take) checked = checked.filter((k) => k !== item.key);
		void save(decision(c, item, take), item.key);
	}
	function toggle(key: string, on: boolean): void {
		checked = on ? [...new Set([...checked, key])] : checked.filter((k) => k !== key);
	}

	/** Apply in one press: loom prepares what was taken, and writes it when nothing stands in the way; a refusal is said in the bar, one reason a line. */
	async function apply(): Promise<void> {
		busy = 'apply';
		step = 'prepare';
		say(null);
		// read now: the publisher may drop the copy from the manifest before its answer arrives, and this contribution with it
		const { copy, fingerprint, source, choices } = c;
		const taken = n.taken;
		const prepared = await write('adopt-preview', { copy, fingerprint });
		if (!prepared.ok) {
			say({ text: refusal(prepared.error, 'prepare'), refused: true });
			busy = '';
			return;
		}
		const p = prepared.result as unknown as { token: string; review: IncorporationMathReview; adoption_base?: { mapping?: Record<string, string> } };
		const accept = acceptFor(p.review, checked.filter((k) => choices.keys.includes(k)), p.adoption_base?.mapping ?? {});
		step = 'write';
		const done = await write('adopt-finish', { copy, token: p.token, review_token: p.review.token, accept });
		if (done.ok) {
			const o = done.result as unknown as IncorporationOutcome;
			const into = file(source);
			// marked as checked yet not accepted: recording failed, or what they rest on was not accepted
			const dropped = checked.filter((k) => choices.keys.includes(k)).length - accept.length;
			const why = o.acceptance_error ? words.notRecorded : dropped > 0 ? words.dropped(dropped) : '';
			say({ text: words.took(taken, into, o.accepted?.length ?? 0, o.pending?.length ?? 0) + why, refused: false, undo: await undoOf(source, o.landmark) });
			checked = [];
			step = 'publish';
			await landed();
		} else say({ text: refusal(done.error, 'apply'), refused: true });
		busy = '';
	}
	async function refreshCopy(): Promise<void> {
		busy = 'refresh';
		const done = await write('adopt-refresh', { copy: c.copy });
		say({ text: done.ok ? words.refreshed : refusal(done.error, 'refresh'), refused: !done.ok });
		if (done.ok) await landed();
		busy = '';
	}
</script>

<section class="contribution" data-testid="contribution" data-copy={c.copy}>
	<ActionBar testid="contribution-bar" said={answer?.text ?? ''} refused={answer?.refused}>
		{#snippet lead()}
			{@const [from, copy, into] = words.lead(file(c.copy), file(c.source))}{from}<b>{copy}</b>{into}{words.counts(n.taken, n.left, n.undecided, n.clash)}
		{/snippet}
		{#snippet actions()}
			{#if acts}
				<button class="btn" disabled={!!busy || n.undecided + n.left === 0} onclick={() => save(takeAll(items))} data-testid="take-all">{words.takeAll}</button>
				<button class="btn primary" disabled={!!busy || !n.taken} onclick={apply} data-testid="apply">{busy === 'apply' ? (step === 'write' ? words.applying.write(file(c.source)) : words.applying[step]) : words.apply(n.taken)}</button>
			{/if}
			{#if answer?.undo}<AppliedUndo undo={answer.undo} onanswer={undone} />{/if}
		{/snippet}
		{#snippet below()}
			<div class="step">
				<button class="btn small quiet" disabled={index <= 0} onclick={() => go(index - 1)} aria-label={words.previous} data-testid="prev-change">‹</button>
				<ChangeList changes={listed} active={current?.key ?? ''} onpick={(key) => (active = key)} findable />
				<button class="btn small quiet" disabled={index >= items.length - 1} onclick={() => go(index + 1)} aria-label={words.next} data-testid="next-change">›</button>
				<span class="now">{current?.name ?? ''}</span>
				{#if acts && current}
					{#if current.can}
						<button class="btn small" class:primary={standing === 'taken'} aria-pressed={standing === 'taken'} disabled={!!busy} onclick={() => choose(current, true)} data-testid="take-it">{standing === 'taken' ? words.taken : words.take}</button>
						<button class="btn small" aria-pressed={standing === 'left'} disabled={!!busy} onclick={() => choose(current, false)} data-testid="leave-it">{standing === 'left' ? words.left : words.leave}</button>
						{#if current.kind === 'result'}
							<label class="accept" title={words.acceptHover}><input type="checkbox" checked={checked.includes(current.key)} disabled={standing !== 'taken' || !!busy} onchange={(e) => toggle(current.key, e.currentTarget.checked)} data-testid="accept-checked" /> {words.accept}</label>
						{/if}
					{:else}
						<span class="why" data-testid="cannot-take">{current.why}</span>
						<button class="btn small" disabled={!!busy} onclick={refreshCopy} data-testid="refresh-copy">{words.refresh}</button>
					{/if}
				{/if}
			</div>
		{/snippet}
	</ActionBar>
	<p class="lead">{words.about(file(c.source))} <a href={masterUrl(c.copy)}>{words.read}</a></p>
	{#if c.issues.length}<Said text={words.unreadable} refused />{/if}
	{#if writable && !reviewer}<p class="muted">{words.noName}</p>{/if}
	<div>
		<div class="change" data-testid="change-shown">
			{#if current}
				<h2>{current.name}</h2>
				{#if current.detail}<p class="detail">{current.detail}</p>{/if}
				{#if current.kind === 'result' && current.change}
					{@const ch = current.change}
					{#if ch.class === 'merged'}<p class="note" data-testid="merged-note">{words.mergedNote}</p>{/if}
					{#if ch.class === 'removed'}<p class="note">{words.removes(file(c.source))}</p>{/if}
					{#if ch.class === 'separate-result'}<p class="note">{words.separate}</p>{/if}
					{#if !ch.math_changed && ch.class !== 'new' && ch.class !== 'removed'}<p class="note">{words.sourceOnly}</p>{/if}
					<div class="pair">
						<div><h4>{words.yours}</h4>{#if ch.local}<Fragment path={ch.local} />{:else}<p class="muted">{words.isNew}</p>{/if}</div>
						<div><h4>{ch.class === 'merged' ? words.both : words.copys}</h4>{#if ch.incoming}<Fragment path={ch.incoming} macroSet={ch.incoming_macros} isolatedMacros />{:else}<p class="muted">{ch.class === 'removed' ? words.removed : ch.proposed}</p>{/if}</div>
					</div>
					{#if ch.documents.length > 1}<p class="muted">{words.shared(ch.documents.filter((d) => d !== c.source).map(file).join(', '))}</p>{/if}
					{#if ch.affected.length}<p class="muted">{words.bears}{#each ch.affected as a, i (a.key)}{i ? ', ' : ''}<a href={placeUrl(m, a.key)}>{keyName(m, a.key)}</a>{/each}</p>{/if}
				{:else if current.kind === 'prose'}
					{#if c.document_comparison}
						{@const pair = c.document_comparison}
						<div class="pair">
							<div><h4>{words.yours}</h4>{#if pair.local}<Fragment path={pair.local} />{:else}<pre>{pair.current}</pre>{/if}</div>
							<div><h4>{words.copys}</h4>{#if pair.incoming}<Fragment path={pair.incoming} macroSet={pair.incoming_macros} isolatedMacros />{:else}<pre>{pair.proposed}</pre>{/if}</div>
						</div>
					{/if}
					<details><summary>{words.proseSource}</summary><pre>{c.document_diff}</pre></details>
				{:else if current.kind === 'preamble'}
					<div class="pair">
						<div><h4>{words.yours}</h4><pre>{c.preamble_current}</pre></div>
						<div><h4>{words.copys}</h4><pre>{c.preamble_proposed}</pre></div>
					</div>
				{/if}
			{/if}
		</div>
	</div>
</section>

<style>
	.step {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--gap-tight);
		font-size: 12.5px;
	}
	.now {
		flex: 1;
		min-width: 8em;
		font-weight: 600;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.accept {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		color: var(--ink-soft);
	}
	.why {
		flex-basis: 100%;
		color: var(--state-stale);
	}
	.lead {
		color: var(--ink-soft);
		font-size: 13px;
	}
	.change {
		min-width: 0;
	}
	.change h2 {
		font: 400 21px/1.3 Georgia, serif;
		margin: 0;
	}
	.detail,
	.note {
		margin: 4px 0;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	.pair {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: var(--gap-wide);
		margin-top: var(--gap);
	}
	.pair > div + div {
		border-left: 1px solid var(--rule);
		padding-left: var(--gap-wide);
	}
	.pair h4 {
		margin: 0 0 6px;
		font-size: 11.5px;
		font-weight: 500;
		color: var(--ink-faint);
	}
	.pair :global(.review-changed) {
		background: var(--state-accepted-wash);
	}
	pre {
		white-space: pre-wrap;
		overflow-wrap: anywhere;
		font-size: 12px;
	}
	@media (max-width: 560px) {
		.pair {
			grid-template-columns: 1fr;
		}
		.pair > div + div {
			border-left: 0;
			padding-left: 0;
		}
	}
</style>
