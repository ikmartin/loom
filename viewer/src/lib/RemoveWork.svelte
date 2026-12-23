<script lang="ts">
	// Keep the question with the action, even with the column folded. Cancel is first so Enter never deletes by default.
	import { decode, type Work } from './library';
	import { shelf } from './shelf.svelte';
	import { library } from './words/library';

	let { work }: { work: Work } = $props();
	const words = library.acts;
	let dialog: HTMLDialogElement;

	function close(): void {
		dialog.close();
		shelf.deleting = null;
	}
</script>

<dialog bind:this={dialog} {@attach (el) => el.showModal()} aria-labelledby="delete-work" aria-describedby="which-work why-delete" oncancel={close} onkeydown={(e) => e.stopPropagation()}>
	<h2 id="delete-work">{work.removable ? words.confirmDelete : words.cannotDelete}</h2>
	<p id="which-work">{decode(work.title)} <span>{library.add.key(work.key)}</span></p>
	<p id="why-delete">{work.removable ? words.removing(!!work.pdf, work.tex) : words.blocked(work.removal_reason)}</p>
	<footer>
		<button onclick={close}>{work.removable ? library.details.cancel : words.close}</button>
		{#if work.removable}
			<button class="delete" onclick={() => (void shelf.remove(work.id), close())}>{library.list.delete}</button>
		{/if}
	</footer>
</dialog>

<style>
	dialog {
		width: min(400px, 90vw);
		padding: 16px;
		font-size: 13px;
		line-height: 1.5;
		overflow-wrap: anywhere;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
	}
	dialog::backdrop {
		background: var(--neutral-wash);
	}
	h2 {
		margin: 0;
		font-size: 15px;
		font-weight: 600;
	}
	#which-work {
		font: 16px var(--serif);
	}
	span {
		display: block;
		margin-top: 4px;
		font: 12px var(--mono);
		color: var(--ink-soft);
	}
	footer {
		display: flex;
		justify-content: flex-end;
		gap: 8px;
	}
	button {
		padding: 4px 12px;
		font: inherit;
		color: inherit;
		background: none;
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
		cursor: pointer;
	}
	button:hover {
		background: var(--neutral-wash);
	}
	.delete {
		color: var(--state-incomplete);
		border-color: currentColor;
	}
</style>
