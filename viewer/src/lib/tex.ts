// A fragment of a paper's LaTeX as it reads: its formulas left for MathJax (`mathjax.ts`), the few text commands a sentence uses turned into what they mean, and anything else left as written, so nothing on screen silently misreads the source.
import { expand, type Macro } from './library';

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
	// an agent's comment opens with its kind in Markdown's bold, as the modes ask: **Gap, minor.**
	[/\*\*([^*\n]+)\*\*/g, '<strong>', '</strong>']
];
/** Environments MathJax typesets; any other `\begin` stays as written. */
const MATHS = "equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|split|aligned|gathered|cases|array|[pbvBV]?matrix";
const MATH = new RegExp(`^(?:${MATHS})\\*?$`);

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
export function marked(tex: string, span: [number, number] | null, insert?: string, names: Names = {}, said = false): string {
	if (!span || inMath(tex, span[0]) || inMath(tex, span[1])) return prose(tex, names, said);
	const [a, b] = span;
	const html = prose(tex.slice(0, a) + OPEN + tex.slice(a, b) + (insert === undefined ? '' : SWAP + insert) + CLOSE + tex.slice(b), names, said);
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

/** What stands round a fragment: whether it is a Markdown or Org file's text (`note`), whose formulas alone are LaTeX; else its document's macros, written out in its formulas before anything else is read (`macros`, `expand`), what the PDF prints for a label (`refs`, its number; `heads`, what a reference prints, a result's head) and a citation key (`cites`), and where a label stands (`at`), from the report (`/api/report`'s `printed`); each library node a record's words name, by its head (`nodes`); and what following a label named in them does (`go`). */
export type Names = { note?: boolean; macros?: Map<string, Macro>; refs?: Record<string, string>; heads?: Record<string, string>; cites?: Record<string, string>; at?: Record<string, { page: number; y: number }>; nodes?: Record<string, string>; go?: (label: string) => void };

/** Characters standing for a change's marks and a `\todo`'s, until `prose` has escaped the rest. */
const DEL = '';
const DEL_END = '';
const INS = '';
const INS_END = '';
const TODO = '';
const TODO_END = '';
/** Characters round the index of a result named in someone's words (`named`), until `prose` has escaped the rest. */
const NAME = '';
const NAME_END = '';

/** A formula, whole: delimited, or a mathematics environment. */
const FORMULA = new RegExp(`\\$\\$[\\s\\S]*?\\$\\$|\\$[^$]*\\$|\\\\\\([\\s\\S]*?\\\\\\)|\\\\\\[[\\s\\S]*?\\\\\\]|\\\\begin\\{(${MATHS})(\\*?)\\}[\\s\\S]*?\\\\end\\{\\1\\2\\}`, 'g');

/** A fragment of LaTeX in the pieces a change is marked by, so no mark cuts a formula: each formula whole, each run of space, each word. */
export function pieces(tex: string): string[] {
	const out: string[] = [];
	let at = 0;
	for (const m of tex.matchAll(FORMULA)) {
		out.push(...tex.slice(at, m.index).split(/(\s+)/), m[0]);
		at = m.index + m[0].length;
	}
	return [...out, ...tex.slice(at).split(/(\s+)/)].filter(Boolean);
}

/** The pieces of `a` and `b` as kept (0), struck (-1) and added (1), by their longest common run; a run of space matches any other. */
export function diff(a: string[], b: string[]): [number, string][] {
	const same = (x: string, y: string) => x === y || (!x.trim() && !y.trim());
	let head = 0;
	while (head < a.length && head < b.length && same(a[head], b[head])) head++;
	let tail = 0;
	while (tail < a.length - head && tail < b.length - head && same(a[a.length - 1 - tail], b[b.length - 1 - tail])) tail++;
	const x = a.slice(head, a.length - tail);
	const y = b.slice(head, b.length - tail);
	const L = Array.from({ length: x.length + 1 }, () => new Uint32Array(y.length + 1));
	for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) L[i][j] = same(x[i], y[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
	const mid: [number, string][] = [];
	for (let i = 0, j = 0; i < x.length || j < y.length; ) {
		if (i < x.length && j < y.length && same(x[i], y[j])) mid.push([0, y[(i++, j++)]]);
		else if (j < y.length && (i === x.length || L[i][j + 1] >= L[i + 1][j])) mid.push([1, y[j++]]);
		else mid.push([-1, x[i++]]);
	}
	return [...b.slice(0, head).map((t): [number, string] => [0, t]), ...mid, ...b.slice(b.length - tail).map((t): [number, string] => [0, t])];
}

/** HTML for how `was` became `now`: each run of changes as its old pieces struck, then its new ones marked, no formula cut, so one that changed shows whole, struck, then as it is now (a display struck row by row, `strike`); given `context`, only that many words either side of the changes, the rest elided, and a run whose old pieces are longer than `long` characters shows its new ones first. */
export function changed(was: string, now: string, names: Names = {}, context = Infinity, long = Infinity): string {
	const ops = diff(pieces(was), pieces(now));
	// a run of fewer than three kept words between two changes is taken into them, so a rewrite reads as old then new, not as confetti
	for (let k = 0, last = -1; k < ops.length; k++) {
		if (ops[k][0] === 0) continue;
		const kept = ops.slice(last + 1, k).filter((o) => o[1].trim()).length;
		if (last >= 0 && kept < 3) for (let j = last + 1; j < k; j++) if (ops[j][0] === 0) ops.splice(j, 1, [-1, ops[j][1]], [1, ops[j][1]]), (j++, k++);
		last = k;
	}
	const first = ops.findIndex((o) => o[0] !== 0);
	const last = ops.findLastIndex((o) => o[0] !== 0);
	if (first < 0) return prose(now, names);
	let [a, b] = [first, last];
	for (let w = 0; a > 0 && w < context; ) if (ops[--a][1].trim()) w++;
	for (let w = 0; b < ops.length - 1 && w < context; ) if (ops[++b][1].trim()) w++;
	let tex = a > 0 ? '… ' : '';
	for (let k = a; k <= b; k++) {
		if (ops[k][0] === 0) tex += ops[k][1];
		else {
			let [old, add] = ['', ''];
			for (; k <= b && ops[k][0] !== 0; k++) ops[k][0] < 0 ? (old += ops[k][1]) : (add += ops[k][1]);
			const [struck, marked] = [old ? DEL + old.replace(FORMULA, strike) + DEL_END : '', add ? INS + add + INS_END : ''];
			tex += old.length > long ? marked + struck : struck + marked;
			k--;
		}
	}
	const html = prose(tex + (b < ops.length - 1 ? ' …' : ''), names);
	return html.replaceAll(DEL, '<del>').replaceAll(DEL_END, '</del>').replaceAll(INS, '<ins>').replaceAll(INS_END, '</ins>');
}

/** A display struck, as `changed` strikes it: each cell of each row struck on its own, as one strike across the display would fall between its rows; left whole, for `Tex.svelte`'s strike, where a cell holds an environment or unbalanced braces. */
function strike(f: string): string {
	const m = /^(\\\[\s*(?:\\begin\{[^{}]*\})?|\$\$|\\begin\{[^{}]*\})([\s\S]*?)((?:\\end\{[^{}]*\}\s*)?\\\]|\$\$|\\end\{[^{}]*\})$/.exec(f);
	if (!m) return f;
	const cells = m[2].split(/(\\\\(?:\[[^\]]*\])?|(?<!(?<!\\)\\)&)/);
	const depth = (c: string) => [...c.replace(/\\[{}]/g, '')].reduce((d, ch) => (d < 0 ? d : d + (ch === '{' ? 1 : ch === '}' ? -1 : 0)), 0);
	if (cells.some((c) => /\\(?:begin|end)(?![A-Za-z])/.test(c) || depth(c) !== 0)) return f;
	return m[1] + cells.map((c, i) => (i % 2 || !c.trim() ? c : `\\class{loom-del}{\\enclose{horizontalstrike}{${c}}}`)).join('') + m[3];
}

/** Where a formula's TeX starts a cell or a row of an alignment: an unescaped `&`, or `\\`. */
const ROWS = /\\\\|(?:^|[^\\])&/;

/** Words cut from inside a formula, set as one: where `math` says so, or, not knowing, where they hold a sub- or superscript or an alignment's `&` or `\\`, and no delimiter or run of words; an alignment's rows as an `aligned` display, so they are set as the paper sets them. */
export function fragment(tex: string, math?: boolean): string {
	const looks = (/[_^]/.test(tex) || ROWS.test(tex)) && !/\$|\\[([]|\\begin|[A-Za-z]{2,}\s+[A-Za-z]{2,}/.test(tex);
	if (!(math ?? looks)) return tex;
	return ROWS.test(tex) ? `\\[\\begin{aligned}${tex}\\end{aligned}\\]` : `\\(${tex}\\)`;
}

/** HTML for a fragment of LaTeX: escaped, comments, labels and what prints nothing (`\lean`, `\uses`) dropped, `$` delimiters as `\(` and `\[`, a citation and a reference as the PDF prints them (`names`), else the key, a `\todo` marked in place, a list's items on lines of their own; given words someone wrote (`said`), each label and library id in them as `named` puts it; a note's text as it is written, but for its bold. */
export function prose(tex: string, names: Names = {}, said = false): string {
	const one = (kind: string, key: string) => (kind === 'eq' ? `(${names.refs?.[key] ?? key})` : (kind && names.heads?.[key]) || names.refs?.[key] || key);
	if (names.note) return formulas(tex.replace(/[&<>"]/g, (c) => ESCAPE[c]).replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>'));
	const defs = names.macros;
	let out = (defs ? tex.replace(FORMULA, (f) => expand(f, defs)) : tex)
		.replace(/(?<!\\)%[^\n]*/g, '')
		.replace(/\\(?:label|lean|uses)\{[^{}]*\}/g, '')
		.replace(/\\(?:noindent|smallskip|medskip|bigskip)(?![A-Za-z])\s*/g, '')
		.replace(/\\todo(?:\[[^\]]*\])?\{([^{}]*)\}/g, (_, text: string) => TODO + (text || '…') + TODO_END)
		.replace(/\\href\{[^{}]*\}\{([^{}]*)\}|\\url\{([^{}]*)\}/g, (_, text?: string, url?: string) => text ?? url ?? '')
		.replace(/---/g, '—')
		.replace(/(?<![-\\])--(?!-)/g, '–')
		.replace(/\\[A-Za-z]*cite[a-z]*\*?(?:\[([^\]]*)\])?\{([^{}]*)\}/g, (_, note: string | undefined, keys: string) => {
			const shown = keys.split(',').map((k) => names.cites?.[k.trim()] ?? k.trim());
			return `[${shown.join(', ')}${note ? `, ${note}` : ''}]`;
		})
		.replace(/\\(eq|c|C|auto)?ref\{([^{}]*)\}/g, (_, kind: string | undefined, keys: string) => keys.split(',').map((k) => one(kind ?? '', k.trim())).join(', '))
		.replace(/~/g, ' ');
	const found: [string, string][] = [];
	if (said) out = outside(out, (text) => named(text, names, found));
	out = out.replace(/[&<>"]/g, (c) => ESCAPE[c]);
	for (const [re, open, close] of MARKUP) out = out.replace(re, (_, inner: string) => open + inner + close);
	out = out.replace(new RegExp(`${NAME}(\\d+)${NAME_END}`, 'g'), (_, k: string) => {
		const [key, name] = found[Number(k)];
		const [label, head] = [key, name].map((x) => x.replace(/[&<>"]/g, (c) => ESCAPE[c]));
		return names.go && !names.nodes?.[key] ? `<a class="named" href="#" data-label="${label}" title="${label}">${head}</a>` : `<span class="named" title="${label}">${head}</span>`;
	});
	return formulas(lists(out.replaceAll(TODO, '<mark class="todo">').replaceAll(TODO_END, '</mark>')));
}

/** `tex` with `f` applied to what stands outside its formulas. */
function outside(tex: string, f: (text: string) => string): string {
	let out = '';
	let at = 0;
	for (const m of tex.matchAll(FORMULA)) {
		out += f(tex.slice(at, m.index)) + m[0];
		at = m.index + m[0].length;
	}
	return out + f(tex.slice(at));
}

const escaped = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** Words someone wrote, each whole word in them that is a label of the document (`names.heads`, `names.refs`) or a library node's id (`names.nodes`) put as what the PDF prints for it, the same head or kind written just before it taken in (`Proposition 4.5 (rl-001B)`, `Convention rl-0006`); each as its index in `found` between `NAME` and `NAME_END`. A label of letters alone is left as written, as it reads as a word. */
function named(text: string, names: Names, found: [string, string][]): string {
	const shown = (k: string) => names.heads?.[k] || names.refs?.[k] || names.nodes?.[k] || '';
	const keys = [...new Set([...Object.keys(names.heads ?? {}), ...Object.keys(names.refs ?? {}), ...Object.keys(names.nodes ?? {})])].filter((k) => /[^\p{L}]/u.test(k) && shown(k));
	if (!keys.length) return text;
	const alts = keys.sort((a, b) => b.length - a.length).map(escaped);
	const re = new RegExp(`(?<![\\p{L}\\p{N}_:./\\\\@-])(?:${alts.join('|')})(?![\\p{L}\\p{N}_:/@-]|\\.[\\p{L}\\p{N}])`, 'gu');
	let out = '';
	let last = 0;
	for (const m of text.matchAll(re)) {
		const name = shown(m[0]);
		let [before, end] = [text.slice(last, m.index), m.index + m[0].length];
		const close = /^\s*\)/.exec(text.slice(end));
		const head = new RegExp(`${escaped(name).replace(/ /g, '\\s+')}\\s*\\(\\s*$`).exec(before);
		const kind = name.split(' ').find((w) => /^\p{L}+$/u.test(w))?.toLowerCase();
		const word = /(\p{L}+)\s+$/u.exec(before);
		if (head && close) [before, end] = [before.slice(0, head.index), end + close[0].length];
		else if (word && word[1].toLowerCase() === kind) before = before.slice(0, word.index);
		out += before + NAME + (found.push([m[0], name]) - 1) + NAME_END;
		last = end;
	}
	return out + text.slice(last);
}

/** HTML for words loom tells as they print (`Labelled`), their formulas in `\(…\)`. */
export const told = (words: string): string => prose(words, { note: true });

/** `html` with its `$` delimiters as the ones MathJax reads, and an environment it does not typeset kept from it. */
function formulas(html: string): string {
	return html
		.replace(/(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$/g, (_, m: string) => `\\[${m}\\]`)
		.replace(/(?<!\\)\$([^$]+?)(?<!\\)\$/g, (_, m: string) => `\\(${m}\\)`)
		.replace(/\\(?:begin|end)\{([^{}]*)\}/g, (all: string, env: string) => (MATH.test(env) ? all : `<span class="tex2jax_ignore">${all}</span>`));
}
