// The leader: a chord (Ctrl-l unless the person chose another in Settings) after which one key names a command, as Doom Emacs's leader does; the list of those keys shows after it (`WhichKey.svelte`).

/** A chord by its physical key (`code`, so Alt-l is `KeyL` even where the layout types `¬`) and its modifiers. */
export type Chord = { ctrl: boolean; alt: boolean; meta: boolean; shift: boolean; code: string };

/** What a key event says of itself, which is all the leader reads. */
export type Pressed = Pick<KeyboardEvent, 'ctrlKey' | 'altKey' | 'metaKey' | 'shiftKey' | 'code' | 'key'>;

export const DEFAULT_LEADER: Chord = { ctrl: true, alt: false, meta: false, shift: false, code: 'KeyL' };

/** The commands, each by the key that runs it after the leader; which are offered depends on the view, and in Docs on what it shows (`DOCS`). */
export type Command = 'jump' | 'view' | 'tree' | 'settings' | 'docs' | 'library' | 'web' | 'review' | DocsCommand;
/** Docs' own: the page before and after and a page by number, zoom in and out and fit to the width, the marks shown or hidden, the next and the previous note or suggestion, the review copy in place of the paper or beside it, the tab before and after, the tab shown moved one place left or right, or closed, the other pane, and the tab shown moved there or its file open in both. */
export type DocsCommand = 'pageUp' | 'pageDown' | 'page' | 'zoomIn' | 'zoomOut' | 'fit' | 'marks' | 'next' | 'previous' | 'copy' | 'beside' | 'previousTab' | 'nextTab' | 'moveLeft' | 'moveRight' | 'otherPane' | 'across' | 'both' | 'close';
export const DOCS: readonly DocsCommand[] = ['pageUp', 'pageDown', 'page', 'zoomIn', 'zoomOut', 'fit', 'marks', 'next', 'previous', 'copy', 'beside', 'previousTab', 'nextTab', 'moveLeft', 'moveRight', 'otherPane', 'across', 'both', 'close'];
export const KEYS: Record<Command, string> = {
	jump: 'k',
	view: 'v',
	tree: 't',
	settings: 's',
	docs: 'd',
	library: 'l',
	web: 'w',
	review: 'r',
	pageUp: '[',
	pageDown: ']',
	page: 'g',
	zoomIn: '=',
	zoomOut: '-',
	fit: '0',
	marks: 'm',
	next: 'n',
	previous: 'p',
	copy: 'c',
	beside: 'b',
	previousTab: ',',
	nextTab: '.',
	moveLeft: '<',
	moveRight: '>',
	otherPane: 'o',
	across: '|',
	both: '\\',
	close: 'x'
};

const NAMED: Record<string, string> = {
	Semicolon: ';',
	Quote: "'",
	Comma: ',',
	Period: '.',
	Slash: '/',
	Backslash: '\\',
	BracketLeft: '[',
	BracketRight: ']',
	Minus: '-',
	Equal: '=',
	Backquote: '`',
	Space: 'Space'
};

/** The key a `code` names, as a person writes it: `KeyL` is `l`, `Digit1` is `1`. */
export function keyName(code: string): string {
	if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
	if (/^Digit\d$/.test(code)) return code.slice(5);
	return NAMED[code] ?? code;
}

/** A chord as a person writes it: `Ctrl-l`, `Alt-Shift-j`, `⌘-.`. */
export function describe(c: Chord): string {
	const mods = [c.ctrl && 'Ctrl', c.alt && 'Alt', c.meta && '⌘', c.shift && 'Shift'].filter(Boolean);
	return [...mods, keyName(c.code)].join('-');
}

/** Whether `e` is the chord `c`. */
export function matches(e: Pressed, c: Chord): boolean {
	return e.code === c.code && e.ctrlKey === c.ctrl && e.altKey === c.alt && e.metaKey === c.meta && e.shiftKey === c.shift;
}

/** Whether `e` is only a modifier going down, which neither ends the leader's wait nor records a chord. */
export function onlyModifier(e: Pressed): boolean {
	return ['Control', 'Alt', 'Meta', 'Shift', 'CapsLock', 'Fn'].includes(e.key);
}

/** Whether `e` is ⌘K (Ctrl-K off a Mac), which goes to a result whatever the leader. */
export function isJump(e: Pressed): boolean {
	return (e.metaKey || e.ctrlKey) && !e.altKey && e.code === 'KeyK';
}

/** The chord `e` would make as a leader, or why it cannot: a chord without Ctrl, Alt or ⌘ would be typed, and ⌘K is taken. */
export function chordOf(e: Pressed): Chord | 'needs-modifier' | 'taken' {
	if (!e.ctrlKey && !e.altKey && !e.metaKey) return 'needs-modifier';
	if (isJump(e)) return 'taken';
	return { ctrl: e.ctrlKey, alt: e.altKey, meta: e.metaKey, shift: e.shiftKey, code: e.code };
}

/** The command key pressed after the leader: a letter or digit by its physical key, whether or not Ctrl is still held; else the key itself, `+` read as `=`, the key it shares. */
export function commandKey(e: Pressed): string {
	return /^(Key[A-Z]|Digit\d)$/.test(e.code) ? keyName(e.code) : e.key === '+' ? '=' : e.key;
}

const MODS = { Ctrl: 'ctrl', Alt: 'alt', '⌘': 'meta', Shift: 'shift' } as const;

/** A chord as `describe` writes it, as the person's settings keep it, read back: the default where `said` is not one that can lead, as a hand-written `Ctrl-L` is not, a key being named in lower case. */
export function readChord(said: string | null): Chord {
	const c: Chord = { ctrl: false, alt: false, meta: false, shift: false, code: '' };
	let key = said ?? '';
	for (let m; (m = /^(Ctrl|Alt|⌘|Shift)-(?=.)/.exec(key)); key = key.slice(m[0].length)) c[MODS[m[1] as keyof typeof MODS]] = true;
	const named = Object.keys(NAMED).find((k) => NAMED[k] === key);
	// a key no letter, digit or mark names is written as its code, as `F5` or `ArrowLeft`
	c.code = /^[a-z]$/.test(key) ? `Key${key.toUpperCase()}` : /^\d$/.test(key) ? `Digit${key}` : (named ?? (/^[A-Z]\w+$/.test(key) ? key : ''));
	return c.code && (c.ctrl || c.alt || c.meta) && describe(c) === said ? c : DEFAULT_LEADER;
}
