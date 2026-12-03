// Review's words: the queues in its column, the sentence that states the whole list, each item's row and what it opens to, and the acts on it.

/** The queues in Review's column, the catch-all first and the rest alphabetical by name. */
export const QUEUES = ['all', 'checks', 'gaps', 'notes', 'suggestions', 'tasks'] as const;
export type Queue = (typeof QUEUES)[number];

/** How many items, counted as the sentence atop the list counts them. */
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** A list's words joined as a sentence joins them: `a`, `a and b`, `a, b and c`. */
const joined = (parts: string[]) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`);

export const review = {
	/** Review's column: its section's head, and each queue's name, saying what waits and what is done to it. */
	queues: {
		head: 'Waiting',
		all: 'Everything to decide',
		checks: 'Checks to redo or discard',
		gaps: 'Gaps to fill',
		notes: 'Notes to resolve',
		suggestions: 'Suggestions to keep or discard',
		tasks: 'Tasks for the agent'
	} as Record<Queue | 'head', string>,
	/** The sentence atop the list, stating the whole of it before the list breaks it down. */
	whole: (n: Record<string, number>) => {
		const mine = [
			n.suggestions && count(n.suggestions, 'suggested edit', 'suggested edits'),
			n.notes && count(n.notes, 'note', 'notes'),
			n.checks && count(n.checks, 'check', 'checks'),
			n.gaps && count(n.gaps, 'gap', 'gaps')
		].filter((x): x is string => !!x);
		const yours = mine.length ? `Waiting for you: ${joined(mine)}.` : 'Nothing waits for you.';
		return n.tasks ? `${yours} Waiting for an agent: ${count(n.tasks, 'edit to redo', 'edits to redo')}.` : yours;
	},
	/** Under the sentence, while a queue other than the catch-all is chosen. */
	only: (queue: string) => `Showing ${queue.toLowerCase()}.`,
	/** Where the chosen queue holds nothing now. */
	none: 'Nothing here waits now.',
	/** The view's accessible name, and what shows before loom serve has answered. */
	name: 'Review',
	loading: 'reading what waits',
	/** Each row's kind, before what it stands on. */
	kind: (kind: string, state: string, by: string) =>
		({
			suggestion: `Suggested edit · ${by === 'person' ? 'yours' : by}${state === 'stale' ? ' · its words changed' : ''}`,
			task: 'Asked of an agent: redo this edit',
			note: `Note · ${by === 'person' ? 'yours' : by}`,
			check: state === 'lost' ? 'Your check, on nothing now' : 'Your check, gone stale',
			gap: 'Gap'
		})[kind] ?? kind,
	/** What a record or check on a removed statement stood on. */
	gone: (env: string, label: string) => `${env === 'prose' ? 'A paragraph' : `A ${env}`}${label ? ` (${label})` : ''} no longer in the document`,
	/** The row's fold, by whether it is open. */
	unfold: 'Show what it stands on',
	fold: 'Hide what it stands on',
	/** What a check gone stale or lost, and a gap, say in their row. */
	since: (changed: string[]) => `Since you checked it: ${changed.join('; ')}.`,
	lost: 'Its result is no longer found: its statement and its proof both changed, or it was removed.',
	gap: (g: { file: string; line: number; text: string }) => `\\todo at ${g.file} line ${g.line}${g.text ? `: ${g.text}` : ''}`,
	/** Opened: where it stands in the source, the words a note was filed on where they differ now, and what a stale edit, a task and a gap ask. */
	lines: (file: string, lines: [number, number]) => `${file}, lines ${lines[0]}–${lines[1]}`,
	filedOn: 'Filed on',
	why: 'Why',
	proof: 'Proof',
	stale: 'Its words have changed since it was filed, so it cannot be kept. Ask an agent to redo it on the text as it stands, or discard it.',
	task: 'An agent redoes it when you ask one for the tasks you left it in loom; its new edit then replaces this one here. Drop the task to decide on this edit yourself.',
	fill: 'Fill the gap in the source; the result can then be checked.',
	/** The acts, by name; hover text where the act needs saying. */
	acts: {
		keep: 'Keep',
		discard: 'Discard',
		resolve: 'Resolve',
		redo: 'Ask an agent to redo',
		drop: 'Drop',
		check: 'Check again',
		undo: 'Undo',
		reopen: 'Reopen'
	} as Record<string, string>,
	hints: {
		keep: 'Write the new text into the source in place of the old',
		discard: 'Close it without changing the source',
		resolve: 'Close the note; its mark leaves the page',
		redo: 'Leave a task for an agent: file this edit again on the text as it stands',
		drop: 'Take the task back; the stale edit waits for you again',
		check: 'Record that you checked this result again: its statement, its proof and what it uses, as shown'
	} as Record<string, string>,
	/** A row once acted on, kept where it stood until Review is left. */
	done: {
		kept: 'Kept in the source.',
		discarded: 'Discarded.',
		resolved: 'Resolved.',
		checked: 'Checked.'
	} as Record<string, string>,
	/** Why loom refused an act, by its code; the server's own message otherwise. */
	refused: (code: string | undefined, message: string | undefined) =>
		({ 'stale-pdf': 'A newer PDF replaced the one this was read against; try again.' })[code ?? ''] ?? message ?? 'loom serve did not answer.'
};
