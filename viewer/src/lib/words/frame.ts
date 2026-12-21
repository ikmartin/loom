// The frame's words: the column's head and foot, the four views' names, their hover cards and their empty states, the leader's list and Settings. Every sentence the viewer says is in this folder, a file for each view and this one for the frame; a component holds none (`scripts/checks/words.py`). An entry is named for the place it shows, with a comment saying where.

export type View = 'docs' | 'library' | 'web' | 'review';

export const frame = {
	/** The address names no readable document or asks for a LaTeX label on another kind of file. */
	missing: (path: string) => path ? `Cannot open the link to ${path}. Check the document and label in the address.` : 'Cannot open this link without a document.',
	dismiss: 'Dismiss',
	views: {
		/** The row of four view names, and the folded column's strip: its accessible name. */
		nav: 'Views',
		docs: {
			name: 'Docs',
			/** Hover card on the view name Docs, after a short delay. */
			hover: 'Your documents, read as they print: each compiles again on every save, its results outlined on the page. The quilt’s files are listed beside it.'
		},
		library: {
			name: 'Library',
			/** Hover card on the view name Library. */
			hover: 'Your works, as a reference manager lists them: those your document cites, each opening in a tab of its own, read in the same reader as Docs. View ▾ there marks the results loom holds of it, and digest… reads more of them.'
		},
		web: {
			name: 'Web',
			/** Hover card on the view name Web. */
			hover: 'Your results by dependency: start from any result of your documents or your library and follow what it uses and what uses it.'
		},
		review: {
			name: 'Review',
			/** Hover card on the view name Review. */
			hover: 'One list of what waits for your decision: suggestions to keep or discard, comments whose last word is an agent’s to answer or resolve, the Lean of a result to confirm or confirm again, each \\todo in a result, and what you left for an agent to do. Each opens in place to show what it stands on, and is decided there.'
		}
	},
	/** A view with nothing in it yet: what it will hold, then that this version of loom does not have it. */
	empty: {
		web: 'Every result of your documents and your library will be here, to follow by what it uses and what uses it.',
		/** Under each empty state. */
		later: 'Not in this version of loom yet.'
	},
	column: {
		/** The column's head before the quilt's name has come. */
		unnamed: 'loom',
		/** The button at the column's head that folds it to a strip, and its hover card. */
		hide: 'Hide the column',
		hideHint: (keys: string) => `Hide the column, its views and the quilt’s files, to give the page the width (${keys}). Kept as you leave it.`,
		/** The button atop the folded strip that opens the column again, and its hover card. */
		show: 'Show the column',
		showHint: (keys: string) => `Show the column again: the views, the quilt’s files and Review’s queues (${keys}).`
	},
	/** The band atop the panes while loom serve does not answer: what has stopped, and how to start it again. */
	offline: {
		head: 'loom serve is not answering.',
		body: 'This page shows the quilt as it last was and keeps nothing you do here. Run loom serve in the quilt’s folder again, and the page picks up where it is.'
	},
	/** The list the leader shows (which-key), and each command's name in it. */
	leader: {
		/** The list's accessible name. */
		label: 'commands after the leader',
		jump: 'go to a result',
		hideColumn: 'hide the column',
		showColumn: 'show the column',
		settings: 'settings',
		/** Beside the current view's name in the list. */
		here: 'here'
	},
	/** The gear at the column's head, and Settings › Reader: the leader, and what the reader keeps. */
	settings: {
		open: 'Settings',
		/** The gear's hover card. */
		hover: (keys: string) => `Settings: your name, the theme and how text reads, which files Docs lists, the reader’s leader key and defaults, and whether loom fetches works’ sources from arXiv (${keys})`,
		leader: 'Leader key',
		/** Under the leader's key in Settings. */
		leaderHint: 'Pressed first, then a key from the list it shows. ⌘K goes to a result whatever the leader.',
		/** The leader's button while it waits for a key. */
		recording: 'press the new leader…',
		/** Said when the key pressed cannot lead: a plain key would be typed, and ⌘K is taken. */
		needsModifier: 'A leader holds Ctrl, Alt or ⌘, so it is never typed.',
		taken: '⌘K goes to a result; choose another key.',
		/** The button that puts back the leader loom starts with. */
		reset: (key: string) => `Back to ${key}`,
		/** Whether comments, suggestions and the Lean glyphs are marked on the pages, as View ▾ sets it. */
		marks: 'Marks on the page',
		shown: 'Shown',
		hidden: 'Hidden',
		marksHint: 'Comments and suggestions marked on their words, and the glyphs in the margin by each result, for its Lean or your notes on it, their cards opening on hover. Hidden, the cards of comments and suggestions still open from the reader’s arrows.',
		/** The zoom new tabs open at; each tab keeps its own. */
		zoom: 'Zoom',
		fit: 'Fit to width',
		zoomHint: 'The zoom new tabs open at, as you last gave it here or in the reader’s bar; a tab keeps the zoom you last gave it, and a choice here zooms the tab shown too. Fitted, the pages take the pane’s width.',
		/** Whether the review copy opens beside the paper where the pane is wide enough. */
		beside: 'Review copy',
		alone: 'In place',
		together: 'Beside the paper',
		besideHint: 'Where the pane is wide enough, the review copy can stand beside the paper and scroll with it.'
	}
};

/** The four views in the column's order. */
export const VIEWS: readonly View[] = ['docs', 'library', 'web', 'review'];
