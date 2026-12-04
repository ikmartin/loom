// Review's words: its column's queues and their hover cards, the sentence that states the whole list, each item's row and what it opens to, a stale confirmation's narrative, and the acts on each.
import { day } from './docs';

/** The person's queues in Review's column: Everything first, then the rest by name. Below a rule come what waits for an agent (`tasks`) and, at the column's foot, what was decided lately (`decided`). */
export const QUEUES = ['all', 'confirmations', 'notes', 'suggestions', 'todos'] as const;
export type Queue = (typeof QUEUES)[number] | 'tasks' | 'decided';

/** How many items, as the sentences count them. */
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Words joined as a sentence joins them: `a`, `a and b`, `a, b and c`. */
const joined = (parts: string[]) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`);

/** Who filed a record, as a row names them. */
const who = (by: string) => (by === 'person' ? 'yours' : by);

export const review = {
	/** Review's column: its label, each queue's name, saying what waits and what is done to it, and each one's hover card. */
	queues: {
		head: 'Waiting for you',
		all: 'Everything',
		confirmations: 'Confirmations to make or renew',
		notes: 'Notes to resolve',
		suggestions: 'Suggestions to keep or discard',
		todos: 'To-dos to finish',
		tasks: 'Waiting for an agent',
		decided: 'Decided'
	} as Record<Queue | 'head', string>,
	hovers: {
		all: 'All that waits for you, in one list.',
		confirmations: 'Results whose \\lean names their Lean, where you have not confirmed that the Lean states what the statement states, or where the statement, a result it uses or the Lean statement changed since you did. Read the two side by side, and confirm.',
		notes: 'Notes on your document, an agent’s or your own, still open. Read each, and resolve it.',
		suggestions: 'Edits proposed to your text, by an agent or by you. Keep or discard each.',
		todos: 'Results with a \\todo in their statement or a proof. Finish each in the source.',
		tasks: 'Work you asked of an agent that none has finished. Nothing here needs you.',
		decided: 'What you decided in the last seven days, newest first. Any of it can be taken back here.'
	} as Record<Queue, string>,
	/** The sentence atop the list, stating the whole before the list breaks it down; then, beside it, what waits for an agent, '' for nothing. */
	whole: (n: Partial<Record<Queue, number>>) => {
		const mine = [
			n.suggestions && count(n.suggestions, 'suggested edit', 'suggested edits'),
			n.notes && count(n.notes, 'note', 'notes'),
			n.confirmations && count(n.confirmations, 'confirmation', 'confirmations'),
			n.todos && count(n.todos, 'to-do', 'to-dos')
		].filter((x): x is string => !!x);
		return mine.length ? `Waiting for you: ${joined(mine)}.` : 'Nothing waits for you.';
	},
	agents: (n: Partial<Record<Queue, number>>) => (n.tasks ? `Waiting for an agent: ${count(n.tasks, 'edit to redo', 'edits to redo')}.` : ''),
	/** Atop the decided queue. */
	decided: (n: number) => (n ? `Decided in the last seven days: ${count(n, 'item', 'items')}, newest first. Any can be taken back.` : 'Nothing decided in the last seven days.'),
	/** Under the sentence, while a queue other than Everything is chosen. */
	only: (queue: string) => `Showing ${queue.toLowerCase()}.`,
	/** Where the chosen queue holds nothing now. */
	none: 'Nothing here waits now.',
	/** The view's accessible name, and what shows before loom serve has answered. */
	name: 'Review',
	loading: 'reading what waits',
	/** Each row's kind, before what it stands on. */
	kind: (kind: string, state: string, by: string, more: { redoes?: string; made?: boolean; done?: string | null } = {}) =>
		({
			suggestion: `Suggested edit · ${who(by)}${more.redoes ? ' · redone by an agent' : ''}${state === 'stale' && !more.done ? (more.made ? ' · already made' : ' · its words changed') : ''}`,
			task: 'Left for an agent to redo',
			note: `Note · ${who(by)}`,
			confirmation: more.done === 'confirmed' || state === 'confirmed' ? 'Your confirmation of its Lean' : state === 'stale' ? 'Your confirmation of its Lean, gone stale' : 'Its Lean, to confirm',
			gap: 'To-do'
		})[kind] ?? kind,
	/** What a record on a removed statement stood on. */
	gone: (env: string, label: string) => `${env === 'prose' ? 'A paragraph' : `A ${env}`}${label ? ` (${label})` : ''} no longer in the document`,
	/** The row's fold, by whether it is open. */
	unfold: 'Show what it stands on',
	fold: 'Hide what it stands on',
	/** What a confirmation to make or gone stale, and a to-do, say at rest. */
	since: (changed: string[]) => `Since you confirmed it: ${changed.join('; ')}.`,
	declared: (names: string[]) => `Its Lean: ${names.join(', ')}`,
	todo: (g: { line: number; text: string }) => g.text || `a to-do with no words, at line ${g.line}`,
	/** Opened: where it stands, the PDF at that place, a note's own words, and what a stale edit, a task and a to-do ask. */
	lines: (file: string, lines: [number, number]) => `${file}, lines ${lines[0]}–${lines[1]}`,
	see: (document: string) => `see it in ${document}`,
	seeHint: 'Show the PDF at this place, over Review',
	close: 'Close',
	filedOn: 'Filed on',
	why: 'Why',
	proof: 'Proof',
	stale: 'Its words have changed since it was filed, so it cannot be kept. Leave it for an agent to redo on the text as it stands, or discard it.',
	removed: 'What it was filed on is no longer in the document, so it cannot be kept. Discard it.',
	made: 'Already made in the source: its new text stands where its old text stood. Nothing is left to do but discard it.',
	task: 'Left for an agent. Tell one “do the tasks I left you in loom”; its new edit then takes this one’s place here. Drop the task to decide on this edit yourself.',
	fill: 'Finish the to-do in the source.',
	/** A stale confirmation, opened: what was confirmed, what changed since, part by part, and the question. */
	story: {
		confirmed: (head: string, time: string) => `You confirmed the Lean of ${head} on ${day(time)}.`,
		changed: 'What changed since',
		part: (part: string) => (part === 'statement' ? 'Its statement' : part.startsWith('lean:') ? `Lean’s ${part.slice(5)}` : `${part}, which it uses`),
		gone: 'No longer there, or no longer used.',
		asks: (head: string) => `Does its Lean still state what ${head} states?`
	},
	/** The acts, by name; hover text where the act needs saying. */
	acts: {
		keep: 'Keep',
		discard: 'Discard',
		resolve: 'Resolve',
		redo: 'Leave for an agent to redo',
		drop: 'Drop',
		confirm: 'Confirm',
		open: 'Confirm…',
		undo: 'Undo',
		reopen: 'Reopen',
		withdraw: 'Withdraw'
	} as Record<string, string>,
	hints: {
		keep: 'Write the new text into the source in place of the old',
		discard: 'Close it without changing the source',
		resolve: 'Close the note; its mark leaves the page',
		redo: 'Leave this edit for an agent to file again on the text as it stands. Tell an agent “do the tasks I left you in loom”.',
		drop: 'Take the task back; the stale edit waits for you again',
		confirm: 'Record that its Lean states what the statement states, as both stand now',
		open: 'Open it to read the statement beside its Lean, then confirm',
		withdraw: 'Take this confirmation back, as made by mistake; the one before it, if any, stands again'
	} as Record<string, string>,
	/** A row once acted on, kept where it stood until Review is left. */
	done: {
		kept: 'Kept in the source.',
		discarded: 'Discarded.',
		resolved: 'Resolved.',
		confirmed: 'Confirmed.',
		undone: 'Undone. It stands here again once the source compiles.',
		back: 'Taken back.',
		asked: '',
		dropped: 'Taken back from the agent.'
	} as Record<string, string>,
	/** A row the logs moved on from while the pointer rested on the list, in place of its acts. */
	moved: (redone: boolean) => (redone ? 'An agent redid this edit; move off the list to see it' : 'This changed since; move off the list to see it'),
	/** Why loom refused an act, by its code; the server's own message otherwise, as a sentence. */
	refused: (code: string | undefined, message: string | undefined) =>
		({ 'stale-pdf': 'A newer PDF replaced the one this was read against; try again.' })[code ?? ''] ??
		(message ? message.replace(/^(?!loom )[a-z](?=[a-z]* )/, (c) => c.toUpperCase()).replace(/(?<![.!?])$/, '.') : 'loom serve did not answer.')
};
