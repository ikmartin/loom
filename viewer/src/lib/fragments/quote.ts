// What a reader selected in a fragment, as loom will look for it in the source: the words as they are, each formula as its TeX between `$`s, and each citation or reference as the command it was written as, which is the form loom's quote matching reads (records/selectors.py). `readOf` reads the same words as the reader sees them, a formula as its symbols and a citation or reference as drawn, for what a person hands their agent, so no raw TeX shows where the request is drawn. The chrome a fragment carries — the gutter's id and state, a comment count, MathJax's hidden copy — is not text of the result and is left out, and a quote leaves out what TeX printed that the source does not write (`MADE`).

const SKIP = '.node-margin, button, .comment-slot, mjx-assistive-mml, .env-label, .qed';
/** What TeX printed and the source does not write, left out of a quote though the reader sees it: a footnote's mark, a theorem's head set in its paragraph (`Theorem C.`), an abstract's title, a number. */
const MADE = 'sup.footnote-mark, span.head, span.title, span.number';
/** A citation or reference the renderer drew from a command, carrying the command as written. */
const COMMAND = '.cite[data-tex], a.ref[data-tex]';

/** A formula's TeX as a quote carries it: `$…$` inline, `$$…$$` displayed. */
export function texOf(el: HTMLElement): string {
	let tex = (el.dataset.tex ?? el.textContent ?? '').trim();
	const display = el.classList.contains('display') || tex.startsWith('\\[');
	if (tex.startsWith('\\(') || tex.startsWith('\\[')) tex = tex.slice(2);
	if (tex.endsWith('\\)') || tex.endsWith('\\]')) tex = tex.slice(0, -2);
	tex = tex.trim();
	return display ? `$$${tex}$$` : `$${tex}$`;
}

/** An element of MathML, as much of one as `mathText` reads: a node of the formula MathJax keeps beside its drawing for screen readers. */
export interface MathNode {
	localName: string;
	textContent: string | null;
	children: ArrayLike<MathNode>;
	getAttribute(name: string): string | null;
}

/** Operators drawn hard against what they stand beside, and the invisible ones MathJax puts between a function and its argument or two factors. */
const TIGHT = new Set(['(', ')', '[', ']', '{', '}', '|', '‖', '⟨', '⟩', '⌊', '⌋', '⌈', '⌉', '!', "'", '′', '.', '⁡', '⁢', '⁣', '']);

/**
 * A formula's MathML as a line of plain text, as it reads on the page: its symbols, `^` and `_` for a superscript and a subscript, a fraction as `a/b`, space round a relation or an operation.
 *
 * Parameters
 * ----------
 * el : MathNode
 *     A `math` element, or any element in one.
 *
 * Returns
 * -------
 * string
 *     Whitespace collapsed; never the formula's TeX.
 */
export function mathText(el: MathNode): string {
	return read(el)
		.replace(/[⁡-⁣]/g, '')
		.replace(/\s+/g, ' ')
		.replace(/\( /g, '(')
		.replace(/ \)/g, ')')
		.replace(/ ,/g, ',')
		.trim();
}

function read(el: MathNode): string {
	const kids = Array.from(el.children);
	const part = (i: number): string => (kids[i] ? read(kids[i]).trim() : '');
	// a script of more than one symbol is put in brackets, so `x^(n+1)` is not read as `x^n+1`
	const script = (i: number): string => {
		const t = part(i).replace(/[⁡-⁣]/g, '');
		return [...t].length > 1 && !/^\(.*\)$/.test(t) ? `(${t})` : t;
	};
	switch (el.localName) {
		case 'annotation':
		case 'annotation-xml':
			return '';
		case 'semantics':
			return part(0);
		case 'mi':
		case 'mn':
		case 'mtext':
		case 'ms':
			return el.textContent ?? '';
		case 'mo': {
			const t = (el.textContent ?? '').trim();
			if (TIGHT.has(t)) return t;
			if (t === ',' || t === ';' || t === ':') return `${t} `;
			return ` ${t} `;
		}
		case 'mspace':
			return ' ';
		case 'msup':
			return `${part(0)}^${script(1)}`;
		case 'msub':
			return `${part(0)}_${script(1)}`;
		case 'msubsup':
		case 'munderover':
			return `${part(0)}_${script(1)}^${script(2)}`;
		case 'munder':
			return el.getAttribute('accentunder') === 'true' ? part(0) : `${part(0)}_${script(1)}`;
		case 'mover':
			return el.getAttribute('accent') === 'true' ? part(0) + part(1) : `${part(0)}^${script(1)}`;
		case 'mfrac':
			return `${script(0)}/${script(1)}`;
		case 'msqrt':
			return `√(${kids.map(read).join('').trim()})`;
		case 'mroot':
			return `${script(1)}√(${part(0)})`;
		case 'mtable':
			return kids.map((r) => read(r).trim()).join('; ');
		case 'mtr':
		case 'mlabeledtr':
			return kids.map((c) => read(c).trim()).join(' ');
		default:
			return kids.length ? kids.map(read).join('') : (el.textContent ?? '');
	}
}

/** A formula as the reader sees it: MathJax's MathML for it as a line of text (`mathText`), or, before it is typeset, its TeX without the delimiters. */
function readMath(el: HTMLElement): string {
	const math = el.querySelector('mjx-assistive-mml math');
	if (math) return mathText(math as unknown as MathNode);
	return texOf(el).replace(/^\$+|\$+$/g, '');
}

/**
 * The quote a range stands for: its text, with every formula it touches whole, as TeX.
 *
 * Parameters
 * ----------
 * range : Range
 *     A selection's range, or a block's contents.
 *
 * Returns
 * -------
 * string
 *     Whitespace collapsed; '' when the range holds no text.
 */
export function quoteOf(range: Range): string {
	return walked(range, true);
}

/**
 * The words a range stands for as the reader sees them: its text, every formula it touches whole as its symbols (`mathText`), and each citation or reference as it is drawn (`[1, Proposition 2.1]`, `Lemma 1.2`), never as its command or its TeX.
 *
 * Parameters
 * ----------
 * range : Range
 *     A selection's range.
 *
 * Returns
 * -------
 * string
 *     Whitespace collapsed; '' when the range holds no text.
 *
 * See Also
 * --------
 * quoteOf : the same words as loom finds them in the source, each citation and reference as its command.
 */
export function readOf(range: Range): string {
	return walked(range, false);
}

/** A range's words: with `commands` each formula as TeX and each citation or reference as its command, else each as drawn. */
function walked(range: Range, commands: boolean): string {
	const root = range.commonAncestorContainer;
	const top = root.nodeType === Node.ELEMENT_NODE ? (root as Element) : root.parentElement;
	if (!top) return '';
	// a selection wholly inside one formula is that formula
	const inMath = top.closest<HTMLElement>('.math');
	if (inMath) return commands ? texOf(inMath) : readMath(inMath);
	// and one wholly inside a citation or a reference is the command (study F5)
	const inCommand = commands ? top.closest<HTMLElement>(COMMAND) : null;
	if (inCommand) return inCommand.dataset.tex ?? '';
	const out: string[] = [];
	// a `\cite{a,b}` is drawn as one element per key, and quoted once
	const quoted = new Set<string>();
	const walk = (node: Node): void => {
		if (!range.intersectsNode(node)) return;
		if (node.nodeType === Node.TEXT_NODE) {
			const t = node.textContent ?? '';
			const a = node === range.startContainer ? range.startOffset : 0;
			const b = node === range.endContainer ? range.endOffset : t.length;
			out.push(t.slice(a, b));
			return;
		}
		if (node.nodeType !== Node.ELEMENT_NODE) return;
		const el = node as HTMLElement;
		// a PDF's text layer ends each line with a break and no space, so without one the last word of a line and the first of the next run together
		if (el.tagName === 'BR') {
			out.push(' ');
			return;
		}
		if (el.matches(SKIP) || (commands && el.matches(MADE))) return;
		if (el.matches('.math')) {
			out.push(commands ? texOf(el) : readMath(el));
			return;
		}
		if (commands && el.matches(COMMAND)) {
			// one command drawn as several elements carries one offset; one with none is quoted wherever it stands
			const at = el.dataset.at ?? '';
			if (!at || !quoted.has(at)) out.push(el.dataset.tex ?? '');
			if (at) quoted.add(at);
			return;
		}
		for (const c of el.childNodes) walk(c);
	};
	walk(top);
	return out.join('').replace(/\s+/g, ' ').trim();
}

const KEYED = 'div.env[data-key], details.env-proof[data-key], section[data-key], section[data-id]';

/** The key a place in a fragment belongs to: the closest result, proof or section around it whose source holds the place's block, else `fallback`. amsart prints the authors' addresses after the last section, inside it, while the source writes them before the first. */
export function keyOf(node: Node, fallback: string): string {
	const el = node.nodeType === Node.ELEMENT_NODE ? (node as Element) : node.parentElement;
	const block = el?.closest<HTMLElement>('[data-src]');
	let at = el?.closest<HTMLElement>(KEYED);
	while (at && block && at.contains(block) && !holds(at, block)) at = at.parentElement?.closest<HTMLElement>(KEYED) ?? null;
	return at?.dataset.key ?? at?.dataset.id ?? fallback;
}

/** Whether `outer`'s source span holds where `block`'s begins; true where either has none or they are in different files, which cannot be told. */
function holds(outer: HTMLElement, block: HTMLElement): boolean {
	const span = (e: HTMLElement) => /^(.*):(\d+):(\d+)$/.exec(e.dataset.src ?? '');
	const o = span(outer);
	const b = span(block);
	if (!o || !b || o[1] !== b[1]) return true;
	return Number(o[2]) <= Number(b[2]) && Number(b[2]) <= Number(o[3]);
}

/** A run of a fragment's text as a quote reads it: a text node's characters, or a formula or command whole, as its TeX (`atom`). */
export interface Piece {
	text: string;
	atom: boolean;
}

/**
 * Where quoted words stand among a fragment's pieces, read as `quoteOf` reads them, with whitespace collapsed: the piece each end is in and the offset there, an atom taken whole.
 *
 * Parameters
 * ----------
 * pieces : list of Piece
 *     The fragment's text in reading order.
 * quote : str
 *     Words as a link or an annotation quotes them.
 *
 * Returns
 * -------
 * { start: [number, number]; end: [number, number] } | null
 *     The first occurrence: `[piece, offset]` for each end, the end's offset past its last character; null where the words are not there.
 */
export function findIn(pieces: Piece[], quote: string): { start: [number, number]; end: [number, number] } | null {
	const want = quote.replace(/\s+/g, ' ').trim();
	if (!want) return null;
	let read = '';
	const at: [number, number][] = [];
	let space = true;
	pieces.forEach((p, i) => {
		for (let k = 0; k < p.text.length; k++) {
			const white = /\s/.test(p.text[k]);
			if (white && space) continue;
			read += white ? ' ' : p.text[k];
			at.push([i, k]);
			space = white;
		}
	});
	const hit = read.indexOf(want);
	if (hit < 0) return null;
	const [si, so] = at[hit];
	const [ei, eo] = at[hit + want.length - 1];
	return { start: [si, pieces[si].atom ? 0 : so], end: [ei, pieces[ei].atom ? pieces[ei].text.length : eo + 1] };
}

/** The range quoted words stand at in `root`, read as `quoteOf` reads a selection, so the words a selection was quoted as are found where it was; a formula or a command is taken whole. Null where they are not there. */
export function quoteRange(root: Element, quote: string): Range | null {
	const nodes: Node[] = [];
	const pieces: Piece[] = [];
	const quoted = new Set<string>();
	const walk = (node: Node): void => {
		if (node.nodeType === Node.TEXT_NODE) {
			nodes.push(node);
			pieces.push({ text: node.textContent ?? '', atom: false });
			return;
		}
		if (node.nodeType !== Node.ELEMENT_NODE) return;
		const el = node as HTMLElement;
		if (el.matches(SKIP) || el.matches(MADE)) return;
		if (el.matches('.math')) {
			nodes.push(el);
			pieces.push({ text: texOf(el), atom: true });
			return;
		}
		if (el.matches(COMMAND)) {
			const at = el.dataset.at ?? '';
			if (!at || !quoted.has(at)) {
				nodes.push(el);
				pieces.push({ text: el.dataset.tex ?? '', atom: true });
			}
			if (at) quoted.add(at);
			return;
		}
		for (const c of el.childNodes) walk(c);
	};
	walk(root);
	const hit = findIn(pieces, quote);
	if (!hit) return null;
	const range = document.createRange();
	const [si, so] = hit.start;
	const [ei, eo] = hit.end;
	if (pieces[si].atom) range.setStartBefore(nodes[si]);
	else range.setStart(nodes[si], so);
	if (pieces[ei].atom) range.setEndAfter(nodes[ei]);
	else range.setEnd(nodes[ei], eo);
	return range;
}

/** The words a link quotes, lit while the link is in force: one highlight for every pane, each fragment adding its range and taking it away. Nothing where the browser draws no highlights. */
const LIT = 'loom-quote';
export function lightRange(range: Range): () => void {
	const reg = (globalThis.CSS as unknown as { highlights?: Map<string, { add(r: Range): void; delete(r: Range): void; size: number }> })?.highlights;
	const Make = (globalThis as unknown as { Highlight?: new () => { add(r: Range): void; delete(r: Range): void; size: number } }).Highlight;
	if (!reg || !Make) return () => {};
	const lit = reg.get(LIT) ?? new Make();
	lit.add(range);
	reg.set(LIT, lit);
	return () => {
		lit.delete(range);
		if (!lit.size) reg.delete(LIT);
	};
}
