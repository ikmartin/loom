// What Docs' pane head says of the PDF on screen: whether it is the document as last saved, and, quietly, any command loom supplies that the paper does not define. Whether loom serve answers is the column's foot's to say.

import type { State } from './api';
import { docs as words } from './words/docs';

export type Tone = 'current' | 'busy' | 'failed';

/** The head's tone and words for `state`, with `showing` whether a PDF is on screen and `provided` the commands loom defined for it; while the PDF is current, words only where loom supplies a command. */
export function statusOf(state: State | null, showing: boolean, provided: string[] = []): { tone: Tone; words: string } {
	if (state === null) return { tone: 'busy', words: words.compile.connecting };
	if (state.document === null) return { tone: 'current', words: '' };
	if (state.compiling) return { tone: 'busy', words: words.compile.compiling };
	if (state.last && !state.last.ok) return { tone: 'failed', words: showing ? words.compile.failedShowing : words.compile.failed };
	if (state.pdf === null) return { tone: 'busy', words: words.compile.first };
	return { tone: 'current', words: provided.length ? words.compile.supplies(provided) : '' };
}

/** Where a failed compile stopped, in the reader's words: `draft.tex, line 12`, or the file alone. */
export function stoppedAt(file: string | null, line: number | null): string {
	if (!file) return '';
	return line === null ? file : `${file}, line ${line}`;
}
