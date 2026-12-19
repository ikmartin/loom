<script lang="ts">
	// Settings › Agents › Clients: a switch for each agent's app loom writes its orientation, modes and denies for, each with what it writes; off takes back what loom wrote for it.
	import { CLIENTS, shared, type Client } from '../quilt.svelte';
	import { settings } from '../words/settings';
	import Row from './Row.svelte';
	import Toggle from './Toggle.svelte';

	const words = settings.clients;
	const ticked = $derived(shared.settings.agents.clients);

	function set(client: Client, on: boolean): void {
		void shared.set('agents', 'clients', CLIENTS.filter((c) => (c === client ? on : ticked.includes(c))));
	}
</script>

<div class="card">
	<Row name={words.name} what={words.what} />
	{#each CLIENTS as client (client)}
		<Row name={words[client][0]} what={words[client][1]}>
			<Toggle label={words.toggle(words[client][0])} hint={words.toggleHint(words[client][0], ticked.includes(client))} checked={ticked.includes(client)} set={(on) => set(client, on)} />
		</Row>
	{/each}
</div>
