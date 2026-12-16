import { describe, expect, it } from 'vitest';
import { decode, definitions, expand, found, listed, markOf, short, surnames, type Work } from '../../src/lib/library';

const work = (authors: string, year = '2024', title = 'Widgets', key = 'Smi24') => ({ authors, year, title, key });

describe('a work named as a reference manager names it', () => {
	it('takes each surname from either of BibTeX’s forms, a braced name whole and TeX’s accents as characters', () => {
		expect(surnames('Smith, Jane and Doe, John')).toEqual(['Smith', 'Doe']);
		expect(surnames('Jane Smith AND John {van der Berg}')).toEqual(['Smith', 'van der Berg']);
		expect(surnames('Kova{\\v{c}}, Ana and Gr{\\"o}bner, W.')).toEqual(['Kovač', 'Gröbner']);
		expect(surnames('{Anderson and Sons}')).toEqual(['Anderson and Sons']);
	});

	it('names one, two or many authors with the year, and an entry naming none by its title, else its key', () => {
		expect(short(work('Smith, Jane'))).toBe('Smith 2024');
		expect(short(work('Halberd, A. and Ravel, B.', '2021'))).toBe('Halberd and Ravel 2021');
		expect(short(work('Vance, A. and Ott, B. and Ruiz, C.', '2023'))).toBe('Vance et al. 2023');
		expect(short(work('Vance, A. and others', '2023'))).toBe('Vance et al. 2023');
		expect(short(work('', '', 'Virtual {pull-backs}'))).toBe('Virtual pull-backs');
		expect(short(work('', '', ''))).toBe('Smi24');
	});

	it('reads a title as it prints, keeping its mathematics', () => {
		expect(decode('{G}romov--{W}itten invariants of $\\mathbb{P}^1$')).toBe('Gromov–Witten invariants of $\\mathbb{P}^1$');
		expect(decode('Erd\\H{o}s~and P\\\'{o}lya')).toBe('Erdős and Pólya');
		expect(decode('\\textit{Stacks} Project')).toBe('Stacks Project');
	});
});

describe('which works the list holds', () => {
	const work = (more: { cited_by_work?: boolean; pdf?: string | null; digested?: string | null }) => ({ cited_by_work: false, pdf: null, digested: null, ...more });

	it('holds the person’s own works, and one only a digested work cites once they gave it a PDF or digested it', () => {
		expect(listed(work({}))).toBe(true);
		expect(listed(work({ cited_by_work: true }))).toBe(false);
		expect(listed(work({ cited_by_work: true, pdf: 'sha256:a' }))).toBe(true);
		expect(listed(work({ cited_by_work: true, digested: '2026-12-05T10:00:00+00:00' }))).toBe(true);
	});
});

describe('the works Docs lists', () => {
	it('are the Library’s, by title as it prints, found by words of their titles, authors, years and keys, accents aside', () => {
		const entry = (id: string, title: string, authors: string, year: string, cited_by_work = false) => ({ ...work(authors, year, title), id, key: `Key${id}_${year}`, cited_by_work, pdf: null, digested: null }) as unknown as Work;
		const works = [entry('w', '{W}idgets', 'Smith, Jane', '2024'), entry('e', 'On {\\\'e}tale maps', 'Kova{\\v{c}}, Ana', '2012'), entry('r', 'Remote', 'Smith, Jane', '2001', true)];
		const ids = (query: string) => found(works, query).map((w) => w.id);
		expect(ids('')).toEqual(['e', 'w']);
		expect([ids('kovac etale'), ids('Kovač'), ids('smith 2024'), ids('smith 2012'), ids('remote'), ids('keye_2012')]).toEqual([['e'], ['e'], ['w'], [], [], ['e']]);
	});
});

describe('how a result stands', () => {
	it('is one mark: a stub not read, a transcription to compare or changed since confirmed, and otherwise one that matches the paper', () => {
		expect(markOf({ stub: true })).toBe('stub');
		expect(markOf({ stub: false, matches: 'extracted' })).toBe('matches');
		expect(markOf({ stub: false, matches: 'confirmed' })).toBe('matches');
		expect(markOf({ stub: false, matches: 'unconfirmed' })).toBe('compare');
		expect(markOf({ stub: false, matches: 'stale' })).toBe('changed');
	});
});

describe('a work’s macros laid into a node', () => {
	const defs = definitions(
		'\\usepackage{amsmath}\n\\newcommand{\\Wid}{\\mathcal{W}}\n\\DeclareMathOperator{\\diam}{diam}\n\\newcommand\\pair[2]{\\langle #1, #2\\rangle}\n\\renewcommand{\\vec}[2][x]{#1_{#2}}\n\\def\\R{\\mathbb{R}}\n\\newcommand{\\loop}{\\loop}'
	);

	it('reads the definitions a formula can use, with their parameters and an optional one’s default', () => {
		expect([...defs.keys()].sort()).toEqual(['R', 'Wid', 'diam', 'loop', 'pair', 'vec']);
		expect(defs.get('diam')).toEqual({ n: 0, optional: undefined, body: '\\operatorname{diam}' });
		expect(defs.get('vec')).toEqual({ n: 2, optional: 'x', body: '#1_{#2}' });
	});

	it('writes each out where it is used, its arguments in place, and stops on one that uses itself', () => {
		expect(expand('$W \\subset \\Wid$ and $\\diam W$', defs)).toBe('$W \\subset {\\mathcal{W}}$ and ${\\operatorname{diam}} W$');
		expect(expand('$\\pair{a}{\\R}$, $\\pair ab$', defs)).toBe('${\\langle a, {\\mathbb{R}}\\rangle}$, ${\\langle a, b\\rangle}$');
		expect(expand('$\\vec{i} + \\vec[y]{j}$', defs)).toBe('${x_{i}} + {y_{j}}$');
		expect(expand('$\\Widget$', defs)).toBe('$\\Widget$');
		expect(expand('$\\loop$', defs, 3)).toBe('${{{\\loop}}}$');
	});
});
