<script lang="ts">
	// Settings › Library: whether loom asks arXiv for a work's TeX source and details, and doi.org for a DOI's, each on until the person turns it off; whether the quilt's HTML files reach the internet as they run, off until the person turns it on; and their folder of PDFs, saved when they press Enter or leave the field, with Find PDFs beside it, which scans it as the Library's column does and says what it found on a line kept for it, until the field changes (`scan`). `loom serve` reads each at each act.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { scan } from '../scan.svelte';
	import { library } from '../words/library';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Toggle from './Toggle.svelte';

	let value = $state('');
	let seen: string | null = null;
	$effect(() => {
		const kept = mine.settings.library.folder;
		if (kept !== seen) value = seen = kept;
	});
	$effect(() => void scan.load());

	function save(): void {
		if (value.trim() !== mine.settings.library.folder) void mine.set('library', 'folder', value.trim());
	}

	/** Find PDFs: the folder as typed is written first, so the scan reads that one. */
	async function look(): Promise<void> {
		save();
		await mine.settled();
		if (!mine.refused) await scan.start();
	}
</script>

<div class="card">
	<Row name={words.fetch} what={words.fetchWhat}><Toggle label={words.fetch} hint={words.fetchHint(mine.settings.library.fetch)} checked={mine.settings.library.fetch} set={(on) => mine.set('library', 'fetch', on)} /></Row>
	<Row name={words.doi} what={words.doiWhat}><Toggle label={words.doi} hint={words.doiHint(mine.settings.library.doi)} checked={mine.settings.library.doi} set={(on) => mine.set('library', 'doi', on)} /></Row>
	<Row name={words.widgets} what={words.widgetsWhat}><Toggle label={words.widgets} hint={words.widgetsHint(mine.settings.library.widget_internet)} checked={mine.settings.library.widget_internet} set={(on) => mine.set('library', 'widget_internet', on)} /></Row>
	<Row name={words.pdfFolder} what={words.pdfFolderWhat} stack>
		<form
			class="add"
			onsubmit={(e) => {
				e.preventDefault();
				void look();
			}}
		>
			<input class="text mono" bind:value placeholder={words.pdfFolderPlaceholder} aria-label={words.pdfFolder} spellcheck="false" autocomplete="off" use:hovercard={{ text: words.pdfFolderHint, delay: QUICK }} oninput={() => scan.forget()} onchange={save} />
			<button class="act" type="submit" disabled={scan.running || !value.trim()} use:hovercard={{ text: library.scan.buttonHint(value.trim()), delay: QUICK }}>{words.look}</button>
		</form>
		<p class="said" role="status" aria-label={words.pdfFolder}>{scan.message}</p>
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
	/* two lines kept for the scan's message, so the window does not move as it changes */
	.said {
		min-height: 36px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--ink-soft);
		overflow-wrap: anywhere;
	}
</style>
