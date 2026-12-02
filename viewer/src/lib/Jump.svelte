<script lang="ts">
	// ⌘K: find a result by what its head prints ("Lemma 3.2"), its number or a label, and jump to it; Enter jumps to the chosen match, the arrows choose, Escape or a click elsewhere closes.
	import type { Result } from './api';
	import { find } from './search';

	let { results, onjump, onclose }: { results: Result[]; onjump: (r: Result) => void; onclose: () => void } = $props();
	let query = $state('');
	let chosen = $state(0);
	let input: HTMLInputElement;
	const matches = $derived(find(query, results));

	$effect(() => input.focus());

	function key(e: KeyboardEvent): void {
		if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
			e.preventDefault();
			chosen = Math.max(0, Math.min(matches.length - 1, chosen + (e.key === 'ArrowDown' ? 1 : -1)));
		} else if (e.key === 'Enter' && matches[chosen]) onjump(matches[chosen]);
		else if (e.key === 'Escape') onclose();
	}
</script>

<div
	class="jump"
	role="dialog"
	aria-label="go to a result"
	onfocusout={(e) => {
		if (!e.currentTarget.contains(e.relatedTarget as Node | null)) onclose();
	}}
>
	<input
		bind:this={input}
		bind:value={query}
		oninput={() => (chosen = 0)}
		onkeydown={key}
		placeholder="Lemma 3.2, 3.2 or a label"
		aria-label="result to go to"
		spellcheck="false"
		autocomplete="off"
	/>
	{#if query.trim()}
		<ul>
			{#each matches as r, i (r.id)}
				<li>
					<button class:chosen={i === chosen} onclick={() => onjump(r)}>
						<b>{r.printed || r.env}</b>
						{#if r.note}<span class="note">{r.note}</span>{/if}
						<span class="where">{r.labels[0] ?? ''}</span>
						<span class="page">p.&nbsp;{r.start.page}</span>
					</button>
				</li>
			{:else}
				<li class="none">no result is named so</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.jump {
		position: absolute;
		top: 48px;
		left: 50%;
		transform: translateX(-50%);
		width: min(480px, calc(100% - 32px));
		background: white;
		border: 1px solid #bbb;
		border-radius: 6px;
		box-shadow: 0 6px 24px #0003;
		z-index: 10;
		overflow: hidden;
	}
	input {
		box-sizing: border-box;
		width: 100%;
		padding: 10px 12px;
		border: 0;
		font: inherit;
		font-size: 15px;
		outline: none;
	}
	ul {
		margin: 0;
		padding: 4px 0;
		list-style: none;
		border-top: 1px solid #ddd;
	}
	button {
		display: flex;
		gap: 8px;
		align-items: baseline;
		width: 100%;
		padding: 5px 12px;
		border: 0;
		background: none;
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	button.chosen,
	button:hover {
		background: #e8f0fb;
	}
	b,
	.page {
		flex: none;
		white-space: nowrap;
	}
	.page {
		color: #777;
	}
	.note,
	.where {
		min-width: 0;
		overflow: hidden;
		white-space: nowrap;
		text-overflow: ellipsis;
		color: #555;
	}
	.where {
		margin-left: auto;
		color: #777;
	}
	.none {
		padding: 5px 12px;
		color: #777;
	}
</style>
