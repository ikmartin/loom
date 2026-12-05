<script lang="ts">
	// Settings › Variants: the variants a comment or a suggestion may carry, a card for each kind, each variant its name drawn in its look as the sample, its colour, its style and its line's thickness, and the line telling agents when to use it; each change written at once, a name or a line once the field is left. Add makes one of that kind and puts the cursor in its name; × removes one, and what carried it is drawn in the plain look. Why a change was not written is said on a line kept for it at the card's foot, so nothing above it moves.
	import { hovercard, QUICK } from '../hovercards.svelte';
	import { COLOURS, STYLES, THICKNESSES, vars, type Kind, type Variant } from '../looks';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	const all = $derived(shared.settings.variants);
	/** Why the last change to each kind's variants was not written; '' while there is nothing to say. */
	let why = $state<Record<Kind, string>>({ comment: '', suggestion: '' });
	/** The name of the variant just added, whose field takes the cursor once it shows. */
	let named: string | null = null;

	async function change(kind: Kind, list: Variant[]): Promise<void> {
		why = { ...why, [kind]: await shared.variants(list) };
	}

	const set = (v: Variant, field: Partial<Variant>) => change(v.kind, all.map((x) => (x.id === v.id ? { ...x, ...field } : x)));

	async function add(kind: Kind): Promise<void> {
		const taken = new Set(all.map((v) => v.name.toLowerCase()));
		let name = words.variants.untitled(kind);
		for (let n = 2; taken.has(name.toLowerCase()); n++) name = `${words.variants.untitled(kind)} ${n}`;
		const look = { colour: COLOURS[all.length % COLOURS.length], style: kind === 'comment' ? 'highlight' : 'underline', thickness: 2 } as const;
		named = name;
		await change(kind, [...all, { id: '', name, kind, ...look, when: '' }]);
	}

	/** Put the cursor in the name of the variant just added, once it shows. */
	function focus(el: HTMLInputElement, v: Variant): void {
		if (v.id && v.name === named) {
			el.focus();
			el.select();
			named = null;
		}
	}
</script>

{#each ['comment', 'suggestion'] as const as kind (kind)}
	<div class="card" aria-label={words.variants.kinds[kind]} role="group">
		<Row name={words.variants.kinds[kind]} what={words.variants.what[kind]} />
		{#each all.filter((v) => v.kind === kind) as v (v.id)}
			<div class="variant" data-variant={v.id}>
				<div class="top">
					<span class="look-sample look-{v.style}" style={vars(v)}>{v.name}</span>
					<input class="text" aria-label={words.variants.name} value={v.name} spellcheck="false" use:focus={v} use:hovercard={{ text: words.variants.nameHint, delay: QUICK }} onchange={(e) => e.currentTarget.value.trim() !== v.name && void set(v, { name: e.currentTarget.value.trim() })} onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
					<button class="icon-button" aria-label={words.variants.remove(v.name)} use:hovercard={{ text: words.variants.removeHint(kind), delay: QUICK }} onclick={() => void change(kind, all.filter((x) => x.id !== v.id))}>×</button>
				</div>
				<div class="look">
					<div class="swatches" role="radiogroup" aria-label={words.variants.colour}>
						{#each COLOURS as c (c)}
							<button role="radio" aria-checked={v.colour === c} aria-label={words.variants.colours[c]} style={vars({ colour: c, style: 'highlight', thickness: 2 })} use:hovercard={{ text: words.variants.colours[c], delay: QUICK }} onclick={() => v.colour !== c && void set(v, { colour: c })}><span></span></button>
						{/each}
					</div>
					<Seg label={words.variants.style} options={Object.fromEntries(STYLES.map((s) => [s, words.variants.styles[s]]))} current={v.style} pick={(s) => s !== v.style && void set(v, { style: s as Variant['style'] })} />
					<Seg label={words.variants.thickness} options={Object.fromEntries(THICKNESSES.map((t) => [String(t), [String(t), words.variants.thick(t)]]))} current={String(v.thickness)} dim={v.style === 'highlight'} pick={(t) => v.style !== 'highlight' && Number(t) !== v.thickness && void set(v, { thickness: Number(t) })} />
				</div>
				<input class="text when" aria-label={words.variants.when} placeholder={words.variants.whenPlaceholder} value={v.when} use:hovercard={{ text: words.variants.whenHint, delay: QUICK }} onchange={(e) => e.currentTarget.value.trim() !== v.when && void set(v, { when: e.currentTarget.value.trim() })} onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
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
	.look,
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
	.top .icon-button {
		margin-left: auto;
		font-size: 17px;
		line-height: 1;
	}
	.look {
		margin-top: 8px;
	}
	/* each colour a 14px dot on a 28px target, the chosen one ringed */
	.swatches {
		display: inline-flex;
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
	input.when {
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
