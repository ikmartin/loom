<script lang="ts">
	// One setting, v0.1's row: its name and what it does on the left, its control on the right, or beneath them with `stack`, or its words alone, with no name, under the setting they are about; what stands in backticks is set as code, and `warn` says the words are a refusal.
	import type { Snippet } from 'svelte';

	let { name, what, stack = false, warn = false, children }: { name?: string; what: string; stack?: boolean; warn?: boolean; children?: Snippet } = $props();
	const parts = $derived(what.split(/`([^`]+)`/));
</script>

<div class="set" class:stack>
	<div class="about">
		{#if name}<div class="name">{name}</div>{/if}
		{#if what}<div class="what" class:warn>{#each parts as part, i (i)}{#if i % 2}<code class:long={part.length > 40}>{part}</code>{:else}{part}{/if}{/each}</div>{/if}
		{#if stack}{@render children?.()}{/if}
	</div>
	{#if !stack}<div class="control">{@render children?.()}</div>{/if}
</div>

<style>
	.set {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		gap: 18px;
		align-items: center;
		padding: 14px 16px;
		border-top: 1px solid var(--rule);
	}
	.set:first-child {
		border-top: 0;
	}
	.set.stack {
		grid-template-columns: minmax(0, 1fr);
	}
	.name {
		font-size: 14px;
		font-weight: 500;
	}
	.what {
		margin-top: 3px;
		font-size: 12.5px;
		line-height: 1.45;
		color: var(--ink-soft);
	}
	.what.warn {
		color: var(--state-incomplete);
	}
	/* a span of code never breaks, so `% !TEX program` reads whole, but for one too long to stand on a line */
	code {
		font-family: var(--mono);
		font-size: 0.92em;
		white-space: nowrap;
	}
	code.long {
		white-space: normal;
		overflow-wrap: anywhere;
	}
	.control {
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	/* a narrow window puts the control under its words */
	@media (max-width: 560px) {
		.set {
			grid-template-columns: minmax(0, 1fr);
			gap: 10px;
		}
	}
</style>
