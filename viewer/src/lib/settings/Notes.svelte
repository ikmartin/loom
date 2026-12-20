<script lang="ts">
	// Settings › Notes: the person's new-note command, which loom runs with no shell when they choose New note (`CommandField`). Beneath, in a card of its own under a line saying so, the one setting here that is the quilt's: the notes folder New note writes in, written into `quilt.toml` at once, a folder outside the quilt refused under its field, which keeps what was typed.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import CommandField from './CommandField.svelte';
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
</script>

<div class="card">
	<CommandField name={words.command} what={words.commandWhat} placeholder={words.commandPlaceholder} kept={mine.settings.notes.command} said={words.commandKept} clearHint={words.commandClearHint} set={(v) => mine.command(v)} />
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
	.mono {
		font-family: var(--mono);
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
</style>
