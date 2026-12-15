<script lang="ts">
	// Settings › Documents: the TeX engine the quilt's documents compile with, written into `quilt.toml` at once; the row names each document whose own line names an engine, which wins over it.
	import { shared, type Engine } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import Row from './Row.svelte';
	import Seg from './Seg.svelte';

	const own = $derived(Object.entries(shared.programs).map(([path, engine]): [string, string] => [path, words.engines[engine][0]]));
</script>

<div class="card">
	<Row name={words.engine} what={[words.engineWhat, ...own.map(([path, engine]) => words.engineOwn(path, engine))].join(' ')}>
		<Seg label={words.engine} options={words.engines} current={shared.settings.tex.engine} pick={(v) => void shared.set('tex', 'engine', v as Engine)} />
	</Row>
</div>
