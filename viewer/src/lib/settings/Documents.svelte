<script lang="ts">
	// Settings › Documents: the quilt's main document, chosen from the `.tex` files that begin one, the TeX engine it compiles with, and the folder New note writes in; each written into `quilt.toml` at once, a folder outside the quilt refused under its field, which keeps what was typed, and `loom serve` shows and compiles as they say. Where the command line named the document, the row says so and its choice waits for the next start; where the document names its own engine, the switch is dimmed on that engine and the row says once that the document's line wins.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { shared, type Engine } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	const tex = $derived(shared.settings.tex);
	const listed = $derived(tex.main && !shared.documents.includes(tex.main) ? [tex.main, ...shared.documents] : shared.documents);
	const what = $derived(
		[words.mainWhat, shared.pinned && shared.document ? words.pinned(shared.document) : '', !shared.documents.length ? words.mainNone : ''].filter(Boolean).join(' ')
	);
	/** The engine the shown document's own `% !TEX program` line names, which wins over the switch. */
	const line = $derived(shared.document ? shared.program : null);
	/** The notes folder as typed, following the one kept unless the person is typing over it. */
	let folder = $state('');
	let seen: string | null = null;
	$effect(() => {
		const kept = shared.settings.notes.folder;
		if (kept !== seen) folder = seen = kept;
	});
	/** Why the folder typed was not saved, said under the field on a line kept for it, what was typed kept; '' while there is nothing to say. */
	let why = $state('');

	async function save(): Promise<void> {
		const typed = folder.trim();
		if (typed !== shared.settings.notes.folder) why = await shared.folder(typed);
	}
</script>

<div class="card">
	<Row name={words.main} {what}>
		<span class="pick">
			<select aria-label={words.main} value={tex.main} use:hovercard={{ text: shared.pinned ? words.mainHintPinned : words.mainHint, delay: QUICK }} onchange={(e) => void shared.set('tex', 'main', e.currentTarget.value)}>
				<option value="">{words.mainUnset(shared.documents.length === 1 ? shared.documents[0] : null)}</option>
				{#each listed as path (path)}<option value={path}>{path}</option>{/each}
			</select>
		</span>
	</Row>
	<Row name={words.engine} what={line && shared.document ? words.engineOwn(shared.document, words.engines[line][0]) : words.engineWhat}>
		<Seg label={words.engine} options={words.engines} current={line ?? tex.engine} dim={!!line} pick={(v) => line || void shared.set('tex', 'engine', v as Engine)} />
	</Row>
	<Row name={words.folder} what={words.folderWhat}>
		<span class="field">
			<input
				class="text mono"
				aria-label={words.folder}
				spellcheck="false"
				autocomplete="off"
				bind:value={folder}
				oninput={() => (why = '')}
				use:hovercard={{ text: words.folderHint, delay: QUICK }}
				onchange={() => void save()}
				onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
			/>
			<span class="why" role="status">{why}</span>
		</span>
	</Row>
</div>

<style>
	/* the person's documents in one list, drawn as the text field is, its chevron at the right */
	.pick {
		position: relative;
		display: inline-block;
	}
	.pick::after {
		content: '▾';
		position: absolute;
		top: 50%;
		right: 10px;
		transform: translateY(-50%);
		font-size: 11px;
		color: var(--ink-faint);
		pointer-events: none;
	}
	select {
		appearance: none;
		width: 15rem;
		max-width: 100%;
		min-height: 30px;
		padding: 5px 28px 5px 10px;
		font: inherit;
		font-size: 13px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: 8px;
		cursor: pointer;
	}
	/* the folder's field over two lines kept for why it was not saved, so the row never moves */
	.field {
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 4px;
	}
	.why {
		min-height: 32px;
		max-width: 15rem;
		font-size: 12px;
		line-height: 16px;
		color: var(--state-incomplete);
	}
	select:focus-visible {
		outline: 2px solid var(--link);
		outline-offset: 1px;
	}
</style>
