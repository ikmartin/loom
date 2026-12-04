// A column of a PDF's pages drawn by PDF.js into a scrolling element, each page drawn only while it is near the view, each result TeX reported outlined on it and each record marked; a new PDF replaces the old at the same place, once the pages it will show are drawn, so the reader never sees a blank page between the two. A selectable column lays each drawn page's text over it, and may keep a column for cards beside the pages.

import type { PageViewport, PDFDocumentLoadingTask, PDFPageProxy, PDFWorker, RenderTask } from 'pdfjs-dist';
import type { Records, Report } from './api';
import { marksOf } from './marks';
import { docs } from './words/docs';
import { ABOVE, boxes } from './outline';
import { MARGIN as PLACE } from './lines';
import { layout, placeAt, scrollFor, visible } from './place';

type PdfJs = typeof import('pdfjs-dist');

/** Pages are as wide as the view allows, but never wider than this times their printed size. */
const MAX_SCALE = 1.6;
/** Pixels left beside the widest page. */
const SIDE = 16;
/** Pixels of the view kept above a result's head when it is jumped to. */
const MARGIN = 24;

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
	private gutter = 0;
	private records: Records | null = null;
	private lib: PdfJs | null = null;

	/** `onShown` is told each PDF's version and report once they are on screen, and again when they are laid out anew; a `selectable` column lays each page's text over it, and keeps `overlay` after its pages, scrolling with them. */
	constructor(
		private scroller: HTMLElement,
		private onShown: (version: number, report: Report | null) => void = () => {},
		private options: { selectable?: boolean; overlay?: HTMLElement } = {}
	) {
		let timer: ReturnType<typeof setTimeout> | undefined;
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

	/** Keep `px` pixels beside the pages for cards, laying them out anew where that changes. */
	setGutter(px: number): void {
		if (px === this.gutter) return;
		this.gutter = px;
		void this.relayout();
	}

	/** Mark `records` on the PDF on screen, and on each laid out after it. */
	mark(records: Records | null): void {
		this.records = records;
		if (this.shown) paint(records, this.shown.report, this.shown.sizes, this.shown.els);
	}

	/** Where the pages on screen stand; null before a PDF is shown. */
	geometry(): Geometry | null {
		const shown = this.shown;
		if (!shown) return null;
		const middle = (this.scroller.clientWidth - this.gutter) / 2;
		const pages = shown.sizes.map((v, i) => {
			const width = v.width * shown.scale;
			return { top: shown.tops[i], left: middle - width / 2, width, height: shown.heights[i], points: [v.width, v.height] as [number, number] };
		});
		return { version: shown.version, scale: shown.scale, pages };
	}

	destroy(): void {
		this.asked++;
		this.resized.disconnect();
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
		const scale = Math.min(MAX_SCALE, Math.max(0.1, (s.clientWidth - 2 * SIDE - this.gutter) / widest));
		const heights = sizes.map((v) => v.height * scale);
		const { tops, total } = layout(heights);
		const top = old ? scrollFor(placeAt(s.scrollTop, old.tops, old.heights), tops, heights) : 0;
		const sheet = document.createElement('div');
		sheet.className = 'sheet';
		sheet.dataset.pdf = String(version);
		sheet.style.height = `${total}px`;
		const els = sizes.map((v, i) => {
			const el = document.createElement('div');
			el.className = 'page';
			el.dataset.page = String(i + 1);
			Object.assign(el.style, { top: `${tops[i]}px`, left: `calc(50% - ${this.gutter / 2}px)`, width: `${v.width * scale}px`, height: `${heights[i]}px` });
			el.style.setProperty('--total-scale-factor', String(scale));
			el.append(document.createElement('div')); // the drawing's place, under the outlines
			sheet.append(el);
			return el;
		});
		outline(report, sizes, els);
		paint(this.records, report, sizes, els);
		const next: Shown = { version, task, pages, report, sizes, scale, tops, heights, els, drawing: new Map(), observer: null };
		await Promise.all(visible(top, s.clientHeight, tops, heights).map((i) => this.draw(next, i)));
		if (asked !== this.asked) {
			this.release(next);
			if (task !== old?.task) void task.destroy();
			return false;
		}
		s.replaceChildren(sheet, ...(this.options.overlay ? [this.options.overlay] : []));
		s.scrollTop = top;
		if (old) {
			this.release(old);
			if (old.task !== task) void old.task.destroy();
		}
		this.shown = next;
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
		if (this.options.selectable && this.lib) {
			const layer = document.createElement('div');
			layer.className = 'textLayer';
			await new this.lib.TextLayer({ textContentSource: shown.pages[i].streamTextContent(), container: layer, viewport }).render();
			if (shown.drawing.get(i) !== task) return;
			shown.els[i].querySelector('.textLayer')?.remove();
			shown.els[i].append(layer);
		}
	}

	/** Free page `i`'s drawing, which a page far from the view does not keep. */
	private undraw(shown: Shown, i: number): void {
		shown.drawing.get(i)?.cancel();
		shown.drawing.delete(i);
		shown.els[i].firstElementChild?.replaceChildren();
		shown.els[i].querySelector('.textLayer')?.remove();
	}

	private release(shown: Shown): void {
		shown.observer?.disconnect();
		for (const task of shown.drawing.values()) task.cancel();
		shown.drawing.clear();
	}
}

/** Outline each result of `report` on its pages, placed in fractions of a page so a new width keeps them in place; the piece holding the head is tagged with what the head prints, a button that opens the result's check. */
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
			if (b.first) {
				const tag = document.createElement('button');
				tag.type = 'button';
				tag.className = 'name';
				tag.dataset.result = String(r.id);
				tag.title = docs.checks.hint(r.printed || r.env);
				tag.append(r.printed || r.env, document.createElement('span'));
				el.append(tag);
			}
			els[b.page - 1].append(el);
		}
	}
}

/** Mark each record of `records` on its page, as `marksOf` places them, in fractions of the page so a new width keeps them in place, marks drawn before removed; and say after each result's name how its check stands, where it has one or a gap. */
function paint(records: Records | null, report: Report | null, sizes: PageViewport[], els: HTMLDivElement[]): void {
	for (const el of els) for (const m of el.querySelectorAll('.mark')) m.remove();
	for (const el of els)
		for (const name of el.querySelectorAll<HTMLElement>('.outline .name')) {
			const state = records?.checks?.find((c) => c.result === Number(name.dataset.result))?.state ?? '';
			name.dataset.check = state;
			name.lastElementChild!.textContent = state ? ` · ${docs.checks.margin[state]}` : '';
		}
	for (const m of marksOf(records, report)) {
		const v = sizes[m.page - 1];
		if (!v) continue;
		const [x1, y1] = v.convertToViewportPoint(m.left, m.bottom);
		const [x2, y2] = v.convertToViewportPoint(m.right, m.top);
		const el = document.createElement('div');
		el.className = `mark ${m.kind}`;
		el.dataset.record = m.id;
		Object.assign(el.style, {
			left: `${(100 * Math.min(x1, x2)) / v.width}%`,
			top: `${(100 * Math.min(y1, y2)) / v.height}%`,
			width: `${(100 * Math.abs(x2 - x1)) / v.width}%`,
			height: `${(100 * Math.abs(y2 - y1)) / v.height}%`
		});
		els[m.page - 1].append(el);
	}
}
