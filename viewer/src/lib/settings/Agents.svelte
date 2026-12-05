<script lang="ts">
	// Settings › Agents: where agents may not write, as `.gitignore` patterns from the quilt's top, each removed by its ×, another added by the field; what no agent ever writes; and how each agent is held to the list, with why Claude Code's permission file lags it where it does. The file tree's marks change the same list.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';

	const deny = $derived(shared.settings.agents.deny);
	let pattern = $state('');

	function add(): void {
		const p = pattern.trim();
		if (p && !deny.includes(p)) void shared.set('agents', 'deny', [...deny, p]);
		pattern = '';
	}
</script>

<div class="card">
	<Row name={words.deny} what={words.denyWhat} stack>
		<div class="chips">
			{#each deny as p (p)}
				<span class="chip">{p}<button aria-label={words.remove(p)} use:hovercard={{ text: words.removeHint, delay: QUICK }} onclick={() => void shared.set('agents', 'deny', deny.filter((x) => x !== p))}>×</button></span>
			{:else}
				<span class="none">{words.denyNone}</span>
			{/each}
		</div>
		<form
			class="add"
			onsubmit={(e) => {
				e.preventDefault();
				add();
			}}
		>
			<input class="text mono" bind:value={pattern} placeholder={words.denyPlaceholder} aria-label={words.denyLabel} spellcheck="false" autocomplete="off" />
			<button class="act" type="submit" disabled={!pattern.trim()} use:hovercard={{ text: words.addHint, delay: QUICK }}>{words.add}</button>
		</form>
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
	.chip.fixed {
		padding-right: 10px;
		color: var(--ink-soft);
		border-style: dashed;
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
</style>
