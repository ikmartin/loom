// A column of a PDF's pages drawn by PDF.js into a scrolling element, each page drawn only while it is near the view, each result TeX reported placed on it (its outline, seen only when the reader shows it, and its glyph in the margin: where its `\lean` names its Lean, its confirmation's, else the small page of the person's notes on it) and each record marked; a new PDF replaces the old at the same place, once the pages it will show are drawn, so the reader never sees a blank page between the two. A selectable column lays each drawn page's text over it. A column given `links` lays each drawn page's links over it too, each followed by a click or Enter: a place in the PDF is scrolled to the view's place, with a control there that returns to the place left until the next scroll away; a web address opens in a new tab; a file is the caller's to open. Pages are as wide as the view allows unless a zoom is given; one wider than the view scrolls sideways, never past its left edge.

import type { PageViewport, PDFDocumentLoadingTask, PDFDocumentProxy, PDFPageProxy, PDFWorker, RenderTask } from 'pdfjs-dist';
import type { Records, Report } from './api';
import { markup, NOTES } from './icons';
import { vars, type Variant } from './looks';
import { classes, marksOf } from './marks';
import { docs } from './words/docs';
import { ABOVE, boxes, CELL, cellFor, EDGE, glyphAt, inkColumns, NEAR } from './outline';
import { MARGIN as PLACE } from './lines';
import { layout, placeAt, scrollFor, shownPage, visible } from './place';
import { clampZoom } from './zoom';
import { heightOf, targetOf } from './links';

type PdfJs = typeof import('pdfjs-dist');

/** Pixels left beside the widest page. */
const SIDE = 16;
/** Pixels of the view kept above a result's head when it is jumped to. */
const MARGIN = 24;
/** The mark of the person's notes on a result, drawn as the controls are. */
const NOTED = markup(NOTES);
/** Pixels a scroll moves the view from where a link went before the control back goes. */
const AWAY = 48;
/** Pixels the pointer moves between press and release past which a click on a link is a drag, which selects. */
const DRAG = 4;

let library: Promise<{ lib: PdfJs; worker: PDFWorker }> | null = null;

/** PDF.js and one worker for every PDF, loaded once and only in the browser. */
function pdfjs(): Promise<{ lib: PdfJs; worker: PDFWorker }> {
	library ??= Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')]).then(
		([lib, source]) => {
			lib.GlobalWorkerOptions.workerSrc = source.default;
			return { lib, worker: new lib.PDFWorker() };
		}
	);
	return library;
}

/** A PDF being read from these bytes, to draw bands of with `crop` once read; its owner destroys it. */
export async function openPdf(bytes: Uint8Array): Promise<PDFDocumentLoadingTask> {
	const { lib, worker } = await pdfjs();
	return lib.getDocument({ data: bytes.slice(), worker });
}

/** A canvas `width` pixels wide holding the part of page `page` of `pdf` that `box` covers, in PDF points from the page's lower left, at the device's resolution. */
export async function crop(pdf: PDFDocumentProxy, page: number, box: { left: number; bottom: number; right: number; top: number }, width: number): Promise<HTMLCanvasElement> {
	const p = await pdf.getPage(page);
	const scale = width / (box.right - box.left);
	const viewport = p.getViewport({ scale });
	const [x, y] = viewport.convertToViewportPoint(box.left, box.top);
	const ratio = window.devicePixelRatio || 1;
	const height = (box.top - box.bottom) * scale;
	const canvas = document.createElement('canvas');
	canvas.width = Math.floor(width * ratio);
	canvas.height = Math.floor(height * ratio);
	Object.assign(canvas.style, { width: `${width}px`, height: `${height}px` });
	await p.render({ canvas, viewport, transform: [ratio, 0, 0, ratio, -x * ratio, -y * ratio] }).promise;
	return canvas;
}

/** Where the reader is in a PDF: the page at the view's place, counted from 1, how many there are, the scale drawn in pixels to a point, and whether it is fitted to the view's width. */
export type Reading = { page: number; count: number; scale: number; fit: boolean };

/** What a link to a file says on hover, as the address it names, and how it opens; null opens nothing. */
export type FileLink = (raw: string) => { says: string; open: (() => void) | null };

/** Where each page of the PDF on screen stands in the scrolling element, in pixels, with its size in PDF points; `scale` pixels to a point. */
export type Geometry = { version: number; scale: number; pages: { top: number; left: number; width: number; height: number; points: [number, number] }[] };

type Shown = {
	version: number;
	task: PDFDocumentLoadingTask;
	pages: PDFPageProxy[];
	report: Report | null;
	sizes: PageViewport[];
	scale: number;
	tops: number[];
	lefts: number[];
	heights: number[];
	els: HTMLDivElement[];
	drawing: Map<number, RenderTask>;
	observer: IntersectionObserver | null;
};

export class PdfPages {
	private shown: Shown | null = null;
	private asked = 0;
	private resized: ResizeObserver;
	private width = 0;
	/** The zoom given, in pixels to a point; null fits the widest page to the view. */
	private zoom: number | null = null;
	private records: Records | null = null;
	private variants: Variant[] = [];
	private noted = new Map<number, number>();
	private lib: PdfJs | null = null;
	/** The link's address shown while the pointer is on it or it has the focus; the control that returns to the place a link was followed from, and the scroll it stands at. */
	private tip = document.createElement('div');
	private back: { el: HTMLButtonElement; left: { page: number; y: number }; at: number; from: HTMLElement | null } | null = null;

	/** `onShown` is told each PDF's version and report once they are on screen, and again when they are laid out anew; a `selectable` column lays each page's text over it, and keeps `overlay` after its pages, scrolling with them; `onreading` is told where the reader is and at what scale, after each layout and each scroll; `links` lays each page's links over it, a link to a file opening as it says. */
	constructor(
		private scroller: HTMLElement,
		private onShown: (version: number, report: Report | null) => void = () => {},
		private options: { selectable?: boolean; overlay?: HTMLElement; onreading?: (reading: Reading) => void; links?: FileLink } = {}
	) {
		let timer: ReturnType<typeof setTimeout> | undefined;
		let frame = 0;
		scroller.addEventListener('scroll', () => {
			if (this.back && Math.abs(scroller.scrollTop - this.back.at) > AWAY) this.unback();
			cancelAnimationFrame(frame);
			frame = requestAnimationFrame(() => this.told());
		}, { passive: true });
		this.tip.className = 'pdf-link-tip';
		this.tip.setAttribute('role', 'tooltip');
		if (options.links) {
			scroller.addEventListener('pointermove', (e) => this.hover(e.buttons ? null : this.linkAt(e)), { passive: true });
			scroller.addEventListener('pointerleave', () => this.hover(null));
			// a click follows a link, but not one that ends a drag, which selects, nor one that extends a selection or selects a word
			let down = { x: 0, y: 0 };
			scroller.addEventListener('pointerdown', (e) => (down = { x: e.clientX, y: e.clientY }), { passive: true });
			scroller.addEventListener('click', (e) => {
				const link = this.linkAt(e);
				if (!link || e.defaultPrevented || e.shiftKey || e.detail > 1 || Math.hypot(e.clientX - down.x, e.clientY - down.y) > DRAG) return;
				e.preventDefault();
				this.follow(link);
			});
		}
		this.width = scroller.clientWidth;
		this.resized = new ResizeObserver(() => {
			if (scroller.clientWidth === this.width) return;
			this.width = scroller.clientWidth;
			clearTimeout(timer);
			timer = setTimeout(() => void this.relayout(), 100);
		});
		this.resized.observe(scroller);
	}

	/** Show the PDF at `url`, or these bytes, its results outlined from `report`, in place of the one on screen, at the same place; false when a later call overtook it. */
	async show(url: string | Uint8Array, version: number, report: Promise<Report> | Report | null = null): Promise<boolean> {
		const asked = ++this.asked;
		const { lib, worker } = await pdfjs();
		this.lib = lib;
		// PDF.js takes the bytes over into its worker, so it is handed a copy
		const task = lib.getDocument(typeof url === 'string' ? { url, worker } : { data: url.slice(), worker });
		let pages: PDFPageProxy[];
		let outlined: Report | null;
		try {
			const [doc, got] = await Promise.all([task.promise, report]);
			pages = await Promise.all(Array.from({ length: doc.numPages }, (_, i) => doc.getPage(i + 1)));
			outlined = got;
		} catch (error) {
			void task.destroy();
			throw error;
		}
		if (asked !== this.asked) {
			void task.destroy();
			return false;
		}
		return this.lay(task, pages, version, asked, outlined);
	}

	/** Lay the PDF on screen out again for the view's width, keeping the place. */
	async relayout(): Promise<boolean> {
		const shown = this.shown;
		return shown ? this.lay(shown.task, shown.pages, shown.version, ++this.asked, shown.report) : false;
	}

	/** Scroll result `id`'s head to the top of the view and mark its outline found; false when the PDF on screen has no such result. */
	reveal(id: number): boolean {
		const shown = this.shown;
		const r = shown?.report?.results.find((x) => x.id === id);
		const size = r && shown?.sizes[r.start.page - 1];
		if (!shown || !r || !size) return false;
		const [, y] = size.convertToViewportPoint(r.start.x, r.start.y + ABOVE);
		this.scroller.scrollTop = Math.max(0, shown.tops[r.start.page - 1] + y * shown.scale - MARGIN);
		for (const el of this.scroller.querySelectorAll('.outline.found')) el.classList.remove('found');
		for (const el of this.scroller.querySelectorAll(`.outline[data-result="${id}"]`)) el.classList.add('found');
		return true;
	}

	/** The point at the view's place (`MARGIN` below its top): its page, counted from 1, and its height in PDF points from the page's foot; null with no PDF on screen. */
	here(): { page: number; y: number } | null {
		return this.at(this.scroller.scrollTop + PLACE);
	}

	/** The points at the top and the foot of the view; null with no PDF on screen. */
	view(): { top: { page: number; y: number }; bottom: { page: number; y: number } } | null {
		const top = this.at(this.scroller.scrollTop);
		const bottom = this.at(this.scroller.scrollTop + this.scroller.clientHeight);
		return top && bottom ? { top, bottom } : null;
	}

	/** The point `px` pixels down the column, on the page at or above it, within its height. */
	private at(px: number): { page: number; y: number } | null {
		const shown = this.shown;
		if (!shown) return null;
		const { page, fraction } = placeAt(px, shown.tops, shown.heights);
		const size = shown.sizes[page];
		if (!size) return null;
		const down = Math.min(1, Math.max(0, fraction)) * size.height;
		return { page: page + 1, y: Math.round(size.convertToPdfPoint(0, down)[1] * 10) / 10 };
	}

	/** Scroll the point at height `y` of `page` to the view's place; false with no such page on screen. */
	goTo(page: number, y: number): boolean {
		const shown = this.shown;
		const size = shown?.sizes[page - 1];
		if (!shown || !size) return false;
		this.scroller.scrollTop = Math.max(0, shown.tops[page - 1] + size.convertToViewportPoint(0, y)[1] * shown.scale - PLACE);
		return true;
	}

	/** Draw the pages at `zoom` pixels to a point, kept within loom's bounds, or fitted to the view's width with null; laid out anew where that changes. */
	setZoom(zoom: number | null): void {
		const z = zoom === null ? null : clampZoom(zoom);
		if (z === this.zoom) return;
		this.zoom = z;
		void this.relayout();
	}

	/** Scroll page `page`, counted from 1 and kept within the PDF, to the view's place; false with no PDF on screen. */
	goToPage(page: number): boolean {
		const sizes = this.shown?.sizes ?? [];
		const n = Math.max(1, Math.min(sizes.length, Math.round(page)));
		return sizes.length > 0 && this.goTo(n, sizes[n - 1].height);
	}

	/** Where the reader is: the page most in view (`shownPage`), how many there are, the scale drawn and whether it fits the view; null before a PDF is shown. */
	reading(): Reading | null {
		const shown = this.shown;
		if (!shown) return null;
		const page = shownPage(this.scroller.scrollTop, this.scroller.clientHeight, shown.tops, shown.heights) + 1;
		return { page, count: shown.sizes.length, scale: shown.scale, fit: this.zoom === null };
	}

	private told(): void {
		const v = this.reading();
		if (v) this.options.onreading?.(v);
	}

	/** Mark `records` on the PDF on screen, and on each laid out after it, each in the look of the variant it names among `variants`; `noted` says how many of the person's notes link to each result, by its id. */
	mark(records: Records | null, variants: Variant[] = [], noted = new Map<number, number>()): void {
		this.records = records;
		this.variants = variants;
		this.noted = noted;
		if (this.shown) paint(records, this.variants, this.shown.report, this.shown.sizes, this.shown.els, noted);
	}

	/** Where the pages on screen stand; null before a PDF is shown. */
	geometry(): Geometry | null {
		const shown = this.shown;
		if (!shown) return null;
		const pages = shown.sizes.map((v, i) => ({ top: shown.tops[i], left: shown.lefts[i], width: v.width * shown.scale, height: shown.heights[i], points: [v.width, v.height] as [number, number] }));
		return { version: shown.version, scale: shown.scale, pages };
	}

	/** The PDF on screen, to crop with `crop`; null before one is shown. It is destroyed when another replaces it, so a crop of it may fail. */
	pdf(): Promise<PDFDocumentProxy> | null {
		return this.shown?.task.promise ?? null;
	}

	destroy(): void {
		this.asked++;
		this.resized.disconnect();
		this.unback();
		if (this.shown) {
			this.release(this.shown);
			void this.shown.task.destroy();
		}
		this.shown = null;
	}

	private async lay(
		task: PDFDocumentLoadingTask,
		pages: PDFPageProxy[],
		version: number,
		asked: number,
		report: Report | null
	): Promise<boolean> {
		const s = this.scroller;
		const old = this.shown;
		const sizes = pages.map((p) => p.getViewport({ scale: 1 }));
		const widest = Math.max(...sizes.map((v) => v.width));
		const scale = this.zoom ?? Math.max(0.1, (s.clientWidth - 2 * SIDE) / widest);
		const heights = sizes.map((v) => v.height * scale);
		const { tops, total } = layout(heights);
		const across = Math.max(s.clientWidth, widest * scale + 2 * SIDE);
		const lefts = sizes.map((v) => (across - v.width * scale) / 2);
		const top = old ? scrollFor(placeAt(s.scrollTop, old.tops, old.heights), tops, heights) : 0;
		const sheet = document.createElement('div');
		sheet.className = 'sheet';
		sheet.dataset.pdf = String(version);
		sheet.style.height = `${total}px`;
		sheet.style.width = `${across}px`;
		const els = sizes.map((v, i) => {
			const el = document.createElement('div');
			el.className = 'page';
			el.dataset.page = String(i + 1);
			Object.assign(el.style, { top: `${tops[i]}px`, left: `${lefts[i]}px`, width: `${v.width * scale}px`, height: `${heights[i]}px` });
			el.style.setProperty('--total-scale-factor', String(scale));
			el.append(document.createElement('div')); // the drawing's place, under the outlines
			sheet.append(el);
			return el;
		});
		outline(report, sizes, els);
		paint(this.records, this.variants, report, sizes, els, this.noted);
		const next: Shown = { version, task, pages, report, sizes, scale, tops, lefts, heights, els, drawing: new Map(), observer: null };
		await Promise.all(visible(top, s.clientHeight, tops, heights).map((i) => this.draw(next, i)));
		if (asked !== this.asked) {
			this.release(next);
			if (task !== old?.task) void task.destroy();
			return false;
		}
		// the overlay is never moved, or a box being written in there would lose the keyboard
		for (const el of [...s.children]) if (el !== this.options.overlay && el !== this.back?.el) el.remove();
		s.prepend(sheet);
		s.scrollTop = top;
		s.scrollLeft = (across - s.clientWidth) / 2;
		if (old) {
			this.release(old);
			if (old.task !== task) void old.task.destroy();
		}
		this.shown = next;
		if (this.back) this.standBack(this.back.el);
		next.observer = new IntersectionObserver(
			(entries) => {
				for (const e of entries) {
					const i = Number((e.target as HTMLElement).dataset.page) - 1;
					if (e.isIntersecting) void this.draw(next, i);
					else this.undraw(next, i);
				}
			},
			{ root: s, rootMargin: '100% 0px' }
		);
		for (const el of els) next.observer.observe(el);
		this.onShown(version, report);
		this.told();
		return true;
	}

	/** Draw page `i` at the device's resolution, unless it is drawn or being drawn. */
	private async draw(shown: Shown, i: number): Promise<void> {
		if (shown.drawing.has(i)) return;
		const viewport = shown.pages[i].getViewport({ scale: shown.scale });
		const ratio = window.devicePixelRatio || 1;
		const canvas = document.createElement('canvas');
		canvas.width = Math.floor(viewport.width * ratio);
		canvas.height = Math.floor(viewport.height * ratio);
		const transform = ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0];
		const task = shown.pages[i].render({ canvas, viewport, transform });
		shown.drawing.set(i, task);
		try {
			await task.promise;
		} catch {
			return; // cancelled: the page left the view, or the PDF was replaced
		}
		if (shown.drawing.get(i) !== task) return;
		shown.els[i].firstElementChild?.replaceChildren(canvas);
		clearOfInk(shown.els[i], canvas, ratio);
		if (this.options.selectable && this.lib) {
			const layer = document.createElement('div');
			layer.className = 'textLayer';
			await new this.lib.TextLayer({ textContentSource: shown.pages[i].streamTextContent(), container: layer, viewport }).render();
			if (shown.drawing.get(i) !== task) return;
			shown.els[i].querySelector('.textLayer')?.remove();
			shown.els[i].append(layer);
		}
		if (this.options.links) {
			const links = await this.linksOf(shown, i);
			if (shown.drawing.get(i) !== task) return;
			shown.els[i].querySelector('.pdf-links')?.remove();
			shown.els[i].append(links);
		}
	}

	/** Page `i`'s links, each an element placed in fractions of the page as `outline` places its boxes, holding where it leads: the page and height of a place in the PDF, a web address, or a file's path as the PDF writes it. */
	private async linksOf(shown: Shown, i: number): Promise<HTMLElement> {
		const layer = document.createElement('div');
		layer.className = 'pdf-links';
		const v = shown.sizes[i];
		const annotations = await shown.pages[i].getAnnotations().catch(() => []);
		// every destination asked of the worker at once, so a page of many links is not one round trip after another
		const places = await Promise.all(annotations.map((a) => targetOf(a)).map((t) => (t?.to === 'place' ? this.placeOf(shown, t.dest) : null)));
		for (const [n, a] of annotations.entries()) {
			const target = targetOf(a);
			const rect = a.rect as number[] | undefined;
			if (!target || rect?.length !== 4) continue;
			const el = document.createElement('a');
			el.className = 'pdf-link';
			if (target.to === 'place') {
				const at = places[n];
				if (!at) continue;
				Object.assign(el.dataset, { page: String(at.page), y: String(at.y) });
			} else if (target.to === 'web') el.dataset.url = target.url;
			else el.dataset.file = target.raw;
			const [x1, y1] = v.convertToViewportPoint(rect[0], rect[1]);
			const [x2, y2] = v.convertToViewportPoint(rect[2], rect[3]);
			Object.assign(el.style, {
				left: `${(100 * Math.min(x1, x2)) / v.width}%`,
				top: `${(100 * Math.min(y1, y2)) / v.height}%`,
				width: `${(100 * Math.abs(x2 - x1)) / v.width}%`,
				height: `${(100 * Math.abs(y2 - y1)) / v.height}%`
			});
			el.tabIndex = 0;
			el.setAttribute('role', 'link');
			el.setAttribute('aria-label', this.says(el));
			el.addEventListener('keydown', (e) => {
				if (e.key !== 'Enter') return;
				e.preventDefault();
				this.follow(el);
				// from the keyboard, back takes the focus, and gives it to the link again
				if (this.back?.from === el) this.back.el.focus({ preventScroll: true });
			});
			el.addEventListener('focus', () => this.hover(el));
			el.addEventListener('blur', () => this.hover(null));
			layer.append(el);
		}
		return layer;
	}

	/** The page, counted from 1, and the height a named or explicit destination of the PDF on screen leads to; null where it names no page of it. */
	private async placeOf(shown: Shown, dest: string | unknown[]): Promise<{ page: number; y: number } | null> {
		try {
			const doc = await shown.task.promise;
			const explicit = typeof dest === 'string' ? await doc.getDestination(dest) : dest;
			const ref = explicit?.[0];
			const index = Number.isInteger(ref) ? (ref as number) : ref && typeof ref === 'object' ? await doc.getPageIndex(ref as { num: number; gen: number }) : -1;
			const size = shown.sizes[index];
			const [, bottom, , top] = size?.viewBox ?? [];
			return explicit && size ? { page: index + 1, y: heightOf(explicit, Math.min(bottom, top), Math.max(bottom, top)) } : null;
		} catch {
			return null;
		}
	}

	/** The link under the pointer, on the page it is over; null for none. Links take no pointer events, so a drag across one selects the words under it. */
	private linkAt(e: MouseEvent): HTMLElement | null {
		const target = e.target as HTMLElement;
		if (this.options.overlay?.contains(target) || target.closest('button, input, textarea')) return null;
		for (const el of target.closest('.page')?.querySelectorAll<HTMLElement>('.pdf-link') ?? []) {
			const r = el.getBoundingClientRect();
			if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) return el;
		}
		return null;
	}

	/** What link `el` leads to, as its hover says it. */
	private says(el: HTMLElement): string {
		const { page, url, file } = el.dataset;
		return page ? docs.links.page(Number(page)) : (url ?? (file && this.options.links?.(file).says) ?? '');
	}

	/** Show the address of link `el` above it (a mark's card on the same words stands below them where there is room), the pointer shown as a hand over it; none with null. Its accessible name is said again, as a file's may have changed with the quilt's files. */
	private hover(el: HTMLElement | null): void {
		this.scroller.classList.toggle('on-link', !!el);
		if (!el) return void this.tip.remove();
		const page = el.closest<HTMLElement>('.page');
		if (!page) return;
		this.tip.textContent = this.says(el);
		el.setAttribute('aria-label', this.tip.textContent);
		this.tip.style.left = `${page.offsetLeft + el.offsetLeft}px`;
		this.tip.style.top = `${page.offsetTop + el.offsetTop - 4}px`;
		if (this.tip.parentElement !== this.scroller) this.scroller.append(this.tip);
	}

	/** Follow link `el`: to its place in the PDF, its web address in a new tab, or its file as the caller opens it, which may be none. */
	private follow(el: HTMLElement): void {
		const { page, y, url, file } = el.dataset;
		if (page) this.jump(Number(page), Number(y), el);
		else if (url) window.open(url, '_blank', 'noopener');
		else if (file) this.options.links?.(file).open?.();
	}

	/** Scroll to the point at height `y` of `page`, followed from link `from`, with a control at the view's place back to where the view was. */
	private jump(page: number, y: number, from: HTMLElement): void {
		const left = this.here();
		if (!left || !this.goTo(page, y)) return;
		this.hover(null);
		const el = this.back?.el ?? document.createElement('button');
		el.dataset.page = String(page);
		el.type = 'button';
		el.className = 'pdf-link-back';
		el.textContent = docs.links.back(left.page);
		el.title = docs.links.backHint;
		el.onclick = () => {
			const was = this.back;
			const keyed = el.matches(':focus-visible');
			this.unback();
			if (!was) return;
			this.goTo(was.left.page, was.left.y);
			if (keyed && was.from?.isConnected) was.from.focus({ preventScroll: true });
		};
		this.back = { el, left, at: this.scroller.scrollTop, from };
		this.standBack(el);
	}

	/** Stand the control back at the view's place as the view now stands, inside the left edge of the page gone to. */
	private standBack(el: HTMLElement): void {
		if (!this.back) return;
		const s = this.scroller;
		this.back.at = s.scrollTop;
		el.style.top = `${s.scrollTop + PLACE}px`;
		el.style.left = `${Math.max(s.scrollLeft, this.shown?.lefts[Number(el.dataset.page) - 1] ?? 0) + 8}px`;
		if (el.parentElement !== this.scroller) this.scroller.append(el);
	}

	private unback(): void {
		this.back?.el.remove();
		this.back = null;
	}

	/** Free page `i`'s drawing, which a page far from the view does not keep. */
	private undraw(shown: Shown, i: number): void {
		shown.drawing.get(i)?.cancel();
		shown.drawing.delete(i);
		shown.els[i].firstElementChild?.replaceChildren();
		shown.els[i].querySelector('.textLayer')?.remove();
		shown.els[i].querySelector('.pdf-links')?.remove();
	}

	private release(shown: Shown): void {
		shown.observer?.disconnect();
		for (const task of shown.drawing.values()) task.cancel();
		shown.drawing.clear();
	}
}

/** Place each result of `report` on its pages, in fractions of a page so a new width keeps them in place: its outline, unseen until the reader shows it, and by its head's line a glyph, a button that opens its card (its Lean and the person's confirmation of it, or the person's notes on it), set by `paint`, in the right margin until the page is drawn and `clearOfInk` moves it clear of the paper's ink. */
function outline(report: Report | null, sizes: PageViewport[], els: HTMLDivElement[]): void {
	if (!report?.block) return;
	for (const r of report.results) {
		for (const b of boxes(r, report.block)) {
			const v = sizes[b.page - 1];
			if (!v) continue;
			const [x1, y1] = v.convertToViewportPoint(b.left, b.bottom);
			const [x2, y2] = v.convertToViewportPoint(b.right, b.top);
			const el = document.createElement('div');
			el.className = 'outline';
			el.dataset.result = String(r.id);
			el.classList.toggle('after', !b.first);
			el.classList.toggle('before', !b.last);
			Object.assign(el.style, {
				left: `${(100 * Math.min(x1, x2)) / v.width}%`,
				top: `${(100 * Math.min(y1, y2)) / v.height}%`,
				width: `${(100 * Math.abs(x2 - x1)) / v.width}%`,
				height: `${(100 * Math.abs(y2 - y1)) / v.height}%`
			});
			els[b.page - 1].append(el);
		}
		const at = glyphAt(r, report.block);
		const v = sizes[at.page - 1];
		if (!v) continue;
		const [left, y] = v.convertToViewportPoint(at.left, at.y);
		const [right] = v.convertToViewportPoint(at.right, at.y);
		const glyph = document.createElement('button');
		glyph.type = 'button';
		glyph.className = 'glyph';
		// the outline's edges and the head's line, in fractions of the page, for `clearOfInk` once the page is drawn
		Object.assign(glyph.dataset, { result: String(r.id), left: String(left / v.width), right: String(right / v.width), y: String(y / v.height) });
		// at first the right margin's first cell, no wider than the margin, so a glyph never reaches past the page
		Object.assign(glyph.style, { left: `calc(${(100 * right) / v.width}% + ${NEAR}px)`, top: `${(100 * y) / v.height}%`, maxWidth: `calc(${(100 * (v.width - right)) / v.width}% - ${NEAR + EDGE}px)` });
		els[at.page - 1].append(glyph);
	}
}

/** Move each glyph on page `el` to the cell beside its head's line that `cellFor` finds clear of ink in the page's drawing, `canvas` (`ratio` of its pixels to the page's). */
function clearOfInk(el: HTMLElement, canvas: HTMLCanvasElement, ratio: number): void {
	const glyphs = el.querySelectorAll<HTMLElement>('.glyph');
	const ctx = glyphs.length ? canvas.getContext('2d') : null;
	if (!ctx) return;
	const [width, height] = [canvas.width / ratio, canvas.height / ratio];
	for (const glyph of glyphs) {
		const { left, right, y } = glyph.dataset;
		const top = Math.max(0, Math.round((Number(y) * height - CELL / 2) * ratio));
		const rows = Math.min(canvas.height - top, Math.round(CELL * ratio));
		if (rows <= 0) continue;
		const ink = inkColumns(ctx.getImageData(0, top, canvas.width, rows).data, canvas.width);
		const inked = (x: number) => ink.subarray(Math.floor(x * ratio), Math.ceil((x + CELL) * ratio)).includes(1);
		const at = cellFor(inked, { left: Number(left) * width, right: Number(right) * width }, width);
		glyph.style.left = `${(100 * at.x) / width}%`;
		glyph.style.maxWidth = '';
		glyph.classList.toggle('backed', at.backed);
	}
}

/** Mark each record of `records` on its page, as `marksOf` places them in their variants' looks, in fractions of the page so a new width keeps them in place, marks drawn before removed; and set each result's glyph to how the person's confirmation of its Lean stands, or, for a result whose `\lean` names none, to its notes' page, `noted` where `noted` counts notes linking to it, else `note`. */
function paint(records: Records | null, variants: Variant[], report: Report | null, sizes: PageViewport[], els: HTMLDivElement[], noted = new Map<number, number>()): void {
	for (const el of els) for (const m of el.querySelectorAll('.mark')) m.remove();
	for (const el of els)
		for (const glyph of el.querySelectorAll<HTMLElement>('.glyph')) {
			const id = Number(glyph.dataset.result);
			const c = records?.confirmations?.find((x) => x.result === id);
			const n = noted.get(id) ?? 0;
			const state = c?.state ?? (n ? 'noted' : 'note');
			const r = report?.results.find((x) => x.id === id);
			glyph.dataset.state = state;
			if (c) glyph.textContent = docs.confirmations.glyphs[state] ?? '';
			else glyph.innerHTML = NOTED;
			glyph.setAttribute('aria-label', c ? docs.confirmations.glyph(r?.printed || r?.env || '', state, c.proof) : docs.notes.glyphLabel(r?.printed || r?.env || '', n));
		}
	for (const m of marksOf(records, report, variants)) {
		const v = sizes[m.page - 1];
		if (!v) continue;
		const [x1, y1] = v.convertToViewportPoint(m.left, m.bottom);
		const [x2, y2] = v.convertToViewportPoint(m.right, m.top);
		const el = document.createElement('div');
		el.className = classes(m);
		el.dataset.record = m.id;
		el.style.cssText = vars(m.look);
		Object.assign(el.style, {
			left: `${(100 * Math.min(x1, x2)) / v.width}%`,
			top: `${(100 * Math.min(y1, y2)) / v.height}%`,
			width: `${(100 * Math.abs(x2 - x1)) / v.width}%`,
			height: `${(100 * Math.abs(y2 - y1)) / v.height}%`
		});
		els[m.page - 1].append(el);
	}
}
