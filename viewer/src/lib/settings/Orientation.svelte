<script lang="ts">
	// Who starts with loom's orientation, one choice of three with what it does to an agent beneath, and what the choice does not reach; then, unless every agent has it, the quilt's roles, each with the line of its file that says whether it starts with it, a switch that changes that line at once, and, once it is switched here, the line as it was and as it is. A file loom cannot read has no switch and says why, as does one saved since it was listed, its switch drawn again as the file stands.
	import { shared, type Oriented, type Role } from '../quilt.svelte';
	import { settings } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';
	import Toggle from './Toggle.svelte';

	const words = settings.orientation;
	const choice = $derived(shared.settings.agents.orientation);
	const MODE = /^\.claude\/skills\/(loom-\w+)\//;
	const modes = $derived(shared.unreached.flatMap((path) => MODE.exec(path)?.[1] ?? []));
	const file = (role: Role) => role.path.replace('.claude/agents/', '');
	/** What stands under the choice: each file it does not reach, each role that opts out, or may, where every agent has it, each line of loom's from another choice. */
	const notes = $derived([
		...shared.unreached.filter((path) => !MODE.test(path)).map(words.kept),
		...(modes.length ? [words.modes(modes)] : []),
		...shared.roles.filter((r) => r.stale).map((r) => words.stale(file(r), r.stale ?? '')),
		...(choice === 'every' ? shared.roles : []).filter((r) => (r.why ? r.out : !r.on && !r.stale)).map((r) => (r.why ? words.may(file(r), r.why, r.line ?? '') : words.out(r.name, r.line ?? '')))
	]);
	/** What the last switch of each role did here, or why it did nothing (`refused`), by its file. */
	let last = $state<Record<string, { said: string; refused: boolean }>>({});

	function choose(v: string): void {
		last = {};
		void shared.orient(v as Oriented);
	}

	async function change(role: Role): Promise<void> {
		const why = await shared.role(role);
		last = { ...last, [role.path]: { said: why || words.changed(file(role), role.line ?? '', role.click ?? ''), refused: !!why } };
	}

	/** What stands under a role's name: what its switch did here, else its line, and whether nothing of loom's reaches it. */
	const under = (role: Role) => [last[role.path]?.said ?? (role.line && words.role(file(role), role.line)), choice === 'request' && role.mute && !role.on && words.mute].filter(Boolean).join(' ');
</script>

<div class="card">
	<Row name={words.name} what={words.what} stack>
		<div class="choices"><Seg label={words.name} options={words.choices} current={choice} pick={choose} /></div>
	</Row>
	<Row what={shared.placed ? words.does[choice] : words.absent} warn={!shared.placed} />
	{#if shared.placed && shared.settings.agents.clients.includes('codex')}<Row what={settings.clients.codexDoes[choice]} />{/if}
	{#each shared.placed ? notes : [] as said (said)}<Row what={said} />{/each}
</div>
{#if shared.placed && choice !== 'every'}
	<div class="card">
		<Row name={words.roles} what={shared.roles.length ? words.rolesWhat : words.rolesNone} />
		{#each shared.roles as role (role.path)}
			{#if role.why}
				<Row name={role.name} what={words.unread(file(role), role.why, role.line ?? '')} />
			{:else}
				<Row name={role.name} what={under(role)} warn={last[role.path]?.refused}>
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
