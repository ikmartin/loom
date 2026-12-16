<script lang="ts">
	// A run an HTML file asks for, in its page's place and outside its frame, which it covers wholly: the file, its words and every value as text, whole and as they will be filed, with Dismiss and Leave for an agent, which alone writes anything. It takes the keyboard from Show as it opens, to the card and neither button.
	import { onMount } from 'svelte';
	import { send } from './api';
	import type { Run } from './run';
	import { docs } from './words/docs';
	import { review } from './words/review';

	const words = docs.widget.run;

	let { run, onend }: { run: Run; onend: (left: boolean) => void } = $props();
	let card: HTMLElement;
	let busy = false;
	let refused = $state('');

	/** The milliseconds in which a person sees the card once it is drawn, and when they are over, which readies its buttons: a press made before was meant for what the page had there, as where it held the browser up since Show, and one may be handled late. */
	const SEEN = 500;
	let ready = $state(Infinity);

	onMount(() => {
		card.focus();
		requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(() => (ready = performance.now()), SEEN)));
	});

	async function leave(e: MouseEvent): Promise<void> {
		if (busy || e.timeStamp < ready) return;
		busy = true;
		const answer = await send('/api/run', { file: run.file, says: run.says, values: Object.fromEntries(run.values) });
		busy = false;
		if (answer.ok) onend(true);
		else refused = review.refused(answer.body.error, answer.body.message);
	}
</script>

<div class="veil">
	<div class="run" role="dialog" aria-label={words.name} tabindex="-1" bind:this={card} onkeydown={(e) => e.key === 'Escape' && !busy && onend(false)}>
		<h2><bdi>{run.file}</bdi> {words.asks}</h2>
		<p class="says" dir="auto">{run.says}</p>
		{#if run.values.length}
			<dl>
				{#each run.values as [name, value] (name)}<dt dir="auto">{name}</dt><dd dir="ltr">{value}</dd>{/each}
			</dl>
		{/if}
		<p class="what">{words.what}</p>
		{#if refused}<p class="refused" role="alert">{refused}</p>{/if}
		<div class="acts">
			<button disabled={ready === Infinity} onclick={() => busy || onend(false)}>{words.dismiss}</button>
			<button class="leave" disabled={ready === Infinity} onclick={(e) => void leave(e)}>{words.leave}</button>
		</div>
	</div>
</div>

<style>
	.veil {
		position: absolute;
		inset: 0;
		z-index: 1;
		overflow: auto;
		background: var(--paper);
	}
	.run {
		box-sizing: border-box;
		width: min(100% - 2 * var(--gap-wide), 40rem);
		margin: 0 auto var(--gap-wide);
		padding: 4px var(--gap-wide) var(--gap);
		font-size: 14px;
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-top: 0;
		border-radius: 0 0 var(--rad-card) var(--rad-card);
		box-shadow: var(--float-shadow);
		outline: none;
	}
	h2,
	p,
	dl {
		margin: var(--gap-tight) 0;
		font-size: inherit;
		overflow-wrap: anywhere;
	}
	/* the page's name, words and values, each in a box of its own that nothing in it reaches out of, its spaces as they are */
	bdi,
	.says,
	dt,
	dd {
		margin: 0;
		padding: 4px 8px;
		overflow: hidden;
		line-height: 1.5;
		white-space: break-spaces;
		unicode-bidi: isolate;
		background: var(--leaf);
		border: 1px solid var(--rule);
		border-radius: var(--rad-pill);
	}
	dl {
		display: grid;
		grid-template-columns: fit-content(40%) 1fr;
		gap: 4px;
	}
	dt,
	.what {
		color: var(--ink-soft);
	}
	bdi,
	dd {
		font-family: var(--mono);
	}
	/* a value's characters in the order they are filed in */
	dd {
		unicode-bidi: isolate-override;
	}
	bdi {
		padding: 2px 5px;
		font-weight: 400;
		box-decoration-break: clone;
		-webkit-box-decoration-break: clone;
	}
	.refused {
		color: var(--state-incomplete);
	}
	.acts {
		display: flex;
		justify-content: flex-end;
		gap: var(--gap-tight);
	}
	button {
		min-height: 28px;
		padding: 0 14px;
		font: inherit;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: var(--rad-control);
	}
	button:disabled {
		opacity: 0.5;
	}
	.leave {
		color: var(--sheet);
		background: var(--link);
		border-color: var(--link);
	}
</style>
