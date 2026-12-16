<script lang="ts">
	// Who starts with loom's orientation, one choice of three with what it does to an agent beneath, and what the choice does not reach; then, unless every agent has it, the quilt's roles, each with the line of its file that says whether it starts with it, a switch that changes that line at once, and, once it is switched here, the line as it was and as it is. A file loom cannot read has no switch and says why, as does one saved since it was listed, its switch drawn again as the file stands.
	import { shared, type Oriented, type Role } from '../quilt.svelte';
	import { settings } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';
	import Toggle from './Toggle.svelte';

	const words = settings.orientation;
	const choice = $derived(shared.settings.agents.orientation);
	/** What stands under the choice: each file it does not reach, each role that opts out where every agent has it, each line loom could not take back. */
	const notes = $derived([
		...shared.unreached.map((path) => ({ said: words.unreached(path), warn: true })),
		...shared.roles.filter((r) => r.stale).map((r) => ({ said: words.stale(r.path, r.stale ?? ''), warn: true })),
		...shared.roles.filter((r) => choice === 'every' && r.on === false && !r.stale).map((r) => ({ said: words.out(r.name, r.line ?? ''), warn: false }))
	]);
	/** What the last switch of each role did here, or why it did nothing (`refused`), by its file. */
	let last = $state<Record<string, { said: string; refused: boolean }>>({});

	function choose(v: string): void {
		last = {};
		void shared.orient(v as Oriented);
	}

	async function change(role: Role): Promise<void> {
		const why = await shared.role(role);
		last = { ...last, [role.path]: { said: why || words.changed(role.path, role.line ?? '', role.click ?? ''), refused: !!why } };
	}
</script>

<div class="card">
	<Row name={words.name} what={words.what} stack>
		<div class="choices"><Seg label={words.name} options={words.choices} current={choice} pick={choose} /></div>
	</Row>
	<Row what={shared.placed ? words.does[choice] : words.absent} warn={!shared.placed} />
	{#each shared.placed ? notes : [] as { said, warn } (said)}<Row what={said} {warn} />{/each}
</div>
{#if shared.placed && choice !== 'every'}
	<div class="card">
		<Row name={words.roles} what={shared.roles.length ? words.rolesWhat : words.rolesNone} />
		{#each shared.roles as role (role.path)}
			{#if role.why}
				<Row name={role.name} what={words.unread(role.path, role.why)} />
			{:else}
				<Row name={role.name} what={last[role.path]?.said ?? words.role(role.path, role.line ?? '')} warn={last[role.path]?.refused}>
					{#key last[role.path]?.refused ? last[role.path] : null}<Toggle label={words.toggle(role.name)} hint={words.toggleHint(!!role.on, role.line ?? '', role.click ?? '')} checked={!!role.on} set={() => void change(role)} />{/key}
				</Row>
			{/if}
		{/each}
	</div>
{/if}

<style>
	.choices {
		margin-top: 10px;
	}
</style>
