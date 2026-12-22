<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { send } from '../api';
	import { settings } from '../words/settings';

	const words = settings.updates;
	type Action = 'check' | 'update' | 'rollback' | 'automatic' | 'status';
	type Status = {
		installed: string;
		version: string;
		previous?: string;
		latest?: string;
		checked?: number;
		updated?: number;
		automatic: boolean;
		busy: keyof typeof words.activity | '';
		error?: keyof typeof words.errors;
	};
	let { release }: { release: string } = $props();
	const initial = untrack(() => release);
	let info = $state<Status>();
	let confirm = $state<'update' | 'rollback' | ''>('');
	let working = $state(false);
	let offline = $state(false);
	const locked = $derived(working || !!info?.busy || offline);
	const newer = $derived(info?.latest && info.latest !== info.installed);
	const date = (stamp?: number) => stamp ? new Date(stamp * 1000).toLocaleString() : words.never;

	async function request(action: Action) {
		if (working || (action !== 'status' && locked)) return;
		working = true;
		confirm = '';
		const input = action === 'automatic' ? { action, enabled: !info?.automatic }
			: action === 'update' || action === 'rollback' ? { action, installed: info?.installed }
			: { action };
		const { ok, body } = await send('/api/updates', input);
		if (ok && body.installed) {
			info = body as Status;
			offline = false;
		} else if (info && (body.error === 'busy' || body.error === 'changed')) {
			info.error = body.error;
		} else offline = true;
		working = false;
	}

	onMount(() => {
		void request('status');
		const timer = setInterval(() => {
			if (!confirm && (offline || info?.busy || info?.installed !== release)) void request('status');
		}, 1500);
		const refresh = setInterval(() => {
			if (!confirm && !info?.busy) void request('status');
		}, 30000);
		return () => { clearInterval(timer); clearInterval(refresh); };
	});
</script>

{#if info}
	<div class="card">
		<div class="row"><strong>{words.installed}</strong><code title={info.installed}>{info.version} · {info.installed.slice(0, 9)}</code></div>
		<div class="row"><span>{words.updated}</span><span>{date(info.updated)}</span></div>
		<div class="row"><span>{words.checked}</span><span>{date(info.checked)}</span></div>
	</div>
	<div class="card">
		<label><input type="checkbox" checked={info.automatic} disabled={locked || !!confirm} onchange={() => request('automatic')} />{words.auto}</label>
		<p>{words.interval}</p>
	</div>
	{#if info.busy}
		<p role="status">{words.activity[info.busy]}</p>
	{:else if !offline}
		{#if info.error}<p class="warning" role="alert">{words.errors[info.error]}</p>{/if}
		{#if info.latest && !info.error}<p role="status">{newer ? words.available(info.latest.slice(0, 9)) : words.current}</p>{/if}
		{#if initial !== info.installed}<button class="primary" onclick={() => location.reload()}>{words.reload}</button>{/if}
	{/if}
	{#if confirm}
		<p>{words.restart} {confirm === 'rollback' ? words.pause : ''}</p>
		<div class="actions">
			<button onclick={() => confirm = ''}>{words.cancel}</button>
			<button class="primary" disabled={locked} onclick={() => confirm && request(confirm)}>{confirm === 'rollback' ? words.back : words.confirm}</button>
		</div>
	{:else}
		<div class="actions">
			<button disabled={locked} onclick={() => request('check')}>{words.check}</button>
			<button class="primary" disabled={locked || !newer} onclick={() => confirm = 'update'}>{words.update}</button>
		</div>
		{#if info.previous}
			<div class="row previous"><span>{words.previous} · <code>{info.previous.slice(0,9)}</code></span>
				<button disabled={locked} onclick={() => confirm = 'rollback'}>{words.rollback}</button>
			</div>
		{/if}
	{/if}
{/if}
{#if offline}<p role="alert" class="warning">{words.unavailable}</p>{/if}

<style>
	.card { padding: 14px 16px; }
	.row, .actions, label { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; font-size: 13px; }
	.row { justify-content: space-between; }
	.row + .row { margin-top: 10px; }
	.row span, p { font-size: 12.5px; line-height: 1.5; color: var(--ink-soft); }
	code { font: 12px/1.5 var(--mono); }
	label { font-weight: 600; }
	.card p { margin: 5px 0 0; }
	.actions { margin-top: 14px; }
	.previous { margin-top: 16px; border-top: 1px solid var(--rule); padding-top: 14px; }
	.warning { padding: 10px; border-radius: 8px; color: var(--state-incomplete); background: var(--state-incomplete-wash); }
	button { padding: 8px 12px; border-radius: 8px; font: inherit; font-size: 13px; cursor: pointer; background: var(--sheet); color: var(--ink); border: 1px solid var(--rule); }
	button.primary { color: var(--sheet); background: var(--ink); }
	button:disabled { opacity: .5; cursor: default; }
</style>
