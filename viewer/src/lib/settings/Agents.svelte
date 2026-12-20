<script lang="ts">
	// Settings › Agents: the agents' apps loom writes for (`Clients.svelte`); who starts with loom's orientation (`Orientation.svelte`); then where its rules bind and where agents may not write, each a list of `.gitignore` patterns from the quilt's top (`Patterns.svelte`); what no agent ever writes; and how each agent is held to the list, with why Claude Code's permission file lags it where it does. The file tree's marks change the deny too.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Clients from './Clients.svelte';
	import Orientation from './Orientation.svelte';
	import Patterns from './Patterns.svelte';
	import Row from './Row.svelte';
</script>

<Clients />
<Orientation />
<div class="card">
	<Row name={words.scope} what={words.scopeWhat} stack>
		<Patterns name={words.scope} list={shared.settings.agents.scope} send={(list) => shared.patterns('agents', 'scope', list)} label={words.scopeLabel} placeholder={words.scopePlaceholder} none={words.scopeNone} remove={words.scopeRemove} removeHint={words.scopeRemoveHint} addHint={words.scopeAddHint} />
	</Row>
	<Row name={words.deny} what={words.denyWhat} stack>
		<Patterns name={words.deny} list={shared.settings.agents.deny} send={(list) => shared.patterns('agents', 'deny', list)} label={words.denyLabel} placeholder={words.denyPlaceholder} none={words.denyNone} remove={words.remove} removeHint={words.removeHint} addHint={words.addHint} />
	</Row>
	<Row name={words.always} what={words.alwaysWhat} stack>
		<div class="chips">
			{#each shared.always as p (p)}<span class="chip fixed" tabindex="-1" use:hovercard={{ text: words.alwaysHint(p), delay: QUICK }}>{p}</span>{/each}
		</div>
	</Row>
	<Row name={words.told} what={shared.lags ? `${words.toldWhat} ${words.lags(shared.lags)}` : words.toldWhat} warn={!!shared.lags} />
</div>

<style>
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
		padding: 0 10px;
		min-height: 28px;
		font-family: var(--mono);
		font-size: 12px;
		color: var(--ink-soft);
		background: var(--leaf);
		border: 1px dashed var(--rule);
		border-radius: 7px;
		overflow-wrap: anywhere;
	}
</style>
