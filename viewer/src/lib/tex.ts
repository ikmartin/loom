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
export function marked(tex: string, span: [number, number] | null, insert?: string, names: Names = {}): string {
	if (!span || inMath(tex, span[0]) || inMath(tex, span[1])) return prose(tex, names);
	const [a, b] = span;
	const html = prose(tex.slice(0, a) + OPEN + tex.slice(a, b) + (insert === undefined ? '' : SWAP + insert) + CLOSE + tex.slice(b), names);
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

/** What the PDF prints for a label (`refs`, its number; `heads`, a result's head, for cleveref) and a citation key (`cites`), from the report (`/api/report`'s `printed`). */
export type Names = { refs?: Record<string, string>; heads?: Record<string, string>; cites?: Record<string, string> };

/** Characters standing for a change's marks and a `\todo`'s, until `prose` has escaped the rest. */
const DEL = '';
const DEL_END = '';
const INS = '';
const INS_END = '';
const TODO = '';
const TODO_END = '';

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

/** A formula's TeX in the tokens a change inside it is marked by: a control sequence, a group in braces whole, or one character. */
const TOKEN = /\\[A-Za-z]+\*?|\\.|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\S/g;
/** What closes each delimiter a formula opens with. */
const CLOSER: Record<string, string> = { '\\(': '\\)', '\\[': '\\]', $$: '$$', $: '$' };

/** Formula `was` become `now`, marked token by token as one formula: struck tokens faint and struck through, added ones on the suggestion's wash (`Tex.svelte` colours both), a changed script kept to its base and set at the formula's size; '' where they are not delimited alike or hold what a mark would break (an alignment, `\left`, a brace beyond three levels). */
export function within(was: string, now: string): string {
	const open = /^(?:\\\(|\\\[|\$\$|\$)/.exec(was)?.[0] ?? '';
	const close = CLOSER[open];
	if (!close || !now.startsWith(open) || !was.endsWith(close) || !now.endsWith(close) || pieces(was).length + pieces(now).length > 2) return '';
	const [a, b] = [was, now].map((f) => f.slice(open.length, f.length - close.length).match(TOKEN) ?? []);
	if ([...a, ...b].some((t) => /^(?:[{}&]|\\\\|\\left|\\right|\\begin|\\end)$/.test(t))) return '';
	const ops = diff(a, b);
	let out = '';
	for (let k = 0; k < ops.length; ) {
		if (ops[k][0] === 0) {
			out += `${ops[k++][1]} `;
			continue;
		}
		// a run ending in a script's `_` or `^` takes the script's argument into both sides
		let [old, add] = ['', ''];
		while (k < ops.length && (ops[k][0] !== 0 || /[_^] $/.test(old) || /[_^] $/.test(add))) {
			const [sign, t] = ops[k++];
			if (sign <= 0) old += `${t} `;
			if (sign >= 0) add += `${t} `;
		}
		const run = (old ? `\\class{loom-del}{\\enclose{horizontalstrike}{${old}}}` : '') + (add ? `\\class{loom-ins}{\\bbox[#F3DDD5]{${add}}}` : '');
		// a change in a script is set at the formula's own size, so its struck and added words can be read
		out += /[_^] $/.test(out) ? `{\\textstyle ${run}} ` : `${run} `;
	}
	return open + out.trimEnd() + close;
}

/** HTML for how `was` became `now`: each run of changes as its old pieces struck, then its new ones marked, a formula changed into another marked inside it (`within`); given `context`, only that many words either side of the changes, the rest elided, and a run whose old pieces are longer than `long` characters shows its new ones first. */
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
			const [struck, marked] = [old ? DEL + old + DEL_END : '', add ? INS + add + INS_END : ''];
			tex += (old && add && within(old.trim(), add.trim())) || (old.length > long ? marked + struck : struck + marked);
			k--;
		}
	}
	const html = prose(tex + (b < ops.length - 1 ? ' …' : ''), names);
	return html.replaceAll(DEL, '<del>').replaceAll(DEL_END, '</del>').replaceAll(INS, '<ins>').replaceAll(INS_END, '</ins>');
}

/** Words cut from inside a formula, set as one: where `math` says so, or, not knowing, where they hold a sub- or superscript and no delimiter or run of words. */
export function fragment(tex: string, math?: boolean): string {
	const looks = /[_^]/.test(tex) && !/\$|\\[([]|\\begin|[A-Za-z]{2,}\s+[A-Za-z]{2,}/.test(tex);
	return (math ?? looks) ? `\\(${tex}\\)` : tex;
}

/** HTML for a fragment of LaTeX: escaped, comments, labels and what prints nothing (`\lean`, `\uses`) dropped, `$` delimiters as `\(` and `\[`, a citation and a reference as the PDF prints them (`names`), else the key, a `\todo` marked in place, a list's items on lines of their own. */
export function prose(tex: string, names: Names = {}): string {
	const one = (kind: string, key: string) => (kind === 'eq' ? `(${names.refs?.[key] ?? key})` : (kind && names.heads?.[key]) || names.refs?.[key] || key);
	let out = tex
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
		.replace(/~/g, ' ')
		.replace(/[&<>"]/g, (c) => ESCAPE[c]);
	for (const [re, open, close] of MARKUP) out = out.replace(re, (_, inner: string) => open + inner + close);
	return lists(out.replaceAll(TODO, '<mark class="todo">').replaceAll(TODO_END, '</mark>'))
		.replace(/(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$/g, (_, m: string) => `\\[${m}\\]`)
		.replace(/(?<!\\)\$([^$]+?)(?<!\\)\$/g, (_, m: string) => `\\(${m}\\)`)
		.replace(/\\(?:begin|end)\{([^{}]*)\}/g, (all: string, env: string) => (MATH.test(env) ? all : `<span class="tex2jax_ignore">${all}</span>`));
}
