import { describe, expect, it } from 'vitest';
import { changed, fragment, inMath, marked, pieces, prose } from '../../src/lib/tex';
import { definitionsOf } from '../../src/lib/library';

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

	it('never cuts a formula: one that changed shows whole, its old form struck, then its new form', () => {
		expect(changed('so \\(A_*(X)[t]\\) here', 'so \\(A_*(X)_{\\mathbb Q}[t]\\) here')).toBe('so <del>\\(A_*(X)[t]\\)</del><ins>\\(A_*(X)_{\\mathbb Q}[t]\\)</ins> here');
		const was = 'Because \\(T\\) acts trivially on \\(\\mathcal M^T\\) and \\(\\mathcal Y^T\\), \\(L_{\\mathcal M^T/\\mathcal Y^T}\\) is of pure weight zero';
		const now = 'Because \\(T\\) acts trivially on \\(M^T\\) and \\(\\mathcal Y^T\\), \\(L_{M^T/\\mathcal Y^T}\\) is of pure weight zero';
		const html = changed(fragment(was), fragment(now), {}, 6);
		expect(html).toBe(
			'Because \\(T\\) acts trivially on <del>\\(\\mathcal M^T\\)</del><ins>\\(M^T\\)</ins> and \\(\\mathcal Y^T\\), <del>\\(L_{\\mathcal M^T/\\mathcal Y^T}\\)</del><ins>\\(L_{M^T/\\mathcal Y^T}\\)</ins> is of pure weight zero'
		);
		expect(html).not.toContain('\\class');
		expect(prose('it is perfect---so, pages 2--3, \\cite[\\href{https://x.org}{Tag 04Y5}]{s}', names)).toBe('it is perfect—so, pages 2–3, [s, Tag 04Y5]');
	});

	it('sets a fragment of an alignment’s rows as an aligned display, and strikes its old form row by row', () => {
		const was = String.raw`&h^{-1}(\iota^*L_{\mathcal Y^T/\mathcal Y})^f \to h^{-1}(L_{M^T/\mathcal Y})^f \xrightarrow{h^{-1}(\beta^f)} h^{-1}(L_{M^T/\mathcal Y^T})^f \to \dots\\\dots \to ~& h^{0}(\iota^*L_{\mathcal Y^T/\mathcal Y})^f`;
		const now = was.replaceAll('\\iota^*', '(\\pi^T)^*');
		expect(fragment(was)).toBe(`\\[\\begin{aligned}${was}\\end{aligned}\\]`);
		expect(fragment('x_1 \\& y')).toBe('\\(x_1 \\& y\\)');
		expect(fragment('h^{-1}(L)', true)).toBe('\\(h^{-1}(L)\\)');
		const struck = (c: string) => `\\class{loom-del}{\\enclose{horizontalstrike}{${c}}}`;
		const html = (s: string) => s.replaceAll('&', '&amp;').replace('~', '\u00a0');
		const [first, second, third] = html(was).slice(5).split(/\\\\|&amp;/);
		expect(changed(fragment(was), fragment(now), {}, 6)).toBe(
			`<del>\\[\\begin{aligned}&amp;${struck(first)}\\\\${struck(second)}&amp;${struck(third)}\\end{aligned}\\]</del><ins>\\[\\begin{aligned}${html(now)}\\end{aligned}\\]</ins>`
		);
		expect(changed('\\begin{align}a \\\\&= b \\& c\\end{align}', 'x')).toBe(`<del>\\begin{align}${struck('a ')}\\\\&amp;${struck('= b \\&amp; c')}\\end{align}</del><ins>x</ins>`);
		// a cell holding an environment is struck whole, by the card's own strike
		expect(changed('\\[a & \\begin{matrix}b\\end{matrix}\\]', '\\[c\\]')).toBe('<del>\\[a &amp; \\begin{matrix}b\\end{matrix}\\]</del><ins>\\[c\\]</ins>');
	});
});

describe('a Markdown or Org file’s words', () => {
	it('show as they are written but for their formulas and their bold, no comment, reference or list of LaTeX read into them', () => {
		expect(prose('50% of $a_b$, **all** -- see \\ref{x} & ~y~', { note: true })).toBe('50% of \\(a_b\\), <strong>all</strong> -- see \\ref{x} &amp; ~y~');
		expect(fragment('snake_case & more', false)).toBe('snake_case & more');
	});
});

describe('a result named in someone’s words, as the PDF prints it', () => {
	const doc = { refs: { 'rl-001B': '4.5', 'rl-001D': '4.7', 'rl-001F': '4.8', 'rl-0006': '2.1', main: '1', 'eq:20': '20' }, heads: { 'rl-001B': 'Proposition 4.5', 'rl-001D': 'Proposition 4.7', 'rl-001F': 'Theorem 4.8', 'rl-0006': 'Convention 2.1' } };
	const plain = (html: string) => html.replace(/<[^>]+>/g, '');
	it('reads a label of the document as its head, taking in the head or kind written beside it', () => {
		expect(plain(prose('Composing Proposition 4.5 (rl-001B) and Proposition~4.7 (rl-001D) gives (20)', doc, true))).toBe('Composing Proposition 4.5 and Proposition 4.7 gives (20)');
		expect(plain(prose('Theorem 4.8 (Theorem 4.8 (rl-001F), display (20))', doc, true))).toBe('Theorem 4.8 (Theorem 4.8, display (20))');
		expect(plain(prose('Convention rl-0006(3) sets $q$ by rl-001B.', doc, true))).toBe('Convention 2.1(3) sets \\(q\\) by Proposition 4.5.');
	});
	it('makes each a link to its label where it can be followed, the label on hover', () => {
		expect(prose('By rl-001B.', { ...doc, go: () => {} }, true)).toBe('By <a class="named" href="#" data-label="rl-001B" title="rl-001B">Proposition 4.5</a>.');
		expect(prose('By rl-001B.', doc, true)).toBe('By <span class="named" title="rl-001B">Proposition 4.5</span>.');
	});
	it('names a library node by its work and result, and leaves what no label names as written', () => {
		expect(plain(prose('As in Lemma q-0042, see q-0001-ref.', { ...doc, nodes: { 'q-0042': 'Man12 Lemma 2.1', 'q-0001-ref': 'Man12' } }, true))).toBe('As in Man12 Lemma 2.1, see Man12.');
		for (const text of ['rl-0099 and xrl-001B and rl-001Bx', 'the main result', 'in $rl-001B$', 'rl-001B.tex'])
			expect(prose(text, doc, true)).not.toContain('class="named"');
		expect(prose('By rl-001B.', doc)).toBe('By rl-001B.');
	});
});

describe('a document’s macros in its fragments', () => {
	const draft = { macros: definitionsOf({ potE: '\\check{E}', pair: ['\\langle #1, #2\\rangle', 2, 'x'] }) };
	it('are written out in its formulas, an optional argument’s default kept, before MathJax sees them', () => {
		expect(prose('so $\\potE^f$ and \\[\\pair{a} \\pair[b]{c}\\] in \\potE', draft)).toBe('so \\({\\check{E}}^f\\) and \\[{\\langle x, a\\rangle} {\\langle b, c\\rangle}\\] in \\potE');
		expect(changed('$\\potE$', '$\\potE^f$', draft)).toBe('<del>\\({\\check{E}}\\)</del><ins>\\({\\check{E}}^f\\)</ins>');
	});
	it('are unknown to another document’s', () => {
		expect(prose('so $\\potE^f$', { macros: definitionsOf({}) })).toBe('so \\(\\potE^f\\)');
		expect(prose('so $\\potE^f$')).toBe('so \\(\\potE^f\\)');
	});
});
