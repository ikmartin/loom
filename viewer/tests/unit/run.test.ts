import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { asked as read, MOST, NAME, VALUE, WORDS } from '../../src/lib/run';

const [file, says] = ['w/sim.html', 'Run sim.py'];
const asked = (said: object) => read(file, said);

describe('a run read from a page’s message', () => {
	it('is its words and each value as text, in the page’s order', () => {
		expect(asked({ says, values: { paths: 1e4, seed: '7', quick: true, 'σ²': -0.5, none: '' } })).toEqual({ file, says, values: [['paths', '10000'], ['seed', '7'], ['quick', 'true'], ['σ²', '-0.5'], ['none', '']] });
		expect(asked({ says })).toEqual({ file, says, values: [] });
		expect(asked({ says: 'Run <b>a</b> & שלום', values: JSON.parse('{"__proto__": "1"}') })).toEqual({ file, says: 'Run <b>a</b> & שלום', values: [['__proto__', '1']] });
	});

	it('is refused where it says nothing, or more than the person is shown whole', () => {
		for (const bad of [undefined, 7, '', '  ', 'x'.repeat(WORDS + 1)]) expect(asked({ says: bad })).toBe('words');
		for (const values of ['ab', null, [1], new Map([['a', 1]]), { a: null }, { a: {} }, { a: [1] }, { '': 1 }, { ['n'.repeat(NAME + 1)]: 1 }, { a: 'x'.repeat(VALUE + 1) }]) expect(asked({ says, values })).toBe('values');
		expect(read(`${'a'.repeat(WORDS)}.html`, { says })).toBe('file');
		expect(asked({ says, values: Object.fromEntries([...Array(MOST + 1).keys()].map((n) => [`n${n}`, n])) })).toBe('values');
	});

	it('is refused where a text holds what does not show: a control, a line break, a bidirectional mark, a blank that is no space', () => {
		for (const c of ['\n', '\r', '\t', '\0', '\x1b', '\u0085', ' ', '‮', '⁦', '‏', '​', '­', ' ', '　', 'ㅤ', '⠀', '️', '\u{e0110}', '\u{e0041}', '\ud800']) {
			const code = c.codePointAt(0)!.toString(16);
			for (const said of [{ says: `Run${c}a` }, { says, values: { [`n${c}m`]: 1 } }, { says, values: { n: `1${c}2` } }]) expect(asked(said), code).toBe('unseen');
			expect(read(`w/a${c}.html`, { says }), code).toBe('file');
		}
	});

	it('is bounded as loom.records files it', () => {
		const kept = readFileSync('../loom/src/loom/records.py', 'utf-8');
		expect(kept).toContain(`LONGEST, MOST = {"words": ${WORDS}, "file": ${WORDS}, "name": ${NAME}, "value": ${VALUE}}, ${MOST}`);
	});
});
