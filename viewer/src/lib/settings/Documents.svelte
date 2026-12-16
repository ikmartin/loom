<script lang="ts">
	// Settings › Documents: the file the quilt opens on, its field completing from the files a tab can show and saved when they press Enter or leave it, '' for none, with why no tab shows the one named on a line kept for it, as the last list of files has it; and the TeX engine the quilt's documents compile with, whose row names each document whose own line names an engine, which wins over it. Both are written into `quilt.toml` at once.
	import type { Listing } from '../api';
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { shared, type Engine } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	let { listing }: { listing: Listing | null } = $props();
	const own = $derived(Object.entries(shared.programs).map(([path, engine]): [string, string] => [path, words.engines[engine][0]]));
	const openable = $derived((listing?.files ?? []).filter((f) => f.opens && f.opens !== 'app'));
	const landing = $derived(shared.settings.viewer.open_on ? listing?.open_on : null);

	let value = $state('');
	let seen: string | null = null;
	$effect(() => {
		const kept = shared.settings.viewer.open_on;
		if (kept !== seen) value = seen = kept;
	});

	function save(): void {
		if (value.trim() !== shared.settings.viewer.open_on) void shared.set('viewer', 'open_on', value.trim());
	}
</script>

<div class="card">
	<Row name={words.openOn} what={words.openOnWhat} stack>
		<div class="field">
			<input
				class="text mono"
				list="openable"
				bind:value
				placeholder={words.openOnPlaceholder}
				aria-label={words.openOn}
				spellcheck="false"
				autocomplete="off"
				use:hovercard={{ text: words.openOnHint, delay: QUICK }}
				onchange={save}
				onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
			/>
		</div>
		<datalist id="openable">{#each openable as f (f.path)}<option value={f.path}></option>{/each}</datalist>
		<p class="why" role="status" aria-label={words.openOn}>{landing?.why ? words.openOnWhy(landing.path, landing.why) : ''}</p>
	</Row>
	<Row name={words.engine} what={[words.engineWhat, ...own.map(([path, engine]) => words.engineOwn(path, engine))].join(' ')}>
		<Seg label={words.engine} options={words.engines} current={shared.settings.tex.engine} pick={(v) => void shared.set('tex', 'engine', v as Engine)} />
	</Row>
</div>

<style>
	.field {
		display: flex;
		margin-top: 10px;
	}
	.field input {
		flex: 1;
		min-width: 0;
	}
	.mono {
		font-family: var(--mono);
	}
	.why {
		min-height: 18px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--state-incomplete);
		overflow-wrap: anywhere;
	}
</style>
