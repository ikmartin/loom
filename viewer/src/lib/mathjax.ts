// MathJax 3, TeX in and SVG out, bundled from the mathjax package so nothing loads from a CDN; the quilt's macros (`/api/macros`, read from its `.sty` files) are its configuration, read once when it loads.

type MJ = {
	typesetPromise: (els: Element[]) => Promise<void>;
	typesetClear: (els: Element[]) => void;
	startup: { promise: Promise<void>; document: { getMathItemsWithin: (els: Element[]) => { math: string; display: boolean; typesetRoot: Element }[] } };
};

declare global {
	interface Window {
		MathJax: unknown;
	}
}

let loaded: Promise<MJ> | null = null;
/** Typesetting one page at a time: MathJax is not safe to enter twice. */
let queue: Promise<unknown> = Promise.resolve();

function load(): Promise<MJ> {
	loaded ??= fetch('/api/macros', { cache: 'no-store' })
		.then((res) => (res.ok ? res.json() : {}))
		.catch(() => ({}))
		.then(async (macros: Record<string, string | [string, number]>) => {
			window.MathJax = {
				tex: {
					inlineMath: [['\\(', '\\)']],
					displayMath: [['\\[', '\\]']],
					processEscapes: true,
					processRefs: false,
					packages: { '[+]': ['ams', 'amscd', 'boldsymbol', 'mathtools', 'newcommand', 'color', 'cancel', 'bbox', 'unicode', 'textmacros'] },
					macros,
					tags: 'none'
				},
				// one glyph cache for the page: a cache per formula gives every display a scrollbar
				svg: { fontCache: 'global' },
				// no menu: it would make every formula a Tab stop
				options: { skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'], enableMenu: false },
				startup: { typeset: false }
			};
			await import('mathjax/es5/tex-svg-full.js');
			const mj = window.MathJax as MJ;
			await mj.startup.promise;
			return mj;
		});
	return loaded;
}

/** Load MathJax ahead of the first formula it sets, as when a document's records first come, so a card's first hover shows its formulas typeset rather than their source. */
export function preload(): void {
	void load().catch(() => {});
}

/** Typeset the mathematics written inside `el`, once what was typeset there before is forgotten, each formula's TeX kept as its `data-tex`; a MathJax that does not load leaves the source showing. No formula is a Tab stop, though a display that scrolls would be one by itself. */
export async function typeset(el: Element): Promise<void> {
	const mj = await load().catch(() => null);
	if (!mj) return;
	const next = queue.then(async () => {
		mj.typesetClear([el]);
		if (el.isConnected) await mj.typesetPromise([el]);
		for (const f of el.querySelectorAll('mjx-container')) f.setAttribute('tabindex', '-1');
		// each formula keeps its TeX, for words selected across it (`lines.selectedIn`)
		for (const m of mj.startup.document.getMathItemsWithin([el])) m.typesetRoot.setAttribute('data-tex', m.display ? `$$${m.math}$$` : `$${m.math}$`);
	});
	queue = next.catch(() => {});
	await next.catch(() => {});
}
