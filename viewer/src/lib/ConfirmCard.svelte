<script lang="ts">
	// A result's Lean, over the page by its statement: how the person's confirmation that its Lean states what it states stands (none; confirmed, with Lean not yet accepting it; confirmed and accepted; stale, with what changed since, part by part, `Changes`; or blocked, with each \todo in its statement), and the statement and the results it uses beside its Lean with Lean's verdict (`LeanBeside`). Its one act stands in its head beside ×, where nothing it says moves it, as wide as the widest it can be: Confirm, Confirm again once stale, Withdraw once confirmed; none while a \todo blocks it, and Confirm held back with the reason where only an agent's act moves it. The person's notes on the result stand at its foot.
	import type { Snippet } from 'svelte';
	import Changes from './Changes.svelte';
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
		onwithdraw,
		onclose,
		onpointerenter,
		onpointerleave,
		place = 'below',
		children
	}: {
		printed: string;
		confirmation: Confirmation;
		busy?: boolean;
		refused?: string | null;
		style: string;
		onheight: (px: number) => void;
		onconfirm: () => void;
		onwithdraw: () => void;
		onclose: () => void;
		onpointerenter?: () => void;
		onpointerleave?: () => void;
		/** Where its buttons' hover cards open: away from the words it is about, `above` where it stands over them. */
		place?: Placement;
		/** At its foot, the person's notes on the result (`Noted`). */
		children?: Snippet;
	} = $props();
	let height = $state(0);
	const status = $derived(confirmation.state);
	const made = $derived(status === 'confirmed' || status === 'formalized');
	/** The act's words, each of the three in the same place so the button is as wide as the widest. */
	const acts = $derived([words.confirm, words.again, words.withdraw]);
	const act = $derived(made ? words.withdraw : status === 'stale' ? words.again : words.confirm);

	$effect(() => onheight(height));
</script>

<div class="card confirm" data-state={status} role="group" aria-label={words.card} {style} bind:clientHeight={height} {onpointerenter} {onpointerleave}>
	<header>
		<span class="head">{printed}</span>
		{#if status !== 'blocked'}
			<button class="act" class:primary={!made} use:hovercard={{ text: made ? words.withdrawHint : words.confirmHint, place, delay: QUICK }} onclick={made ? onwithdraw : onconfirm} disabled={busy || (!made && !!confirmation.unready)}>
				{#each acts as label (label)}<span class:shown={label === act}>{label}</span>{/each}
			</button>
		{/if}
		<button class="icon-button" aria-label={docs.records.close} use:hovercard={{ text: docs.records.closeHint, place, delay: QUICK }} onclick={onclose}><Icon name="close" /></button>
	</header>
	<p class="said">{words.said(status, confirmation.time, confirmation.proof)}</p>
	{#if status === 'blocked'}
		<ul>
			{#each confirmation.todos.map(words.todo) as line (line)}<li>{line}</li>{/each}
		</ul>
	{:else if status === 'stale'}
		<Changes parts={confirmation.parts} />
	{/if}
	{#if refused}<p class="refused">{refused}</p>{:else if confirmation.unready && status !== 'blocked'}<p class="unready">{confirmation.unready}</p>{/if}
	<LeanBeside statement={confirmation.statement} uses={confirmation.uses} lean={confirmation.lean} />
	{@render children?.()}
</div>

<style>
	header {
		display: flex;
		align-items: center;
		gap: 6px;
		margin: -4px -6px 0 0;
		color: var(--ink-faint);
		font-size: 12px;
	}
	.head {
		flex: 1;
	}
	/* the three words stacked in one cell, the one shown as visible as the card, which a tab out of sight hides: the button keeps its width whichever it says */
	.act {
		display: inline-grid;
	}
	.act > span {
		grid-area: 1 / 1;
		visibility: hidden;
	}
	.act > span.shown {
		visibility: inherit;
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
