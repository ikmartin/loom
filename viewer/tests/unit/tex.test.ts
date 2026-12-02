import { describe, expect, it } from 'vitest';
import { prose } from '../../src/lib/tex';

describe('a fragment of LaTeX as it reads', () => {
	it('keeps its formulas for MathJax and turns a sentence’s commands into what they mean', () => {
		expect(prose('Let $X$ be \\emph{proper}~\\cite[Thm.~2]{rom} by \\eqref{eq:1}.\\label{x}% note')).toBe('Let \\(X\\) be <em>proper</em> [rom, Thm. 2] by eq:1.');
		expect(prose('$$a<b$$ and \\begin{itemize}\\end{itemize} \\begin{align}x\\end{align}')).toBe(
			'\\[a&lt;b\\] and <span class="tex2jax_ignore">\\begin{itemize}</span><span class="tex2jax_ignore">\\end{itemize}</span> \\begin{align}x\\end{align}'
		);
	});
});
