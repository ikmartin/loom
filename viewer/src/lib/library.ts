// The library as `loom serve` gives it under `/api/library`: the works, a work with its results and where TeX set each on its kept PDF, a node's page; how a reference manager names a work, from its entry's names and title as they print; how a result stands, in one vocabulary; and a work's macros laid into a node's text, so it is drawn as its paper defines it and no other work's definitions leak into it.

import type { Block, Point } from './api';

/** A work as the list shows it: its entry's key, title (or, for an entry a paper's own bibliography printed, its note), authors (as BibTeX writes them) and year, whether a digest made it from a digested work's bibliography, its arXiv number, its kept PDF's hash, whether loom holds its TeX source, how many statements it has (stubs among them), how many of those the quilt's documents cite are not read, when it was last digested, whether it was ever digested whole, its entry as loom keeps it, and whether it may be taken out, as one added by hand that nothing rests on. */
export type Work = { id: string; key: string; title: string; authors: string; year: string; cited_by_work: boolean; arxiv: string; pdf: string | null; tex: boolean; results: number; stubs: number; cited_unread: number; proofs: number; digested: string | null; whole: boolean; entry: string; removable: boolean; removal_reason?: string };
/** A citation in a document of the quilt, as `/api/library/rests` gives it: the node cited, the document, its file and line, and the result of the document it stands in, or whose proof it stands in; null in prose. */
export type Rest = Brief & { document: string; file: string; line: number; within: { result: string; note: string; proof: boolean } | null };
/** A task the person asked of an agent in the library, and how it stands. */
export type Task = { id: string; kind: 'digest' | 'stubs'; work: string; time: string; state: 'open' | 'done' | 'dropped' };
/** `/api/library`: the works, those the quilt's documents cite, whether the person allows fetching from arXiv, the tasks, and the library's files that did not read. */
export type Shelf = { works: Work[]; cited: string[]; fetch: boolean; tasks: Task[]; problems: string[]; rekeyed?: { id: string; was: string; key: string }[] };
/** How one kind of confirmation stands on a node: `extracted` (matches on its own, as loom extracted it from TeX source), `unconfirmed`, `confirmed` or `stale`. */
export type Standing = 'extracted' | 'unconfirmed' | 'confirmed' | 'stale';
/** A node named: its id, its head as loom names it, whether it is a stub, its work and its number. */
export type Brief = { id: string; head: string; stub: boolean; work: string; number: string };
/** One of a work's results, in the paper's order, with how its confirmations stand and, where its digest's compile made the kept PDF, where TeX set it there. */
export type Row = Brief & { taxon: string; title: string; label: string; pages: string; proofs: string[]; matches?: Standing; lean?: Standing; start?: Point; stop?: Point | null };
/** `/api/library/work`: a work with its entry, its results and the text block of its kept PDF where its places are known. */
export type Opened = Work & { nodes: Row[]; block: Block | null; waiting: Record<string, string> };
/** A confirmation of a node: how it stands, its id and time, what changed since, and the Lean declarations it names. */
export type Said = { state: Standing; id: string | null; changed: string[]; time: string | null; lean: string[] };
/** `/api/library/node`: a node's header, body and hash, how it was made (`extracted`, `transcribed`, `edited`, `another hand`), its neighbours, its confirmations and its work's macros. */
export type Page = Brief & {
	kind: string;
	header: { taxon: string; number?: string; title?: string; source?: string; pages?: string; anchors?: Record<string, string> };
	body: string;
	hash: string;
	made: string;
	neighbours: Record<'uses' | 'used by' | 'proofs', Brief[]>;
	confirmations: { matches?: Said; lean?: Said };
	macros: { id: string; body: string } | null;
};

async function read<T>(path: string, get: typeof fetch): Promise<T> {
	const res = await get(path, { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as T;
}

export const shelfOf = (get: typeof fetch = fetch) => read<Shelf>('/api/library', get);
export const workOf = (id: string, get: typeof fetch = fetch) => read<Opened>(`/api/library/work?id=${encodeURIComponent(id)}`, get);
export const pageOf = (id: string, get: typeof fetch = fetch) => read<Page>(`/api/library/node?id=${encodeURIComponent(id)}`, get);
export const restsOf = (get: typeof fetch = fetch) => read<{ rests: Rest[] }>('/api/library/rests', get).then((r) => r.rests);
/** Whether a drag carries files from outside the browser, as one from the Finder does. */
export const carriesFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes('Files');
/** Whether the list of works holds work `w`: one a digest took from another work's bibliography only once the person gave it a PDF or digested it, and otherwise reached from a result's Uses. */
export const listed = (w: Pick<Work, 'cited_by_work' | 'pdf' | 'digested'>) => !w.cited_by_work || !!w.pdf || !!w.digested;
/** The works of the list (`listed`) whose title, authors, year and key hold each word of `query`, accents aside, by title. */
export function found(works: Work[], query: string): Work[] {
	const plain = (s: string) => decode(s).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
	const asked = plain(query).split(/\s+/).filter(Boolean);
	const said = (w: Work) => plain(`${w.title} ${w.authors} ${w.year} ${w.key}`);
	return works.filter((w) => listed(w) && asked.every((x) => said(w).includes(x))).sort((a, b) => decode(a.title).localeCompare(decode(b.title), undefined, { sensitivity: 'base', numeric: true }));
}
export const pdfUrl = (w: Pick<Work, 'id' | 'pdf'>) => `/api/library/pdf?id=${encodeURIComponent(w.id)}&v=${(w.pdf ?? '').slice(7, 19)}`;

/** TeX's accents on a letter, by the command, as the combining mark Unicode gives each. */
const ACCENTS: Record<string, string> = { "'": '́', '`': '̀', '^': '̂', '"': '̈', '~': '̃', '=': '̄', '.': '̇', u: '̆', v: '̌', H: '̋', c: '̧', k: '̨', r: '̊' };
const LETTERS: Record<string, string> = { o: 'ø', O: 'Ø', l: 'ł', L: 'Ł', ss: 'ß', ae: 'æ', AE: 'Æ', oe: 'œ', OE: 'Œ', aa: 'å', AA: 'Å', i: 'ı' };

/** An entry's field as it prints: TeX's accents and named letters as characters, braces dropped, dashes and ties as typeset; mathematics between `$` is kept. */
export function decode(tex: string): string {
	return tex
		.split(/(\$[^$]*\$)/)
		.map((part, i) => (i % 2 ? part : text(part)))
		.join('')
		.replace(/\s+/g, ' ')
		.trim();
}

function text(tex: string): string {
	return tex
		.replace(/\\([`'^"~=.uvHckr])\s*\{?\\?([A-Za-z])\}?/g, (_, a: string, x: string) => (x + ACCENTS[a]).normalize('NFC'))
		.replace(/\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i)(?![A-Za-z])\s*/g, (_, x: string) => LETTERS[x])
		.replace(/\\[A-Za-z]+\s*(?=\{)/g, '')
		.replace(/\\&/g, '&')
		.replace(/---/g, '—')
		.replace(/--/g, '–')
		.replace(/~/g, ' ')
		.replace(/[{}]/g, '');
}

/** The surnames of BibTeX's `author` field, in order: `Last, First` or `First Last`, a braced name kept whole; `others` stays as it is. */
export function surnames(authors: string): string[] {
	// braced groups stand aside while the names are split and each surname found, so `{van der Berg}` and `Kova{\v{c}}` stay whole
	const kept: string[] = [];
	const flat = authors.replace(/\{(?:[^{}]|\{[^{}]*\})*\}/g, (g) => `\u0000${kept.push(g) - 1}\u0001`);
	const back = (s: string) => decode(s.replace(/\u0000(\d+)\u0001/g, (_, k: string) => kept[Number(k)]));
	return flat
		.split(/\s+and\s+/i)
		.map((n) => n.trim())
		.filter(Boolean)
		.map((n) => back(n.includes(',') ? n.split(',')[0] : (n.split(/\s+/).at(-1) ?? n)));
}

/** How a reference manager names a work: `Smith 2024`, `Halberd and Ravel 2021`, `Vance et al. 2023`; for an entry that names no author, its title, else its key. */
export function short(w: Pick<Work, 'authors' | 'year' | 'title' | 'key'>): string {
	const who = byline(w.authors);
	return who ? `${who} ${w.year}`.trim() : decode(w.title) || w.key;
}

/** The authors as a list of works names them: `Smith`, `Halberd and Ravel`, `Vance et al.`; '' for none. */
export function byline(authors: string): string {
	const names = surnames(authors).filter((n) => n !== 'others');
	const many = names.length > 2 || /\band\s+others\s*$/i.test(authors);
	return !names.length ? '' : many ? `${names[0]} et al.` : names.join(' and ');
}

/** How a result stands on its paper, the one vocabulary every surface draws (`.status-mark` in `theme.css`): `matches` (extracted exactly from TeX source, or a transcription the person confirmed), `compare` (an agent's transcription not yet confirmed), `changed` (its text changed since it was confirmed) or `stub` (known from a citation and not read). */
export type Mark = 'matches' | 'compare' | 'changed' | 'stub';

export function markOf(r: Pick<Row, 'stub' | 'matches'>): Mark {
	if (r.stub) return 'stub';
	return r.matches === 'stale' ? 'changed' : r.matches === 'unconfirmed' ? 'compare' : 'matches';
}

/** A definition a work's macros node or a document's preamble makes: its parameters, the default of an optional first one, and its body. */
export type Macro = { n: number; optional?: string; body: string };

/** The definitions `/api/macros` gives, by name a body, or a body, its number of parameters and an optional first one's default, as `expand` takes them. */
export function definitionsOf(table: Record<string, string | [string, number, string?]>): Map<string, Macro> {
	return new Map(Object.entries(table).map(([name, d]) => [name, typeof d === 'string' ? { n: 0, body: d } : { n: d[1], optional: d[2], body: d[0] }]));
}

/** Offset just past the group `{…}` or `[…]` opening at `i`; -1 where none opens there or it is not closed. */
function group(s: string, i: number, open = '{', close = '}'): number {
	if (s[i] !== open) return -1;
	for (let depth = 0, j = i; j < s.length; j++) {
		if (s[j] === '\\') j++;
		else if (s[j] === open) depth++;
		else if (s[j] === close && --depth === 0) return j + 1;
	}
	return -1;
}

/** The definitions of a work's macros node that a formula can use: `\newcommand` and its kin with their parameters and an optional one's default, `\DeclareMathOperator` and `\def` without parameters; a package or anything else is left to MathJax. */
export function definitions(macros: string): Map<string, Macro> {
	const out = new Map<string, Macro>();
	const head = /\\(?:(?:re|provide)?newcommand|DeclareRobustCommand|(DeclareMathOperator)|def)(\*?)\s*\{?\s*\\([A-Za-z]+)\s*\}?/g;
	for (let m; (m = head.exec(macros)); ) {
		let i = m.index + m[0].length;
		const count = /^\s*\[(\d)\]/.exec(macros.slice(i));
		if (count) i += count[0].length;
		let optional: string | undefined;
		const skip = () => (i += /^\s*/.exec(macros.slice(i))![0].length);
		skip();
		if (count && macros[i] === '[') {
			const end = group(macros, i, '[', ']');
			optional = macros.slice(i + 1, end - 1);
			i = end;
			skip();
		}
		const end = group(macros, i);
		if (end < 0) continue;
		const body = macros.slice(i + 1, end - 1);
		out.set(m[3], { n: count ? Number(count[1]) : 0, optional, body: m[1] ? `\\operatorname${m[2]}{${body}}` : body });
		head.lastIndex = end;
	}
	return out;
}

/** `tex` with each of `defs` written out where it is used, its arguments put in its parameters' places, in at most `depth` passes so a definition that uses itself ends. */
export function expand(tex: string, defs: Map<string, Macro>, depth = 8): string {
	if (!defs.size) return tex;
	const names = [...defs.keys()].sort((a, b) => b.length - a.length).join('|');
	const use = new RegExp(`\\\\(${names})(?![A-Za-z])`, 'g');
	for (let pass = 0; pass < depth; pass++) {
		let changed = false;
		let out = '';
		let at = 0;
		for (let m; (m = use.exec(tex)); ) {
			const def = defs.get(m[1])!;
			let i = m.index + m[0].length;
			const args: string[] = [];
			for (let k = 0; k < def.n; k++) {
				i += /^\s*/.exec(tex.slice(i))![0].length;
				if (k === 0 && def.optional !== undefined) {
					const end = group(tex, i, '[', ']');
					args.push(end < 0 ? def.optional : tex.slice(i + 1, end - 1));
					if (end >= 0) i = end;
					continue;
				}
				const end = tex[i] === '{' ? group(tex, i) : tex[i] === '\\' ? i + (/^\\(?:[A-Za-z]+|.)/.exec(tex.slice(i))?.[0].length ?? 1) : i + 1;
				args.push(tex[i] === '{' ? tex.slice(i + 1, end - 1) : tex.slice(i, end));
				i = end;
			}
			out += `${tex.slice(at, m.index)}{${def.body.replace(/#(\d)/g, (_, d: string) => args[Number(d) - 1] ?? '')}}`;
			at = use.lastIndex = i;
			changed = true;
		}
		tex = out + tex.slice(at);
		if (!changed) break;
	}
	return tex;
}
