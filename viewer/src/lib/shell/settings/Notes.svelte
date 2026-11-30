<script lang="ts">
	// Settings › Notes: the folder new notes go in, chosen in the system's folder dialog (`notes-choose`), or typed where loom has none, and saved in config.toml with the other quilt settings (a draft until Save); and the new-note command, the person's own, read and saved at once through `notes-settings`, never through config.toml or the manifest, and set by no agent.
	import { refusalOf } from '$lib/library/said';
	import { store } from '$lib/manifest/client.svelte';
	import { notes as words } from '$lib/words/notes';
	import { can, known, write, type WriteResult } from '$lib/write';
	import { notesDir } from './draft';
	import { draft } from './draft.svelte';
	import Row from './Row.svelte';

	let { editable }: { editable: boolean } = $props();

	const fallback = $derived(store.manifest?.config?.notes?.default ?? 'notes');
	const chosen = $derived(String(draft.value('notes.dir') ?? ''));

	// the dialog where the publisher serves it; a typed path where it does not, or once loom says it has no dialog to show
	let dialog = $state(known('notes-choose') ?? true);
	let choosing = $state(false);
	let pickRefused = $state('');
	$effect(() => {
		void can('notes-choose').then((ok) => (dialog = ok));
	});

	async function choose(): Promise<void> {
		choosing = true;
		pickRefused = '';
		const res: WriteResult & { folder?: string; cancelled?: boolean } = await write('notes-choose', {});
		choosing = false;
		if (res.ok) {
			if (!res.cancelled && typeof res.folder === 'string') draft.set('notes.dir', notesDir(res.folder, fallback));
			return;
		}
		const code = res.error?.code;
		if (code === 'no-dialog') dialog = false;
		pickRefused = code === 'no-dialog' ? words.settings.noDialog : code === 'outside-quilt' ? words.settings.outside : code === 'quilt-itself' ? words.settings.itself : code === 'hidden' ? words.settings.hidden : refusalOf(res.error);
	}

	let served = $state(false);
	let command = $state('');
	let kept = $state('');
	let saved = $state('');
	let busy = $state(false);
	let refused = $state('');
	$effect(() => {
		void can('notes-settings').then(async (ok) => {
			served = ok;
			if (!ok) return;
			const res: WriteResult & { command?: string; kept?: string } = await write('notes-settings', {});
			if (res.ok) {
				command = saved = res.command ?? '';
				kept = res.kept ?? '';
			} else refused = refusalOf(res.error);
		});
	});

	async function save(): Promise<void> {
		busy = true;
		refused = '';
		const res: WriteResult & { command?: string; kept?: string } = await write('notes-settings', { command });
		if (res.ok) {
			command = saved = res.command ?? '';
			kept = res.kept ?? kept;
		} else refused = refusalOf(res.error);
		busy = false;
	}
</script>

<div class="card">
	<Row id="notes.dir" refused={draft.refused['notes.dir'] || pickRefused}>
		{#if dialog}
			<span class="folder" data-testid="notes-dir"><span class="path">{chosen || fallback}/</span>{#if !chosen}<span class="default">{words.settings.dirDefault}</span>{/if}</span>
			<button class="btn" type="button" disabled={!editable || choosing} title={words.settings.chooseHover} onclick={() => void choose()} data-testid="notes-dir-choose">{choosing ? words.settings.choosing : words.settings.choose}</button>
		{:else}
			<input
				class="text mono"
				value={chosen}
				placeholder={fallback}
				disabled={!editable}
				spellcheck="false"
				autocomplete="off"
				aria-label={words.settings.dirType}
				onchange={(e) => {
					pickRefused = '';
					draft.set('notes.dir', notesDir(e.currentTarget.value, fallback));
				}}
				data-testid="config-notes.dir"
			/>
		{/if}
	</Row>
	<Row id="notes.command" stack refused={refused}>
		{#if served}
			<form
				class="command"
				onsubmit={(event) => {
					event.preventDefault();
					void save();
				}}
			>
				<input class="text mono" bind:value={command} spellcheck="false" autocomplete="off" placeholder={words.settings.commandPlaceholder} aria-label={words.settings.command} data-testid="notes-command" />
				<button class="btn" type="submit" disabled={busy || command.trim() === saved} data-testid="notes-command-save">{busy ? words.settings.saving : words.settings.save}</button>
			</form>
			{#if kept}<p class="kept" data-testid="notes-command-kept">{words.settings.kept(kept)}</p>{/if}
		{:else}
			<p class="kept">{words.settings.cannot}</p>
		{/if}
	</Row>
</div>

<style>
	.folder {
		min-width: 0;
		font-size: 13px;
		overflow-wrap: anywhere;
	}
	.path {
		font-family: var(--mono);
		font-size: 12.5px;
		color: var(--ink);
	}
	.default {
		color: var(--ink-faint);
		margin-left: 6px;
	}
	.btn {
		flex: none;
	}
	.command {
		display: flex;
		gap: 8px;
		margin-top: 10px;
	}
	.command input {
		flex: 1 1 auto;
		width: auto;
	}
	.kept {
		font-size: 12px;
		color: var(--ink-faint);
		margin: 6px 0 0;
		overflow-wrap: anywhere;
	}
</style>
