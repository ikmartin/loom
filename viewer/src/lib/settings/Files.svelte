<script lang="ts">
	// Settings › Files: which of the quilt's files Docs lists, LaTeX's own and the agents' config files; `loom serve` lists them as these say, at once. And the editor Open in starts for a text file (`CommandField`). Beneath, in a card of its own under a line saying so, the quilt's folders loom leaves out (`[files] ignore`), a list of patterns as Settings › Agents edits the deny.
	import { mine } from '../mine.svelte';
	import { shared } from '../quilt.svelte';
	import { settings as words } from '../words/settings';
	import CommandField from './CommandField.svelte';
	import Patterns from './Patterns.svelte';
	import Row from './Row.svelte';
	import Toggle from './Toggle.svelte';

	const f = $derived(mine.settings.files);
</script>

<div class="card">
	<Row name={words.hideAux} what={words.hideAuxWhat}><Toggle label={words.hideAux} hint={words.hideAuxHint(f.hide_aux)} checked={f.hide_aux} set={(on) => mine.set('files', 'hide_aux', on)} /></Row>
	<Row name={words.hideAgents} what={words.hideAgentsWhat}><Toggle label={words.hideAgents} hint={words.hideAgentsHint(f.hide_agent_config)} checked={f.hide_agent_config} set={(on) => mine.set('files', 'hide_agent_config', on)} /></Row>
	<CommandField name={words.editor} what={words.editorWhat} placeholder={words.editorPlaceholder} kept={f.editor} said={words.editorKept} clearHint={words.editorClearHint} set={(v) => mine.editor(v)} />
</div>
<p class="quilt">{words.ignoreQuilt}</p>
<div class="card">
	<Row name={words.ignore} what={words.ignoreWhat} stack>
		<Patterns name={words.ignore} list={shared.settings.files.ignore} send={(list) => shared.patterns('files', 'ignore', list)} label={words.ignoreLabel} placeholder={words.ignorePlaceholder} none={words.ignoreNone} remove={words.ignoreRemove} removeHint={words.ignoreRemoveHint} addHint={words.ignoreAddHint} />
	</Row>
</div>

<style>
	.quilt {
		margin: 18px 4px 8px;
		font-size: 12.5px;
		color: var(--ink-soft);
	}
</style>
