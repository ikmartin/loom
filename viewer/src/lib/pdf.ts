// A column of a PDF's pages drawn by PDF.js into a scrolling element, each page drawn only while it is near the view; a new PDF replaces the old at the same place, once the pages it will show are drawn, so the reader never sees a blank page between the two.

import type { PDFDocumentLoadingTask, PDFPageProxy, PDFWorker, RenderTask } from 'pdfjs-dist';
import { layout, placeAt, scrollFor, visible } from './place';

type PdfJs = typeof import('pdfjs-dist');

/** Pages are as wide as the view allows, but never wider than this times their printed size. */
const MAX_SCALE = 1.6;
/** Pixels left beside the widest page. */
const SIDE = 16;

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

	/** `onShown` is told each PDF's version once it is on screen. */
	constructor(
		private scroller: HTMLElement,
		private onShown: (version: number) => void = () => {}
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

	/** Show the PDF at `url` in place of the one on screen, at the same place; false when a later call overtook it. */
	async show(url: string, version: number): Promise<boolean> {
		const asked = ++this.asked;
		const { lib, worker } = await pdfjs();
		const task = lib.getDocument({ url, worker });
		const doc = await task.promise;
		const pages = await Promise.all(Array.from({ length: doc.numPages }, (_, i) => doc.getPage(i + 1)));
		if (asked !== this.asked) {
			void task.destroy();
			return false;
		}
		return this.lay(task, pages, version, asked);
	}

	/** Lay the PDF on screen out again for the view's width, keeping the place. */
	async relayout(): Promise<boolean> {
		const shown = this.shown;
		return shown ? this.lay(shown.task, shown.pages, shown.version, ++this.asked) : false;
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

	private async lay(task: PDFDocumentLoadingTask, pages: PDFPageProxy[], version: number, asked: number): Promise<boolean> {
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
			sheet.append(el);
			return el;
		});
		const next: Shown = { version, task, pages, scale, tops, heights, els, drawing: new Map(), observer: null };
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
		this.onShown(version);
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
		if (shown.drawing.get(i) === task) shown.els[i].replaceChildren(canvas);
	}

	/** Free page `i`'s drawing, which a page far from the view does not keep. */
	private undraw(shown: Shown, i: number): void {
		shown.drawing.get(i)?.cancel();
		shown.drawing.delete(i);
		shown.els[i].replaceChildren();
	}

	private release(shown: Shown): void {
		shown.observer?.disconnect();
		for (const task of shown.drawing.values()) task.cancel();
		shown.drawing.clear();
	}
}
