<script lang="ts">
	// Review › Problems: the problems in a document's LaTeX, one that did not compile among them, filtered by class from the manifest, which keeps loom's model and its own difficulties for agents; a link a pending move left going nowhere is left out and counted in a line that opens Moved files. The person's files first, open and counted; an agent's copy's and every remark below, each folded and said to be whose it is. Each problem is titled by what is wrong, opens at its place, and offers a fix only where the viewer can do it as a button: never a command. The filters stand in the page; the severity and a code live in the URL, so a link can open it showing one of them.
	import { refusalOf } from '$lib/library/said';
	import { barShown } from '$lib/shell/scrollbars';
	import { page } from '$app/state';
	import HelpDot from '$lib/components/HelpDot.svelte';
	import { store } from '$lib/manifest/client.svelte';
	import { landed } from '$lib/manifest/updating.svelte';
	import type { Diagnostic, Fix } from '$lib/manifest/types';
	import { isAgentDocument } from '$lib/manifest/documents';
	import { forPerson, groupProblems, lineUrl, messageSaid, movedOut, openUrl, partsOf, splitFixes, titleOf, type Group } from '$lib/diagnostics';
	import { keyName } from '$lib/workspace/names';
	import { keyTarget, placeUrl } from '$lib/nav';
	import { route } from '$lib/paths';
	import { setQuery } from '$lib/query';
	import { can, write } from '$lib/write';
	import Empty from '$lib/review/Empty.svelte';
	import ReviewHeading from '$lib/review/ReviewHeading.svelte';
	import Said from '$lib/review/Said.svelte';
	import SettleLeft from '$lib/review/SettleLeft.svelte';
	import { PREVIEW, SETTLE, settleAct } from '$lib/review/settle';
	import { rv } from '$lib/views/review/state.svelte';
	import { review as reviewWords } from '$lib/words/review';

	const m = $derived(store.manifest!);
	const SEVERITIES = ['error', 'warning', 'info'] as const;
	const NAMES: Record<string, [string, string]> = { error: ['error', 'errors'], warning: ['warning', 'warnings'], info: ['remark', 'remarks'] };
	const severity = $derived((SEVERITIES as readonly string[]).includes(page.url.searchParams.get('severity') ?? '') ? page.url.searchParams.get('severity')! : '');
	const code = $derived(page.url.searchParams.get('code') ?? '');
	let search = $state('');
	const words = $derived(search.trim().toLowerCase());
	const matches = (d: Diagnostic) => (!severity || d.severity === severity) && (!code || d.code === code) && (!words || `${titleOf(d)} ${messageSaid(m, d)} ${d.message} ${d.code}`.toLowerCase().includes(words));
	const shown = $derived(forPerson(m.diagnostics, !!rv.served));
	// the links a pending move left going nowhere, which Review's Moved files follows: left out, and said how many
	const moved = $derived(rv.served ? movedOut(m.diagnostics).length : 0);
	const all = $derived(partsOf(shown));
	const parts = $derived(partsOf(shown.filter(matches)));
	const filtered = $derived(!!(severity || code || words));
	// a quilt with no document of the person's has had nothing checked, which is not "nothing is wrong"
	const documents = $derived(m.masters.some((x) => !isAgentDocument(x)));
	// what Review asks about the person's citations, which is no fault here, counted where it waits
	const cited = $derived(rv.counts.value?.kinds.cited ?? 0);
	const counts = $derived(Object.fromEntries(SEVERITIES.map((s) => [s, shown.filter((d) => d.severity === s).length])));
	const pick = (v: string) => void setQuery(page.url, 'severity', severity === v ? '' : v);
	// what the person opened or folded, kept across the manifest drawn again after an act
	let folds = $state<Record<string, boolean>>({});
	const isOpen = (id: string, fallback: boolean) => folds[id] ?? (fallback || !!code);
	const toggled = (id: string) => (e: Event) => (folds[id] = (e.currentTarget as HTMLDetailsElement).open);

	// the acts this publisher serves; a static build serves none, and the page then offers no fix
	let served = $state<Record<string, boolean>>({});
	$effect(() => {
		void Promise.all([can('agents-update'), can(PREVIEW), can(SETTLE)]).then(([agents, preview, settle]) => (served = { 'agents-update': agents, [SETTLE]: preview && settle }));
	});
	// what settling a left write did, said over the person's problems, since its notice goes with it
	let settled = $state('');

	// each act's answer, said beside it until the next act there
	let answers = $state<Record<string, { text: string; refused: boolean }>>({});
	let busy = $state('');
	const said = (id: string): { text: string; refused: boolean } | undefined => answers[id];
	async function act(id: string, fix: Fix): Promise<void> {
		const a = fix.act!;
		busy = id;
		let text = '';
		let refused = false;
		const done = await write(a.endpoint, a.body);
		if (done.ok) {
			text = typeof done.result === 'string' ? `Done: ${done.result}.` : 'Done.';
			await landed();
		} else [text, refused] = [refusalOf(done.error, 'That was not done.'), true];
		answers = { ...answers, [id]: { text, refused } };
		busy = '';
	}
</script>

{#snippet problem(d: Diagnostic, id: string)}
	{@const acts = splitFixes(d).acts.filter((f) => served[f.act!.endpoint] && f.act!.endpoint !== SETTLE)}
	{@const left = served[SETTLE] ? settleAct(d) : ''}
	{@const open = openUrl(m, d)}
	<li data-testid="problem">
		<span class="message">{messageSaid(m, d)}</span>
		<span class="where">
			{#if open}<a class="open" href={open} data-testid="problem-open">Open</a>{/if}
			{#each d.locations as l, j (j)}{#if m.files?.some((f) => f.path === l.file)}<a class="loc" href={lineUrl(m, l.file, l.line)} data-testid="problem-location">{l.file}:{l.line}</a>{:else}<code class="loc">{l.file}:{l.line}</code>{/if}{/each}
			{#if d.keys.length > 1}{#each d.keys as k (k)}{#if keyTarget(m, k)}<a class="key" href={placeUrl(m, k)} title={k}>{keyName(m, k)}</a>{:else}<code class="key">{k}</code>{/if}{/each}{/if}
		</span>
		{#if left}<SettleLeft act={left} onsettled={(text) => (settled = text)} />{/if}
		{#if acts.length}
			<ul class="fixes">
				{#each acts as f, j (j)}
					<li class="act">
						<button class="btn small" disabled={!!busy} onclick={() => act(`${id}:${j}`, f)} data-testid="fix-act">{f.label.replace(/^./, (c) => c.toUpperCase())}</button>
						{#if said(`${id}:${j}`)}<Said text={said(`${id}:${j}`)!.text} refused={said(`${id}:${j}`)!.refused} testid="fix-said" />{/if}
					</li>
				{/each}
			</ul>
		{/if}
	</li>
{/snippet}

{#snippet groups(items: Diagnostic[], part: string)}
	{#each groupProblems(items) as g (g.title)}
		{@render group(g, part)}
	{/each}
{/snippet}

{#snippet group(g: Group, part: string)}
	<!-- the person's groups stand open; in a folded part each is folded to its title and count -->
	<details class="group sev-{g.severity}" open={isOpen(`${part}:${g.title}`, part === 'yours')} ontoggle={toggled(`${part}:${g.title}`)} data-testid="problem-group" data-codes={g.codes.join(' ')}>
		<summary><h3><span class="title">{g.title}</span> <span class="n">{g.items.length}</span> {#each g.codes as c (c)}<code class="code">{c}</code>{/each}</h3></summary>
		<ul>
			{#each g.items as d, i (i)}{@render problem(d, `${part}:${g.title}:${i}`)}{/each}
		</ul>
	</details>
{/snippet}

<main class="page" use:barShown>
	<ReviewHeading title="Problems">{#snippet aside()}<HelpDot label="what the problems page shows" topic="problems" />{/snippet}</ReviewHeading>
	<p class="lead">What is wrong in your LaTeX, a document that did not compile among it, comes first, and is what Review counts. What is wrong in the LaTeX of an agent document is below it, folded.</p>
	<div class="filters" data-testid="problem-filters">
		{#each SEVERITIES as s (s)}
			<button class="chip" class:on={severity === s} aria-pressed={severity === s} onclick={() => pick(s)} data-testid="filter-{s}">{counts[s]} {NAMES[s][counts[s] === 1 ? 0 : 1]}</button>
		{/each}
		{#if code}<button class="chip on" aria-pressed="true" onclick={() => void setQuery(page.url, 'code', '')} data-testid="filter-code"><code>{code}</code> ×</button>{/if}
		<input type="search" bind:value={search} placeholder="Find a problem" aria-label="Find a problem" data-testid="problem-search" />
	</div>

	<section class="part yours" data-testid="problems-yours">
		<h2>In your files <span class="n" data-testid="problems-yours-count">{parts.yours.length}</span></h2>
		{#if settled}<Said text={settled} testid="settle-said" />{/if}
		{#if parts.yours.length}
			{@render groups(parts.yours, 'yours')}
		{:else}
			<Empty text={filtered && all.yours.length ? reviewWords.problems.unmatched : documents ? reviewWords.problems.none : reviewWords.problems.noDocument} testid="problems-none" />
		{/if}
	</section>

	{#if rv.served && cited}
		<p class="whose" data-testid="problems-cited">{reviewWords.problems.cited(cited)} <a href={route('/review')} onclick={() => rv.choose('cited')} data-testid="problems-cited-link">{reviewWords.kinds.cited.name}</a>.</p>
	{/if}

	{#if moved}
		<p class="whose" data-testid="problems-moved">{reviewWords.problems.moved(moved)} <a href={route('/review')} onclick={() => rv.choose('moved')} data-testid="problems-moved-link">{reviewWords.kinds.moved.name}</a>.</p>
	{/if}

	{#if parts.copy.length}
		<details class="part" open={isOpen('copy', false)} ontoggle={toggled('copy')} data-testid="problems-copy">
			<summary><h2>In an agent document <span class="n">{parts.copy.length}</span></h2></summary>
			<p class="whose">The agent's to put right, or to leave out when you take the agent document back in {#if rv.served}<a href={route('/review')} onclick={() => rv.choose('edits')} data-testid="problems-copy-link">{reviewWords.kinds.edits.name}</a>{:else}<a href={route('/review/proposed')} data-testid="problems-copy-link">Agent documents</a>{/if}.</p>
			{@render groups(parts.copy, 'copy')}
		</details>
	{/if}

	{#if parts.remarks.length}
		<details class="part" open={isOpen('remarks', false)} ontoggle={toggled('remarks')} data-testid="problems-remarks">
			<summary><h2>Remarks <span class="n">{parts.remarks.length}</span></h2></summary>
			<p class="whose">Things worth knowing that are not wrong.</p>
			{@render groups(parts.remarks, 'remarks')}
		</details>
	{/if}

	{#if filtered && !parts.yours.length && !parts.copy.length && !parts.remarks.length && shown.length}
		<p class="faint" data-testid="problems-unmatched">Nothing anywhere matches these filters.</p>
	{/if}
</main>

<style>
	.lead {
		max-width: var(--measure);
		color: var(--ink-soft);
		font-size: 13px;
		line-height: 1.6;
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--gap-tight);
		margin: var(--gap) 0 var(--gap-wide);
		font-size: 12px;
	}
	.chip {
		font: inherit;
		color: var(--ink-soft);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		padding: 1px 9px;
		cursor: pointer;
	}
	.chip:hover {
		color: var(--link);
		border-color: var(--link);
	}
	.chip.on {
		background: var(--link-wash);
		color: var(--link);
		border-color: var(--link);
	}
	.filters input {
		font: inherit;
		min-width: 12em;
		flex: 0 1 18em;
		padding: 2px 8px;
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		background: var(--leaf);
		color: var(--ink);
	}
	.part {
		margin: 0 0 var(--gap-wide);
	}
	.part h2 {
		display: inline;
		font: 400 18px/1.3 Georgia, serif;
		margin: 0;
	}
	.part.yours h2 {
		display: block;
		margin-bottom: var(--gap-tight);
	}
	details.part > summary {
		cursor: pointer;
		list-style-position: outside;
		margin-left: 1em;
	}
	details.part[open] > summary {
		margin-bottom: var(--gap-tight);
	}
	.n {
		font: 400 12px var(--sans);
		color: var(--ink-faint);
		font-variant-numeric: tabular-nums;
	}
	.whose {
		max-width: var(--measure);
		font-size: 12.5px;
		color: var(--ink-soft);
		margin: 0 0 var(--gap);
	}
	.group {
		margin: 0 0 var(--gap);
	}
	.group > summary {
		cursor: pointer;
		list-style-position: outside;
		margin-left: 1em;
	}
	.group h3 {
		display: inline;
		font-size: 13.5px;
		font-weight: 600;
		margin: 0;
	}
	.sev-error .title {
		color: var(--state-incomplete);
	}
	.sev-warning .title {
		color: var(--state-stale);
	}
	.code {
		font-family: var(--mono);
		font-size: 10.5px;
		font-weight: 400;
		color: var(--ink-faint);
		margin-left: 4px;
	}
	.group ul {
		margin: 0;
		padding-left: 1.2em;
	}
	.group > ul > li {
		font-size: 12.5px;
		line-height: 1.55;
		margin: 2px 0;
	}
	.where a,
	.where code {
		margin-left: 0.5em;
		font-size: 11.5px;
	}
	.where .loc {
		font-family: var(--mono);
	}
	.fixes {
		list-style: none;
		margin: 2px 0 0;
		padding: 0;
	}
	.fixes li {
		font-size: 11.5px;
		padding: 1px 0;
	}
	.fixes .act {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--gap-tight);
	}
</style>
