<script lang="ts">
	// A result's check, over the page by its statement: how the person's check of it stands (none; current; stale, with what changed since; or blocked, with each \todo's file and line), and Check, or Check again, while no \todo blocks it; under it, quietly, how the Lean its \lean names stands, in the Lean check's words.
	import type { Checked } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { docs } from './words/docs';

	const words = docs.checks;

	let {
		printed,
		checked = null,
		lean = [],
		busy = false,
		refused = null,
		style,
		onheight,
		oncheck,
		onclose,
		onpointerenter,
		onpointerleave,
		place = 'below'
	}: {
		printed: string;
		checked?: Checked | null;
		lean?: string[];
		busy?: boolean;
		refused?: string | null;
		style: string;
		onheight: (px: number) => void;
		oncheck: () => void;
		onclose: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** Where its buttons' hover cards open: away from the words it is about, `above` where it stands over them. */
		place?: Placement;
	} = $props();
	let height = $state(0);
	const standing = $derived(checked?.state ?? 'none');

	$effect(() => onheight(height));
</script>

<div class="card check" data-state={standing} role="group" aria-label={words.card} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
	<header>
		<span>{printed}</span>
		<button class="icon-button" aria-label={docs.records.close} use:hovercard={{ text: docs.records.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
	<p class="said">{words.said(standing, checked?.time ?? null)}</p>
	{#if checked && (standing === 'stale' || standing === 'blocked')}
		<ul>
			{#each standing === 'stale' ? checked.changed : checked.gaps.map(words.todo) as line (line)}<li>{line}</li>{/each}
		</ul>
	{/if}
	{#if refused}<p class="refused">{refused}</p>{/if}
	{#if standing !== 'blocked'}
		<div class="actions">
			<button class:primary={standing !== 'current'} use:hovercard={{ text: words.checkHint, place, delay: QUICK }} onclick={oncheck} disabled={busy}>{standing === 'none' ? words.check : words.again}</button>
		</div>
	{/if}
	{#if lean.length}
		<section class="lean" aria-label={words.lean}>
			<span>{words.lean}</span>
			<ul>
				{#each lean as line (line)}<li>{line}</li>{/each}
			</ul>
		</section>
	{/if}
</div>

<style>
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin: -4px -6px 0 0;
		color: var(--ink-faint);
		font-size: 12px;
	}
	p,
	ul {
		margin: 4px 0;
	}
	ul {
		padding-left: 18px;
	}
	.lean {
		margin-top: 6px;
		border-top: 1px solid var(--rule);
		padding-top: 4px;
		color: var(--ink-faint);
		font-size: 12px;
	}
	.check[data-state='current'] .said {
		color: var(--state-accepted);
	}
	.check[data-state='stale'] .said {
		color: var(--state-stale);
	}
	.check[data-state='blocked'] .said,
	.refused {
		color: var(--state-incomplete);
	}
</style>
