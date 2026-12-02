// The frame's words: the column's head and foot, the four views' names, their hover cards and their empty states, the leader's list and Settings. Every sentence the viewer says is in this folder, a file for each view and this one for the frame; a component holds none (`scripts/checks/words.py`). An entry is named for the place it shows, with a comment saying where.

export type View = 'docs' | 'library' | 'web' | 'review';

export const frame = {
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
			hover: 'Your works and reading them: the papers and books your documents rely on, read in the same reader, their results marked to digest.'
		},
		web: {
			name: 'Web',
			/** Hover card on the view name Web. */
			hover: 'Your results by dependency: start from any result of your documents or your library and follow what it uses and what uses it.'
		},
		review: {
			name: 'Review',
			/** Hover card on the view name Review. */
			hover: 'One list of what waits for you: suggested edits, checks gone stale, digests to check and agents’ questions.'
		}
	},
	/** A view with nothing in it yet: what it will hold, then that this version of loom does not have it. */
	empty: {
		library: 'The works this quilt relies on will be listed here, each opening in loom’s reader in this view, with its results to mark and digest.',
		web: 'Every result of your documents and your library will be here, to follow by what it uses and what uses it.',
		review: 'Everything that waits for your decision will be one list here: suggested edits, checks gone stale, digests to check and agents’ questions.',
		/** Under each empty state. */
		later: 'Not in this version of loom yet.'
	},
	column: {
		/** The column's head before the quilt's name has come. */
		unnamed: 'loom',
		/** The button at the column's head that folds it to a strip. */
		hide: 'Hide the column',
		/** The button atop the folded strip that opens the column again. */
		show: 'Show the column'
	},
	/** The column's foot: the dot and its words, whether loom serve answers. */
	foot: {
		connected: 'connected to loom serve',
		offline: 'not connected to loom serve'
	},
	/** The list the leader shows (which-key), and each command's name in it. */
	leader: {
		/** The list's accessible name. */
		label: 'commands after the leader',
		jump: 'go to a result',
		hideTree: 'hide the file tree',
		showTree: 'show the file tree',
		hideColumn: 'hide the column',
		showColumn: 'show the column',
		/** Beside the current view's name in the list. */
		here: 'here'
	},
	/** The gear at the column's head and the panel it opens. */
	settings: {
		open: 'Settings',
		leader: 'Leader key',
		/** Under the leader's key in Settings. */
		leaderHint: 'Pressed first, then a key from the list it shows. ⌘K goes to a result whatever the leader.',
		/** The leader's button while it waits for a key. */
		recording: 'press the new leader…',
		/** Said when the key pressed cannot lead: a plain key would be typed, and ⌘K is taken. */
		needsModifier: 'A leader holds Ctrl, Alt or ⌘, so it is never typed.',
		taken: '⌘K goes to a result; choose another key.',
		/** The button that puts back the leader loom starts with. */
		reset: (key: string) => `Back to ${key}`
	}
};

/** The four views in the column's order. */
export const VIEWS: readonly View[] = ['docs', 'library', 'web', 'review'];
