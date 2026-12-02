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
	[/\\texttt\{([^{}]*)\}/g, '<code>', '</code>']
];
/** Environments MathJax typesets; any other `\begin` stays as written. */
const MATH = /^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|split|aligned|gathered|cases|array|[pbvBV]?matrix)\*?$/;

/** HTML for a fragment of LaTeX: escaped, comments and labels dropped, `$` delimiters as `\(` and `\[`, a citation as its keys in brackets, a reference as its label. */
export function prose(tex: string): string {
	let out = tex
		.replace(/(?<!\\)%[^\n]*/g, '')
		.replace(/\\label\{[^{}]*\}/g, '')
		.replace(/\\[A-Za-z]*cite[a-z]*\*?(?:\[([^\]]*)\])?\{([^{}]*)\}/g, (_, note: string | undefined, keys: string) => `[${keys}${note ? `, ${note}` : ''}]`)
		.replace(/\\(?:eq|c|C|auto)?ref\{([^{}]*)\}/g, '$1')
		.replace(/~/g, ' ')
		.replace(/[&<>"]/g, (c) => ESCAPE[c]);
	for (const [re, open, close] of MARKUP) out = out.replace(re, (_, inner: string) => open + inner + close);
	return out
		.replace(/(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$/g, (_, m: string) => `\\[${m}\\]`)
		.replace(/(?<!\\)\$([^$]+?)(?<!\\)\$/g, (_, m: string) => `\\(${m}\\)`)
		.replace(/\\(?:begin|end)\{([^{}]*)\}/g, (all: string, env: string) => (MATH.test(env) ? all : `<span class="tex2jax_ignore">${all}</span>`));
}
