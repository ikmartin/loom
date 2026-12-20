<script lang="ts">
	// A setting that is a command: the field, Set… and Clear, and under them, on a line kept for it, what is set, that loom's dialog waits, or why the command was not set. Set… sends it, and loom keeps it only once the person chooses Set in a dialog of its own outside the browser, which no page or agent can answer; Clear removes it, asking nothing.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';

	let {
		name,
		what,
		placeholder,
		kept,
		said,
		clearHint,
		set
	}: {
		name: string;
		what: string;
		placeholder: string;
		/** The command as loom holds it now; '' for none. */
		kept: string;
		/** What stands under the field while nothing else is said, by the command kept. */
		said: (kept: string) => string;
		clearHint: string;
		/** Send a command to be set, '' to remove it: '' once kept, else why not. */
		set: (value: string) => Promise<string>;
	} = $props();

	let value = $state('');
	let seen: string | null = null;
	let waiting = $state(false);
	/** Why the last command was not set; '' while there is nothing to say. */
	let why = $state('');
	$effect(() => {
		if (kept !== seen) value = seen = kept;
	});

	async function send(to: string): Promise<void> {
		waiting = true;
		why = await set(to);
		waiting = false;
	}
</script>

<Row {name} {what} stack>
	<form
		class="add"
		onsubmit={(e) => {
			e.preventDefault();
			if (value.trim() !== kept) void send(value.trim());
		}}
	>
		<input class="text mono" bind:value oninput={() => (why = '')} {placeholder} aria-label={name} spellcheck="false" autocomplete="off" use:hovercard={{ text: words.commandHint, delay: QUICK }} />
		<button class="act" type="submit" disabled={waiting || value.trim() === kept} use:hovercard={{ text: words.commandSetHint, delay: QUICK }}>
			{words.commandSet}
		</button>
		<button class="act" type="button" disabled={waiting || !kept} use:hovercard={{ text: clearHint, delay: QUICK }} onclick={() => void send('')}>{words.commandClear}</button>
	</form>
	<p class="said" class:why role="status">{waiting ? words.commandWaiting : why || said(kept)}</p>
</Row>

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
