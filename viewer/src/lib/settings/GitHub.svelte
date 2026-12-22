<script lang="ts">
	import { onMount } from 'svelte';
	import { send } from '../api';
	import { settings } from '../words/settings';

	const words = settings.github;
	type Status = { project: string; checkpoint: string; published: string; dirty: boolean; ahead: boolean; uncertain: boolean };
	type Review = { token: string; source: string; files: { path: string; added: string; removed: string }[]; diff: string; truncated: boolean };
	let info = $state<Status>();
	let snapshot = $state<Review>();
	let message = $state(words.defaultMessage);
	let busy = $state('');
	let failure = $state('');
	let receipt = $state('');
	const date = (seconds: string) => new Date(Number(seconds) * 1000).toLocaleString();

	async function request(action: 'status' | 'review' | 'push') {
		if (busy || (action === 'push' && !snapshot)) return;
		busy = action;
		failure = '';
		if (action !== 'status') receipt = '';
		const input = action === 'push' ? { action, token: snapshot?.token, message: message.trim() } : { action };
		const { ok, body } = await send('/api/history', input);
		busy = '';
		if (!ok || body.error) {
			failure = body.error || words.failed;
			snapshot = undefined;
			return;
		}
		if (action === 'status') info = body as Status;
		else if (action === 'review' && (body as Review).files.length) snapshot = body as Review;
		else {
			if (action === 'push') {
				receipt = words.success(String(body.commit).slice(0, 9));
				message = words.defaultMessage;
			}
			snapshot = undefined;
			await request('status');
		}
	}

	onMount(() => {
		void request('status');
		const timer = setInterval(() => {
			if (!snapshot && !failure) void request('status');
		}, 15000);
		return () => clearInterval(timer);
	});
</script>

{#if info}
	<div class="repo"><strong>{info.project}</strong><code>{words.branch}</code></div>
	<div class="card">
		<div class="row"><strong>{words.desktop}</strong><span>{date(info.checkpoint)}</span></div>
		<p>{words.timing}</p>
		<div class="row"><strong>{words.published}</strong><span>{date(info.published)}</span></div>
	</div>
{/if}
{#if failure}<p class="warning" role="alert">{failure}</p>{/if}
{#if receipt}<p class="success" role="status">{receipt}</p>{/if}
{#if snapshot}
	<h3>{words.snapshot(snapshot.source, snapshot.files.length)}</h3>
	<div class="files">
		{#each snapshot.files as file}
			<div class="row"><code>{file.path}</code><span>{file.added === '-' ? words.binary : words.lines(file.added, file.removed)}</span></div>
		{/each}
	</div>
	<details>
		<summary>{words.diff}</summary>
		<pre>{snapshot.diff}</pre>
	</details>
	{#if snapshot.truncated}<p class="warning">{words.truncated}</p>{/if}
	<label>{words.message}<input class="text" maxlength="200" disabled={!!busy} bind:value={message} /></label>
	<p>{words.notice}</p>
	<div class="actions">
		<button disabled={!!busy} onclick={() => (snapshot = undefined)}>{words.cancel}</button>
		<button class="primary" disabled={!!busy || !message.trim()} onclick={() => request('push')}>{busy ? words.pushing : words.push}</button>
	</div>
{:else}
	{#if info}<p>{info.uncertain ? words.uncertain : info.dirty ? words.dirty : info.ahead ? words.ready : words.updated}</p>{/if}
	<div class="actions">
		{#if failure || !info}
			<button disabled={!!busy} onclick={() => request('status')}>{busy ? words.waiting : words.check}</button>
		{:else}
			<button class="primary" disabled={!!busy} onclick={() => request('review')}>{busy === 'review' ? words.saving : words.review}</button>
		{/if}
	</div>
{/if}

<style>
	.repo, .row, .actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
	.repo { margin-top: 14px; font-size: 16px; }
	code, pre { font: 12px/1.55 var(--mono); overflow-wrap: anywhere; }
	.repo code { background: var(--leaf); border-radius: 5px; padding: 2px 8px; }
	.card { padding: 14px 16px; }
	.row, label, summary, h3, button { font-size: 13px; }
	.row span, p { font-size: 12.5px; line-height: 1.5; color: var(--ink-soft); }
	.card p { margin: 5px 0 12px; }
	.card .row:last-child { border-top: 1px solid var(--rule); padding-top: 12px; }
	.files, pre { max-height: 190px; overflow: auto; padding: 6px 10px; background: var(--leaf); border-radius: 8px; }
	.files .row { padding: 4px; }
	pre { white-space: pre-wrap; }
	details { margin: 12px 0; }
	label { display: grid; gap: 5px; }
	label input.text { width: 100%; min-width: 0; box-sizing: border-box; }
	.warning, .success { background: var(--leaf); padding: 10px; border-radius: 8px; }
	.warning { color: var(--state-incomplete); background: var(--state-incomplete-wash); }
	.actions { justify-content: flex-end; }
	button, summary { cursor: pointer; }
	button { padding: 8px 12px; border-radius: 8px; font-family: inherit; background: var(--sheet); color: var(--ink); border: 1px solid var(--rule); }
	button.primary { color: var(--sheet); background: var(--ink); }
	button:hover { opacity: .86; }
	button:disabled { opacity: .55; cursor: default; }
</style>
