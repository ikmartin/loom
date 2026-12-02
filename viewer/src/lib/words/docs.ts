// Docs' words: the file tree, the pane's head and its view menu, a note's page, the reader's waiting and failed states, and ⌘K's box.

export const docs = {
	tree: {
		/** The head above the quilt's files in Docs' column, and the tree's accessible name. */
		head: 'Files',
		/** Hover text of a row that opens in its own application. */
		inApp: 'Opens in its own application',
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
	pane: {
		/** The × beside a PDF from the quilt, back to the document. */
		close: (name: string) => `Close ${name}`,
		/** Over the pages while there are none yet. */
		opening: 'opening the PDF',
		/** A PDF from the quilt that could not be read. */
		unreadable: 'This PDF could not be read.',
		/** The compile error under the pages: its accessible name. */
		error: 'compile error'
	},
	/** The view menu in the pane's head, and the leader's command that switches between its two choices. */
	view: {
		menu: 'View',
		rendered: 'Rendered',
		verbatim: 'Verbatim',
		/** Hover text of each choice: what it shows. */
		renderedHint: 'The page as it prints: the PDF, or the note rendered',
		verbatimHint: 'The file as it is written',
		/** Hover text of Rendered where a file has no rendered page. */
		sourceOnly: 'This .tex file is not part of the document, so it has no PDF.',
		/** The leader's command, by what it would show. */
		showSource: 'show the source',
		showPdf: 'show the PDF',
		showPage: 'show the rendered page'
	},
	/** A Markdown or Org file's page. */
	page: {
		/** Shown over the source where an Org file cannot render. */
		noEmacs: 'Emacs is not installed, so this Org file is shown as its source.',
		failed: (message: string) => `Emacs could not render this file, so it is shown as its source: ${message}`,
		/** Above a page whose render left something out. */
		refused: (paths: string[]) => `loom reads nothing outside the quilt, so this page leaves out ${paths.join(', ')}.`,
		/** In a quilt without a document, while no file is open. */
		noDocument: 'This quilt has no document to compile. Open a note or a PDF from its files.',
		/** Hover text of a link or an image the page could not resolve, by why. */
		why: {
			outside: 'Outside the quilt: loom opens nothing there.',
			missing: 'No such file in the quilt.',
			web: 'An image on the web, which loom does not fetch.',
			scheme: 'A link loom does not follow.',
			'no-id': 'No note in this quilt has this id.',
			'no-cite': 'No note in this quilt has this citation key.',
			macro: 'A macro that runs code, which loom does not run.'
		} as Record<string, string>
	},
	/** How the document's compile stands, in the pane's head; nothing while the PDF is the document as last saved. */
	compile: {
		connecting: 'connecting',
		compiling: 'compiling',
		failedShowing: 'did not compile; showing the last good PDF',
		failed: 'did not compile',
		first: 'waiting for the first compile'
	},
	jump: {
		/** ⌘K's box: its accessible name, its field's and the field's placeholder. */
		label: 'go to a result',
		field: 'result to go to',
		placeholder: 'Lemma 3.2, 3.2 or a label',
		none: 'no result is named so',
		page: (n: number) => `p. ${n}`
	}
};
