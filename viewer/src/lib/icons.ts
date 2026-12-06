// The drawings `Icon.svelte` and the margin's glyphs share: one 24-point grid, one stroke, so a glyph drawn outside a component matches the controls.

/** The stroke every drawing is made with. */
export const STROKE = { fill: 'none', stroke: 'currentColor', 'stroke-width': '1.75', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' } as const;
/** A page with its top right corner cut: the review copy's outline, and the notes' page. */
export const PAGE = 'M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7z';
/** The mark of the person's notes on a result: the page with its corner folded. */
export const NOTES = [PAGE, 'M15 2v5h5'];

/** `paths` as an SVG's markup in the shared stroke, for a glyph made outside a component (`pdf.ts`), sized by its element's type. */
export const markup = (paths: string[]) =>
	`<svg viewBox="0 0 24 24" ${Object.entries(STROKE)
		.map(([k, v]) => `${k}="${v}"`)
		.join(' ')} aria-hidden="true" focusable="false">${paths.map((d) => `<path d="${d}"/>`).join('')}</svg>`;
