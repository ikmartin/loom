<script lang="ts">
	// The Library's one message: what the last act on a work is doing, then what it did or why not, wrapped within its box, with what can be done from it: Replace or Keep where a PDF would replace the one a work's marks stand on, Remove or Keep before a work is taken out, Undo once a PDF is given or its details are corrected. It stays until the next act or its ×. It stands at the foot of the Library's column, or of the view while the column is folded.
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { shelf } from './shelf.svelte';
	import { library as words } from './words/library';
</script>

{#if shelf.said}
	{@const said = shelf.said}
	<div class="said" class:running={said.running} role="status">
		<p>
			<span>{said.text}</span>
			{#if !said.running}<button class="icon-button" aria-label={words.acts.dismiss} use:hovercard={{ text: words.acts.dismiss, delay: QUICK }} onclick={() => (shelf.said = null)}><Icon name="close" /></button>{/if}
		</p>
		{#if !said.running && (said.replace || said.remove || said.undo)}
			<span class="acts">
				{#if said.replace}
					<button use:hovercard={{ text: words.acts.replaceHint, delay: QUICK }} onclick={said.replace}>{words.acts.replace}</button>
					<button use:hovercard={{ text: words.acts.keepHint, delay: QUICK }} onclick={() => (shelf.said = null)}>{words.acts.keep}</button>
				{:else if said.remove}
					<button onclick={said.remove}>{words.acts.removeIt}</button>
					<button onclick={() => (shelf.said = null)}>{words.acts.keep}</button>
				{:else if said.undo}
					<button use:hovercard={{ text: words.acts.undoHint, delay: QUICK }} onclick={said.undo}>{words.acts.undo}</button>
				{/if}
			</span>
		{/if}
	</div>
{/if}

<style>
	.said {
		padding: 0 4px 6px 10px;
		font-size: 12px;
		line-height: 1.45;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		overflow-wrap: anywhere;
	}
	p {
		display: flex;
		align-items: flex-start;
		gap: 4px;
		margin: 0;
	}
	p span {
		flex: 1;
		padding-top: 6px;
	}
	.running {
		color: var(--ink-soft);
	}
	.acts {
		display: flex;
		gap: 6px;
		margin-top: 6px;
	}
	.acts button {
		padding: 2px 10px;
		font: inherit;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
		cursor: pointer;
	}
	.acts button:hover {
		border-color: var(--rule-strong);
	}
</style>
