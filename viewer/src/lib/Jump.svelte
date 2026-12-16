<script lang="ts">
	// ⌘K: find a result by what its head prints ("Lemma 3.2"), its number or a label, or a section, an equation, an item or a float by its label or what a reference to it prints, and jump to it; the document they are of named where several are open (`of`), and said where none is (`results` null); Enter jumps to the chosen match, the arrows choose, Escape or a click elsewhere closes.
	import type { Result, Labelled } from './api';
	import { find } from './search';
	import { told } from './tex';
	import Tex from './Tex.svelte';
	import { docs as words } from './words/docs';

	let { results, labels = [], of = '', onjump, onclose }: { results: Result[] | null; labels?: Labelled[]; of?: string; onjump: (r: Result | Labelled) => void; onclose: () => void } = $props();
	let query = $state('');
	let chosen = $state(0);
	let input: HTMLInputElement;
	const matches = $derived(find(query, results ?? [], labels));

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
	aria-label={words.jump.label}
	onfocusout={(e) => {
		if (!e.currentTarget.contains(e.relatedTarget as Node | null)) onclose();
	}}
>
	<div class="ask">
		<input
			bind:this={input}
			bind:value={query}
			oninput={() => (chosen = 0)}
			onkeydown={key}
			placeholder={words.jump.placeholder}
			aria-describedby={of ? 'jump-of' : undefined}
			aria-label={words.jump.field}
			spellcheck="false"
			autocomplete="off"
		/>
		{#if of}<span class="of" id="jump-of">{words.jump.of(of)}</span>{/if}
	</div>
	{#if query.trim()}
		<ul>
			{#each matches as r, i (r)}
				<li>
					<button class:chosen={i === chosen} onclick={() => onjump(r)}>
						<b><Tex html={told(r.printed || ('env' in r ? r.env : r.labels[0]))} /></b>
						{#if r.note}<span class="note">{#if 'env' in r}{r.note}{:else}<Tex html={told(r.note)} />{/if}</span>{/if}
						<span class="where">{r.labels.join(', ')}</span>
						<span class="page">{words.jump.page(r.start.page)}</span>
					</button>
				</li>
			{:else}
				<li class="none">{results ? words.jump.none : words.jump.closed}</li>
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
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		box-shadow: var(--float-shadow);
		z-index: 10;
		overflow: hidden;
	}
	.ask {
		display: flex;
		align-items: baseline;
	}
	.of {
		flex: none;
		max-width: 45%;
		padding-right: 12px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink-faint);
		font-size: 13px;
	}
	input {
		box-sizing: border-box;
		flex: 1;
		min-width: 0;
		padding: 10px 12px;
		border: 0;
		font: inherit;
		font-size: 15px;
		color: var(--ink);
		background: none;
		outline: none;
	}
	ul {
		margin: 0;
		padding: 4px 0;
		list-style: none;
		border-top: 1px solid var(--rule);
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
		color: var(--ink);
		text-align: left;
		cursor: pointer;
	}
	button.chosen,
	button:hover {
		background: var(--link-wash);
	}
	b,
	.page {
		flex: none;
		white-space: nowrap;
	}
	.page {
		color: var(--ink-faint);
	}
	.note,
	.where {
		min-width: 0;
		overflow: hidden;
		white-space: nowrap;
		text-overflow: ellipsis;
		color: var(--ink-soft);
	}
	.where {
		margin-left: auto;
		color: var(--ink-faint);
	}
	.none {
		padding: 5px 12px;
		color: var(--ink-faint);
	}
</style>
