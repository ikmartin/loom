<script lang="ts">
	// Settings › Variants: the variants a comment or a suggestion may carry, a card for each kind, each variant its name drawn in its look as the sample, its colour, its style and its line's thickness, and the line telling agents when to use it; each change written at once, a name or a line once the field is left. Add puts a variant of that kind at the card's foot with the cursor in its name, written once it is named, kept on this page alone until then, a name refused kept in its field; × removes one, what carried it then drawn in the plain look, and its row holds its place until the page is left, saying so, with Undo where × was. Why a change was not written is said on a line kept for it at the card's foot, so nothing above it moves.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { COLOURS, STYLES, THICKNESSES, vars, type Kind, type Variant } from '../looks';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	const all = $derived(shared.settings.variants);
	/** Why the last change to each kind's variants was not written; '' while there is nothing to say. */
	let why = $state<Record<Kind, string>>({ comment: '', suggestion: '' });
	/** The variant just added and not yet written, which nothing holds but this page; its id is '' until loom gives it one from its name. */
	let draft = $state<Variant | null>(null);
	/** Each variant removed since the page opened, with the ids of the one of its kind after it then, before which its row holds its place, and of the one after it in the file, before which Undo puts it back. */
	let removed = $state<{ v: Variant; before: string | null; next: string | null }[]>([]);

	async function change(kind: Kind, list: Variant[]): Promise<string> {
		const said = await shared.variants(list);
		why = { ...why, [kind]: said };
		return said;
	}

	/** Change `v` at once; the draft is written once it has a name and stays, its name kept, where that is refused, and is dropped where its name is left empty. */
	async function set(v: Variant, field: Partial<Variant>): Promise<void> {
		if (v !== draft) return void (await change(v.kind, all.map((x) => (x.id === v.id ? { ...x, ...field } : x))));
		const made = { ...v, ...field };
		draft = made;
		if (field.name === undefined) return;
		if (!made.name) draft = null;
		else if (!(await change(v.kind, [...all, made]))) draft = null;
	}

	function remove(v: Variant): void {
		const kin = all.filter((x) => x.kind === v.kind);
		const next = all[all.findIndex((x) => x.id === v.id) + 1]?.id ?? null;
		removed = [...removed, { v, before: kin[kin.findIndex((x) => x.id === v.id) + 1]?.id ?? null, next }];
		void change(v.kind, all.filter((x) => x.id !== v.id));
	}

	/** Give a removed variant back, with its id, where it stood. */
	function restore(v: Variant): void {
		const gone = removed.find((r) => r.v === v);
		removed = removed.filter((r) => r.v !== v);
		const found = all.findIndex((x) => x.id === gone?.next);
		const at = found < 0 ? all.findIndex((x) => x.id === gone?.before) : found;
		void change(v.kind, at < 0 ? [...all, v] : [...all.slice(0, at), v, ...all.slice(at)]);
	}

	/** A kind's rows: its variants as written (one being written shows as the draft), each removed one where it stood, and the draft last. */
	function rows(kind: Kind): { v: Variant; gone: boolean }[] {
		const out = all.filter((v) => v.kind === kind && v.id).map((v) => ({ v, gone: false }));
		for (const r of [...removed].reverse().filter((r) => r.v.kind === kind && !all.some((x) => x.id === r.v.id))) {
			const at = out.findIndex((x) => x.v.id === r.before);
			out.splice(at < 0 ? out.length : at, 0, { v: r.v, gone: true });
		}
		return draft?.kind === kind ? [...out, { v: draft, gone: false }] : out;
	}

	function add(kind: Kind): void {
		const look = { colour: COLOURS[(all.length + 4) % COLOURS.length], style: kind === 'comment' ? 'highlight' : 'underline', thickness: 2 } as const;
		draft = { id: '', name: '', kind, ...look, when: '' };
	}

	/** Put the cursor in the draft's name as it shows. */
	function focus(el: HTMLInputElement, v: Variant): void {
		if (v === draft) el.focus();
	}
</script>

{#each ['comment', 'suggestion'] as const as kind (kind)}
	<div class="card" aria-label={words.variants.kinds[kind]} role="group">
		<Row name={words.variants.kinds[kind]} what={words.variants.what[kind]} />
		{#each rows(kind) as { v, gone } (gone ? `gone:${v.id}` : v.id)}
			<div class="variant" class:gone data-variant={gone ? undefined : v.id}>
				<div class="top">
					<span class="look-sample look-{v.style}" style={vars(v)}>{v.name || words.variants.untitled(kind)}</span>
					{#if gone}
						<span class="said" role="status">{words.variants.removed}</span>
						<button class="act undo" use:hovercard={{ text: words.variants.undoHint, delay: QUICK }} onclick={() => restore(v)}>{words.variants.undo}</button>
					{:else}
						<input class="text" aria-label={words.variants.name} placeholder={words.variants.namePlaceholder} value={v.name} spellcheck="false" use:focus={v} use:hovercard={{ text: words.variants.nameHint, delay: QUICK }} onchange={(e) => e.currentTarget.value.trim() !== v.name && void set(v, { name: e.currentTarget.value.trim() })} onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
						<button class="icon-button" aria-label={words.variants.remove(v.name)} use:hovercard={{ text: words.variants.removeHint(kind), delay: QUICK }} onclick={() => (v === draft ? (draft = null) : remove(v))}>×</button>
					{/if}
				</div>
				<div class="look" inert={gone}>
					<div class="swatches" role="radiogroup" aria-label={words.variants.colour}>
						{#each COLOURS as c (c)}
							<button role="radio" aria-checked={v.colour === c} aria-label={words.variants.colours[c]} style={vars({ colour: c, style: 'highlight', thickness: 2 })} use:hovercard={{ text: words.variants.colours[c], delay: QUICK }} onclick={() => v.colour !== c && void set(v, { colour: c })}><span></span></button>
						{/each}
					</div>
					<Seg label={words.variants.style} options={Object.fromEntries(STYLES.map((s) => [s, words.variants.styles[s]]))} current={v.style} pick={(s) => s !== v.style && void set(v, { style: s as Variant['style'] })} />
					<Seg label={words.variants.thickness} options={Object.fromEntries(THICKNESSES.map((t) => [String(t), [String(t), words.variants.thick(t)]]))} current={String(v.thickness)} dim={v.style === 'highlight'} pick={(t) => v.style !== 'highlight' && Number(t) !== v.thickness && void set(v, { thickness: Number(t) })} />
				</div>
				<input class="text when" inert={gone} aria-label={words.variants.when} placeholder={words.variants.whenPlaceholder} value={v.when} use:hovercard={{ text: words.variants.whenHint, delay: QUICK }} onchange={(e) => e.currentTarget.value.trim() !== v.when && void set(v, { when: e.currentTarget.value.trim() })} onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
			</div>
		{:else}
			<p class="none">{words.variants.none(kind)}</p>
		{/each}
		<div class="foot">
			<button class="act" use:hovercard={{ text: words.variants.addHint(kind), delay: QUICK }} onclick={() => void add(kind)}>{words.variants.add}</button>
			<p class="why" role="status">{why[kind]}</p>
		</div>
	</div>
{/each}

<style>
	.variant,
	.none,
	.foot {
		padding: 12px 16px;
		border-top: 1px solid var(--rule);
	}
	.none {
		margin: 3px 0 0;
		font-size: 12.5px;
		line-height: 1.45;
		color: var(--ink-soft);
	}
	.top,
	.foot {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 8px 12px;
	}
	.top .look-sample {
		min-width: 6rem;
		font-size: 14px;
	}
	.top input {
		flex: 1;
		min-width: 8rem;
	}
	.top {
		min-height: 34px;
	}
	.top .icon-button {
		margin-left: auto;
		font-size: 17px;
		line-height: 1;
	}
	/* a variant removed holds its row, faint, saying so, with Undo where its × was */
	.gone .said {
		flex: 1;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
	.gone .look,
	.gone input.when,
	.gone .look-sample {
		opacity: 0.35;
	}
	/* the colours on a line of their own, the style and the thickness beneath */
	.look {
		display: flex;
		flex-wrap: wrap;
		gap: 6px 12px;
		margin-top: 8px;
	}
	/* each colour a 14px dot on a 28px target, the chosen one ringed */
	.swatches {
		display: flex;
		flex-basis: 100%;
		margin-left: -6px;
	}
	.swatches button {
		display: grid;
		place-items: center;
		width: 28px;
		height: 28px;
		padding: 0;
		background: none;
		border: 0;
		border-radius: 50%;
		cursor: pointer;
	}
	.swatches span {
		width: 14px;
		height: 14px;
		border-radius: 50%;
		background: var(--band);
		box-shadow: inset 0 0 0 1.5px var(--line);
	}
	.swatches button[aria-checked='true'] {
		box-shadow: inset 0 0 0 1.5px var(--ink-soft);
	}
	.swatches button:focus-visible {
		outline: 2px solid var(--link);
	}
	.variant input.text.when {
		width: 100%;
		margin-top: 8px;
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
	/* a line kept for why a change was not written */
	.why {
		flex: 1;
		min-height: 18px;
		margin: 0;
		font-size: 12.5px;
		line-height: 18px;
		color: var(--state-incomplete);
	}
</style>
