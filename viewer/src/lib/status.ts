// What Docs' pane head says of the PDF on screen: whether it is the document as last saved, and, quietly, any command loom supplies that the paper does not define. While loom serve does not answer, it says it is connecting, as before the first answer; the band atop the panes says why.

import type { Doc } from './api';
import { docs as words } from './words/docs';

export type Tone = 'current' | 'busy' | 'failed';

/** The head's tone and words for a document as it stands (`doc`, null before `loom serve` has said), with `heard` whether the server answers now, `showing` whether a PDF is on screen and `provided` the commands loom defined for it; while the PDF is current, words only where loom supplies a command. */
export function statusOf(heard: boolean, doc: Doc | null, showing: boolean, provided: string[] = []): { tone: Tone; words: string } {
	if (!heard) return { tone: 'busy', words: words.compile.connecting };
	if (doc?.gone) return { tone: 'failed', words: words.compile.gone[doc.gone] };
	if (doc?.compiling) return { tone: 'busy', words: words.compile.compiling };
	if (doc?.last && !doc.last.ok) return { tone: 'failed', words: showing ? words.compile.failedShowing : words.compile.failed };
	if ((doc?.pdf ?? null) === null) return { tone: 'busy', words: words.compile.first };
	return { tone: 'current', words: provided.length ? words.compile.supplies(provided) : '' };
}

/** Where a failed compile stopped, in the reader's words: `draft.tex, line 12`, or the file alone. */
export function stoppedAt(file: string | null, line: number | null): string {
	if (!file) return '';
	return line === null ? file : `${file}, line ${line}`;
}
