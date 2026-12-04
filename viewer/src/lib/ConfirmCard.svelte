<script lang="ts">
	// A result's Lean, over the page by its statement: how the person's confirmation that its Lean states what it states stands (none; confirmed, with Lean not yet accepting its proof; confirmed and accepted; stale, with what changed since; or blocked, with each \todo in its statement), the statement beside its Lean with Lean's verdict (`LeanBeside`), and Confirm, or Confirm again, while no \todo blocks it, held back with the reason where Lean has not read the Lean as it stands.
	import type { Confirmation } from './api';
	import { hovercard, QUICK, type Placement } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import LeanBeside from './LeanBeside.svelte';
	import { docs } from './words/docs';

	const words = docs.confirmations;

	let {
		printed,
		confirmation,
		busy = false,
		refused = null,
		style,
		onheight,
		onconfirm,
		onclose,
		onpointerenter,
		onpointerleave,
		place = 'below'
	}: {
		printed: string;
		confirmation: Confirmation;
		busy?: boolean;
		refused?: string | null;
		style: string;
		onheight: (px: number) => void;
		onconfirm: () => void;
		onclose: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** Where its buttons' hover cards open: away from the words it is about, `above` where it stands over them. */
		place?: Placement;
	} = $props();
	let height = $state(0);
	const status = $derived(confirmation.state);
	const made = $derived(status === 'confirmed' || status === 'formalized');

	$effect(() => onheight(height));
</script>

<div class="card confirm" data-state={status} role="group" aria-label={words.card} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
	<header>
		<span>{printed}</span>
		<button class="icon-button" aria-label={docs.records.close} use:hovercard={{ text: docs.records.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
	<p class="said">{words.said(status, confirmation.time)}</p>
	{#if status === 'stale' || status === 'blocked'}
		<ul>
			{#each status === 'stale' ? confirmation.changed : confirmation.todos.map(words.todo) as line (line)}<li>{line}</li>{/each}
		</ul>
	{/if}
	<LeanBeside statement={confirmation.statement} lean={confirmation.lean} />
	{#if refused}<p class="refused">{refused}</p>{:else if confirmation.unready && status !== 'blocked'}<p class="unready">{confirmation.unready}</p>{/if}
	{#if status !== 'blocked'}
		<div class="actions">
			<button class:primary={!made} use:hovercard={{ text: words.confirmHint, place, delay: QUICK }} onclick={onconfirm} disabled={busy || !!confirmation.unready}>{status === 'unconfirmed' ? words.confirm : words.again}</button>
		</div>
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
	.unready {
		color: var(--ink-faint);
		font-size: 12px;
	}
	.confirm[data-state='formalized'] .said {
		color: var(--state-accepted);
	}
	.confirm[data-state='stale'] .said {
		color: var(--state-stale);
	}
	.confirm[data-state='blocked'] .said,
	.refused {
		color: var(--state-incomplete);
	}
</style>
