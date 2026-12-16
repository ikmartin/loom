<script lang="ts">
	// The form `edit details…` opens over the Library's list, or at the foot of the work's tab, clear of the top of its first page: the title, the people one a line, the year, the key, where the work gives it none that stays, the arXiv number and the DOI, each with a look-up that fills the form, and the whole BibTeX entry, the same thing shown twice (`details`). Its foot says how a look-up goes, why it cannot be saved, or which work of the library it is another copy of. Save, or Enter in the year or the key, writes it; Cancel and Escape leave it, asking first where something was changed, as the browser does before the page goes.
	import { details, type Held, type Name } from './details.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import { short } from './library';
	import { shelf } from './shelf.svelte';
	import { ui } from './ui.svelte';
	import { library } from './words/library';

	const words = library.details;
	const now = $derived(details.now);
	const at = (kind: 'arxiv' | 'doi') => (kind === 'arxiv' ? 'arXiv' : 'doi.org');
	const name = (w?: Held) => (w && shelf.work(w.id) ? short(shelf.work(w.id)!) : (w?.key ?? ''));
	/** Whether a line of names holds more commas than one name does, as names copied from a web page do. */
	const crowded = $derived(details.fields.people.split('\n').some((x) => !x.includes('{') && x.split(',').length > 2 && !/,\s*([js]r|[iv]+)\b\.?\s*,/i.test(x)));
	const note = $derived.by(() => {
		const { busy, looked } = details;
		if (busy === 'arxiv' || busy === 'doi') return library.add.looking[busy];
		const said = looked && (looked.state === 'found' ? words.filled(at(looked.kind)) : looked.state === 'bad' ? words.problem(looked.kind) : library.add.note(looked.state, looked.kind, false, false));
		const why = now.problem && words.problem(now.problem, name(now.by));
		if (why) return said && said !== why ? `${said} ${why}` : why;
		return [said, now.kept && words.kept(now.fields?.key ?? ''), crowded && words.names, now.held && words.held(name(now.held), now.held.by)].filter(Boolean).join(' ');
	});

	function keys(e: KeyboardEvent): void {
		if (ui.settings || ui.view !== 'library' || e.isComposing || document.querySelector('[role="menu"]')) return;
		if (e.key !== 'Escape') return;
		e.preventDefault();
		e.stopPropagation();
		if (details.leaving) details.leaving = null;
		else details.leave();
	}
	/** Enter looks up a number, goes on from the title to the names, and saves from the year and the key; with ⌘ or Ctrl it saves from any. */
	function enter(e: KeyboardEvent, of: Name | 'entry'): void {
		const any = e.metaKey || e.ctrlKey;
		if (e.key !== 'Enter' || e.isComposing || (!any && (of === 'people' || of === 'entry'))) return;
		e.preventDefault();
		if (!any && of === 'title') return document.getElementById('details-people')?.focus();
		void (!any && (of === 'arxiv' || of === 'doi') ? details.lookUp(of) : details.save());
	}
	/** A field as tall as what it holds, up to its `max-height`. */
	const fit = (text: string) => (el: HTMLTextAreaElement) => {
		void text;
		el.style.height = 'auto';
		el.style.height = `${el.scrollHeight + 2}px`;
	};
</script>

<svelte:window onkeydowncapture={keys} onbeforeunload={(e) => details.changed && e.preventDefault()} />

{#snippet field(of: Name, rows = 0)}
	{@const label = of === 'people' ? words.labels[now.who ?? 'author'] : words.labels[of]}
	{@const fixed = of === 'key' && !!now.fixed}
	{@const shared = { id: `details-${of}`, spellcheck: false, value: details.fields[of], onblur: () => details.left(), onkeydown: (e: KeyboardEvent) => enter(e, of) }}
	<label for="details-{of}">{label}</label>
	<div class="field" class:wide={rows > 0}>
		{#if rows}
			<textarea {...shared} {rows} placeholder={of === 'people' ? words.people : ''} oninput={(e) => details.type(of, e.currentTarget.value)} {@attach fit(details.fields[of])} {@attach (el) => of === 'title' && el.select()}></textarea>
		{:else}
			<input {...shared} readonly={fixed} use:hovercard={{ text: fixed ? words.fixed[now.fixed!] : words.keyHint, delay: QUICK, when: () => of === 'key' }} oninput={(e) => details.type(of, e.currentTarget.value)} />
		{/if}
		{#if of === 'arxiv' || of === 'doi'}
			<button type="button" disabled={!details.fields[of].trim()} aria-label={words.lookUpIn(words.labels[of])} use:hovercard={{ text: words.lookUpHint(at(of)), delay: QUICK }} onclick={() => details.lookUp(of)}>{words.lookUp}</button>
		{/if}
	</div>
{/snippet}

<form class="panel" class:low={shelf.shown !== null} aria-label={words.title} onsubmit={(e) => (e.preventDefault(), void details.save())}>
	<h2>{words.title}{#if shelf.work(details.work ?? '')}<span>{short(shelf.work(details.work!)!)}</span>{/if}</h2>
	<fieldset disabled={details.busy === 'save'}>
		{@render field('title', 1)}
		{@render field('people', 2)}
		{@render field('year')}
		{@render field('key')}
		{@render field('arxiv')}
		{@render field('doi')}
		<label for="details-entry">{words.labels.entry}</label>
		<div class="field wide">
			<textarea id="details-entry" class="entry" rows="4" {@attach fit(details.entry)} spellcheck="false" value={details.entry} oninput={(e) => details.type('entry', e.currentTarget.value)} onblur={() => details.left()} onkeydown={(e) => enter(e, 'entry')}></textarea>
		</div>
		{#if now.fixed === 'bib'}<p>{words.bib}</p>{/if}
	</fieldset>
	<footer>
		{#if details.leaving}
			<p role="alert">{words.unsaved}</p>
			<button type="button" onclick={() => details.discard()}>{words.discard}</button>
			<button type="button" onclick={() => (details.leaving = null)}>{words.stay}</button>
		{:else}
			<p role="status" class:warn={!!now.problem}>{note}</p>
			<button type="button" onclick={() => details.leave()}>{words.cancel}</button>
			<button class="save" disabled={!!details.busy || !!now.problem || !details.changed}>{words.save}</button>
		{/if}
	</footer>
</form>

<style>
	.panel {
		position: absolute;
		top: var(--gap);
		left: var(--gap-wide);
		z-index: 55;
		container-type: inline-size;
		display: flex;
		flex-direction: column;
		width: min(720px, calc(100% - 2 * var(--gap-wide)));
		max-height: calc(100% - 2 * var(--gap));
		font-size: 13px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
	}
	.panel.low {
		top: auto;
		bottom: var(--gap);
	}
	h2 {
		margin: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		padding: 10px 16px 8px;
		font-size: 14px;
		font-weight: 500;
	}
	h2 span {
		margin-left: 10px;
		font-weight: 400;
		color: var(--ink-faint);
	}
	fieldset {
		display: grid;
		grid-template-columns: auto 1fr auto 1.4fr;
		gap: 8px var(--gap-tight);
		min-height: 0;
		margin: 0;
		padding: 2px 16px 10px;
		overflow-y: auto;
		border: 0;
	}
	label {
		padding-top: 6px;
		color: var(--ink-faint);
	}
	.field {
		display: flex;
		gap: 6px;
		min-width: 0;
	}
	.wide,
	fieldset p {
		grid-column: 2 / -1;
	}
	input,
	textarea {
		flex: 1;
		min-width: 0;
		padding: 5px 10px;
		max-height: 200px;
		resize: none;
		font: inherit;
		line-height: 1.4;
		color: var(--ink);
		background: var(--paper);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	input:read-only {
		padding-left: 0;
		color: var(--ink-soft);
		background: none;
		border-color: transparent;
	}
	.entry {
		max-height: 260px;
		font: 12px/1.5 var(--mono);
	}
	p {
		margin: 0;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	footer {
		display: flex;
		flex: none;
		align-items: center;
		gap: var(--gap-tight);
		min-height: 48px;
		padding: 4px 16px;
		border-top: 1px solid var(--rule);
	}
	footer p {
		flex: 1;
	}
	.warn {
		color: var(--state-stale);
	}
	button {
		flex: none;
		height: 28px;
		padding: 0 12px;
		font: inherit;
		font-size: 12.5px;
		white-space: nowrap;
		color: var(--ink-soft);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	button:hover:not(:disabled) {
		color: var(--ink);
		border-color: var(--rule-strong);
	}
	button:disabled {
		color: var(--ink-faint);
		cursor: default;
		opacity: 0.6;
	}
	.save:not(:disabled) {
		color: var(--link);
	}
	@container (width < 560px) {
		fieldset {
			grid-template-columns: auto 1fr;
		}
	}
</style>
