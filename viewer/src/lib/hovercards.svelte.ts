// Hover cards, v0.1's: one at a time, shown once the pointer has rested on its owner a moment, gone as soon as it leaves; `HoverCard.svelte` draws it. Focus shows it as a hover does, and its words are the owner's description, so a screen reader hears them at once.

/** How long the pointer rests on its owner before the card shows. */
export const HOVER_DELAY = 600;
/** A card's width in pixels, which `HoverCard.svelte` draws it at; one under an owner near the window's right edge is kept inside it. */
export const WIDTH = 300;

/** Under the owner (the view names in the open column, the reader's bar), or beside the column at the owner's height (the folded strip). */
export type Placement = 'below' | 'beside';

class HoverCards {
	shown = $state<{ text: string; left: number; top: number } | null>(null);
	#timer: ReturnType<typeof setTimeout> | null = null;

	arm(owner: HTMLElement, text: string, place: Placement): void {
		this.disarm();
		this.#timer = setTimeout(() => {
			this.#timer = null;
			const r = owner.getBoundingClientRect();
			const column = owner.closest('.column')?.getBoundingClientRect();
			this.shown =
				place === 'below'
					? { text, left: Math.max(8, Math.min(r.left - 8, window.innerWidth - WIDTH - 8)), top: r.bottom + 6 }
					: { text, left: (column?.right ?? r.right) + 8, top: Math.max(8, r.top - 8) };
		}, HOVER_DELAY);
	}

	disarm(): void {
		if (this.#timer) clearTimeout(this.#timer);
		this.#timer = null;
		this.shown = null;
	}
}

export const hovercards = new HoverCards();

/** `use:hovercard={{ text, place }}`: the element's hover card. */
export function hovercard(node: HTMLElement, params: { text: string; place?: Placement }) {
	let current = params;
	node.setAttribute('aria-description', params.text);
	const arm = () => hovercards.arm(node, current.text, current.place ?? 'below');
	const disarm = () => hovercards.disarm();
	const events = [
		['pointerenter', arm],
		['focus', arm],
		['pointerleave', disarm],
		['blur', disarm],
		['click', disarm]
	] as const;
	for (const [name, fn] of events) node.addEventListener(name, fn);
	return {
		update(next: { text: string; place?: Placement }) {
			current = next;
			node.setAttribute('aria-description', next.text);
		},
		destroy() {
			for (const [name, fn] of events) node.removeEventListener(name, fn);
			disarm();
		}
	};
}
