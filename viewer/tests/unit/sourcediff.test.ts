import { describe, expect, it } from 'vitest';
import { sourceDiff, type Row } from '../../src/lib/sourcediff';

/** Each row as git prints it, the changed parts in [brackets]. */
const shown = (rows: Row[]) => rows.map((r) => (r.sign === '…' ? `… ${r.skipped}` : r.sign + r.parts.map(([c, t]) => (c ? `[${t}]` : t)).join('')));

describe('a suggestion’s source as a diff', () => {
	it('shows a changed line removed then added, marking the tokens that changed inside a formula', () => {
		expect(shown(sourceDiff('Let $f(x) = x^2 + 1$ be given.', 'Let $f(x) = x^3 + 1$ be given.'))).toEqual(['-Let $f(x) = x^[2] + 1$ be given.', '+Let $f(x) = x^[3] + 1$ be given.']);
		expect(shown(sourceDiff('a map \\phi : E \\to G', 'a map \\psi : E \\to G'))).toEqual(['-a map [\\phi] : E \\to G', '+a map [\\psi] : E \\to G']);
	});

	it('keeps unchanged lines as they stand, and a line added or removed whole is marked whole', () => {
		expect(shown(sourceDiff('one\n\\[ x \\]\nthree', 'one\n\\[ x \\]\n\\[ y \\]\nthree'))).toEqual([' one', ' \\[ x \\]', '+[\\[ y \\]]', ' three']);
		expect(shown(sourceDiff('one\ntwo\nthree', 'one\nthree'))).toEqual([' one', '-[two]', ' three']);
	});

	it('joins two changes a space apart into one mark, and pairs a run of lines token by token across their breaks', () => {
		expect(shown(sourceDiff('is surjective here', 'is onto everywhere here'))).toEqual(['-is [surjective] here', '+is [onto everywhere] here']);
		expect(shown(sourceDiff('\\begin{align}\n a &= b \\\\\n c &= d\n\\end{align}', '\\begin{align}\n a &= b + 1 \\\\\n c &= e\n\\end{align}'))).toEqual([
			' \\begin{align}',
			'- a &= b \\\\',
			'- c &= [d]',
			'+ a &= b [+ 1 ]\\\\',
			'+ c &= [e]',
			' \\end{align}'
		]);
	});

	it('leaves out a long run of kept lines between changes, keeping three either side', () => {
		const was = ['a', ...Array.from({ length: 10 }, (_, i) => `k${i}`), 'b'].join('\n');
		const now = ['A', ...Array.from({ length: 10 }, (_, i) => `k${i}`), 'B'].join('\n');
		expect(shown(sourceDiff(was, now))).toEqual(['-[a]', '+[A]', ' k0', ' k1', ' k2', '… 4', ' k7', ' k8', ' k9', '-[b]', '+[B]']);
		// none before the first change or after the last but those three
		expect(shown(sourceDiff(['x', 'y', 'z', 'w', 'v', 'old'].join('\n'), ['x', 'y', 'z', 'w', 'v', 'new'].join('\n')))).toEqual(['… 2', ' z', ' w', ' v', '-[old]', '+[new]']);
	});

	it('reads back each side whole from its rows', () => {
		const was = String.raw`Fix \(G_\bullet = [G_0 \to G_1]\) and \[ A^\chi_\bullet = [A_0 \xrightarrow{d_A} A_1] \] whose map is surjective.`;
		const now = was.replace('surjective', 'onto').replace('d_A', 'd');
		const rows = sourceDiff(was, now);
		const side = (s: string) => rows.filter((r) => r.sign === s || r.sign === ' ').map((r) => (r.sign === '…' ? '' : r.parts.map((p) => p[1]).join(''))).join('\n');
		expect(side('-')).toBe(was);
		expect(side('+')).toBe(now);
	});
});
