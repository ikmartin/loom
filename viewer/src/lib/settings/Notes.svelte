<script lang="ts">
	// Settings › Notes: the person's new-note command, which loom runs with no shell when they choose New note. Set… sends it, and loom keeps it only once they choose Set in a dialog of its own outside the browser, which no page or agent can answer; the button says so while it waits, keeping its width. Clear removes it, asking nothing. Under them, on a line kept for it, what is set, or why it was not.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';

	const kept = $derived(mine.settings.notes.command);
	let value = $state('');
	let seen: string | null = null;
	let waiting = $state(false);
	/** Why the last command was not set; '' while there is nothing to say. */
	let why = $state('');
	$effect(() => {
		if (kept !== seen) value = seen = kept;
	});

	async function set(to: string): Promise<void> {
		waiting = true;
		why = await mine.command(to);
		waiting = false;
	}
	const acts = [words.commandSet, words.commandWaiting];
</script>

<div class="card">
	<Row name={words.command} what={words.commandWhat} stack>
		<form
			class="add"
			onsubmit={(e) => {
				e.preventDefault();
				if (value.trim() !== kept) void set(value.trim());
			}}
		>
			<input class="text mono" bind:value oninput={() => (why = '')} placeholder={words.commandPlaceholder} aria-label={words.command} spellcheck="false" autocomplete="off" use:hovercard={{ text: words.commandHint, delay: QUICK }} />
			<button class="act" type="submit" disabled={waiting || value.trim() === kept} use:hovercard={{ text: words.commandSetHint, delay: QUICK }}>
				{#each acts as label (label)}<span class:shown={label === (waiting ? words.commandWaiting : words.commandSet)}>{label}</span>{/each}
			</button>
			<button class="act" type="button" disabled={waiting || !kept} use:hovercard={{ text: words.commandClearHint, delay: QUICK }} onclick={() => void set('')}>{words.commandClear}</button>
		</form>
		<p class="said" class:why role="status">{why || words.commandKept(kept)}</p>
	</Row>
</div>

<style>
	.add {
		display: flex;
		gap: 8px;
		margin-top: 10px;
	}
	.add input {
		flex: 1;
		min-width: 0;
	}
	.mono {
		font-family: var(--mono);
	}
	.act {
		display: inline-grid;
		min-height: 30px;
		padding: 4px 14px;
		font: inherit;
		font-size: 13px;
		color: var(--ink);
		background: var(--sheet);
		border: 1px solid var(--rule-strong);
		border-radius: 8px;
		cursor: pointer;
	}
	/* Set…'s two words stacked in one cell, the one shown visible, so it keeps its width while the dialog waits */
	.act > span {
		grid-area: 1 / 1;
		visibility: hidden;
	}
	.act > span.shown {
		visibility: visible;
	}
	.act:disabled {
		color: var(--ink-faint);
		border-color: var(--rule);
		cursor: default;
	}
	.said {
		min-height: 18px;
		margin: 6px 0 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--ink-soft);
		overflow-wrap: anywhere;
	}
	.said.why {
		color: var(--state-incomplete);
	}
</style>
