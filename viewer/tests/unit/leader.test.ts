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

	it('comes back from the person’s settings as it is written there, and as Ctrl-l from anything else', () => {
		const chords = [
			{ ctrl: false, alt: true, meta: false, shift: false, code: 'KeyJ' },
			{ ctrl: true, alt: false, meta: true, shift: true, code: 'Minus' },
			{ ctrl: true, alt: false, meta: false, shift: false, code: 'Digit2' },
			{ ctrl: false, alt: false, meta: true, shift: false, code: 'Period' }
		];
		for (const c of chords) expect(readChord(said(c))).toEqual(c);
		expect(said(chords[1])).toBe('Ctrl-⌘-Shift--');
		expect(readChord('Alt-F5')).toEqual({ ctrl: false, alt: true, meta: false, shift: false, code: 'F5' });
		for (const no of [null, '', 'j', 'Shift-j', 'Ctrl-', 'ctrl-j', 'Ctrl-J', 'Ctrl-é']) expect(readChord(no)).toEqual(DEFAULT_LEADER);
	});
});
