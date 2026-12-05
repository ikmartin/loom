// Hover cards, v0.1's: one at a time, shown once the pointer has rested on its owner a moment, gone as soon as it leaves; `HoverCard.svelte` draws it. Once one has shown, the next owner the pointer reaches within `WARM` shows its card at once, so a row of controls is read by sweeping across it. Focus shows it as a hover does, and its words are the owner's description, so a screen reader hears them at once.

/** How long the pointer rests on an owner before its card shows, unless the owner gives its own; the reader's bar gives `QUICK`. */
export const HOVER_DELAY = 600;
export const QUICK = 250;
/** Milliseconds after a card goes in which the next owner's shows at once. */
export const WARM = 500;
/** A card's width in pixels, which `HoverCard.svelte` draws it at; one under an owner near the window's right edge is kept inside it. */
export const WIDTH = 300;

/** Under the owner (the view names in the open column, the reader's bar), over it (a card's buttons where the card stands above its words, so the hover card leaves them clear), or beside the column at the owner's height (the folded strip). */
export type Placement = 'below' | 'above' | 'beside';

class HoverCards {
	/** The card on screen: its words, and its left and top, or its foot where it stands `up`, over its owner. */
	shown = $state<{ text: string; left: number; top: number; up?: boolean } | null>(null);
	#owner: HTMLElement | null = null;
	#timer: ReturnType<typeof setTimeout> | null = null;
	#warm = 0;

	arm(owner: HTMLElement, text: string, place: Placement, delay = HOVER_DELAY): void {
		this.disarm();
		this.#owner = owner;
		this.#timer = setTimeout(
			() => {
				this.#timer = null;
				if (!owner.isConnected) return;
				const r = owner.getBoundingClientRect();
				const column = owner.closest('.column')?.getBoundingClientRect();
				const left = Math.max(8, Math.min(r.left - 8, window.innerWidth - WIDTH - 8));
				this.shown =
					place === 'below'
						? { text, left, top: r.bottom + 6 }
						: place === 'above'
							? { text, left, top: r.top - 6, up: true }
							: { text, left: (column?.right ?? r.right) + 8, top: Math.max(8, r.top - 8) };
			},
			Date.now() < this.#warm ? 0 : delay
		);
	}

	disarm(): void {
		if (this.#timer) clearTimeout(this.#timer);
		this.#timer = null;
		this.#owner = null;
		if (this.shown) {
			this.#warm = Date.now() + WARM;
			this.shown = null;
		}
	}

	/** Take the card down where `owner` is the one showing it or about to, so an owner the pointer leaves never takes down another's, as a control does that a window opening over it leaves. */
	leave(owner: HTMLElement): void {
		if (this.#owner === owner) this.disarm();
	}

	/** `leave`, after the update under way, since that may be what removes the owner: as when it leaves the page, or a focused field is blurred by its window closing. */
	release(owner: HTMLElement): void {
		if (this.#owner === owner) queueMicrotask(() => this.#owner === owner && this.disarm());
	}
}

export const hovercards = new HoverCards();

/** `use:hovercard={{ text, place, delay, when }}`: the element's hover card, shown only while `when` holds where it is given, as for a title cut short. */
export function hovercard(node: HTMLElement, params: { text: string; place?: Placement; delay?: number; when?: (node: HTMLElement) => boolean }) {
	let current = params;
	node.setAttribute('aria-description', params.text);
	const arm = () => (current.when?.(node) ?? true) && hovercards.arm(node, current.text, current.place ?? 'below', current.delay);
	const disarm = () => hovercards.disarm();
	const events = [
		['pointerenter', arm],
		['focus', arm],
		['pointerleave', () => hovercards.leave(node)],
		['blur', () => hovercards.release(node)],
		['click', disarm]
	] as const;
	for (const [name, fn] of events) node.addEventListener(name, fn);
	return {
		/** New words; an owner the pointer is on shows them, as a control an act turned into another (Delete into Undo) says what it does now. */
		update(next: { text: string; place?: Placement; delay?: number; when?: (node: HTMLElement) => boolean }) {
			const changed = next.text !== current.text;
			current = next;
			node.setAttribute('aria-description', next.text);
			if (changed && node.matches(':hover')) arm();
		},
		destroy() {
			for (const [name, fn] of events) node.removeEventListener(name, fn);
			hovercards.release(node);
		}
	};
}
