<script lang="ts">
	// A run the HTML file `file` asks for, over its page and outside its frame: the file, its words and every value as text, whole and as they will be filed, with Dismiss and Leave for an agent, which alone writes anything. It takes the keyboard from the page as it opens, to the card and neither button, and both buttons do nothing until `STILL` milliseconds have passed with no press, nor for a press begun before that, so that a double click or keys meant for the page neither file it nor send it away.
	import { onMount } from 'svelte';
	import { send } from './api';
	import type { Run } from './run';
	import { docs } from './words/docs';
	import { review } from './words/review';

	const words = docs.widget.run;
	const STILL = 700;

	let { file, run, onend }: { file: string; run: Run; onend: (filed: boolean) => void } = $props();
	let card: HTMLElement;
	let still = $state(false);
	let early = false;
	let busy = $state(false);
	let refused = $state('');
	let timer: ReturnType<typeof setTimeout>;

	function wait(): void {
		still = false;
		clearTimeout(timer);
		timer = setTimeout(() => (still = true), STILL);
	}
	/** A press anywhere in the viewer: before the card has been still it starts the wait again. */
	function pressed(): void {
		early = !still;
		if (early) wait();
	}
	onMount(() => {
		card.focus();
		wait();
		return () => clearTimeout(timer);
	});

	async function act(files: boolean): Promise<void> {
		if (!still || early || busy) return;
		if (!files) return onend(false);
		busy = true;
		const answer = await send('/api/run', { file, says: run.says, values: Object.fromEntries(run.values) });
		busy = false;
		if (answer.ok) onend(true);
		else refused = review.refused(answer.body.error, answer.body.message);
	}
</script>

<svelte:window onpointerdowncapture={pressed} onkeydowncapture={pressed} />

<div class="veil">
	<div class="run" role="dialog" aria-label={words.name} tabindex="-1" bind:this={card} onkeydown={(e) => e.key === 'Escape' && !busy && onend(false)}>
		<h2><bdi>{file}</bdi> {words.asks}</h2>
		<p class="says" dir="auto">{run.says}</p>
		{#if run.values.length}
			<dl>
				{#each run.values as [name, value] (name)}<dt dir="auto">{name}</dt><dd dir="auto">{value}</dd>{/each}
			</dl>
		{/if}
		<p class="what">{words.what}</p>
		{#if refused}<p class="refused" role="alert">{refused}</p>{/if}
		<div class="acts">
			<button aria-disabled={!still || busy} onclick={() => void act(false)}>{words.dismiss}</button>
			<button class="file" aria-disabled={!still || busy} onclick={() => void act(true)}>{words.file}</button>
		</div>
	</div>
</div>

<style>
	.veil {
		position: absolute;
		inset: 0;
		z-index: 1;
		overflow: auto;
		background: color-mix(in srgb, var(--paper) 65%, transparent);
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
	/* the page's texts, each in a box of its own that nothing in it reaches out of, its spaces as they are */
	.says,
	dt,
	dd {
		margin: 0;
		padding: 4px 8px;
		overflow: hidden;
		line-height: 1.5;
		white-space: pre-wrap;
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
	dd {
		font-family: var(--mono);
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
	.file {
		color: var(--sheet);
		background: var(--link);
		border-color: var(--link);
	}
	[aria-disabled='true'] {
		opacity: 0.5;
	}
</style>
