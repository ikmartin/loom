<script lang="ts">
	// The viewer's glyphs, v0.1's set: line icons on one 24-point grid at one stroke, drawn at 16 pixels inside a 28-pixel target, so they sit evenly where a font's marks would not.
	let { name, size = 16 }: { name: 'gear' | 'left' | 'right' | 'minus' | 'plus' | 'fit' | 'eye' | 'eye-off' | 'note' | 'pen' | 'copy' | 'beside' | 'more'; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
	{#if name === 'gear'}
		<path d="M10.40 5.08L10.66 2.49L13.34 2.49L13.60 5.08A7.1 7.1 0 0 1 15.76 5.98L17.78 4.33L19.67 6.22L18.02 8.24A7.1 7.1 0 0 1 18.92 10.40L21.51 10.66L21.51 13.34L18.92 13.60A7.1 7.1 0 0 1 18.02 15.76L19.67 17.78L17.78 19.67L15.76 18.02A7.1 7.1 0 0 1 13.60 18.92L13.34 21.51L10.66 21.51L10.40 18.92A7.1 7.1 0 0 1 8.24 18.02L6.22 19.67L4.33 17.78L5.98 15.76A7.1 7.1 0 0 1 5.08 13.60L2.49 13.34L2.49 10.66L5.08 10.40A7.1 7.1 0 0 1 5.98 8.24L4.33 6.22L6.22 4.33L8.24 5.98A7.1 7.1 0 0 1 10.40 5.08Z" />
		<circle cx="12" cy="12" r="3" />
	{:else if name === 'left'}
		<path d="m15 18-6-6 6-6" />
	{:else if name === 'right'}
		<path d="m9 18 6-6-6-6" />
	{:else if name === 'minus'}
		<path d="M5 12h14" />
	{:else if name === 'plus'}
		<path d="M5 12h14M12 5v14" />
	{:else if name === 'fit'}
		<path d="M3 5v14M21 5v14M7 12h10m-8-3-3 3 3 3m6-6 3 3-3 3" />
	{:else if name === 'eye'}
		<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
		<circle cx="12" cy="12" r="3" />
	{:else if name === 'eye-off'}
		<path d="M10.7 5.1A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-2.2 3.1M6.6 6.6C3.7 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2M3 3l18 18" />
	{:else if name === 'note'}
		<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
	{:else if name === 'pen'}
		<path d="M21.2 6.8a2.8 2.8 0 0 0-4-4L3.8 16.2 3 21l4.8-.8z" />
		<path d="m15 5 4 4" />
	{:else if name === 'copy'}
		<!-- the review copy: a page with its changes, one added and one taken out -->
		<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7z" />
		<path d="M9 10h6M12 7v6M9 17h6" />
	{:else if name === 'beside'}
		<rect x="3" y="4" width="7.5" height="16" rx="1.5" />
		<rect x="13.5" y="4" width="7.5" height="16" rx="1.5" />
	{:else}
		<circle cx="5" cy="12" r="1" />
		<circle cx="12" cy="12" r="1" />
		<circle cx="19" cy="12" r="1" />
	{/if}
</svg>
