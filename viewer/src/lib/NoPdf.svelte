<script lang="ts">
	// In place of a work's pages where loom keeps no PDF of it, in its tab of the Library or of Docs: that it has none, what else would bring one (`why`, where the view offers it), and how to give it one, by dropping it here from the Finder, which each view takes its own way (`ondropped`), or choosing one of the quilt's (`pdfs`).
	import { hovercard, QUICK } from './hovercards.svelte';
	import { carriesFiles } from './library';
	import { shelf } from './shelf.svelte';
	import { library as words } from './words/library';

	let { id, pdfs, why = '', hint, ondropped }: { id: string; pdfs: string[]; why?: string; hint: string; ondropped: (files: File[]) => void } = $props();
	/** Whether a file is dragged over this. */
	let dropping = $state(false);
</script>

<div
	class="none"
	class:drop={dropping}
	role="presentation"
	ondragover={(e) => carriesFiles(e) && (e.preventDefault(), (dropping = true))}
	ondragleave={() => (dropping = false)}
	ondrop={(e) => {
		e.preventDefault();
		dropping = false;
		ondropped([...(e.dataTransfer?.files ?? [])]);
	}}
>
	<p>{words.work.noPdf}</p>
	{#if why}<p class="quiet">{why}</p>{/if}
	<p class="quiet">{words.work.noPdfGive}</p>
	<div class="pdfs">
		{#each pdfs as path (path)}<button disabled={!!shelf.busy[id]} use:hovercard={{ text: hint, delay: QUICK }} onclick={() => shelf.give(id, path)}>{path}</button>{:else}<span class="quiet">{words.work.noQuiltPdfs}</span>{/each}
	</div>
</div>

<style>
	.none {
		position: absolute;
		inset: 18vh 0 auto;
		max-width: 30rem;
		margin: 0 auto;
		padding: 0 var(--gap-wide);
		font-size: 14px;
		color: var(--ink-soft);
	}
	.none p {
		margin: 0 0 var(--gap-tight);
	}
	.none.drop {
		outline: 2px dashed var(--link);
		outline-offset: 12px;
	}
	.pdfs {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		max-height: 40vh;
		overflow-y: auto;
	}
	.pdfs button {
		padding: 3px 0;
		font: inherit;
		font-size: 13px;
		text-align: left;
		overflow-wrap: anywhere;
		color: var(--link);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.quiet {
		font-size: 13px;
		color: var(--ink-faint);
	}
</style>
