<script lang="ts">
	// Settings › Web connections: what the quilt's HTML files may reach on the internet as they run, with why they may reach nothing until the person allows it. Then the person's switch for every https site, off until they turn it on and holding for every quilt; then, under a line saying so, the quilt's own list of sites its widgets may fetch from, written into `quilt.toml` at once: each removed by its ×, another added by the field (a bare host gets `https://`, a trailing `/` goes), a site loom cannot use said on a line kept for it under the field, what was typed kept. While the switch is on the list changes nothing, and is drawn faint. Last, in a card of its own, the folders the quilt's pages may read though Docs leaves them out (`[widgets] read`), a list of patterns as Settings › Files edits what loom leaves out.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Patterns from './Patterns.svelte';
	import Row from './Row.svelte';
	import Toggle from './Toggle.svelte';

	const sites = $derived(shared.settings.widgets.sites);
	const anywhere = $derived(mine.settings.library.widget_internet);
	let typed = $state('');
	/** Why the site typed was not added; '' while there is nothing to say. */
	let why = $state('');

	/** The site as typed, as an origin: spaces and a trailing `/` dropped, `https://` put before a bare host, the host in lower case. */
	function origin(text: string): string {
		const bare = text.trim().replace(/\/+$/, '');
		const full = /^[a-z][a-z0-9+.-]*:\/\//i.test(bare) ? bare : `https://${bare}`;
		return full.replace(/^[a-z]+:\/\/[^/:?#]*/i, (head) => head.toLowerCase());
	}

	async function add(): Promise<void> {
		const site = origin(typed);
		why = typed.trim() && !sites.includes(site) ? await shared.sites([...sites, site]) : '';
		if (!why) typed = '';
	}
</script>

<p class="why-limit">{words.webWhy}</p>
<div class="card">
	<Row name={words.widgets} what={words.widgetsWhat}><Toggle label={words.widgets} hint={words.widgetsHint(anywhere)} checked={anywhere} set={(on) => mine.set('library', 'widget_internet', on)} /></Row>
</div>
<p class="quilt">{words.widgetsQuilt}</p>
<div class="card" class:moot={anywhere}>
	<Row name={words.sites} what={anywhere ? `${words.sitesWhat} ${words.sitesMoot}` : words.sitesWhat} stack>
		<div class="chips">
			{#each sites as site (site)}
				<span class="chip">{site}<button aria-label={words.siteRemove(site)} use:hovercard={{ text: words.siteRemoveHint, delay: QUICK }} onclick={() => void shared.sites(sites.filter((x) => x !== site))}>×</button></span>
			{:else}
				<span class="none">{words.sitesNone}</span>
			{/each}
		</div>
		<form
			class="add"
			onsubmit={(e) => {
				e.preventDefault();
				void add();
			}}
		>
			<input class="text mono" bind:value={typed} oninput={() => (why = '')} placeholder={words.sitesPlaceholder} aria-label={words.sitesLabel} spellcheck="false" autocomplete="off" />
			<button class="act" type="submit" disabled={!typed.trim()} use:hovercard={{ text: words.siteAddHint, delay: QUICK }}>{words.siteAdd}</button>
			<button class="act" type="button" disabled={!sites.length} use:hovercard={{ text: words.sitesClearHint, delay: QUICK }} onclick={() => void shared.sites([])}>{words.sitesClear}</button>
		</form>
		<p class="why" role="status" aria-label={words.sites}>{why}</p>
	</Row>
</div>
<div class="card">
	<Row name={words.read} what={words.readWhat} stack>
		<Patterns name={words.read} list={shared.settings.widgets.read} send={(list) => shared.patterns('widgets', 'read', list)} label={words.readLabel} placeholder={words.readPlaceholder} none={words.readNone} remove={words.readRemove} removeHint={words.readRemoveHint} addHint={words.readAddHint} />
	</Row>
</div>

<style>
	.why-limit {
		margin: 12px 4px 0;
		font-size: 13px;
		line-height: 1.5;
		color: var(--ink-soft);
	}
	.quilt {
		margin: 18px 4px 8px;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	.moot .chips {
		opacity: 0.55;
	}
	/* as tall with no chip as with one, so the field below holds still */
	.chips {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		min-height: 28px;
		gap: 6px;
		margin-top: 10px;
	}
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 2px;
		padding: 0 2px 0 10px;
		min-height: 28px;
		font-family: var(--mono);
		font-size: 12px;
		background: var(--leaf);
		border: 1px solid var(--rule);
		border-radius: 7px;
		overflow-wrap: anywhere;
	}
	.chip button {
		width: 24px;
		height: 24px;
		font: inherit;
		font-size: 15px;
		line-height: 1;
		color: var(--ink-faint);
		background: none;
		border: 0;
		border-radius: 5px;
		cursor: pointer;
	}
	.chip button:hover {
		color: var(--ink);
		background: var(--neutral-wash);
	}
	.none {
		font-size: 12.5px;
		color: var(--ink-faint);
	}
	.add {
		display: flex;
		gap: 8px;
		margin-top: 10px;
	}
	.add input {
		flex: 1;
		min-width: 0;
		width: auto;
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
	/* a line kept for why a site was not added */
	.why {
		min-height: 18px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--state-incomplete);
		overflow-wrap: anywhere;
	}
</style>
