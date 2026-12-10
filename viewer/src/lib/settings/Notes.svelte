<script lang="ts">
	// Settings › Notes: the person's new-note command, which loom runs with no shell when they choose New note. Set… sends it, and loom keeps it only once they choose Set in a dialog of its own outside the browser, which no page or agent can answer. Clear removes it, asking nothing. Under them, on a line kept for it, what is set, that loom's dialog waits, or why the command was not set. Beneath, in a card of its own under a line saying so, the one setting here that is the quilt's: the notes folder New note writes in, written into `quilt.toml` at once, a folder outside the quilt refused under its field, which keeps what was typed.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';

	/** The notes folder as typed, following the one kept unless the person is typing over it. */
	let folder = $state('');
	let seenFolder: string | null = null;
	$effect(() => {
		const kept = shared.settings.notes.folder;
		if (kept !== seenFolder) folder = seenFolder = kept;
	});
	/** Why the folder typed was not saved, said under the field on a line kept for it, what was typed kept; '' while there is nothing to say. */
	let refused = $state('');

	async function save(): Promise<void> {
		const typed = folder.trim();
		if (typed !== shared.settings.notes.folder) refused = await shared.folder(typed);
	}

	const kept = $derived(mine.settings.notes.command);
	let value = $state('');
	let seen: string | null = null;
	let waiting = $state(false);
	/** Why the last command was not set; '' while there is nothing to say. */
	let why = $state('');
	$effect(() => {
		if (kept !== seen) value = seen = kept;
	});

	async function set(to: string): Promise<void> {
		waiting = true;
		why = await mine.command(to);
		waiting = false;
	}
</script>

<div class="card">
	<Row name={words.command} what={words.commandWhat} stack>
		<form
			class="add"
			onsubmit={(e) => {
				e.preventDefault();
				if (value.trim() !== kept) void set(value.trim());
			}}
		>
			<input class="text mono" bind:value oninput={() => (why = '')} placeholder={words.commandPlaceholder} aria-label={words.command} spellcheck="false" autocomplete="off" use:hovercard={{ text: words.commandHint, delay: QUICK }} />
			<button class="act" type="submit" disabled={waiting || value.trim() === kept} use:hovercard={{ text: words.commandSetHint, delay: QUICK }}>
				{words.commandSet}
			</button>
			<button class="act" type="button" disabled={waiting || !kept} use:hovercard={{ text: words.commandClearHint, delay: QUICK }} onclick={() => void set('')}>{words.commandClear}</button>
		</form>
		<p class="said" class:why role="status">{waiting ? words.commandWaiting : why || words.commandKept(kept)}</p>
	</Row>
</div>
<p class="quilt">{words.folderQuilt}</p>
<div class="card">
	<Row name={words.folder} what={words.folderWhat}>
		<span class="field">
			<input
				class="text mono"
				aria-label={words.folder}
				spellcheck="false"
				autocomplete="off"
				bind:value={folder}
				oninput={() => (refused = '')}
				use:hovercard={{ text: words.folderHint, delay: QUICK }}
				onchange={() => void save()}
				onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
			/>
			<span class="refused" role="status" aria-label={words.folder}>{refused}</span>
		</span>
	</Row>
</div>

<style>
	.add {
		display: flex;
		gap: 8px;
		margin-top: 10px;
	}
	.add input {
		flex: 1;
		min-width: 0;
	}
	.mono {
		font-family: var(--mono);
	}
	.act {
		min-height: 30px;
		padding: 4px 14px;
		font: inherit;
		font-size: 13px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: 8px;
		cursor: pointer;
	}
	.act:disabled {
		color: var(--ink-faint);
		border-color: var(--rule);
		cursor: default;
	}
	.said {
		min-height: 18px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--ink-soft);
		overflow-wrap: anywhere;
	}
	.quilt {
		margin: 18px 4px 8px;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	/* the folder's field over two lines kept for why it was not saved, so the row never moves */
	.field {
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 4px;
	}
	.refused {
		min-height: 32px;
		max-width: 15rem;
		font-size: 12px;
		line-height: 16px;
		color: var(--state-incomplete);
	}
	.said.why {
		color: var(--state-incomplete);
	}
</style>
