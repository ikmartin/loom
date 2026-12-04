<script lang="ts">
	// Settings › Appearance, with v0.1's Reading in it: the theme and whether the PDF's pages turn dark under it, the switch faint while the theme shows light; then rendered text's face, size and width, for Markdown and Org pages and the cards over the page, with a sentence set as that text is.
	import { mine, type Face, type Size, type Theme, type Width } from '../mine.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';
	import Toggle from './Toggle.svelte';

	const a = $derived(mine.settings.appearance);
</script>

<div class="card">
	<Row name={words.theme} what={words.themeWhat}><Seg label={words.theme} options={words.themes} current={a.theme} pick={(v) => mine.set('appearance', 'theme', v as Theme)} /></Row>
	<Row name={words.darkPages} what={mine.dark ? words.darkPagesWhat : `${words.darkPagesWhat} ${words.darkPagesIdle}`}>
		<Toggle label={words.darkPages} hint={words.darkPagesHint(a.dark_pages)} checked={a.dark_pages} dim={!mine.dark} set={(on) => mine.set('appearance', 'dark_pages', on)} />
	</Row>
</div>
<div class="card">
	<Row name={words.typeface} what={words.typefaceWhat}><Seg label={words.typeface} options={words.typefaces} current={a.typeface} pick={(v) => mine.set('appearance', 'typeface', v as Face)} /></Row>
	<Row name={words.size} what={words.sizeWhat}><Seg label={words.size} options={words.sizes} current={a.size} pick={(v) => mine.set('appearance', 'size', v as Size)} /></Row>
	<Row name={words.width} what={words.widthWhat}><Seg label={words.width} options={words.widths} current={a.width} pick={(v) => mine.set('appearance', 'width', v as Width)} /></Row>
	<p class="sample" role="note" aria-label={words.sampleLabel}>{words.sample}</p>
</div>

<style>
	.sample {
		margin: 0;
		padding: 12px 16px 14px;
		font: var(--text-size) / 1.5 var(--text-face);
		border-top: 1px solid var(--rule);
		background: var(--paper);
		border-radius: 0 0 12px 12px;
	}
</style>
