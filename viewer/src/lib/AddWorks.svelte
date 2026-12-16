<script lang="ts">
	// The panel `add works…` opens over the Library's list, and a file dropped there: a field for arXiv numbers, DOIs, links and BibTeX, read as it is pasted or on Enter, `choose files…`, and a row for each thing read (`adding`), which shows the entry loom would keep, where its details came from, the work the library holds or the earlier row that it is, and its BibTeX to correct. Add, on a row or on all that can be, is the one act that writes; × drops the rest, and Escape closes it while it holds nothing, the field neither, and nothing stands over it. What loom serve did not read goes back in the field.
	import { adding, named, type Row } from './adding.svelte';
	import { details } from './details.svelte';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { short, surnames } from './library';
	import { shelf } from './shelf.svelte';
	import { ui } from './ui.svelte';
	import { library } from './words/library';

	const words = library.add;
	let text = $state('');
	let picker: HTMLInputElement;
	const ready = $derived(adding.rows.filter(adding.ready));
	const waiting = $derived(adding.rows.some((r) => r.busy));

	async function read(): Promise<void> {
		const said = text;
		text = '';
		if (!(await adding.paste(said))) text = said + (text && `\n${text}`);
	}
	/** Enter reads the field, but within an entry whose braces are open makes a line, as Shift Enter does. */
	function typed(e: KeyboardEvent & { currentTarget: HTMLTextAreaElement }): void {
		if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
		const before = text.slice(0, e.currentTarget.selectionStart);
		if (before.includes('@') && before.split('{').length > before.split('}').length) return;
		e.preventDefault();
		void read();
	}
	function escape(e: KeyboardEvent): void {
		const under = ui.settings || ui.view !== 'library' || !!details.work || e.defaultPrevented || !!document.querySelector('[role="menu"]');
		if (e.key === 'Escape' && !under && !adding.rows.length && !adding.reading && !text.trim()) adding.close();
	}
	/** The work a row is, as the library lists it. */
	const work = (r: Row) => (shelf.work(r.held!.id) ? short(shelf.work(r.held!.id)!) : r.held!.key);
	const meta = (r: Row) => [surnames(r.authors ?? '').join(', '), r.year, !r.untitled && !r.held && !r.like && words.key(r.key ?? ''), !(r.busy === 'look') && words.from[r.from!], r.file?.name].filter(Boolean).join(' · ');
	/** Whether a row's service gave no answer, and its entry is as that left it. */
	const again = (r: Row) => r.said === 'unanswered' && !!r.lookup && r.draft === r.entry;
	const focus = (el: HTMLElement) => el.focus();
</script>

<svelte:window onkeydowncapture={escape} />

<div class="panel" role="dialog" aria-label={words.title}>
	<header>
		<h2>{words.title}</h2>
		<button class="icon-button" aria-label={words.close} use:hovercard={{ text: words.closeHint, delay: QUICK }} onclick={() => adding.close()}><Icon name="close" /></button>
	</header>
	<form onsubmit={(e) => (e.preventDefault(), void read())}>
		<textarea
			rows="2"
			bind:value={text}
			placeholder={words.field}
			aria-label={words.field}
			spellcheck="false"
			use:focus
			onpaste={() => !text && setTimeout(read)}
			onkeydown={typed}
		></textarea>
		<div class="side">
			<button type="submit" disabled={!text.trim()} use:hovercard={{ text: words.readHint, delay: QUICK }}>{words.read}</button>
			<button type="button" use:hovercard={{ text: words.chooseHint, delay: QUICK }} onclick={() => picker.click()}>{words.choose}</button>
		</div>
		<input bind:this={picker} type="file" multiple hidden accept=".pdf,.bib" aria-label={words.choose} onchange={() => (void adding.files([...(picker.files ?? [])]), (picker.value = ''))} />
	</form>
	{#if adding.rows.length}
		<ul>
			{#each adding.rows as r (r.n)}
				<li>
					{#if r.problem}
						<div class="about"><p class="note warn">{words.problem(r.problem, r.text ?? '')}</p></div>
					{:else}
						{@const unread = r.said === 'entry' || r.said === 'serve'}
						<div class="about">
							<p class="title" class:none={!r.title}>{named(r)}</p>
							<p class="meta">{meta(r)}</p>
							{#if r.busy === 'look'}
								<p class="note">{words.looking[r.lookup![0]]}</p>
							{:else if r.held && !unread}
								<p class="note">{words.held(work(r), r.held.by, !!r.file && r.held.pdf && r.held.by !== 'pdf')}</p>
							{:else if r.like && !unread}
								<p class="note">{words.like(r.like.name, r.like.by)}</p>
							{:else if r.said || r.untitled || r.from === 'pdf'}
								<p class="note" class:warn={r.said === 'entry'}>{words.note(r.said, r.lookup?.[0], !!r.untitled, r.from === 'pdf')}</p>
							{/if}
							{#if again(r)}<div class="acts"><button use:hovercard={{ text: words.againHint, delay: QUICK }} onclick={() => adding.again(r)}>{words.again}</button></div>{/if}
							{#if (r.held || r.like) && r.busy !== 'look' && ((r.file && r.held && !r.held.pdf) || !r.untitled)}
								<div class="acts">
									{#if r.file && r.held && !r.held.pdf}<button disabled={!!r.busy} use:hovercard={{ text: words.giveHint(work(r)), delay: QUICK }} onclick={() => adding.give(r)}>{words.give}</button>{/if}
									{#if !r.untitled}<button disabled={!!r.busy} use:hovercard={{ text: words.anotherHint(r.free ?? ''), delay: QUICK }} onclick={() => adding.add([r], true)}>{words.another}</button>{/if}
								</div>
							{/if}
						</div>
						{#if r.busy !== 'look'}<button class="link" aria-expanded={r.open} use:hovercard={{ text: words.bibtexHint, delay: QUICK }} onclick={() => (r.open = !r.open)}>{r.open ? words.hide : words.bibtex}</button>{/if}
						{#if !r.held && !r.like}<button class="add" disabled={!adding.ready(r)} aria-label={words.addOne(named(r))} use:hovercard={{ text: r.untitled ? words.untitledHint : words.addHint, delay: QUICK }} onclick={() => adding.add([r])}>{words.one}</button>{/if}
					{/if}
					<button class="icon-button" aria-label={words.leave(r.problem ? words.first(r.text ?? '') : named(r))} use:hovercard={{ text: words.leaveHint, delay: QUICK }} onclick={() => adding.leave(r)}><Icon name="close" /></button>
					{#if r.open}<textarea class="entry" rows={Math.min(14, r.draft.trimEnd().split('\n').length)} bind:value={r.draft} aria-label={words.entryOf(r.problem ? words.first(r.text ?? '') : named(r))} spellcheck="false" onchange={() => adding.correct(r)}></textarea>{/if}
				</li>
			{/each}
		</ul>
	{/if}
	<footer>
		<p role="status">{adding.reading ? words.reading : adding.said || (adding.rows.length ? words.nothingYet : words.drop)}</p>
		{#if ready.length > 1 || waiting}<button class="add" disabled={waiting} use:hovercard={{ text: words.allHint, delay: QUICK }} onclick={() => adding.add(ready)}>{words.all(ready.length)}</button>{/if}
	</footer>
</div>

<style>
	.panel {
		position: absolute;
		top: var(--gap);
		left: var(--gap-wide);
		z-index: 40;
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
	header,
	footer {
		display: flex;
		flex: none;
		align-items: center;
		justify-content: space-between;
		gap: var(--gap);
		min-height: 40px;
		padding: 4px 10px 4px 16px;
	}
	footer {
		padding-right: 16px;
		color: var(--ink-faint);
		font-size: 12.5px;
	}
	h2 {
		margin: 0;
		font-size: 14px;
		font-weight: 500;
	}
	p {
		margin: 0;
	}
	form {
		display: flex;
		flex: none;
		gap: var(--gap-tight);
		padding: 0 16px 4px;
	}
	.side {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	textarea {
		flex: 1;
		min-width: 0;
		padding: 7px 10px;
		resize: vertical;
		font: inherit;
		color: var(--ink);
		background: var(--paper);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	textarea.entry {
		flex: 0 0 100%;
		font: 12px/1.5 var(--mono);
	}
	ul {
		flex: 1;
		min-height: 0;
		margin: 6px 0 0;
		padding: 0 10px 0 16px;
		overflow-y: auto;
		list-style: none;
		border-bottom: 1px solid var(--rule);
	}
	li {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-start;
		gap: var(--gap-tight);
		padding: 9px 0;
		border-top: 1px solid var(--rule);
	}
	li .icon-button {
		height: 24px;
	}
	.about {
		flex: 1;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.title {
		font: 15px/1.35 var(--serif);
	}
	.title.none {
		color: var(--ink-faint);
	}
	.meta,
	.note {
		margin-top: 2px;
		font-size: 12px;
		color: var(--ink-faint);
	}
	.note {
		color: var(--ink-soft);
	}
	.note.warn {
		color: var(--state-stale);
	}
	.acts {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin-top: 5px;
	}
	button:not(.icon-button) {
		flex: none;
		height: 24px;
		padding: 0 10px;
		font: inherit;
		font-size: 12.5px;
		white-space: nowrap;
		color: var(--ink-soft);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	button:not(.icon-button):hover:not(:disabled) {
		color: var(--ink);
		border-color: var(--rule-strong);
	}
	button.add:not(:disabled) {
		color: var(--link);
	}
	button.link:not(.icon-button) {
		padding: 0 2px;
		color: var(--ink-faint);
		background: none;
		border-color: transparent;
	}
	button:disabled:not(.icon-button) {
		color: var(--ink-faint);
		cursor: default;
		opacity: 0.6;
	}
</style>
