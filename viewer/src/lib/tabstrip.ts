// A strip of tabs, Docs' and the Library's: `strip` keeps the tab shown in view, holds the tabs' widths while the pointer closes several, and scrolls the strip by any wheel, since it shows no scrollbar; `reorder` drags a tab to another place in it, `theme.css` drawing the bar where it will land (`bar`), and past it where its view takes one there. Neither knows what the tabs hold.
import { hovercards } from './hovercards.svelte';

/** Pixels of the next tab left showing beside the one brought into view, which say there are more. */
const PEEK = 28;
/** Pixels the pointer moves before a press on a tab is a drag, and from the strip's ends where a drag scrolls it. */
const SLOP = 5;
const EDGE = 32;
/** How fast it scrolls there, in pixels a second. */
const RATE = 1600;
/** Milliseconds the tabs take to their new width once the pointer leaves a strip it closed tabs in. */
const SETTLE = 140;

/** The gap among tabs at `spans`, left to right, that a tab dropped at `x` lands in, from 0 before the first to their number after the last. */
export function landing(spans: { left: number; width: number }[], x: number): number {
	return spans.filter((s) => s.left + s.width / 2 < x).length;
}

/** `list` with its item at `from` moved into gap `gap`, counted among the items as they stood. */
export function moved<T>(list: T[], from: number, gap: number): T[] {
	const rest = list.filter((_, i) => i !== from);
	return [...rest.slice(0, gap > from ? gap - 1 : gap), list[from], ...rest.slice(gap > from ? gap - 1 : gap)];
}

const tabsIn = (node: HTMLElement) => [...node.querySelectorAll<HTMLElement>(':scope > .tab')];

/** The gap in the strip `node` that a tab dropped at `x` lands in (`landing`). */
export const gapAt = (node: HTMLElement, x: number): number => landing(tabsIn(node).map((t) => t.getBoundingClientRect()), x);

/** Stand the bar in gap `gap` of the strip `node`; null takes it away. */
export function bar(node: HTMLElement, gap: number | null): void {
	node.toggleAttribute('data-landing', gap !== null);
	if (gap === null) return;
	const spans = tabsIn(node).map((t) => t.getBoundingClientRect());
	const at = (gap < spans.length ? spans[gap].left : spans[gap - 1].right) - node.getBoundingClientRect().left + node.scrollLeft;
	node.style.setProperty('--landing', `${at}px`);
}

/** A tab's name as a narrow tab cuts it: what it begins with as another of `names` does, cut first, and how many characters of the rest, the word or the number where they part, tell it from them. */
export function parted(name: string, names: string[]): [string, number] {
	const shares = (n: string) => [...n].findIndex((c, i) => c !== name[i]);
	let at = Math.max(0, ...names.filter((n) => n !== name).map((n) => (shares(n) < 0 ? n.length : Math.min(shares(n), name.length))));
	while (at && /\d/.test(name[at - 1])) at--;
	return [name.slice(0, at), /^([^\p{L}\d]*[\p{L}\d]+)?/u.exec(name.slice(at))![0].length];
}

/** Where a tab under way is, by its place in its strip and the pointer's; `past`, told each move and null as the drag ends, answers whether the view takes it there, past the strip, and takes it where `dropped`. */
export type Drag = { from: number; x: number; y: number };
export type Past = (drag: Drag | null, dropped?: boolean) => boolean;

/** `use:strip={key}`: the tab shown brought into view whenever `key` or the strip's width changes. The key names the tab shown and not the others, or closing one would scroll the strip from under the pointer. A tab closed by the pointer holds the others' widths and the strip's scroll until the pointer leaves, so the next one's × comes under it; the last one closed, those left widen or scroll to bring theirs there, as far as the standard width lets them. */
export function strip(node: HTMLElement, _key: unknown) {
	let [held, closing, owed] = [false, false, false];
	const reveal = () => {
		const tab = node.querySelector('.tab.on, .tab[aria-selected="true"]')?.getBoundingClientRect();
		if (!tab) return;
		const own = node.getBoundingClientRect();
		const [before, after] = [tab.left - PEEK - own.left, tab.right + PEEK - own.right];
		if (before < 0 || after > 0) node.scrollLeft += before < 0 ? before : Math.min(after, before);
	};
	const hold = (e: MouseEvent) => {
		const tab = (e.target as Element).closest('.icon-button')?.closest<HTMLElement>('.tab');
		// a click by the keyboard or a finger has no pointer left over the strip to leave it
		if (!tab || !e.detail || (e as PointerEvent).pointerType === 'touch') return;
		const [all, at, own] = [tabsIn(node), tab.getBoundingClientRect(), node.getBoundingClientRect()];
		const last = tab === all.at(-1);
		const start = own.left + all[0].offsetLeft;
		node.style.setProperty('--held', `${last ? (at.right - start) / Math.max(1, all.length - 1) : at.width}px`);
		node.style.setProperty('--reach', `${node.scrollLeft + node.clientWidth}px`);
		node.toggleAttribute('data-held', (held = closing = true));
		requestAnimationFrame(() => {
			closing = false;
			const end = last && tabsIn(node).at(-1)?.getBoundingClientRect().right;
			if (end) node.scrollLeft += end - at.right;
		});
	};
	const settle = () => {
		if (!held) return;
		const width = () => tabsIn(node)[0]?.getBoundingClientRect().width;
		const [was, left] = [width(), node.scrollLeft];
		node.toggleAttribute('data-held', (held = false));
		node.style.removeProperty('--held');
		if (owed) reveal();
		owed = false;
		const [now, shift] = [width(), node.scrollLeft - left];
		if ((now === was && !shift) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		for (const t of tabsIn(node)) t.animate([{ maxWidth: `${was}px`, translate: `${shift}px` }, { maxWidth: `${now}px`, translate: '0px' }], { duration: SETTLE, easing: 'ease-out' });
	};
	const wheel = (e: WheelEvent) => {
		if (e.ctrlKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY) || node.scrollWidth <= node.clientWidth) return;
		e.preventDefault();
		node.scrollLeft += e.deltaY * (e.deltaMode ? 16 : 1);
	};
	node.addEventListener('wheel', wheel, { passive: false });
	node.addEventListener('click', hold);
	node.addEventListener('pointerleave', settle);
	const sized = new ResizeObserver(() => (settle(), reveal()));
	sized.observe(node);
	return {
		update: () => void (closing ? (owed = true) : requestAnimationFrame(reveal)),
		destroy() {
			sized.disconnect();
			node.removeEventListener('wheel', wheel);
			node.removeEventListener('click', hold);
			node.removeEventListener('pointerleave', settle);
		}
	};
}

/** `use:reorder={{ move, past }}`: a tab dragged along the strip, by anything but its ×, lands where the bar stands, told to `move` by its place and its gap (`moved`), unless `past` takes it; Escape drops the drag. A press that moves less than `SLOP` stays a click, and a drag let go in its own place is one. */
export function reorder(node: HTMLElement, { move, past = () => false }: { move: (from: number, gap: number) => void; past?: Past }) {
	let drag: { from: number; pointer: number; start: [number, number]; x: number; y: number; gap: number; gone: boolean; on: 'pressed' | 'dragging' | 'dropped' } | null = null;
	const tabs = () => tabsIn(node);

	function draw(): void {
		if (drag?.on !== 'dragging') return;
		drag.gone = past(drag);
		const gap = (drag.gap = gapAt(node, drag.x));
		bar(node, drag.gone || gap === drag.from || gap === drag.from + 1 ? null : gap);
	}

	/** Scroll the strip while the pointer rests by one of its ends, the faster the nearer the end; `since` is the frame before. */
	function creep(now: number, since = now): void {
		if (drag?.on !== 'dragging') return;
		const own = node.getBoundingClientRect();
		const [before, after] = [own.left + EDGE - drag.x, drag.x - own.right + EDGE];
		const depth = Math.min(1, Math.max(before, after) / EDGE);
		if (depth > 0 && !drag.gone) {
			node.scrollLeft += Math.sign(before - after) * -(RATE / 4 + RATE * depth) * ((now - since) / 1000);
			draw();
		}
		requestAnimationFrame((next) => creep(next, now));
	}

	function still(): void {
		past(null);
		bar(node, null);
		node.removeAttribute('data-dragging');
		for (const t of tabs()) t.removeAttribute('data-dragged');
	}

	function down(e: PointerEvent): void {
		const tab = (e.target as Element).closest<HTMLElement>('.tab');
		if (drag || e.button !== 0 || !tab || (e.target as Element).closest('.icon-button')) return;
		drag = { from: tabs().indexOf(tab), pointer: e.pointerId, start: [e.clientX, e.clientY], x: e.clientX, y: e.clientY, gap: -1, gone: false, on: 'pressed' };
	}

	function over(e: PointerEvent): void {
		if (!drag || e.pointerId !== drag.pointer) return;
		[drag.x, drag.y] = [e.clientX, e.clientY];
		draw();
		if (drag.on !== 'pressed' || Math.hypot(drag.x - drag.start[0], drag.y - drag.start[1]) < SLOP) return;
		drag.on = 'dragging';
		node.setPointerCapture(drag.pointer);
		node.setAttribute('data-dragging', '');
		tabs()[drag.from]?.setAttribute('data-dragged', '');
		hovercards.disarm();
		draw();
		requestAnimationFrame(creep);
	}

	function up(e: PointerEvent): void {
		if (!drag || e.pointerId !== drag.pointer) return;
		if (e.type === 'pointerup') over(e);
		const { on, from, gap, gone } = drag;
		const dropped = on === 'dragging' && e.type === 'pointerup';
		if (dropped && gone) past(drag, true);
		drag = null;
		still();
		if (on === 'pressed') return;
		const stays = gap === from || gap === from + 1;
		if (dropped && !gone && stays) tabs()[from]?.querySelector<HTMLElement>('[role="tab"]')?.click();
		// the click a browser sends after the release is the drag's end, not a tab's
		const swallow = (c: Event) => (c.stopImmediatePropagation(), c.preventDefault());
		window.addEventListener('click', swallow, { capture: true, once: true });
		setTimeout(() => window.removeEventListener('click', swallow, true));
		if (dropped && !gone && !stays) move(from, gap);
	}

	function key(e: KeyboardEvent): void {
		if (drag?.on !== 'dragging' || e.key !== 'Escape') return;
		e.stopImmediatePropagation();
		e.preventDefault();
		drag.on = 'dropped';
		still();
	}

	node.addEventListener('pointerdown', down);
	const heard = [['pointermove', over], ['pointerup', up], ['pointercancel', up], ['keydown', key]] as [string, EventListener][];
	for (const [name, fn] of heard) window.addEventListener(name, fn, true);
	return {
		destroy() {
			node.removeEventListener('pointerdown', down);
			for (const [name, fn] of heard) window.removeEventListener(name, fn, true);
		}
	};
}
