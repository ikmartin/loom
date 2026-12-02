// A column of a PDF's pages drawn by PDF.js into a scrolling element, each page drawn only while it is near the view, each result TeX reported outlined on it; a new PDF replaces the old at the same place, once the pages it will show are drawn, so the reader never sees a blank page between the two.

import type { PageViewport, PDFDocumentLoadingTask, PDFPageProxy, PDFWorker, RenderTask } from 'pdfjs-dist';
import type { Report } from './api';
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

	/** `onShown` is told each PDF's version and report once they are on screen. */
	constructor(
		private scroller: HTMLElement,
		private onShown: (version: number, report: Report | null) => void = () => {}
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

	/** Show the PDF at `url`, its results outlined from `report`, in place of the one on screen, at the same place; false when a later call overtook it. */
	async show(url: string, version: number, report: Promise<Report> | Report | null = null): Promise<boolean> {
		const asked = ++this.asked;
		const { lib, worker } = await pdfjs();
		const task = lib.getDocument({ url, worker });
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
		const shown = this.shown;
		if (!shown) return null;
		const { page, fraction } = placeAt(this.scroller.scrollTop + PLACE, shown.tops, shown.heights);
		const size = shown.sizes[page];
		return size ? { page: page + 1, y: size.convertToPdfPoint(0, Math.max(0, fraction) * size.height)[1] } : null;
	}

	/** Scroll the point at height `y` of `page` to the view's place; false with no such page on screen. */
	goTo(page: number, y: number): boolean {
		const shown = this.shown;
		const size = shown?.sizes[page - 1];
		if (!shown || !size) return false;
		this.scroller.scrollTop = Math.max(0, shown.tops[page - 1] + size.convertToViewportPoint(0, y)[1] * shown.scale - PLACE);
		return true;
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
		const scale = Math.min(MAX_SCALE, Math.max(0.1, (s.clientWidth - 2 * SIDE) / widest));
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
			Object.assign(el.style, { top: `${tops[i]}px`, width: `${v.width * scale}px`, height: `${heights[i]}px` });
			el.append(document.createElement('div')); // the drawing's place, under the outlines
			sheet.append(el);
			return el;
		});
		outline(report, sizes, els);
		const next: Shown = { version, task, pages, report, sizes, scale, tops, heights, els, drawing: new Map(), observer: null };
		await Promise.all(visible(top, s.clientHeight, tops, heights).map((i) => this.draw(next, i)));
		if (asked !== this.asked) {
			this.release(next);
			if (task !== old?.task) void task.destroy();
			return false;
		}
		s.replaceChildren(sheet);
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
		if (shown.drawing.get(i) === task) shown.els[i].firstElementChild?.replaceChildren(canvas);
	}

	/** Free page `i`'s drawing, which a page far from the view does not keep. */
	private undraw(shown: Shown, i: number): void {
		shown.drawing.get(i)?.cancel();
		shown.drawing.delete(i);
		shown.els[i].firstElementChild?.replaceChildren();
	}

	private release(shown: Shown): void {
		shown.observer?.disconnect();
		for (const task of shown.drawing.values()) task.cancel();
		shown.drawing.clear();
	}
}

/** Outline each result of `report` on its pages, placed in fractions of a page so a new width keeps them in place; the piece holding the head is tagged with what the head prints. */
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
				const tag = document.createElement('span');
				tag.textContent = r.printed || r.env;
				el.append(tag);
			}
			els[b.page - 1].append(el);
		}
	}
}
