<script lang="ts">
	// A list of the quilt's `.gitignore` patterns, under its Row and named by it (`name`): each a chip removed by its ×, another added by the field, a pattern loom refuses said on a line kept for it under the field, what was typed kept, so nothing above or beside the field moves. `send` writes the whole list and answers '' or why not.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { settings as words } from '../words/settings';

	let { name, list, send, label, placeholder, none, remove, removeHint, addHint }: { name: string; list: string[]; send: (list: string[]) => Promise<string>; label: string; placeholder: string; none: string; remove: (p: string) => string; removeHint: string; addHint: string } = $props();
	let pattern = $state('');
	/** Why the pattern typed was not added; '' while there is nothing to say. */
	let why = $state('');

	async function add(): Promise<void> {
		const p = pattern.trim();
		why = p && !list.includes(p) ? await send([...list, p]) : '';
		if (!why) pattern = '';
	}
</script>

<div role="group" aria-label={name}>
	<div class="chips">
		{#each list as p (p)}
			<span class="chip">{p}<button aria-label={remove(p)} use:hovercard={{ text: removeHint, delay: QUICK }} onclick={() => void send(list.filter((x) => x !== p))}>×</button></span>
		{:else}
			<span class="none">{none}</span>
		{/each}
	</div>
	<form
		class="add"
		onsubmit={(e) => {
			e.preventDefault();
			void add();
		}}
	>
		<input class="text mono" bind:value={pattern} oninput={() => (why = '')} {placeholder} aria-label={label} spellcheck="false" autocomplete="off" />
		<button class="act" type="submit" disabled={!pattern.trim()} use:hovercard={{ text: addHint, delay: QUICK }}>{words.add}</button>
	</form>
	<p class="why" role="status">{why}</p>
</div>

<style>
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
	.why {
		min-height: 18px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--state-incomplete);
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
