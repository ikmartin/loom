import { describe, expect, it } from 'vitest';
import { changed, inMath, marked, pieces, prose } from '../../src/lib/tex';

describe('a fragment of LaTeX as it reads', () => {
	it('keeps its formulas for MathJax and turns a sentence’s commands into what they mean', () => {
		expect(prose('Let $X$ be \\emph{proper}~\\cite[Thm.~2]{rom} by \\eqref{eq:1}.\\label{x}% note')).toBe('Let \\(X\\) be <em>proper</em> [rom, Thm. 2] by (eq:1).');
		expect(prose('A cubic graph has a cycle. \\lean{G.cubic}\\uses{base}')).toBe('A cubic graph has a cycle. ');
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

describe('a statement as the PDF prints it, and a change', () => {
	const names = { refs: { 'rmk:a': '2.9', 'eq:b': '3' }, heads: { 'rmk:a': 'Remark 2.9' }, cites: { stacks: 'Sta24', rom: 'Rom05a' } };
	it('prints a reference’s number, a citation’s label and a to-do marked in place, else the key', () => {
		expect(prose('By Remark \\ref{rmk:a}, \\cref{rmk:a} and \\eqref{eq:b} \\cite[Tag 04Y5]{stacks,rom}; see \\ref{x}.', names)).toBe(
			'By Remark 2.9, Remark 2.9 and (3) [Sta24, Rom05a, Tag 04Y5]; see x.'
		);
		expect(prose('Done.\\todo[inline]{say why}', names)).toBe('Done.<mark class="todo">say why</mark>');
	});
	it('strikes the old words and marks the new, a formula whole, with only a few words around them when asked', () => {
		expect(pieces('a $x + y$ b')).toEqual(['a', ' ', '$x + y$', ' ', 'b']);
		expect(changed('Let $X$ be a stack over $k$.', 'Let $X$ be a scheme over $K$.')).toBe('Let \\(X\\) be a <del>stack over \\(k\\)</del><ins>scheme over \\(K\\)</ins>.');
		expect(changed('one two three four five six seven eight', 'one two three four FIVE six seven eight', {}, 2)).toBe('… three four <del>five</del><ins>FIVE</ins> six seven …');
		expect(changed('same', 'same')).toBe('same');
		expect(changed('a b c d e', 'a x c y e')).toBe('a <del>b c d</del><ins>x c y</ins> e');
		expect(changed(`a ${'long '.repeat(20)}end`, 'a short end', {}, 2, 80)).toBe('a <ins>short</ins><del>' + 'long '.repeat(19) + 'long</del> end');
	});

	it('marks a formula changed into another inside it, token by token, a changed script kept to its base and set at the formula’s size', () => {
		const del = (t: string) => `\\class{loom-del}{\\enclose{horizontalstrike}{${t} }}`;
		const ins = (t: string) => `\\class{loom-ins}{\\bbox[#F3DDD5]{${t} }}`;
		expect(changed('so \\(A_*(X)[t]\\) here', 'so \\(A_*(X)_{\\mathbb Q}[t^{-1}]\\) here')).toBe(`so \\(A _ * ( X ) ${ins('_ {\\mathbb Q}')} [ t ${ins('^ {-1}')} ]\\) here`);
		expect(changed('\\(x_1\\)', '\\(x_2\\)')).toBe(`\\(x _ {\\textstyle ${del('1')}${ins('2')}}\\)`);
		expect(changed('\\(E_0\\)', '\\(E^0\\)')).toBe(`\\(E ${del('_ 0')}${ins('^ 0')}\\)`);
		expect(changed('\\(a & b\\)', '\\(a & c\\)')).toBe('<del>\\(a &amp; b\\)</del><ins>\\(a &amp; c\\)</ins>');
		expect(prose('it is perfect---so, pages 2--3, \\cite[\\href{https://x.org}{Tag 04Y5}]{s}', names)).toBe('it is perfect—so, pages 2–3, [s, Tag 04Y5]');
	});
});
