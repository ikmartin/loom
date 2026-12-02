<script lang="ts">
	// The list the leader shows, as Doom Emacs's which-key does: each key that may follow it and the command it runs; the current view's name is marked and does nothing. It only lists: the keys are read by the page.
	import { frame as words } from './words/frame';

	let { leader, entries }: { leader: string; entries: { key: string; name: string; here?: boolean }[] } = $props();
</script>

<div class="which" role="dialog" aria-label={words.leader.label}>
	<div class="leader"><kbd>{leader}</kbd></div>
	<ul>
		{#each entries as e (e.key)}
			<li class:here={e.here}><kbd>{e.key}</kbd><span>{e.name}</span>{#if e.here}<span class="aside">{words.leader.here}</span>{/if}</li>
		{/each}
	</ul>
</div>

<style>
	.which {
		position: absolute;
		left: 50%;
		bottom: 24px;
		transform: translateX(-50%);
		z-index: 70;
		width: min(560px, calc(100% - 32px));
		padding: 10px 14px 12px;
		background: var(--sheet);
		border: 1px solid var(--rule);
		border-radius: var(--rad-card);
		box-shadow: var(--float-shadow);
	}
	.leader {
		margin-bottom: 8px;
		color: var(--ink-faint);
	}
	ul {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
		gap: 6px 16px;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	li {
		display: flex;
		align-items: baseline;
		gap: 8px;
		font-size: 13px;
	}
	li.here {
		color: var(--ink-faint);
	}
	.aside {
		font-size: 11px;
		color: var(--ink-faint);
	}
</style>
