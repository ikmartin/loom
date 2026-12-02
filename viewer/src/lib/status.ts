// What the footer says of the PDF on screen: whether it is the document as last saved.

import type { State } from './api';

export type Tone = 'current' | 'busy' | 'failed' | 'offline';

/** The footer's tone and words for `state`, with `connected` whether the server answers and `showing` whether a PDF is on screen. */
export function statusOf(state: State | null, connected: boolean, showing: boolean): { tone: Tone; words: string } {
	if (!connected) return { tone: 'offline', words: 'not connected to loom serve' };
	if (state === null) return { tone: 'busy', words: 'connecting' };
	if (state.compiling) return { tone: 'busy', words: 'compiling' };
	if (state.last && !state.last.ok)
		return { tone: 'failed', words: showing ? 'did not compile; showing the last good PDF' : 'did not compile' };
	if (state.pdf === null) return { tone: 'busy', words: 'waiting for the first compile' };
	return { tone: 'current', words: '' };
}

/** Where a failed compile stopped, in the reader's words: `draft.tex, line 12`, or the file alone. */
export function stoppedAt(file: string | null, line: number | null): string {
	if (!file) return '';
	return line === null ? file : `${file}, line ${line}`;
}
