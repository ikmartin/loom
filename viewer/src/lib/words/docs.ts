// Docs' words: the file tree, the pane's head, the reader's waiting and failed states, and ⌘K's box.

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
