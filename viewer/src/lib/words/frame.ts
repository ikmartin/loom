// The frame's words: the column's head and foot, the four views' names and their hover cards, the panel How loom works, and the column's message. Every sentence the viewer says is written in this folder, a file for each view and this one for the frame; a component holds none (`scripts/checks/words.py`). An entry is named for the place it shows, with a comment saying where, on one line, so that words seen on screen are found by searching for them.

import { home } from './home';

export const frame = {
	views: {
		/** The row of four view names under the quilt's name, and the folded column's strip; its accessible name. */
		nav: 'Views',
		docs: {
			/** The first of the four view names. */
			name: 'Docs',
			/** Hover card on the view name Docs, after a short delay. */
			hover: 'Write and edit your documents. A paper from your library opens beside your draft, and changes proposed to your text show where they apply.'
		},
		library: {
			/** The second of the four view names. */
			name: 'Library',
			/** Hover card on the view name Library. */
			hover: 'The papers you rely on. Find one, read and annotate it, and digest its results so that your drafts can cite and check them.'
		},
		web: {
			/** The third of the four view names. */
			name: 'Web',
			/** Hover card on the view name Web. */
			hover: 'Every result and what it rests on, across your drafts and your library. Start from any result and follow what it uses and what uses it.'
		},
		review: {
			/** The fourth of the four view names. */
			name: 'Review',
			/** Hover card on the view name Review. */
			hover: 'What waits for your decision: questions from agents, edits proposed to your text, digested results to check against their papers, and Lean statements to attest.'
		}
	},
	column: {
		/** The house at the left of the column's head, and atop the folded strip, that opens loom's home page: its accessible name, and its hover text while a home runs, the home page's own heading. Where none runs, its hover text and what a click says are `stopped.noHome`. */
		yourQuilts: home.heading,
		/** The button at the column's head that folds it to a strip. */
		hide: 'Hide the column',
		/** The button at the top of the folded strip that opens the column again. */
		show: 'Show the column',
		/** The line at the column's right edge, which the reader drags; its accessible name. */
		resize: 'Resize the column',
		/** Under the quilt's name, in a read-only view: whose review it shows. */
		perspective: (name: string) => `Review status for ${name}`,
		/** Under the quilt's name, in a read-only view whose reviewer is not named. */
		perspectiveUnnamed: 'Review perspective unspecified',
		/** The column's head while the manifest has not come yet, in place of the quilt's name; also the browser tab's title meanwhile. */
		unnamed: 'loom'
	},
	/** A pane's row of tabs and each tab's two controls. */
	tabs: {
		/** The row's accessible name. */
		row: 'open in this pane',
		/** A tab's ⇄ with one pane: its hover text, and its accessible name with the tab's name. */
		split: 'Split: open in a second pane beside',
		splitLabel: (name: string) => `Split: open ${name} in a second pane beside`,
		/** A tab's ⇄ with two panes, where it goes into the other pane as its front tab: its hover text, and its accessible name with the tab's name and the other pane's front tab's. */
		move: 'Move to the other pane',
		moveLabel: (name: string, other: string) => `Move ${name} to the other pane, the one showing ${other}`,
		/** A tab's × : its hover text, and its accessible name with the tab's name. */
		close: 'Close',
		closeLabel: (name: string) => `Close ${name}`
	},
	message: {
		/** The column's message, its accessible name as a group. */
		label: 'What was just done',
		/** The link in the column's message that takes back what was just done. */
		undo: 'undo',
		/** The close button on the column's message. */
		dismiss: 'Dismiss',
		/** The column's message when an undo failed, with the publisher's reason. */
		undoFailed: (why: string) => (why ? `It could not be undone. ${why}` : 'It could not be undone.')
	},
	updating: {
		/** The line in the column's foot, and the folded dot's name, from a write's answer until the page carries it. */
		on: 'Updating the page…',
		/** The line in its place when the build that was to show a write failed: the write is done, the page is not up to date. */
		failed: 'Done, but the page could not be brought up to date.',
		/** The close button on that line. */
		dismiss: 'Dismiss'
	},
	legend: {
		/** The quiet link in the column's foot that opens the panel How loom works, and the panel's heading. */
		open: 'How loom works',
		/** The panel's line over the icons in the margin beside a text. */
		margin: 'Beside your text',
		/** Under Beside your text, one for each icon of the margin, drawn beside it. */
		icons: {
			annotation: 'an annotation; click to open it',
			comment: 'an annotation with a comment',
			edit: 'a proposed edit, to keep or discard',
			count: 'several on one line'
		},
		/** The panel's line over the marks of a result's reading of its paper. */
		head: 'How a result stands, on every screen',
		/** The panel's line over the marks of Lean. */
		lean: 'Lean',
		/** The panel's line over the mark a person puts on a page. */
		page: 'On a page',
		/** The panel's line over when a version is kept and how to compare. */
		versions: 'Versions',
		/** Under Versions: when loom keeps one. */
		made: "Loom keeps a version of a document when it comes in; when you keep or undo a proposed edit, take in an agent document or restore a version; and when you record one. Saving a file makes none.",
		/** Under Versions: how to compare two. */
		compare: "To compare, open history on the document's toolbar and choose a version: it opens beside the text with what differs marked. Review › History lists every version.",
		/** The panel's line over how to read two things at once. */
		sideBySide: 'Side by side',
		/** Under Side by side: how to open a second document beside the first. */
		beside: 'To read two at once, point at a file under Files and choose ⇄: it opens in a second pane beside the one you are reading. ⇄ on a tab moves it there too.'
	},
	marks: {
		/** A result's paper mark, filled green: the person found loom's copy matches its paper. Also the mark's accessible name. */
		checked: 'matches the paper',
		/** A result's paper mark, an amber ring: digested, its copy not yet checked against its paper, as Review's Results to check list it. */
		unchecked: 'not yet checked against its paper',
		/** A result's paper mark, a dotted ring: a stub, known and not read. */
		stub: 'not read',
		/** The flag on a place of a page the person marked to digest. */
		marked: 'marked by you',
		/** A result's Lean mark, a filled diamond. */
		formalized: 'formalized',
		/** A result's Lean mark, an amber diamond: Lean accepted it and it waits for the person's word. */
		attest: 'Lean accepted, not attested',
		/** A result's Lean mark, a half-filled diamond. */
		assumed: 'assumed in Lean',
		/** A result's Lean mark, an outlined diamond. */
		not: 'not formalized'
	},
	errors: {
		/** Where the publisher does not serve what was asked of it yet. */
		notServed: 'This loom does not serve that yet.',
		/** Where the publisher could not be reached. */
		unreachable: 'Loom could not be reached.',
		/** Where the publisher answered with no reason a person can read, or a refusal this viewer has no sentence for. */
		failed: 'Loom could not do that.',
		/** Edited pages saved under a name loom refused: one outside the quilt, or not ending in .pdf. */
		pdfName: 'Name the new file inside the quilt, ending in .pdf.'
	},
	/** What a refusal of loom's says, by its code: never loom's own message, which may name a setting, a field or an id. A code with none here says `errors.failed`. */
	refused: {
		ambiguous: 'That label is on a result in more than one copy of your draft, so loom cannot tell which you mean.',
		'author-only': 'Only a person can do this; loom does not take it from an agent.',
		'bad-entry': 'That is not a BibTeX entry loom can keep for this work.',
		busy: 'Loom is already installing or checking Lean for this quilt. Try again when it is done.',
		'cannot-record': 'This document defines one of its labels twice, so loom cannot keep a version of it until one definition remains.',
		changed: 'It has changed since, so loom left it as it is.',
		closed: 'That has been answered already.',
		'compile-failed': 'The document did not compile, so nothing was changed.',
		'cut-short': 'The file arrived cut short. Drop it again.',
		exists: 'A file of that name is there already, and loom never replaces one. Give it another name.',
		'format-unknown': 'Loom does not know this kind of file.',
		'has-results': 'Results have been read from this document, so it stays with its work. Delete the work instead.',
		'key-taken': 'Another work in the library already has that key.',
		'name-in-use': 'A version of that name is kept already. Give this one another name.',
		'network-unasked': 'Loom has not been told whether it may look papers up online.',
		'no-document': 'This work holds no document.',
		'no-identifier': 'Its entry gives no DOI, arXiv number or zbMATH number to look it up by.',
		'no-reviewer': 'Loom does not know your name yet. Set it in Settings, under Profile, and try again.',
		'no-source': 'Loom holds no TeX source of this work to read its results from.',
		'no-space': 'There is not enough room on this computer for the file.',
		'no-such-annotation': 'That annotation is no longer there.',
		'no-such-change': 'That change no longer waits for you.',
		'no-such-document': 'That document is no longer in the quilt.',
		'no-such-edit': 'That edit no longer waits for you.',
		'no-such-key': 'That result is no longer in your documents.',
		'no-such-mode': 'This quilt has no mode of that name now.',
		'no-such-quote': 'Loom could not find those words in the text, so nothing was written.',
		'no-such-session': 'That session is no longer there.',
		'no-such-version': 'That version is not kept.',
		'no-such-citation': 'That citation is no longer there, or it names a result now.',
		'no-such-incoming': 'That file is no longer waiting to be taken in. Drop it again.',
		'no-such-intake': 'There is nothing of that drop left to undo.',
		'no-such-node': 'That result is no longer in the library.',
		'no-such-proposal': 'That correction is no longer waiting for you.',
		'no-such-question': 'That question has been answered already.',
		'no-such-ref': 'That work is no longer in the library.',
		'no-such-file': 'That PDF is not a file of this quilt the viewer shows.',
		'no-such-result': 'That result is no longer in your drafts.',
		'no-such-row': 'That no longer waits for you.',
		'no-such-task': 'That task no longer waits for an agent.',
		'no-such-undo': 'There is nothing left to undo.',
		'no-such-work': 'That work is no longer in the library.',
		'not-a-candidate': 'That is not one of the works it might be.',
		'not-a-document': 'Loom takes PDFs, TeX sources and .bib files, and this is none of them.',
		'not-found': 'Those words are not in the paper.',
		'not-a-task': 'That is not a box loom can tick.',
		'not-open': 'It was kept or discarded already.',
		'not-openable': 'Loom never opens a file that may run code.',
		'not-utf8': 'That file is not text loom can read, so it was left as it is.',
		'not-writable': 'That file cannot be written.',
		mirrored: 'Its document mirrors Overleaf: make the change there.',
		'outside-quilt': 'That file is outside the quilt.',
		'unknown-version': 'That version is not kept.',
		'settings-refused': 'Nothing was saved: a setting was refused.',
		stale: 'It changed since the page was drawn, so nothing was written. Look at it again.',
		'not-last': 'Something done after it has to be undone first.',
		'not-new': 'Results have been read from it since, so it stays. Delete the work instead.',
		'not-readable': 'Loom holds no copy of this paper it can read on this computer.',
		'not-unresolved': 'That is settled already.',
		off: 'Lean is off for this quilt on this computer. Turn it on in Settings, under Lean.',
		offline: 'This quilt keeps loom offline, so nothing was looked up.',
		reading: 'Loom is still reading this work. Try again when it is done.',
		'review-unavailable': 'Review could not be read just now.',
		'state-refused': 'Loom will not write a research state that holds a link that names nothing or a character that is not text. Mend it, then try again.',
		stub: 'Loom has no text of this result yet, so there is nothing to compare or correct.',
		'reviewer-changed': 'Your name was changed since this page was read. Reload it and try again.',
		unreachable: 'The service that looks papers up could not be reached. Try again later.',
		hidden: 'The viewer does not show that place, so nothing was saved there. Choose a folder it shows.',
		'not-a-file': 'That is a folder, or something else that is not a file, so nothing was written.',
		'too-large': 'That is too large for loom to take.',
		empty: 'Nothing is written in it, so it was not kept. Write something first.',
		'not-on-page': 'Those words are not on that page, so nothing was written.',
		'not-a-pdf': 'That PDF is not held on this computer.',
		'cannot-restore': 'That version cannot be put back now.',
		'cannot-keep': 'Loom could not keep the text as it is now first, so nothing was put back.',
		'no-text': "That version is missing from loom's history, so it cannot be put back.",
		'not-text': 'That file is no longer one loom keeps versions of, so it was left as it is.',
		'bad-command': 'Loom cannot run that new-note command: it must be one line, not empty, with every quote closed.',
		'no-dialog': 'Loom cannot ask you outside the browser on this computer, so the new-note command was not set.',
		'not-confirmed': 'The new-note command was not set: it is set only when you choose Set in the dialog loom opens.',
		'no-agent-layer': "This quilt is not set up for an agent yet. Set up an agent's app in Settings › Agents first.",
		'needs-label': 'A result it needs has no label yet. Give it one in your source, then ask again.',
		'no-lean': 'No Lean that loom checked states this text now, so it cannot be attested.',
		unchecked: 'Something it rests on has not been read and compared with its paper yet, so it cannot be attested.',
		moved: 'The library changed while it was read. Try again.',
		unsupported: 'This computer gives loom no way to open an application.'
	} as Record<string, string>,
	/** Settings › Profile: the name field and where the name now comes from. */
	profile: {
		field: 'Your name',
		save: 'Save',
		saving: 'Saving…',
		unset: 'not set',
		/** Under the field, where no name was saved and git's is used. */
		fromGit: "From git's name for you, until you save one here.",
		/** Said under the field when loom refused the name with no sentence of its own. */
		refused: 'Loom could not save your name.'
	},
	/** The box over the page when a write is refused because loom knows no name to record it under: the name field, then the write is sent again. */
	nameAsk: {
		title: 'Loom does not know your name yet',
		lead: 'It is written beside your comments, annotations and decisions, in every quilt on this computer. Save it and loom does what you asked.',
		/** The quiet button that leaves the name unsaved, and the write undone. */
		later: 'Not now'
	},
	/** The note above the document in the left pane, for what the quilt's first page has to say; elsewhere than a document, the same words float near the foot of the window. */
	note: {
		/** A quilt just made from a paper whose working copy does not typeset as the paper did (the home page opens it so). */
		differs: "Loom's working copy of your paper does not typeset exactly as the paper did; your paper is kept as you gave it.",
		/** Loom was updated under the page, or serves a newer viewer than the page runs. */
		updated: 'Loom was updated.',
		/** The button beside it, which loads the page again. */
		reload: 'Reload',
		/** The close button on the note. */
		close: 'close'
	},
	/** The card over a quilt's page whose server stopped. */
	stopped: {
		/** Its sentence. */
		said: 'Loom has stopped serving this quilt.',
		/** The link to loom's home page, where the quilt is opened again. */
		home: 'Open it again from your quilts',
		/** Under the link. */
		homeDown: 'If that page does not load either, open Loom from your Applications folder or the Dock.',
		/** In place of the link, where no home page was running. */
		noHome: 'Open Loom from your Applications folder or the Dock, and open it again from your quilts.'
	},
	/** A quilt an earlier loom made, while the publisher waits on it: the one sentence, its button, and what is said while it runs and if it fails. */
	upgrade: {
		said: 'This quilt was made by an earlier version of loom; upgrading it carries its papers over to this one.',
		button: 'upgrade the quilt',
		running: 'Upgrading the quilt and carrying its papers over…',
		/** Said after an upgrade that could not carry everything; the button then opens the quilt. */
		problems: (n: number) => `The quilt is upgraded, but ${n === 1 ? 'one thing' : `${n} things`} could not be carried over.`,
		open: 'open the quilt',
		/** Why an upgrade did not happen, by the publisher's refusal; the button stays, for once the cause is gone. */
		failed: (code: string) =>
			code === 'author-only'
				? "Only the quilt's author can upgrade it."
				: code === 'format-unknown'
					? 'This quilt was made by a version of loom this one cannot upgrade from.'
					: code === 'state-refused'
						? 'The quilt was not upgraded: its research state holds a link that names nothing or a character that is not text, which loom will not write. Mend the research state, then upgrade the quilt again.'
						: code === 'unreachable'
							? 'Loom could not be reached, so the quilt was not upgraded.'
							: 'The upgrade did not finish; try it again.'
	},
	open: {
		/** The page `loom open` lands on, when the link it was given names nothing in this quilt. */
		nothing: (link: string) => (link ? `${link} names nothing in this quilt.` : 'No link was given to open.')
	},
	toolbar: {
		/** The accessible name of a pane's toolbar. */
		controls: (name: string) => `controls for ${name}`,
		/** The menu at the toolbar's right holding every other control in full words. */
		view: 'view',
		viewName: (name: string) => `view menu for ${name}`,
		viewMenu: (name: string) => `view of ${name}`,
		/** The view menu's last line, turning every annotation in the pane off or on, and its accessible name. */
		hide: (hidden: boolean) => (hidden ? 'turn annotations on' : 'turn annotations off'),
		hideName: (hidden: boolean, name: string) => `${hidden ? 'turn annotations on' : 'turn annotations off'} in the pane showing ${name}`,
		/** The × closing the line under the toolbar. */
		close: 'close',
		annotate: {
			/** The toolbar's Annotate, which shows its tools that write after it in the same row or puts them away; its hover and accessible name. */
			label: 'Annotate',
			hover: (open: boolean) => (open ? 'Put the annotation tools away' : 'Show the annotation tools'),
			name: (name: string) => `annotation tools for ${name}`,
			/** The ˅ after the tools in the row, opening the menu that holds those that do not fit; its hover and accessible name, and the menu's. */
			more: 'More annotation tools',
			moreName: (name: string) => `more annotation tools for ${name}`,
			menu: (name: string) => `annotation tools for ${name} that do not fit the toolbar`,
			/** The group of tools that write, in the row or the menu. */
			group: (of: string) => `annotating ${of}`,
			/** The tool that marks the words selected, with the look in hand beside its icon. */
			mark: 'Annotate: select words and they are marked',
			markName: (of: string) => `Annotate in ${of}`,
			/** The tool that leaves a comment at the next place clicked. */
			comment: 'Comment: click a place to leave a comment there',
			commentName: (of: string) => `Comment in ${of}`,
			/** The caret beside them opening the format menu, and the menu's own name, its two headings and its two links. */
			format: 'Format for annotations and comments',
			formatName: (of: string) => `Format for annotations in ${of}`,
			type: 'Type',
			look: 'Look',
			saveType: 'Save as new type…',
			customize: 'Customize…',
			/** Undo and Redo over this page's annotation writes: the hover names the next one where it is known. */
			undo: (next: string) => (next ? `Undo ${next} (⌘Z)` : 'Undo'),
			undoName: (of: string) => `Undo in ${of}`,
			redo: (next: string) => (next ? `Redo ${next} (⇧⌘Z)` : 'Redo'),
			redoName: (of: string) => `Redo in ${of}`,
			/** A PDF's drawing tools after them, their group and each tool's hover; its accessible name is the hover and what it draws on. */
			drawing: (of: string) => `drawing on ${of}`,
			draw: { ink: 'Draw freehand', text: 'Words on the page: press where they go', rect: 'Draw a box', oval: 'Draw an oval', arrow: 'Draw an arrow' },
			drawName: (title: string, of: string) => `${title} in ${of}`
		},
		reading: {
			/** The toolbar's reading half: its group, the stepper over the annotations and changes in reading order, and Comments. */
			group: (of: string) => `reading ${of}`,
			prev: 'Previous (K)',
			prevName: (of: string) => `Previous annotation in ${of}`,
			next: 'Next (J)',
			nextName: (of: string) => `Next annotation in ${of}`,
			/** The stepper's count: where the open one stands, or how many there are, a number and then its word, which a narrow toolbar drops. */
			at: (i: number, n: number) => `${i} of ${n}`,
			counted: (n: number, items: boolean) => (items ? (n === 1 ? 'item' : 'items') : n === 1 ? 'annotation' : 'annotations'),
			comments: 'Comments',
			commentsHover: 'The annotations here in reading order, with the changes among them',
			commentsName: (of: string, n: number) => `Comments in ${of}, ${n}`
		}
	},
	page: {
		/** The heading of the page shown when the manifest could not be read. */
		problems: 'Problems',
		/** The page shown while the manifest is loading. */
		loading: 'Loading the quilt…',
		/** The page shown while a quilt's first build runs, before it has anything to show: what loom is doing, and what follows. */
		making: 'Making this quilt: loom is reading its files and typesetting its documents.',
		makingSub: 'They open here once it is done, which the first time can take a few minutes.',
		/** The page shown when a quilt's first build ended without publishing, above loom's own line saying why. */
		unmade: 'Loom could not make this quilt. What stopped it:'
	}
} as const;
