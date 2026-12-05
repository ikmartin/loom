<script lang="ts">
	// Settings › Library: whether loom fetches a work's TeX source from arXiv to digest it, on until the person turns it off; `loom serve` reads it at each fetch.
	import { mine } from '../mine.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Toggle from './Toggle.svelte';
</script>

<div class="card">
	<Row name={words.fetch} what={words.fetchWhat}><Toggle label={words.fetch} hint={words.fetchHint(mine.settings.library.fetch)} checked={mine.settings.library.fetch} set={(on) => mine.set('library', 'fetch', on)} /></Row>
</div>
