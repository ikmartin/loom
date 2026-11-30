<script lang="ts">
	// A moved file or folder, open: how loom found it, every link following it rewrites by file, the annotations drawn on the file again, the box that points New note at the new folder where it named the old, and the lines naming the old place in words, which loom leaves. `Update all` follows it in one act, offered back by the column's message's undo; `Locate…` asks the system's file dialog where it is, and one file placed gives the move its siblings follow. A path loom found by name in several places offers each place, and `Locate…`.
	import { said } from '$lib/library/said';
	import * as api from '$lib/library/api';
	import { library as gen } from '$lib/library/gen.svelte';
	import { Read } from '$lib/library/read.svelte';
	import type { MovedBody, MovedRow, ReviewBody } from '$lib/library/types';
	import { landed } from '$lib/manifest/updating.svelte';
	import { message, type Undone } from '$lib/shell/message.svelte';
	import { review as words } from '$lib/words/review';
	import { capabilities, write, type WriteResult } from '$lib/write';

	type Plan = MovedRow & { body: MovedBody };

	let { row }: { row: MovedRow } = $props();
	const read = new Read<ReviewBody>();
	/** A move the person chose, by a place offered or Locate…, shown in place of the row's own. */
	let chosen = $state<Plan | null>(null);
	let notes = $state(true);
	let busy = $state(false);

	$effect(() => {
		const id = row.row;
		void gen.gen;
		void read.load(id, (s) => api.reviewRow(id, s));
	});

	const move = $derived<MovedRow | null>(chosen ?? (row.new === null ? null : row));
	const body = $derived<MovedBody | null>(chosen ? chosen.body : ((read.value?.body as MovedBody | undefined) ?? null));
	const why = (e?: { code: string; message: string }) => (e ? (words.moved.why[e.code] ?? said(e)) : said({ code: 'failed', message: '' }));

	/** Asks loom to read the quilt again after a write, so the list and the column draw what is there now. */
	async function fresh(): Promise<void> {
		await landed();
		gen.heard(gen.gen + 1);
	}

	async function planned(answer: WriteResult & { move?: Plan; cancelled?: boolean }): Promise<void> {
		if (!answer.ok) message.post(why(answer.error));
		else if (answer.move) chosen = answer.move;
	}

	async function choose(path: string): Promise<void> {
		busy = true;
		await planned(await write('move-plan', { old: row.old, new: path }));
		busy = false;
	}

	async function locate(): Promise<void> {
		busy = true;
		await planned(await write('move-locate', { old: row.old }));
		busy = false;
	}

	/** Puts back the move `act`, in the quilt it was followed in, which loom refuses in any other. */
	async function undo(act: string, quilt: string | undefined): Promise<Undone> {
		const done = await write('move-undo', { act, quilt });
		if (done.ok) {
			await fresh();
			message.post(words.moved.undone);
			return;
		}
		return { ok: false, error: { code: done.error?.code ?? 'failed', message: why(done.error) } };
	}

	async function apply(): Promise<void> {
		if (!move?.new) return;
		busy = true;
		const quilt = (await capabilities())?.quilt;
		const done: WriteResult & { act?: string; links?: number; files?: number; records?: number; notes?: boolean } = await write('move-apply', { old: move.old, new: move.new, notes: move.notes && notes });
		busy = false;
		if (!done.ok || !done.act) {
			message.post(why(done.error));
			return;
		}
		const act = done.act;
		message.post(words.moved.done(done.links ?? 0, done.files ?? 0, done.records ?? 0, !!done.notes), () => undo(act, quilt));
		chosen = null;
		await fresh();
	}
</script>

{#if move && body}
	{#if move.how}<p class="note">{words.moved.how[move.how]}</p>{/if}
	{#if move.links}
		<p class="crop-cap">{words.moved.linksHead(move.links, move.files)}</p>
		<ul class="moved-files folded" data-testid="moved-files">
			{#each body.files as f (f.path)}
				<li>
					<details>
						<summary>{f.path} · {words.moved.fileLinks(f.links.length)}</summary>
						<ul>{#each f.links as l, i (i)}<li class="moved-link">{words.moved.link(l.line, l.from, l.to)}</li>{/each}</ul>
					</details>
				</li>
			{/each}
		</ul>
	{/if}
	{#if move.records}
		<p class="crop-cap">{words.moved.recordsHead(move.records)}</p>
		<ul class="moved-files">{#each body.records as r (r.path)}<li>{words.moved.recordsOn(r.path, r.count)}</li>{/each}</ul>
	{/if}
	{#if move.notes}
		<label class="moved-notes" title={words.moved.notesHover(move.old)}><input type="checkbox" bind:checked={notes} data-testid="moved-notes" /> {words.moved.notes(move.new ?? '')}</label>
	{/if}
	{#if body.mentions.length}
		<p class="crop-cap">{words.moved.mentionsHead(body.mentions.length)}</p>
		<ul class="moved-files">{#each body.mentions as m, i (i)}<li><span class="moved-where">{words.moved.mention(m.path, m.line)}</span> {m.text}</li>{/each}</ul>
	{/if}
	<div class="answers">
		<button type="button" class="btn primary" disabled={busy} onclick={apply} data-testid="moved-apply">{busy ? words.moved.applying : words.moved.apply}</button>
		<button type="button" class="btn" disabled={busy} title={words.moved.locateHover} onclick={locate} data-testid="moved-locate">{words.moved.locate}</button>
	</div>
{:else if row.new === null}
	<p class="crop-cap">{words.moved.candidatesHead(row.candidates.length)}</p>
	<ul class="moved-files">
		{#each row.candidates as c (c)}
			<li>{c} <button type="button" class="linkish" disabled={busy} onclick={() => choose(c)}>{words.moved.choose}</button></li>
		{/each}
	</ul>
	<div class="answers">
		<button type="button" class="btn" disabled={busy} title={words.moved.locateHover} onclick={locate} data-testid="moved-locate">{words.moved.locate}</button>
	</div>
{/if}

<style>
	.moved-files {
		margin: 0 0 10px;
		padding-left: 18px;
		font-size: 12px;
	}
	.moved-files.folded {
		list-style: none;
		padding-left: 4px;
	}
	.moved-files summary {
		cursor: pointer;
	}
	.moved-link,
	.moved-where {
		color: var(--ink-faint);
	}
	.moved-notes {
		display: block;
		margin: 0 0 10px;
		font-size: 12px;
	}
</style>
