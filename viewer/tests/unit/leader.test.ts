import { describe, expect, it } from 'vitest';
import { chordOf, commandKey, DEFAULT_LEADER, describe as said, isJump, matches, readChord, type Pressed } from '../../src/lib/leader';

const press = (code: string, key: string, mods: Partial<Pressed> = {}): Pressed => ({ ctrlKey: false, altKey: false, metaKey: false, shiftKey: false, code, key, ...mods });

describe('the leader', () => {
	it('is Ctrl-l by its physical key, held with exactly its modifiers', () => {
		expect(said(DEFAULT_LEADER)).toBe('Ctrl-l');
		expect(matches(press('KeyL', 'l', { ctrlKey: true }), DEFAULT_LEADER)).toBe(true);
		expect(matches(press('KeyL', 'L', { ctrlKey: true, shiftKey: true }), DEFAULT_LEADER)).toBe(false);
		expect(matches(press('KeyL', 'l'), DEFAULT_LEADER)).toBe(false);
	});

	it('is recorded from a chord holding Ctrl, Alt or ⌘, never a plain key or ⌘K', () => {
		expect(chordOf(press('KeyJ', '∆', { altKey: true }))).toEqual({ ctrl: false, alt: true, meta: false, shift: false, code: 'KeyJ' });
		expect(said({ ctrl: false, alt: true, meta: false, shift: true, code: 'Period' })).toBe('Alt-Shift-.');
		expect(chordOf(press('KeyJ', 'j'))).toBe('needs-modifier');
		expect(chordOf(press('KeyJ', 'J', { shiftKey: true }))).toBe('needs-modifier');
		expect(chordOf(press('KeyK', 'k', { metaKey: true }))).toBe('taken');
		expect(isJump(press('KeyK', 'k', { ctrlKey: true }))).toBe(true);
	});

	it('reads the key after it by its physical key, Ctrl held or not', () => {
		expect(commandKey(press('KeyT', 't'))).toBe('t');
		expect(commandKey(press('KeyT', 't', { ctrlKey: true }))).toBe('t');
		expect(commandKey(press('Digit2', '2'))).toBe('2');
		expect(commandKey(press('Escape', 'Escape'))).toBe('Escape');
		expect(commandKey(press('Equal', '+', { shiftKey: true }))).toBe('=');
		expect(commandKey(press('BracketRight', ']'))).toBe(']');
	});

	it('comes back from storage as it was kept, and as Ctrl-l from anything else', () => {
		const alt = { ctrl: false, alt: true, meta: false, shift: false, code: 'KeyJ' };
		expect(readChord(JSON.stringify(alt))).toEqual(alt);
		expect(readChord(null)).toEqual(DEFAULT_LEADER);
		expect(readChord('{"code": "KeyJ"}')).toEqual(DEFAULT_LEADER);
		expect(readChord(JSON.stringify({ ...alt, alt: false }))).toEqual(DEFAULT_LEADER);
		expect(readChord('not json')).toEqual(DEFAULT_LEADER);
	});
});
