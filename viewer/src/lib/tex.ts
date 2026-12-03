// A fragment of a paper's LaTeX as it reads: its formulas left for MathJax (`mathjax.ts`), the few text commands a sentence uses turned into what they mean, and anything else left as written, so nothing on screen silently misreads the source.

const ESCAPE: Record<string, string> = {
	'&': '&amp;',
	'<': '&lt;',
	'>': '&gt;',
	'"': '&quot;'
};
/** The text commands a sentence uses, and the markup each means. */
const MARKUP: [RegExp, string, string][] = [
	[/\\(?:emph|textit)\{([^{}]*)\}/g, '<em>', '</em>'],
	[/\\textbf\{([^{}]*)\}/g, '<strong>', '</strong>'],
	[/\\texttt\{([^{}]*)\}/g, '<code>', '</code>'],
	// an agent's note opens with its kind in Markdown's bold, as the modes ask: **Gap, minor.**
	[/\*\*([^*\n]+)\*\*/g, '<strong>', '</strong>']
];
/** Environments MathJax typesets; any other `\begin` stays as written. */
const MATH = /^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|split|aligned|gathered|cases|array|[pbvBV]?matrix)\*?$/;

/** Characters no source holds, standing for the tags `marked` puts round a span until `prose` has escaped the rest. */
const OPEN = '\uE000';
const SWAP = '\uE001';
const CLOSE = '\uE002';

/** Whether character `at` of `tex` falls inside a formula: after an unclosed `$`, `$$`, `\(`, `\[` or a mathematics environment's `\begin`. */
export function inMath(tex: string, at: number): boolean {
	let closer = '';
	const env = /\\(begin|end)\{([^{}]*)\}/y;
	for (let i = 0; i < at; i++) {
		if (tex[i] === '\\') {
			const two = tex.slice(i, i + 2);
			env.lastIndex = i;
			const m = env.exec(tex);
			if (m && MATH.test(m[2])) {
				if (m[1] === 'begin' && !closer) closer = `\\end{${m[2]}}`;
				else if (closer === m[0]) closer = '';
				i += m[0].length - 1;
				continue;
			}
			if (!closer && (two === '\\(' || two === '\\[')) closer = two === '\\(' ? '\\)' : '\\]';
			else if (two === closer) closer = '';
			i++;
		} else if (tex[i] === '$') {
			const mark = tex[i + 1] === '$' ? '$$' : '$';
			if (!closer) closer = mark;
			else if (closer === mark) closer = '';
			i += mark.length - 1;
		}
	}
	return closer !== '';
}

/** HTML for `tex` with the words at `span` marked, or, given `insert`, struck through and followed by it; unmarked where a mark would cut a formula. */
export function marked(tex: string, span: [number, number] | null, insert?: string): string {
	if (!span || inMath(tex, span[0]) || inMath(tex, span[1])) return prose(tex);
	const [a, b] = span;
	const html = prose(tex.slice(0, a) + OPEN + tex.slice(a, b) + (insert === undefined ? '' : SWAP + insert) + CLOSE + tex.slice(b));
	return insert === undefined ? html.replace(OPEN, '<mark>').replace(CLOSE, '</mark>') : html.replace(OPEN, '<del>').replace(SWAP, '</del><ins>').replace(CLOSE, '</ins>');
}

/** A list's items each on a line of its own, an enumerate's numbered in the style its option shows (`(i)`, `(a)`, `1.` by default); an item's own label kept. */
function lists(html: string): string {
	return html.replace(/\\begin\{(enumerate|itemize|description)\}(?:\[([^\]]*)\])?([\s\S]*?)\\end\{\1\}/g, (_, env: string, style: string | undefined, body: string) => {
		let n = 0;
		const numbered = (k: number) => {
			const shown = /i/.test(style ?? '') ? ['i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x'][k - 1] : /a/.test(style ?? '') ? String.fromCharCode(96 + k) : String(k);
			return style ? style.replace(/[ia1]/, shown ?? String(k)) : `${k}.`;
		};
		return body.replace(/\s*\\item(?:\[([^\]]*)\])?\s*/g, (_m: string, label?: string) => `<br>${label ?? (env === 'enumerate' ? numbered(++n) : '•')} `);
	});
}

/** HTML for a fragment of LaTeX: escaped, comments and labels dropped, `$` delimiters as `\(` and `\[`, a citation as its keys in brackets, a reference as its label, a list's items on lines of their own. */
export function prose(tex: string): string {
	let out = tex
		.replace(/(?<!\\)%[^\n]*/g, '')
		.replace(/\\label\{[^{}]*\}/g, '')
		.replace(/\\(?:noindent|smallskip|medskip|bigskip)(?![A-Za-z])\s*/g, '')
		.replace(/\\[A-Za-z]*cite[a-z]*\*?(?:\[([^\]]*)\])?\{([^{}]*)\}/g, (_, note: string | undefined, keys: string) => `[${keys}${note ? `, ${note}` : ''}]`)
		.replace(/\\(?:eq|c|C|auto)?ref\{([^{}]*)\}/g, '$1')
		.replace(/~/g, ' ')
		.replace(/[&<>"]/g, (c) => ESCAPE[c]);
	for (const [re, open, close] of MARKUP) out = out.replace(re, (_, inner: string) => open + inner + close);
	return lists(out)
		.replace(/(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$/g, (_, m: string) => `\\[${m}\\]`)
		.replace(/(?<!\\)\$([^$]+?)(?<!\\)\$/g, (_, m: string) => `\\(${m}\\)`)
		.replace(/\\(?:begin|end)\{([^{}]*)\}/g, (all: string, env: string) => (MATH.test(env) ? all : `<span class="tex2jax_ignore">${all}</span>`));
}
