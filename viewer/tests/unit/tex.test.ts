import { describe, expect, it } from 'vitest';
import { inMath, marked, prose } from '../../src/lib/tex';

describe('a fragment of LaTeX as it reads', () => {
	it('keeps its formulas for MathJax and turns a sentence’s commands into what they mean', () => {
		expect(prose('Let $X$ be \\emph{proper}~\\cite[Thm.~2]{rom} by \\eqref{eq:1}.\\label{x}% note')).toBe('Let \\(X\\) be <em>proper</em> [rom, Thm. 2] by eq:1.');
		expect(prose('$$a<b$$ and \\begin{tikzpicture}\\end{tikzpicture} \\begin{align}x\\end{align}')).toBe(
			'\\[a&lt;b\\] and <span class="tex2jax_ignore">\\begin{tikzpicture}</span><span class="tex2jax_ignore">\\end{tikzpicture}</span> \\begin{align}x\\end{align}'
		);
		expect(prose('Then \\begin{enumerate}[(i)] \\item one, \\item[(*)] two, \\item three. \\end{enumerate}')).toBe('Then <br>(i) one,<br>(*) two,<br>(ii) three. ');
		expect(prose('\\begin{itemize}\\item a\\end{itemize}\\begin{enumerate}\\item b\\end{enumerate}')).toBe('<br>• a<br>1. b');
		expect(prose('\\noindent**Gap, minor.** Say why.')).toBe('<strong>Gap, minor.</strong> Say why.');
	});
});

describe('words marked in place', () => {
	const text = 'Let $X$ be \\(Y\\), and \\[Z=W\\] then \\begin{align}a&=b\\end{align} \\$ so.';
	it('knows where a formula holds a place, by its delimiters and its environment', () => {
		for (const w of ['X$', 'Y\\)', '=W', 'a&', '=b']) expect(inMath(text, text.indexOf(w)), w).toBe(true);
		for (const w of ['Let', ', and', ' then', ' \\$', ' so']) expect(inMath(text, text.indexOf(w)), w).toBe(false);
	});
	it('marks a span, or strikes it and adds the new words, and cuts no formula', () => {
		expect(marked('Let $X$ be a stack.', [11, 18])).toBe('Let \\(X\\) be <mark>a stack</mark>.');
		expect(marked('Let $X$ be a stack.', [11, 18], 'a $G$-stack')).toBe('Let \\(X\\) be <del>a stack</del><ins>a \\(G\\)-stack</ins>.');
		expect(marked('Let $X$ be a stack.', [5, 6])).toBe('Let \\(X\\) be a stack.');
		expect(marked('Let $X$ be a stack.', null)).toBe(prose('Let $X$ be a stack.'));
	});
});
