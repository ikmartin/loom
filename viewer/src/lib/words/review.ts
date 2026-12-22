// Review's words: its column's queues and their hover cards, the sentence that states the whole list, each item's row and what it opens to, a stale confirmation's narrative, and the acts on each.
import { day, who as signed } from './docs';

/** The person's queues in Review's column, under Waiting for you: Everything first, then the rest by name. Below a rule come the to-dos in the source, what waits for an agent and the comments for agents (`BELOW`), and, at the column's foot, what was decided lately (`decided`). */
export const QUEUES = ['all', 'suggestions', 'comments', 'confirmations', 'pdfs', 'works'] as const;
export const BELOW = ['todos', 'tasks', 'agents'] as const;
export type Queue = (typeof QUEUES)[number] | (typeof BELOW)[number] | 'decided';

/** How many items, as the sentences count them. */
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Words joined as a sentence joins them: `a`, `a and b`, `a, b and c`. */
const joined = (parts: string[]) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`);

/** A document with how many open comments and suggestions stand on it, and how many of those are for agents. */
const counted = ([d, n, agents]: [string, number, number]) => `${d} (${n}${agents ? `, ${agents === n ? '' : `${agents} `}for agents` : ''})`;

/** Who filed a record, as a row names them. */
const who = (by: string, called = '', client = '') => (by === 'person' ? 'yours' : signed(by, '', called, client));

export const review = {
	/** Review's column: its label, each queue's name, saying what waits and what is done to it, and each one's hover card. */
	queues: {
		head: 'Waiting for you',
		all: 'Everything',
		suggestions: 'Suggestions to keep or discard',
		comments: 'Comments to answer or resolve',
		confirmations: 'Lean to confirm',
		pdfs: 'PDFs to copy',
		works: 'Works to add',
		todos: 'To-dos in the source',
		tasks: 'Waiting for an agent',
		agents: 'Comments for agents',
		decided: 'Decided'
	} as Record<Queue | 'head', string>,
	hovers: {
		all: 'All that waits for you, in one list: suggestions, comments an agent has spoken in, Lean to confirm, PDFs found for your works, and works agents propose for the library.',
		works: 'Works agents propose for the library, each with every use they gave: why, what they read and where. Add puts it in the library, its PDF with it where one can be had; Same as links it to a work the library holds; Decline asks why; Later moves it below the rest. Decided takes any back.',
		pdfs: 'PDFs loom found in your folder for works that lack one, each with what matched. Copy keeps one in the library; Not this sets it aside, and Decided takes that back.',
		confirmations: 'Results whose \\lean names their Lean, where you have not confirmed that the Lean states what the statement states, or where the statement, a result it uses or the Lean statement changed since you did. Read the two side by side, and confirm.',
		suggestions: 'Edits proposed to your text, by an agent or by you. Keep or discard each.',
		comments: 'Open comments an agent left, or replied to, unless your reply in one is left for an agent to answer. Reply to, resolve or delete each. A comment only you have written in never waits for you.',
		todos: 'Results with a \\todo in their statement or a proof, which the source itself holds. Finish each in the source.',
		tasks: 'Work you asked of an agent that none has finished. Nothing here needs you.',
		agents: 'Open comments an agent filed for agents to settle. None waits for you, unless an agent misjudged whose it is: look them over, and reply to one to make it yours. You may resolve or delete any.',
		decided: 'What you decided in the last seven days, and the comments agents resolved among themselves, each with why, and the runs they closed, each with their answer, newest first. Any but a run can be taken back here.'
	} as Record<Queue, string>,
	/** The sentence atop the list, stating the whole before the list breaks it down; then, beside it, what waits for an agent and how many comments are for agents, '' for nothing. */
	whole: (n: Partial<Record<Queue, number>>) => {
		const mine = [
			n.suggestions && count(n.suggestions, 'suggestion', 'suggestions'),
			n.comments && count(n.comments, 'comment', 'comments'),
			n.confirmations && `Lean to confirm on ${count(n.confirmations, 'result', 'results')}`,
			n.pdfs && count(n.pdfs, 'PDF to copy', 'PDFs to copy'),
			n.works && count(n.works, 'work to add', 'works to add')
		].filter((x): x is string => !!x);
		return mine.length ? `Waiting for you: ${joined(mine)}.` : 'Nothing waits for you.';
	},
	agents: (n: Partial<Record<Queue, number>>, works = 0, replies = 0, runs = 0) => {
		const edits = (n.tasks ?? 0) - works - replies - runs;
		const all = [edits && count(edits, 'edit to redo', 'edits to redo'), replies && count(replies, 'reply to answer', 'replies to answer'), works && count(works, 'work to read', 'works to read'), runs && count(runs, 'run to do', 'runs to do')].filter((x): x is string => !!x);
		return [all.length && `Waiting for an agent: ${joined(all)}.`, n.agents && `For agents: ${count(n.agents, 'comment', 'comments')}.`].filter(Boolean).join(' ');
	},
	/** A library's task, a reply left for an agent to answer, or a run, by what it asks, in place of a row's kind; and what it says opened. */
	asks: { digest: 'Left for an agent: digest this work', stubs: 'Left for an agent: read its cited results', reply: 'Left for an agent: answer your reply', run: 'Left for an agent: a run' },
	/** Before an agent's answer to a run, under Decided; and what a run's page asked for, opened. */
	ended: { done: 'An agent did it:', declined: 'An agent declined it:' } as Record<string, string>,
	asksOf: 'What the page asked for',
	/** A PDF found in the person's folder: the row's kind, by what matched, saying where its file matches another work too or other files match its work, and one set aside's under Decided; the file as it names itself; and, opened, where it was found, what matched, the doubles and what Copy and Not this do. */
	pdf: {
		kind: (how: string, also: number, rivals: number) => ['PDF found', ({ arxiv: 'by its arXiv number', doi: 'by its DOI', title: 'by its title and first author' } as Record<string, string>)[how], also && 'its file matches another work too', rivals && `${rivals + 1} files match this work`].filter(Boolean).join(' · '),
		aside: 'PDF set aside',
		file: (heading: string, pages: number, version: string) => [heading && `“${heading}”`, pages && count(pages, 'page', 'pages'), version && `arXiv ${version}`].filter(Boolean).join(', '),
		found: (path: string, file: string) => `Found at ${path}${file ? `: ${file}` : ''}.`,
		matched: (how: string, what: string) =>
			how === 'arxiv' ? `Its first page or its metadata names arXiv ${what}, as the work’s entry does.` : how === 'doi' ? `Its first page or its metadata names the DOI ${what}, as the work’s entry does.` : `It carries the work’s whole title, “${what}”, on its first page or as its title, and its first author’s surname.`,
		also: (works: string[]) => `The same file matches ${joined(works)} as well: copy it for the work it is, and set it aside for the other${works.length > 1 ? 's' : ''}.`,
		rivals: (n: number) => `${count(n, 'other file matches', 'other files match')} this work as well, each on a row of its own: copy the one that is it.`,
		what: 'Copy keeps a copy of the file in this quilt’s library, by its hash, as a PDF dropped on the work is kept; the file in your folder stays as it is. Not this sets it aside: no scan proposes it for this work again until Decided takes that back.'
	},
	/** A work an agent proposed: the row's kind, by its state or what was decided; before a use's why, and what else the use said; its PDF, by which can be had; and what its card says and asks. */
	work: {
		kind: (state: string, done: string | null, uses: number) =>
			({ added: 'Proposed work · added', same: 'Proposed work · the library’s already', declined: 'Proposed work · declined' } as Record<string, string>)[done ?? state] ??
			`Work proposed${uses > 1 ? ` · ${uses} uses` : ''}${state === 'later' ? ' · put off' : ''}`,
		by: (by: string, client: string, time: string) => `${signed(by, '', '', client)}, ${day(time)}:`,
		more: (u: { checked: string; where: string; at: string; file: string }) => [u.checked && `read its ${u.checked}`, u.where && `at ${u.where}`, u.at && `for ${u.at}`, u.file && `named ${u.file}`].filter(Boolean).join(' · '),
		uses: (n: number) => (n === 1 ? 'Its use' : `Its ${n} uses`),
		untitled: 'no title yet',
		gets: (how: string, file: string) =>
			({
				file: `Its PDF: ${file}, in this quilt, kept with it on Add.`,
				arxiv: 'Its PDF: arXiv’s, fetched on Add.',
				off: 'Its PDF is not fetched on Add: asking arXiv is off in Settings › Library.',
				none: 'No PDF comes with it: no use named one, and it has no arXiv number.'
			})[how] ?? '',
		held: (work: string) => `In the library already, as ${work}: Same as… links it.`,
		again: (reason: string) => `Proposed again after you declined it${reason ? `: “${reason}”` : ''}.`,
		decided: (done: string, key: string, reason: string) => ({ added: `Added as ${key}.`, same: `Linked to the library’s ${key}.`, declined: `Declined: ${reason}` } as Record<string, string>)[done] ?? '',
		pick: 'Which work of the library it is',
		filter: 'filter the works by title, author or key',
		nothing: 'No work of the library looks like it. Filter them above.',
		none: 'No work matches.',
		reason: 'Why decline it?',
		decline: 'Decline',
		cancel: 'cancel',
		cancelHint: 'Close this without deciding',
		unkept: (message: string) => `Added, but its PDF was not kept.${message ? ` ${message}` : ''}`,
		retry: 'try again',
		againHint: 'Try to keep its PDF again; the work stays added',
		done: { added: 'Added to the library.', same: 'Linked to the library’s work.', declined: 'Declined.', later: 'Moved below the rest.', back: 'Taken back.', unadded: 'Taken back; the work Add made left the library.' } as Record<string, string>
	},
	/** Before the last reply in a row's gist, by who wrote it. */
	decision: (action: string, name: string) => `${action} · ${name}`,
	replied: (by: string, called = '', client = '', name = '') => (by === 'person' ? (name ? `${name} replied` : 'You replied:') : `An ${signed('agent', '', called, client)} replied:`),
	/** Before the reason an agent gave for resolving a comment, under Decided. */
	closed: (called = '', client = '') => `Resolved by an ${signed('agent', '', called, client)}:`,
	asked: 'Left for an agent. Tell one “do the tasks I left you in loom”; Drop takes it back.',
	/** Atop the decided queue. */
	decided: (n: number, own = false) => (n ? `Decided${own ? ' by you' : ''} in the last seven days: ${count(n, 'item', 'items')}, newest first. ${own ? 'Any' : 'Any but a run'} can be taken back.` : own ? 'You decided nothing in the last seven days.' : 'Nothing decided in the last seven days.'),
	/** Review's column, its documents: its head, every one of them, and the hover card of each. */
	papers: {
		head: 'Documents',
		all: 'Every document',
		allHint: 'What waits in every document of this quilt, and in its library.',
		hint: (path: string) => `Only what waits in ${path}.`
	},
	/** Under the sentence, while a queue other than Everything is chosen, named as the column names it, or one document; '' for neither. */
	only: (queue: string, document = '') => (queue ? `Showing ${queue}${document ? ` in ${document} alone` : ''}.` : `Showing only ${document}.`),
	/** Beside it, the documents whose records no compile here has placed, each with how many stand on it and how many of those are for agents: they are listed once it is opened. */
	unplaced: (of: [string, number, number][]) =>
		`${joined(of.map(counted))} ${of.length === 1 ? 'has' : 'have'} comments or suggestions loom has not placed, as it has not compiled ${of.length === 1 ? 'it' : 'them'} here. Open ${of.length === 1 ? 'it' : 'each'} in Docs once to list them.`,
	/** Beside it, the names records stand on that no document of the quilt has now, each with how many. */
	lost: (of: [string, number, number][]) =>
		`${joined(of.map(counted))} ${of.length === 1 ? 'is no document' : 'are no documents'} of this quilt now: renamed, moved or deleted. The comments and suggestions on ${of.length === 1 ? 'it' : 'them'} are kept, and are listed again once a document has that name.`,
	/** Under Decided's sentence, how many comments agents resolved lately on documents it cannot list them of, not compiled here or no document now; and the switch between every decision and the person's own. */
	elsewhere: (of: [string, number][]) =>
		`Not listed: ${count(of.reduce((n, [, k]) => n + k, 0), 'comment', 'comments')} agents resolved on ${joined(of.map(([d]) => d))}, which ${of.length === 1 ? 'is' : 'are'} not compiled here or no longer in the quilt.`,
	own: 'Show only what you decided',
	every: (n: number) => `Show what agents resolved too (${n})`,
	/** Where the chosen queue holds nothing now. */
	none: 'Nothing here waits now.',
	/** The view's accessible name, and what shows before loom serve has answered. */
	name: 'Review',
	loading: 'reading what waits',
	/** Each row's kind, before what it stands on; a comment's or a suggestion's first word its variant's name where it carries one (`name`). */
	kind: (kind: string, state: string, by: string, more: { redoes?: string; made?: boolean; done?: string | null; name?: string; author?: string; called?: string; client?: string } = {}) =>
		({
			suggestion: `${more.name ?? 'Suggestion'} · ${more.author || who(by, '', more.client)}${more.redoes ? ' · redone by an agent' : ''}${state === 'stale' && !more.done ? (more.made ? ' · already made' : ' · its words changed') : ''}`,
			task: 'Left for an agent to redo',
			comment: `${more.name ?? 'Comment'} · ${more.author || who(by, more.called, more.client)}`,
			confirmation: more.done === 'confirmed' || state === 'confirmed' ? 'Your confirmation of its Lean' : state === 'stale' ? 'Your confirmation of its Lean, gone stale' : 'Lean to confirm',
			todo: 'To-do'
		})[kind] ?? kind,
	/** What a record on a removed statement stood on, or one on a statement loom cannot tell from another (`unsure`). */
	gone: (env: string, label: string, unsure: boolean) => `${env === 'prose' ? 'A paragraph' : `A ${env}`}${label ? ` (${label})` : ''} ${unsure ? 'loom cannot tell from another' : 'no longer in its document'}`,
	/** The row's fold, by whether it is open. */
	unfold: 'Show what it stands on',
	fold: 'Hide what it stands on',
	/** What a confirmation to make or gone stale, and a to-do, say at rest. */
	since: (changed: string[]) => `Since you confirmed it: ${changed.join('; ')}.`,
	declared: (names: string[]) => `Its Lean: ${names.join(', ')}`,
	todo: (g: { line: number; text: string }) => g.text || `a to-do with no words, at line ${g.line}`,
	/** Opened: where it stands, the PDF at that place, a comment's own words, and what a stale edit, a task and a to-do ask. */
	lines: (file: string, lines: [number, number]) => `${file}, ${lines[0] === lines[1] ? `line ${lines[0]}` : `lines ${lines[0]}–${lines[1]}`}`,
	see: (document: string) => `see it in ${document}`,
	seeHint: (note: boolean) => `Show the ${note ? 'file' : 'PDF'} at this place, over Review`,
	close: 'Close',
	filedOn: 'Filed on',
	why: 'Why',
	/** Beside a suggestion kept with the person's edit: what the agent proposed. */
	proposed: 'Proposed',
	proof: 'Proof',
	stale: 'Its words have changed since it was filed, so it cannot be kept. Leave it for an agent to redo on the text as it stands, or discard it.',
	removed: 'What it was filed on is no longer in its document, so it cannot be kept. Discard it.',
	ambiguous: 'What it was filed on stands, or stood, more than once in its document, so loom cannot tell which it was and it cannot be kept. Discard it.',
	made: 'Already made in the source: its new text stands where its old text stood. Nothing is left to do but discard it.',
	task: 'Left for an agent. Tell one “do the tasks I left you in loom”; its new edit then takes this one’s place here. Drop the task to decide on this edit yourself.',
	fill: 'Finish the to-do in the source.',
	/** A stale confirmation, opened: what was confirmed, the head over what changed since (each part named as the card names it), and the question. */
	story: {
		confirmed: (head: string, time: string) => `You confirmed the Lean of ${head} on ${day(time)}.`,
		changed: 'What changed since',
		asks: (head: string) => `Does its Lean still state what ${head} states?`
	},
	/** The acts, by name; hover text where the act needs saying. */
	acts: {
		keep: 'Keep',
		discard: 'Discard',
		resolve: 'Resolve',
		delete: 'Delete',
		redo: 'Leave for an agent to redo',
		drop: 'Drop',
		confirm: 'Confirm',
		open: 'Confirm…',
		undo: 'Undo',
		reopen: 'Reopen',
		withdraw: 'Withdraw',
		copy: 'Copy',
		aside: 'Not this',
		unaside: 'Undo',
		add: 'Add',
		same: 'Same as…',
		decline: 'Decline…',
		later: 'Later',
		undecide: 'Undo'
	} as Record<string, string>,
	hints: {
		keep: 'Write the new text into the source in place of the old',
		discard: 'Close it without changing the source',
		resolve: 'Close the comment; its mark leaves the page',
		delete: 'Delete the comment; Decided brings it back for seven days',
		undo: 'Take it back: a kept edit comes back out of the source, and anything else waits again as it did',
		reopen: 'Open it again; a comment is yours from then on, and no agent resolves it',
		redo: 'Leave this edit for an agent to file again on the text as it stands. Tell an agent “do the tasks I left you in loom”.',
		drop: 'Take the task back; the stale edit waits for you again',
		dropRun: 'Take the run back; no agent does it, and its page can ask for it again',
		dropReply: 'Ask no agent to answer your reply; it stays in the thread, and the comment or the suggestion waits for you again',
		confirm: 'Record that its Lean states what the statement states, as both stand now',
		open: 'Open it to read the statement beside its Lean, then confirm',
		withdraw: 'Take this confirmation back, as made by mistake; the one before it, if any, stands again',
		copy: 'Keep a copy of this PDF as the work’s, in the quilt’s library',
		aside: 'Not this work’s PDF: set it aside, so no scan proposes this file for it; Decided takes that back',
		unaside: 'Take it back: loom proposes this file for this work again',
		add: 'Add it to the library as its card shows it, with its PDF where one can be had',
		same: 'It is a work the library holds: choose which',
		decline: 'Decline it, saying why; an agent that proposes it again is told your reason',
		later: 'Keep it, below the rest',
		undecide: 'Take it back: it waits for you again, and a work Add made leaves the library while nothing rests on it'
	} as Record<string, string>,
	/** A row once acted on, kept where it stood until Review is left. */
	done: {
		kept: 'Kept in the source.',
		keptEdited: 'Kept in the source, with your edit.',
		discarded: 'Discarded.',
		resolved: 'Resolved.',
		deleted: 'Deleted.',
		confirmed: 'Confirmed.',
		undone: 'Undone. It stands here again once the source compiles.',
		back: 'Taken back.',
		closed: 'Resolved by an agent.',
		yours: 'Reopened. It is yours now: no agent resolves it.',
		asked: '',
		dropped: 'Taken back from the agent.',
		replied: 'Replied; left for an agent to answer.',
		declined: 'Declined by an agent.',
		done: 'Done by an agent.',
		copied: 'Copied into the library.',
		aside: 'Set aside.'
	} as Record<string, string>,
	/** A row the logs moved on from while the pointer rested on the list, in place of its acts. */
	moved: (redone: boolean) => (redone ? 'An agent redid this edit; move off the list to see it' : 'This changed since; move off the list to see it'),
	/** Why loom refused an act, by its code; the server's own message otherwise, as a sentence. */
	refused: (code: string | undefined, message: string | undefined) =>
		({ 'stale-pdf': 'A newer PDF replaced the one this was read against; try again.', changed: 'The file changed since loom read it: press Find PDFs again, in the Library.', 'no-such-proposal': 'Loom no longer proposes this PDF for this work.' } as Record<string, string>)[code ?? ''] ??
		(message ? message.replace(/^(?!loom )[a-z](?=[a-z]* )/, (c) => c.toUpperCase()).replace(/(?<![.!?])$/, '.') : 'loom serve did not answer.')
};
