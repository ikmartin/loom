import { describe, expect, it } from 'vitest';
import { classOf, forPerson, groupProblems, messageSaid, movedOut, ownerOf, partsOf, splitFixes, titleOf, yoursCount } from './diagnostics';
import type { Diagnostic } from './manifest/types';

const d = (code: string, more: Partial<Diagnostic> = {}): Diagnostic => ({ severity: 'error', code, message: `${code} said`, locations: [], keys: [], ...more });

describe('Problems', () => {
	it('says whose each diagnostic is, the person being whose a publisher that does not say leaves it', () => {
		expect(ownerOf(d('dangling-link'))).toBe('person');
		expect(ownerOf(d('dangling-link', { owner: 'copy' }))).toBe('copy');
		expect(ownerOf(d('dangling-link', { owner: 'someone new' }))).toBe('person');
	});

	it("shows a person the problems in their own LaTeX alone, and leaves loom's model and its own difficulties in the manifest", () => {
		expect([classOf(d('a')), classOf(d('a', { class: 'model' })), classOf(d('a', { class: 'internal' })), classOf(d('a', { class: 'someday' }))]).toEqual(['latex', 'model', 'internal', 'latex']);
		const items = [
			d('loom:compile-failed', { class: 'latex' }),
			d('loom:unattached-proof', { class: 'model', severity: 'warning' }),
			d('loom:history-corrupt', { class: 'internal' }),
			d('duplicate-id', { class: 'model', severity: 'warning' }),
			d('duplicate-id', { class: 'latex' }),
			d('other:said-nothing')
		];
		expect(forPerson(items).map((x) => [x.code, x.class ?? '-'])).toEqual([
			['loom:compile-failed', 'latex'],
			['duplicate-id', 'latex'],
			['other:said-nothing', '-']
		]);
		// Review counts the person's errors and warnings in their LaTeX, and the manifest still holds every one
		const m = { diagnostics: [...items, d('loom:compile-errors', { class: 'latex', owner: 'copy' }), d('dangling-link', { class: 'latex', severity: 'info' })] };
		expect(yoursCount(m)).toBe(3);
		expect(m.diagnostics.map((x) => x.code)).toContain('loom:unattached-proof');
		expect([titleOf(d('loom:compile-failed')), titleOf(d('loom:compile-errors'))]).toEqual(['A document did not compile', 'A document compiled with errors']);
	});

	it('leaves out a link a pending move left going nowhere where Review serves Moved files, and counts it apart', () => {
		const items = [d('loom:link-target-missing', { severity: 'warning', moved: 'notes' }), d('loom:link-target-missing', { severity: 'warning' }), d('loom:compile-failed')];
		expect(forPerson(items, true).map((x) => x.moved ?? '-')).toEqual(['-', '-']);
		expect(movedOut(items).map((x) => x.moved)).toEqual(['notes']);
		expect(yoursCount({ diagnostics: items }, true)).toBe(2);
		// a viewer without Review's lists has no Moved files to follow it, so it shows every one
		expect(forPerson(items)).toHaveLength(3);
		expect(yoursCount({ diagnostics: items })).toBe(3);
	});

	it("puts the person's errors and warnings first and every remark apart, whoever's it is", () => {
		const parts = partsOf([
			d('a'),
			d('b', { severity: 'warning' }),
			d('c', { owner: 'copy' }),
			d('f', { severity: 'info', owner: 'copy' }),
			d('g', { severity: 'info' })
		]);
		expect([parts.yours, parts.copy, parts.remarks].map((xs) => xs.map((x) => x.code))).toEqual([['a', 'b'], ['c'], ['f', 'g']]);
	});

	it('titles a problem by what is wrong, two codes that say one thing as one group, and an unknown code by its message', () => {
		expect(titleOf(d('dangling-link'))).toBe('A reference points nowhere');
		// a Markdown file's link that goes nowhere is the person's, said by what is missing
		expect(['loom:link-target-missing', 'loom:link-place-missing', 'loom:link-work-unknown'].map((c) => titleOf(d(c, { message: c })))).toEqual(['A link to something that is not there', 'A link to a heading or place that is not there', 'A link to a work the library does not hold']);
		expect(titleOf(d('x:snippet-failed', { severity: 'warning' }))).toBe('TeX could not make a text, shown as its source');
		// an entry of the person's bibliography that the library cannot take is theirs to change, said by what is wrong
		expect(titleOf(d('loom:bib-entry-refused', { severity: 'warning' }))).toBe('A bibliography entry the library cannot take');
		expect(titleOf(d('zzz:made-up', { message: 'Something new.' }))).toBe('Something new.');
		const groups = groupProblems([d('zzz:made-up', { severity: 'info' }), d('loom:duplicate-label'), d('duplicate-id'), d('duplicate-id'), d('dangling-link', { severity: 'warning' })]);
		expect(groups.map((g) => [g.title, g.items.length, g.codes])).toEqual([
			['Defined twice', 3, ['loom:duplicate-label', 'duplicate-id']],
			['A reference points nowhere', 1, ['dangling-link']],
			['zzz:made-up said', 1, ['zzz:made-up']]
		]);
	});

	it("says each key a problem names as a reader names it, never by loom's id, with an agent's copy beside the person's document", () => {
		const m = {
			masters: [{ path: 'drafting/main.tex', default: true }, { path: '.loom/agents/copies/aidoc.tex' }],
			nodes: {
				'dm-0004': { taxon: 'Remark', numbers: { 'drafting/main.tex': { number: '2.1' } } },
				'dm-0005': { taxon: 'Proposition', numbers: { 'drafting/main.tex': { number: '2.2' } } },
				'dm-0005/proof': { kind: 'proof', taxon: 'proof', numbers: {} },
				'dm-0004-ai': { taxon: 'Remark', numbers: { '.loom/agents/copies/aidoc.tex': { number: '2.1' } } }
			},
			keys: { 'dm-0005/proof': { node: 'dm-0005' } }
		};
		const loose = d('loom:reference-to-loose', { message: 'dm-0005 refers to dm-0004-ai, which its master does not reach', keys: ['dm-0005', 'dm-0004-ai'] });
		expect(messageSaid(m, loose)).toBe('Proposition 2.2 refers to Remark 2.1, which its master does not reach');
		const cycle = d('loom:dependency-cycle', { message: 'statement dependencies form a cycle: dm-0005 -> dm-0004 -> dm-0005', keys: ['dm-0005', 'dm-0004'] });
		expect(messageSaid(m, cycle)).toBe('statement dependencies form a cycle: Proposition 2.2 -> Remark 2.1 -> Proposition 2.2');
		// a longer key holding a named one is not cut; a key the manifest does not hold stays as written
		expect(messageSaid(m, d('x', { message: 'dm-0005/proof and dm-0099 and dm-0005', keys: ['dm-0005', 'dm-0099'] }))).toBe('dm-0005/proof and dm-0099 and Proposition 2.2');
		expect(messageSaid(m, d('x', { message: 'dm-0005/proof cites nothing', keys: ['dm-0005/proof'] }))).toBe('proof of Proposition 2.2 cites nothing');
	});

	it("tells a fix a viewer may do as a button from every other, which is an agent's command", () => {
		const { acts, commands } = splitFixes(d('loom:agent-permissions-stale', { fixes: [{ label: 'bring them up to date', command: 'a', act: { endpoint: 'agents-update', body: {} } }, { label: 'by hand', command: 'b' }] }));
		expect([acts.map((f) => f.command), commands.map((f) => f.command)]).toEqual([['a'], ['b']]);
	});
});
