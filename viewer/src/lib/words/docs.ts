// Docs' words: the file tree, the pane's head, its reader's bar and its view menu, a note's page, the reader's waiting and failed states, comments and suggestions on the PDF and on notes, the review copy and a suggestion compared side by side and as a diff, a result's Lean and its confirmation, the person's notes on a result, and ⌘K's box.

import { MOST, NAME, VALUE, WORDS } from '../run';
import { settings } from './settings';

/** The person's own calendar day of a stored time, as YYYY-MM-DD; the time as written where it does not read as one. */
export function day(time: string): string {
	const d = new Date(time);
	const two = (n: number) => String(n).padStart(2, '0');
	return isNaN(d.getTime()) ? time.slice(0, 10) : `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

/** Who wrote something, as its card signs it: the person by their name, else “you”; an agent as that, with its client where loom knew it, and what it calls itself given as its own word, since loom can't tell one agent from another. */
export const who = (by: string, name = '', called = '', client = '') => {
	const agent = client ? `${by} (${client})` : by;
	return name || (by === 'person' ? 'you' : called ? `${agent} calling itself “${called}”` : agent);
};

const size = (bytes: number) => (bytes < 1e6 ? `${Math.round(bytes / 1e3)} KB` : `${(bytes / 1e6).toFixed(bytes < 1e7 ? 1 : 0)} MB`);

export const docs = {
	tree: {
		/** The head above the quilt's files in Docs' column, and the tree's accessible name. */
		head: 'Files',
		/** The head's hover card, by what a click on it does. */
		fold: 'Fold the quilt’s files away. Kept as you leave it.',
		unfold: 'Show the quilt’s files.',
		/** The hover card of a row that opens in its own application. */
		inApp: (name: string) => `${name} opens in its own application`,
		/** The hover card of a file that does not open. */
		notText: (name: string) => `Loom can’t show ${name}: it isn’t text.`,
		/** Beside the name of a folder with nothing to open: it holds nothing at all, or only what the tree leaves out, as its hover card says. */
		empty: '(empty)',
		nothingShown: '(nothing shown)',
		unshown: (name: string) => `${name} is not empty. It holds only what this tree leaves out, such as files git ignores, names that start with a dot and LaTeX’s own files.`,
		/** A row's mark: its accessible name, a toggle pressed where agents may not write the row, and its hover card, which names the row, by what keeps them out. */
		mark: 'Keep agents out',
		/** The mark's glyph, v0.1's, struck through where agents may not write. */
		glyph: 'AI',
		agentsMay: (name: string, folder: boolean) => `Agents may write ${folder ? `anything in ${name}` : name}. Click to keep them out.`,
		agentsMayNot: (name: string, folder: boolean) => `Agents may not write ${folder ? `anything in ${name}` : name}. Click to let them.`,
		always: 'No agent writes quilt.toml: the quilt’s settings are yours alone.',
		agentsPartly: (name: string, kept: string[]) =>
			`Agents may write in ${name}, except ${kept.length > 3 ? `${kept.slice(0, 3).join(', ')} and ${kept.length - 3} more` : kept.join(kept.length === 2 ? ' and ' : ', ')}. Click to keep them out of all of it.`,
		keptBy: (name: string, by: string) => `Agents may not write ${name}: ${by} keeps them out, as Settings › Agents lists it, so a click here changes nothing.`,
		/** Said under the tree when a file did not open, by the server's reason. */
		refused: (name: string, code: string) =>
			`${name} did not open: ${
				{
					'no-such-file': 'it is no longer in the quilt.',
					'not-openable': 'loom opens only documents in their application, never a file that may run code.',
					unsupported: 'this machine has no way for loom to open an application.'
				}[code] ?? 'its application did not start.'
			}`
	},
	/** The tabs over the pane, one for each file opened: each ×'s hover card, what the pane says with none open, and what a document's tab says over its pages once its file is gone, or begins no document (`why`), with or without a PDF still shown. */
	tabs: {
		label: 'Open files',
		/** The strips of two panes side by side, left and right. */
		sides: ['Open files, left', 'Open files, right'],
		/** The button at a strip's end and its hover card: the tab shown goes to a second pane or the other one, or, where the window is too narrow for both, the other pane shows, named by its tab. */
		across: 'Move this tab to the side',
		acrossHint: (two: boolean, only: boolean, keys: string, both: string) =>
			two
				? `Move this tab to the other pane (${keys}), or drag it there. ${both} opens its file in both.`
				: only
					? `Open this file a second time beside itself (${both}), each at its own place. With other tabs open, this moves one to the side.`
					: `Move this tab to the side, to read it beside the others (${keys}), or drag it there. ${both} opens its file on both sides.`,
		hidden: 'Show the other pane',
		hiddenHint: (name: string, keys: string) => `Show the other pane, with ${name} (${keys}). Loom’s window is too narrow for both; they stand side by side again once it is wider.`,
		/** The line between two panes. */
		divider: 'Width of the panes',
		dividerHint: 'Drag to share the width between the panes; double-click for halves',
		closeHint: (name: string, keys: string, work = false) => `Close ${name}; it opens again from ${work ? 'Library, above the files' : 'the file tree'}. ${keys} closes the tab shown.`,
		/** How to open a file or, where the library holds one (`works`), a work, as the column and the file tree stand: the column folded away or not, the tree under `Files` open or not. */
		empty: (folded: boolean, tree: boolean, works: boolean, keys: string) =>
			`Nothing is open. ${tree ? `Choose a file in the file tree${folded ? `, which ${keys} shows,` : ''}` : `Click Files${folded ? `, in the column ${keys} shows,` : ' in the column'} to show the file tree, and choose a file`} to open it here.${works ? ' Library, above Files, opens a work of your library.' : ''}`,
		/** Said once at the pane's foot where the quilt was to open on a file no tab shows. */
		unopened: (file: string, why: 'missing' | 'outside' | 'hidden' | 'kind') => `${settings.openOnWhy(file, why)} Settings › ${settings.sections.documents.name} has the quilt open on it.`,
		gone: (path: string, why: string, showing: boolean) =>
			`${why === 'missing' ? `${path} is no longer in the quilt: it was deleted, moved or renamed.` : `${path} no longer begins a document, so loom does not compile it.`}${showing ? ' This is its last good PDF.' : ''}`
	},
	/** An HTML file running: its bar's two controls, and what the bar says of a page kept from the internet (`blocked`, the sites, and whether the person's switch is on), one that tried to go to another site, one that kept taking the keyboard, one whose files keep being saved, and one whose server started again elsewhere. */
	widget: {
		again: 'Load again',
		againHint: 'Load this page again, as a save of it or of a file it loaded does by itself',
		out: 'Open in the browser',
		outHint: `Open this page in a browser tab of its own, where a change of “${settings.widgets}” holds once you reload it`,
		/** What it was kept from; the switch is named for the https sites among them, which alone it lets a widget reach. */
		blocked: (sites: string[], internet: boolean) => {
			const https = internet ? [] : sites.filter((s) => s.startsWith('https:'));
			const others = https.length < sites.length ? ' A widget reaches this quilt’s files and, where you let it, https sites, and nothing else.' : '';
			return `Kept from reaching ${sites.join(', ')}.${https.length ? ` “${settings.widgets}”, in Settings › Web connections, would let it${others && ` reach ${https.join(', ')}`}. It can also list ${https.length > 1 ? 'those sites' : 'that site'} for this quilt alone.` : ''}${others}`;
		},
		left: (site: string | null) => `This page tried to go to ${site ?? 'an address that is no website’s'}, which a widget’s tab never does. Load it again to bring it back.`,
		/** Of a link clicked in the page that opens nothing, each followed by the link's address: one to a website, with Open beside it, one to a file that is not listed, one to a file that only its own application shows, and one to neither a file nor a website, as `mailto:` is. */
		site: 'This link goes to',
		open: 'Open',
		openHint: 'Open this address in a new browser tab',
		unlisted: 'The quilt lists no file at this link’s address:',
		untabbed: 'Loom shows this link’s file in no tab; open it from the file tree:',
		unopened: 'This link goes to neither a file nor a website, so it opens nothing here:',
		unheld: 'No document of the quilt holds the result this link names:',
		several: (documents: string[]) => `${documents.join(', ')} each hold the result this link names; open the one you mean first, then click it again:`,
		unworked: 'The library holds no work by this link’s key or id:',
		stopped: 'This page kept taking the keyboard from loom, so it was stopped. Load it again to run it.',
		unfinished: 'This page never finished loading when it was last open, so it was not started: its script may run without end. Load it again to run it.',
		waiting: 'Its files are saved again and again, so this page loads again every ten seconds, not at each save.',
		moved: 'loom serve started again since this page of loom was opened. Reload this browser tab to run this page.',
		/** A run the page asks for: what the bar says on its one line, after the file's name, of one that waits for Show or stands under it, of one left for an agent, and of one a page may not ask for; and the card, after the file's name too. */
		run: {
			name: 'A run this page asks for',
			asks: 'asks for a run',
			show: 'Show',
			what: 'The page wrote this, not loom. Left for an agent, it waits as it stands here, under Waiting for an agent in Review. Loom itself runs nothing.',
			leave: 'Leave for an agent',
			dismiss: 'Dismiss',
			left: 'Left for an agent. Tell one “do the tasks I left you in loom”; Drop, in Review, takes it back.',
			wrong: {
				file: `Not taken: this page asked for a run, but its file’s path is over ${WORDS} characters or holds a line break or a character that does not show.`,
				words: `Not taken: this page asked for a run without saying it in 1 to ${WORDS} characters.`,
				values: `Not taken: this page asked for a run with values past what one holds: at most ${MOST}, each a text, a number or true or false of at most ${VALUE} characters, its name at most ${NAME}.`,
				unseen: 'Not taken: this page asked for a run with a line break or a character that does not show in it.'
			}
		}
	},
	/** The library's works in Docs: the column's button and its hover card; the list it opens over Docs, its accessible name, its search, whether loom keeps a PDF of each, and no match; and in a work's tab, the hover card of each of the quilt's PDFs it can be given, what it says once the library holds it no longer, and how `loom here` names it to an agent. */
	works: {
		open: 'Library',
		hint: 'Open a work of your library in a tab here, to read beside your files.',
		label: 'Works of the library',
		search: 'Find a work by title, author or key',
		pdf: (has: boolean) => (has ? 'PDF' : 'no PDF'),
		none: 'No work matches.',
		giveHint: 'Keep this PDF as the work’s, to read it here.',
		gone: (name: string) => `${name} is no longer in the library.`,
		here: (name: string, id: string) => `${name} (${id} in the library)`
	},
	pane: {
		/** A tab's ×, by the file it holds. */
		close: (name: string) => `Close ${name}`,
		/** Over the pages while there are none yet. */
		opening: 'opening the PDF',
		/** A PDF from the quilt that could not be read. */
		unreadable: 'This PDF could not be read.',
		/** An image the browser could not draw, or that is gone. */
		undrawn: 'This image could not be shown.',
		/** The compile error under the pages: its accessible name. */
		error: 'compile error'
	},
	/** The reader's bar in the pane's head; each hover card ends with the leader's keys that do the same (`keys`). */
	bar: {
		label: 'reader',
		previousPage: (keys: string) => `Previous page (${keys})`,
		nextPage: (keys: string) => `Next page (${keys})`,
		/** The page field: its accessible name and hover card. */
		page: 'Page',
		pageHint: (keys: string) => `The page you are on. Type a page and press Enter to go there (${keys}).`,
		zoomOut: (keys: string) => `Zoom out (${keys})`,
		zoomIn: (keys: string) => `Zoom in (${keys})`,
		/** The zoom field: its accessible name and hover card. */
		zoom: 'Zoom',
		zoomHint: 'The zoom. Type a percentage and press Enter; it is kept until you fit the pages to the width again.',
		fit: (keys: string) => `Fit the pages to the pane’s width (${keys})`,
		/** The stepper over comments and suggestions in the paper's order, each held open in turn. */
		previous: (keys: string) => `Previous comment or suggestion, its card held open (${keys})`,
		next: (keys: string) => `Next comment or suggestion, its card held open (${keys})`,
		/** Beside the stepper, how many comments for agents are marked here: the switch that steps through them too, by what it will do. */
		agentsIn: (n: number) => `${n} more ${n === 1 ? 'comment' : 'comments'} here ${n === 1 ? 'is' : 'are'} for agents, marked by a dotted line. Step through ${n === 1 ? 'it' : 'them'} too.`,
		agentsOut: (n: number) => `Step through yours alone, leaving out the ${n === 1 ? 'comment' : `${n} comments`} for agents`,
		/** The review copy's toggle, by what it would show. */
		copy: (keys: string) => `The review copy: the paper compiled with every pending suggestion in red, at the same place (${keys}). Your files are not changed.`,
		paper: (keys: string) => `Back to the paper, at the same place (${keys})`,
		copyNone: 'The review copy: the paper with every pending suggestion in red. No suggestion is pending now.',
		beside: (keys: string) => `The paper and its review copy side by side, scrolling together (${keys})`,
		apart: (keys: string) => `The review copy alone again (${keys})`,
		more: 'More of the reader’s controls, which the pane is too narrow to show',
		/** Each command in the leader's list. */
		leader: {
			pageUp: 'previous page',
			pageDown: 'next page',
			page: 'go to a page',
			zoomIn: 'zoom in',
			zoomOut: 'zoom out',
			fit: 'fit to width',
			marks: 'show or hide the marks',
			showMarks: 'show the marks',
			hideMarks: 'hide the marks',
			next: 'next comment or suggestion',
			previous: 'previous comment or suggestion',
			copy: 'review copy or paper',
			beside: 'paper and review copy side by side',
			previousTab: 'previous tab',
			nextTab: 'next tab',
			moveLeft: 'move this tab left',
			moveRight: 'move this tab right',
			otherPane: 'other pane',
			across: 'move this tab to the side',
			both: 'this file on both sides',
			close: 'close this tab'
		}
	},
	/** A suggestion's Preview, on its card, and the window it opens over the frame: the passage as the paper prints it now beside how the review copy prints it with the edit kept, or the edit's source as a diff; what each side says where it has nothing to show. */
	preview: {
		show: 'Preview',
		hint: 'Compare this edit in a larger window: the passage as the paper prints it now beside how it prints with the edit kept, or its source as a diff.',
		label: 'the suggestion compared',
		views: {
			pdf: ['Side by side', 'The passage as the paper prints it now, beside how it prints with this edit kept, cropped from the review copy.'],
			source: ['Source', 'The LaTeX this edit takes out and puts in, line by line as git shows a diff, the changed words marked.']
		} as Record<string, readonly [string, string]>,
		viewsLabel: 'how to compare',
		now: 'As the paper prints it now',
		kept: 'With this edit kept',
		/** Under the window while the person is editing the suggestion's new text on its card. */
		yours: 'With your edit, which Keep writes in place of the agent’s text.',
		on: (printed: string) => (printed ? `on ${printed}` : ''),
		removed: 'removed',
		added: 'added',
		skipped: (n: number) => `${n} unchanged ${n === 1 ? 'line' : 'lines'}`,
		compiling: 'Compiling the review copy…',
		failed: (message: string) => `The review copy did not compile, so this side cannot be shown: ${message}`,
		nowhere: 'loom could not find where it prints in the review copy.',
		unmarked: 'Applied without red: marking it would change how it reads.',
		gone: 'Its words are not on this PDF.',
		stale: 'Its words have changed since it was filed, so it cannot be shown as it would print. Source shows the edit as it was filed.',
		left: (why: string, message: string) =>
			({
				overlaps: 'Its words overlap another suggestion’s, which the review copy shows instead.',
				breaks: `Its new text breaks the compile (${message.split('\n')[0]}).`
			})[why] ?? message
	},
	/** A file shown as its source: how much of one too long to show whole, in bytes, and the line a link named where it is past that (`past`); and why one is not shown, by the status loom serve answered with. */
	source: {
		cut: (shown: number, whole: number, past = 0) => `Showing the first ${size(shown)} of ${size(whole)}${past ? `, which ends before line ${past.toLocaleString('en')}` : ''}`,
		refused: (path: string, status: number) =>
			status === 415 ? `Loom can’t show ${path}: it isn’t text.` : `${path} is no longer in the quilt, or loom can’t read it.`
	},
	/** The view menu in the pane's head, the leader's command that switches between its two choices, and the item beneath them that hides or shows the marks. */
	view: {
		menu: 'View',
		/** The menu's hover card, naming the marks where what is on screen has them (`marks`, the leader's keys). */
		hover: (keys: string, marks: string | null) =>
			`The page as it prints, or the file as it is written, at the same place (${keys})${marks ? `; and the marks shown or hidden (${marks})` : ''}`,
		rendered: 'Rendered',
		verbatim: 'Verbatim',
		/** Hover text of each choice: what it shows. */
		renderedHint: 'The page as it prints: the PDF, or the note rendered',
		verbatimHint: 'The file as it is written',
		/** The marks' item, by what it will do, and its hover card, which names the margin's glyphs but on a Markdown or Org file (`note`). */
		hideMarks: 'Hide marks',
		showMarks: 'Show marks',
		hideMarksHint: (keys: string, note = false) => `Hide the marks of comments and suggestions on their words${note ? '' : ', and the glyphs in the margin, Lean’s and your notes’'} (${keys}). Comments and suggestions still open from the reader’s arrows.`,
		showMarksHint: (keys: string, note = false) => `Show the marks of comments and suggestions on their words${note ? '' : ', and the glyphs in the margin, Lean’s and your notes’'} (${keys})`,
		/** Hover text of Rendered where a file has no rendered page. */
		sourceOnly: 'This .tex file begins no document, so it has no PDF of its own. Open a document that reads it to see where it prints.',
		textOnly: 'This file has no page of its own: it shows as it is written.',
		/** The leader's command, by what it would show. */
		showSource: 'show the source',
		showPdf: 'show the PDF',
		showPage: 'show the rendered page'
	},
	/** Open in, in Docs' head: the file on screen opened outside loom, a text file in the person's editor and any other in its own application. */
	openIn: {
		editor: 'Open in editor',
		app: 'Open in app',
		/** The button's hover card, by what it opens in: the editor command set in Settings › Files, or none. */
		hover: (name: string, to: 'editor' | 'app', command: string) =>
			to === 'app' ? `Open ${name} in its default application` : command ? `Open ${name} with ${command}. Settings › Files sets the command.` : `Open ${name} in your default text editor. Settings › Files sets the command, such as emacsclient -n.`,
		/** Beside the button once the file did not open, by the server's reason. */
		refused: (code: string) =>
			({
				'no-such-file': 'The file is no longer in the quilt.',
				'not-openable': 'loom opens only documents in their application, never a file that may run code.',
				'no-editor': 'No editor is set: Settings › Files sets one.',
				'bad-command': 'The editor command in Settings › Files cannot be run as it stands.',
				unsupported: 'This machine has no way for loom to open an application.'
			})[code] ?? 'The program did not start.'
	},
	/** A Markdown or Org file's page. */
	page: {
		/** Shown over the source where an Org file cannot render. */
		noEmacs: 'Emacs is not installed, so this Org file is shown as its source.',
		failed: (message: string) => `Emacs could not render this file, so it is shown as its source: ${message}`,
		/** Above a page whose render left something out. */
		refused: (paths: string[]) => `loom reads nothing outside the quilt, so this page leaves out ${paths.join(', ')}.`,
		/** A checkbox no click checks, its hover card: Org's half-done one, and one whose words another file holds. */
		half: 'Org’s half-done mark. loom leaves it as it is; Org updates it in Emacs.',
		away: 'This box is written in another file, which this note shows here. Open that file to check it.',
		/** Over the page when a box was not checked: the file changed, loom serve said why not, or it did not answer. */
		boxChanged: (path: string) => `${path} changed since this page was drawn, so your click wrote nothing. This is the file as it stands now.`,
		boxRefused: (why: string) => `Nothing was written: ${why}.`,
		boxUnanswered: 'Nothing was written: loom serve did not answer.',
		dismiss: 'Dismiss',
		/** Hover text of a link or an image the page could not resolve, by why. */
		why: {
			outside: 'Outside the quilt: loom opens nothing there.',
			missing: 'No such file in the quilt.',
			web: 'An image on the web, which loom does not fetch.',
			scheme: 'A link loom does not follow.',
			'no-id': 'No note in this quilt has this id.',
			'no-cite': 'No note in this quilt has this citation key.',
			'no-label': 'Nothing in this quilt’s documents has this label, as loom last read them. A label loom suggested stands once you keep it.',
			macro: 'A macro that runs code, which loom does not run.'
		} as Record<string, string>
	},
	/** In the pane's head, the comments and suggestions on a Markdown or Org file with no mark on the page shown: how many Verbatim shows, how many that lost their place Review lists, and the words of the person's own comments that did; in short, and whole for its hover text. */
	unshown: (verbatim: number, review: number, own: string[]) => {
		const at = [verbatim && 'Verbatim', review && 'Review'].filter(Boolean).join(' and ');
		const gone = (n: number) => `${n} lost ${n === 1 ? 'its' : 'their'} place, as the words left the file or stand in it more than once`;
		const whole = [verbatim && `${verbatim} ${verbatim === 1 ? 'shows' : 'show'} in Verbatim`, review && `${gone(review)}: Review lists ${review === 1 ? 'it' : 'them'}`, own.length && `${gone(own.length)}, ${own.length === 1 ? 'a comment' : 'comments'} of yours: ${own.map((w) => `“${w}”`).join(', ')}`];
		return { short: `${verbatim + review + own.length} not shown: ${at ? `see ${at}` : 'place lost'}`, whole: `Comments and suggestions not shown on this page: ${whole.filter(Boolean).join('; ')}.` };
	},
	/** How the document's compile stands, in the pane's head; nothing while the PDF is the document as last saved. */
	compile: {
		gone: { missing: 'no longer in the quilt', 'not-document': 'no longer a document' },
		connecting: 'connecting',
		compiling: 'compiling',
		failedShowing: 'did not compile; showing the last good PDF',
		failed: 'did not compile',
		first: 'waiting for the first compile',
		/** While loom defines commands the paper uses and leaves undefined, such as `\lean`. */
		supplies: (names: string[]) => `loom supplies ${names.map((n) => `\\${n}`).join(' and ')}, which this paper does not define; elsewhere it will not compile`
	},
	/** Comments and suggestions on the page: the box that files one on a selection, an opened comment, a suggestion's card. */
	records: {
		/** The filing box: its accessible name, and what it says of where the selection came from. */
		file: 'comment, suggestion or note on the selection',
		whole: 'the whole statement',
		display: 'the whole display',
		/** The filing box's head by what it makes, the acts in the selection's menu, and its fields. */
		on: { comment: 'Comment on', suggestion: 'Suggest an edit to', note: 'New note on' },
		comment: 'Comment',
		commentField: 'your comment',
		/** Comment's and Suggest's hover cards. */
		commentHint: 'A remark, a question or a finding on these words; with no words, a highlight. It never changes your file.',
		suggestHint: 'New text for these words, which you keep or discard later; only Keep writes it into your file.',
		/** The filing box's variants of the kind chosen: their accessible name, and each one's hover card, the line telling agents when to use it. */
		variant: 'variant',
		variantHint: (when: string) => when || 'A variant only tells marks apart; nothing else depends on it.',
		newField: 'the new text, as LaTeX',
		newFieldNote: 'the new text, as the file writes it',
		whyField: 'why (optional)',
		/** Under the new text: how it will read. */
		preview: 'Reads',
		cancel: 'Cancel',
		save: 'File',
		/** An opened comment: its accessible name, its author and time, the words it was filed on where the page now differs, and its close button. */
		opened: 'comment',
		/** A card's ×, and its hover card. */
		closeHint: 'Close this card (Escape)',
		by: (who: string, when: string) => `${who} · ${day(when)}`,
		/** On the card of a comment for agents, under its words. */
		forAgents: 'Filed for an agent to settle. Reply, and it is yours.',
		originally: 'Filed on',
		close: 'Close',
		/** A suggestion's card. */
		card: 'suggestion',
		suggestion: 'Suggestion',
		keep: 'Keep',
		keepHint: 'Write this edit into the source, where its old words stand; Undo takes it back out.',
		undo: 'Undo',
		undoHint: 'Take the edit back out of the source, as it was before Keep',
		/** An undone Keep, until the compile, or a Markdown or Org file's page drawn again, places the edit. */
		undone: 'Undone. It stands here again once the source compiles.',
		undoneNote: 'Undone. It stands here again once the page is drawn.',
		kept: 'Kept in the source.',
		/** Edit on a pending suggestion's card, which opens a field on its new text (`newField`) with Cancel beside it, Cancel's hover card and Keep's meanwhile, and what the card says once the edit is kept, with the agent's text beside it. */
		edit: 'Edit',
		editHint: 'Change the new text, as source, before you keep it: Keep then writes yours. Cancel or Escape leaves the agent’s.',
		cancelHint: 'Leave the agent’s text as it was (Escape)',
		keepEditedHint: 'Write your text into the source, where the old words stand; Undo takes it back out. (⌘Enter)',
		keptEdited: 'Kept in the source, with your edit.',
		proposed: 'Proposed',
		stale: 'Its words have changed since; it cannot be kept.',
		/** A stale suggestion's card: the button that leaves an agent the task of filing it again, what the card says once it has, one whose new text already stands, and Discard. */
		redo: 'Leave for an agent to redo',
		redoHint: 'Leave this edit for an agent to file again on the text as it stands. Tell an agent “do the tasks I left you in loom”; its new edit then takes this one’s place.',
		asked: 'Its words have changed since; it is left for an agent to redo. Tell one “do the tasks I left you in loom”.',
		made: 'Already made in the source: its new text stands where its old text stood.',
		/** Under a suggestion filed to replace another: the line that unfolds the earlier one, which a reply of the person's asked to change, or which went stale. */
		revises: (replied: boolean) => (replied ? 'Revises the suggestion you replied on' : 'Redoes an earlier suggestion'),
		discard: 'Discard',
		discardHint: 'Set this edit aside without changing the source; Reopen brings it back.',
		discarded: 'Discarded.',
		/** A comment's act, and what its card says once it is done. */
		resolve: 'Resolve',
		resolveHint: 'Mark this comment answered; it leaves the page, and Reopen brings it back.',
		resolved: 'Resolved.',
		/** Beside Resolve: Delete, its hover card, what the card says once it is done, and the Undo that takes it back. */
		delete: 'Delete',
		deleteHint: 'Delete this comment; it leaves the page and Review, and Review’s Decided brings it back for seven days.',
		deleted: 'Deleted.',
		undeleteHint: 'Bring the comment back, as it was before',
		/** A record's thread of replies: its accessible name; Reply, which opens its field, the field and Send; Undo on a reply just sent; the fold over earlier replies; and what it says while an agent is left to answer the person's last reply. */
		thread: 'replies',
		reply: 'Reply',
		replyHint: 'Write a reply, kept in a thread under this. Where an agent has spoken here, your reply is left for an agent to answer.',
		replyField: 'your reply',
		send: 'Send',
		sendHint: 'Send this reply (⌘Enter)',
		unreplyHint: 'Take this reply back out of the thread, and from any agent it was left for',
		/** Beside its author, a resolution of an agent's the comment stands open in spite of. */
		closed: 'resolved it',
		/** On a card an agent resolved the comment of while the person was on it: who did, before why; and Send, which reopens it. */
		closedBy: (who: string) => `${who[0].toUpperCase()}${who.slice(1)} resolved this while you had it open:`,
		sendAgain: 'Reopen and send',
		sendAgainHint: 'Reopen the comment, as yours, and send this reply (⌘Enter)',
		earlier: (n: number) => `${n} earlier ${n === 1 ? 'reply' : 'replies'}`,
		earlierHint: 'Show the earlier replies here, above the last two',
		answering: 'Left for an agent to answer. Tell one “do the tasks I left you in loom”.',
		/** Taking back a Discard or a Resolve. */
		reopen: 'Reopen',
		reopenHint: 'Bring it back, as it was before',
		reopenMineHint: 'Bring it back as yours, which no agent resolves',
		/** Why loom refused, by its code; the server's own message otherwise. */
		refused: (code: string | undefined, message: string | undefined) =>
			({
				'stale-pdf': 'A newer PDF replaced this one; select again.',
				moved: 'A save since you selected these words changed them, so loom files nothing. Copy what you wrote, then select them again.',
				'not-there': 'These words stand more than once in the same passage. Select the words beside them too.',
				'says-nothing': 'Write a comment, or change the text.'
			})[code ?? ''] ??
			message ??
			'loom serve did not answer.'
	},
	/** The review copy: what the pane's head says while it compiles, the band over it saying it is not the paper, and what became of each suggestion. */
	review: {
		building: 'Compiling the review copy…',
		name: (document: string) => `Review copy of ${document}`,
		band: 'Review copy, not the paper: pending suggestions in red.',
		back: 'Back to the paper',
		failed: (message: string) => `No review copy: ${message}`,
		dropped: 'The review copy was closed: the source or the suggestions changed since. Ask for it again to see them as they stand.',
		/** The band's count of the suggestions it shows without red or leaves out, which opens to a sentence each. */
		apart: (plain: number, left: number) =>
			[plain ? `${plain} not in red` : '', left ? `${left} left out` : ''].filter(Boolean).join(', '),
		/** A suggestion in the band, before its old and new words, and what became of it, ending its sentence. */
		edit: 'the edit',
		why: (why: string, message: string) =>
			({
				unmarked: 'is in the copy but not in red: marking it would change how it reads.',
				stale: 'is left out: its words have changed since it was filed.',
				overlaps: 'is left out: its words overlap another suggestion’s, which the copy shows.',
				breaks: `is left out: its new text breaks the compile (${message.split('\n')[0]}).`
			})[why] ?? `is left out: ${message}`
	},
	/** A result whose \lean names its Lean: its glyph in the margin by the result's first line (○ until the person confirms that its Lean states what it states), the glyph's accessible name, and its card over the page, its statement beside its Lean (`LeanBeside`). */
	confirmations: {
		glyphs: { unconfirmed: '○', confirmed: '◐', formalized: '✓', stale: '↻', blocked: '!' } as Record<string, string>,
		/** The glyph's accessible name; `proof` false where its Lean is definitions alone, which have no proof. */
		glyph: (printed: string, state: string, proof = true) =>
			`${printed}: ${({ confirmed: proof ? 'Lean confirmed, its proof not yet accepted' : 'Lean confirmed, not yet accepted', formalized: proof ? 'Lean confirmed, its proof accepted' : 'Lean confirmed and accepted', stale: 'Lean confirmation stale', blocked: 'blocked by a \\todo' } as Record<string, string>)[state] ?? 'Lean not confirmed'}`,
		card: 'Lean confirmation',
		/** What the card says first: how its confirmation stands, Lean's acceptance of it, or of its proof where it states one. */
		said: (state: string, time: string | null, proof = true) =>
			({
				unconfirmed: 'You have not confirmed that its Lean states what it states.',
				confirmed: `You confirmed on ${day(time ?? '')} that its Lean states what it states. Lean has not accepted ${proof ? 'its proof' : 'it'} on its standard axioms in a check of lean/ as it stands.`,
				formalized: `You confirmed on ${day(time ?? '')} that its Lean states what it states, and Lean accepted ${proof ? 'its proof' : 'it'} on its standard axioms.`,
				stale: `You confirmed its Lean on ${day(time ?? '')}. Since then:`,
				blocked: time ? `You confirmed its Lean on ${day(time)}. A \\todo stands in its statement now:` : 'A \\todo stands in its statement, so its Lean cannot be confirmed:'
			})[state] ?? '',
		/** Each \todo that blocks a confirmation, by where it stands. */
		todo: (g: { file: string; line: number; text: string }) => `\\todo at ${g.file} line ${g.line}${g.text ? `: ${g.text}` : ''}`,
		/** The two sides, and what stands over each result a statement uses and each of the project's own declarations a Lean statement names. */
		paper: 'The paper',
		lean: 'Lean',
		uses: (name: string) => `It uses ${name}:`,
		/** Each part that changed since the confirmation, by what it is, and one gone or no longer used. */
		part: (p: { kind: string; name: string; via: string }) =>
			({
				statement: 'Its statement',
				result: `${p.name}, which ${p.via || 'it'} uses`,
				lean: `Lean’s ${p.name}`,
				meant: `Lean’s ${p.name}, which it uses`
			})[p.kind] ?? p.name,
		gone: 'No longer there, or no longer used.',
		/** The card's one act, by how its confirmation stands, and each one's hover card. */
		confirm: 'Confirm',
		again: 'Confirm again',
		withdraw: 'Withdraw',
		confirmHint: 'Record that the Lean states what the statement states. An edit to either makes it stale.',
		withdrawHint: 'Take this confirmation back; the one before it, if any, stands again.',
		refused: (code: string | undefined, message: string | undefined) => (code === 'stale-pdf' ? 'A newer PDF replaced this one; confirm again.' : (message ?? 'loom serve did not answer.'))
	},
	/** The person's own notes on a result: the small page in the margin by its first line (faint, while the pointer is over a result no note links to yet), the card it opens (or, on a result whose \lean names its Lean, the foot of that card), New note there and in the filing box, Add a label, and a note's page. */
	notes: {
		/** The page's accessible name, by how many notes link to the result. */
		glyphLabel: (printed: string, n: number) => (n ? `${printed}: ${n === 1 ? 'a note links' : `${n} notes link`} here` : `${printed}: your notes`),
		/** The card's accessible name, and the head of its notes. */
		card: 'notes on this result',
		section: 'Your notes',
		/** The notes linking here: none yet, and each row's hover card. */
		none: 'No note of yours links here yet.',
		open: (path: string) => `Open ${path} in a tab of its own`,
		/** New note: its words, and its hover card by whether the person set a command and the label the note links back by: the result's own, or, where it has none, the one loom suggests with the note (`proposed`). */
		newNote: 'New note',
		newHint: (head: string, folder: string, command: boolean, label: string, proposed: boolean) =>
			`${command ? `Run your new-note command for a note on ${head}` : `Write a note on ${head} in ${folder}/ and open it here`}, linking back to it by ${proposed ? `${label}. ${head} has no label yet, so loom also suggests that one; the link reaches ${head} once you keep the suggestion.` : `its label, ${label}.`}`,
		/** A result without a label: what its card says, the field holding the label loom proposes, and Add a label with its hover card; once filed, what it says. */
		unlabelled: 'It has no label yet. A new note links to the one below, which loom suggests with it.',
		labelled: (label: string) => `Notes link here by its label, ${label}.`,
		labelField: 'the label to suggest',
		labelFieldHint: 'The label loom proposes, from the result’s words; change it before Add a label if you like.',
		addLabel: 'Add a label',
		addLabelHint: (label: string) => `Suggest \\label{${label}} at its head. Your file changes only when you keep the suggestion, from its mark on the page.`,
		suggested: 'Suggested. Keep it from its mark on the page, and the label stands in your file.',
		/** What New note says once done: the person's command ran, or loom wrote the note; and, where the result had no label, the one loom suggested with it. */
		ran: 'Your new-note command ran.',
		wrote: (path: string) => `Wrote ${path}.`,
		suggestedWith: (label: string) => `Its link reaches the result once you keep the suggested label ${label}, from its mark on the page.`,
		/** Why loom refused, by its code; the server's own message otherwise. */
		refused: (code: string | undefined, message: string | undefined) =>
			({ 'stale-pdf': 'A newer PDF replaced this one; try again.', moved: 'A save since you selected these words changed them, so no note was made. Select them again.' })[code ?? ''] ?? message ?? 'loom serve did not answer.',
		/** New note in the selection's menu and its hover card; in the filing box, the title field's label and hover card, the act, Close once nothing is left to cancel, and what it says where the words' result has no label. */
		hint: 'Start a note of your own on these words, quoting their source, with a link back to the result by its label.',
		title: 'Title',
		titleHint: 'The note’s title: the words you selected, until you change it.',
		make: 'Make the note',
		close: 'Close',
		noLink: (head: string) => `${head} has no label yet, so loom suggests one with the note; the note’s link reaches ${head} once you keep it.`,
		/** At the foot of a note's page: the notes that link to it, and each one's hover card. */
		linkedFrom: 'Linked from',
		/** Hover text on a link to a result or another label. */
		toResult: (head: string, of: string | null = null) => `Show ${head} in ${of ?? 'the paper'}`,
		/** A link to a label several documents hold, none of them settled by what is open: its hover card; and once it is clicked, over the page, the box that asks which, its accessible name and each choice; and what the document then says where it holds the label no longer. */
		toWhich: (label: string, of: string[]) => `${of.length} documents have the label ${label}: ${of.join(', ')}. Open the one you mean, or click to choose.`,
		whichLabel: 'which document',
		which: (label: string) => `More than one document has the label ${label}. Show it in:`,
		whichOne: (head: string, document: string) => `${document}: ${head}`,
		unfound: (label: string, document: string) => `Nothing in ${document} has the label ${label}, as it last compiled.`
	},
	/** The button at selected words, its menu and their hover cards: what the menu offers where the words are, and why less where it offers less. */
	selection: {
		label: 'Act on the selected words',
		quoteLabel: 'Quote the selected words',
		menu: 'what to do with the selected words',
		onPdf: 'Comment, suggest an edit, start a note, or quote these words.',
		noSource: 'Quote these words. loom finds no source for them, as for a running head, so nothing is filed on them.',
		noWords: 'Comment, start a note, or quote these words. They stand for the whole statement, so no edit can be suggested on them; select the words it changes.',
		unmapped: 'Quote these words. loom has not said where they come from in the source, so nothing is filed on them yet.',
		/** On a `.tex` file's source, the button is Quote itself. */
		onFile: 'Quote: copy the words with a link back. Comments and notes start on the PDF.',
		/** On a Markdown or Org file, why nothing is filed on the words, by loom's code. */
		nowhere: (why: string) =>
			`Quote these words. ${
				({
					away: 'Some of them are written in another file, which this page shows here. Open that file to comment on them.',
					across: 'They stand in more than one paragraph. Select words of one to comment on them.',
					changed: 'The file was saved since this page was drawn. Select them again once it is drawn anew.',
					'no-place': 'loom cannot tell where the file writes them, so nothing is filed on them here. Select them in Verbatim.'
				})[why] ?? 'loom serve did not say where the file writes them, so nothing is filed on them.'
			}`,
		suggest: 'Suggest',
		quote: 'Quote',
		/** Quote's hover card, by where its link goes: a result by its label, or a file. */
		quoteHint: (link: string, name: string) => (link.startsWith('loom:') ? `Copy the words as a quote with a link back to ${name}. Nothing is written.` : `Copy the words as a quote with a link to the file ${link.slice(1)}, as they stand in no labelled result. Nothing is written.`),
		copied: 'Copied, with a link back',
		refused: 'The browser would not copy'
	},
	links: {
		/** A link's address on a PDF's page, as its hover shows it and its accessible name: a place in the PDF, by its page; a file outside the quilt, or one it does not hold, which opens nowhere, as does a file a work of the library links to. Then the control that returns to the place a link was followed from, and its hover card. */
		page: (n: number) => `p. ${n}`,
		outside: (raw: string) => `${raw} · not a file of this quilt, so it opens nowhere`,
		unopened: (raw: string) => `${raw} · a work's links to files open nowhere`,
		back: (n: number) => `back to p. ${n}`,
		backHint: 'Return to where you followed the link from'
	},
	jump: {
		/** ⌘K's box: its accessible name, its field's, the field's placeholder, and beside it the document searched, where several are open (`of`); no match; and no document open to search. */
		label: 'go to a result',
		field: 'result to go to',
		placeholder: 'Lemma 3.2, 3.2 or a label',
		of: (document: string) => `in ${document}`,
		closed: 'Open a document to go to its results.',
		none: 'nothing is named so',
		page: (n: number) => `p. ${n}`
	}
};
