<script lang="ts">
	// Settings › Profile: the person's name, saved when they press Enter or leave the field, which loom writes beside "person" on what they file and act on. The field follows the name kept, unless the person is typing over it.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { mine } from '../mine.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';

	let value = $state('');
	let seen: string | null = null;
	$effect(() => {
		const kept = mine.settings.author.name;
		if (kept !== seen) value = seen = kept;
	});

	function save(): void {
		if (value.trim() !== mine.settings.author.name) mine.set('author', 'name', value.trim());
	}
</script>

<div class="card">
	<Row name={words.name} what={words.nameWhat}>
		<input
			class="text"
			aria-label={words.name}
			autocomplete="name"
			spellcheck="false"
			bind:value
			use:hovercard={{ text: words.nameHint, delay: QUICK }}
			onchange={save}
			onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
		/>
	</Row>
</div>
