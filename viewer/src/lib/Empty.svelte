<script lang="ts">
	// A view with nothing in it yet (the Library, the Web): its name, what it will hold, and that this version of loom does not have it.
	import { frame as words, type View } from './words/frame';

	let { view }: { view: Exclude<View, 'docs' | 'review'> } = $props();
</script>

<section class="empty" aria-label={words.views[view].name}>
	<h1>{words.views[view].name}</h1>
	<p>{words.empty[view]}</p>
	<p class="later">{words.empty.later}</p>
</section>

<style>
	.empty {
		max-width: 30rem;
		margin: 18vh auto 0;
		padding: 0 var(--gap-wide);
		color: var(--ink-soft);
		font-size: 14px;
		line-height: 1.55;
	}
	h1 {
		margin: 0 0 var(--gap-tight);
		font-size: 15px;
		font-weight: 500;
		color: var(--ink);
	}
	p {
		margin: 0 0 var(--gap-tight);
	}
	.later {
		color: var(--ink-faint);
		font-size: 13px;
	}
</style>
