// A variant's look, as quilt.toml sets it and the page draws it: a colour of `COLOURS`, highlight, underline or strike, and a line's thickness; and the plain look of a comment or a suggestion that names no variant, or one the quilt no longer has. theme.css draws a mark from `vars` and its `look-` class.

/** The colours a look takes, each a pair of theme.css tokens: `--ann-<colour>` for its line and `--ann-<colour>-band` for its band. */
export const COLOURS = ['yellow', 'orange', 'red', 'pink', 'purple', 'blue', 'green', 'grey'] as const;
export type Colour = (typeof COLOURS)[number];
export const STYLES = ['highlight', 'underline', 'strike'] as const;
export type Style = (typeof STYLES)[number];
/** A line's thicknesses, in pixels; a highlight draws none. */
export const THICKNESSES = [1, 2, 3, 4] as const;

export type Kind = 'comment' | 'suggestion';
export type Look = { colour: Colour; style: Style; thickness: number };
/** A variant as `quilt.toml` holds it (`loom.quiltfile`): its id, which an annotation names and a rename keeps, its name, the kind it marks, its look and the line telling agents when to use it. */
export type Variant = Look & { id: string; name: string; kind: Kind; when: string };

/** The look of an annotation that names no variant, or one the quilt no longer has. */
export const PLAIN: Record<Kind, Look> = {
	comment: { colour: 'yellow', style: 'highlight', thickness: 2 },
	suggestion: { colour: 'orange', style: 'underline', thickness: 2 }
};

/** The variant `id` of `kind` among `variants`; undefined where the quilt has none such. */
export function variantOf(kind: Kind, id: string | undefined, variants: Variant[]): Variant | undefined {
	return id ? variants.find((v) => v.id === id && v.kind === kind) : undefined;
}

/** What an annotation of `kind` naming variant `id` is drawn in: that variant's look, else `PLAIN`'s. */
export function lookOf(kind: Kind, id: string | undefined, variants: Variant[]): Look {
	const v = variantOf(kind, id, variants);
	return v ? { colour: v.colour, style: v.style, thickness: v.thickness } : PLAIN[kind];
}

/** A look as the inline variables theme.css draws a mark and a sample from. */
export function vars(look: Look): string {
	return `--line: var(--ann-${look.colour}); --band: var(--ann-${look.colour}-band); --bar: ${look.thickness}px`;
}
