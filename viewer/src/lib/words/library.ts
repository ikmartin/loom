// The Library's words: its tabs, the list of works and the column beside it, a work's tab and its View ▾, the marks on a result and what each says, the digest menu and what each of its acts says when done or refused, the panel that adds works, and a result's page.
import type { Mark } from '../library';
import { day } from './docs';

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** How a work shows to be one there is already, by `loom serve`'s code. */
const same: Record<string, string> = { arxiv: ': the same arXiv number', doi: ': the same DOI', title: ': the same title and first author', key: ': the same key' };

export const library = {
	/** The view's accessible name, and what shows before loom serve has answered. */
	name: 'Library',
	loading: 'reading the library',
	/** The tabs over the view: the list of works, leftmost and always there, then a tab for each work opened. */
	tabs: {
		label: 'Works and the works open',
		works: 'Works',
		worksHint: 'Every work the bibliographies of this quilt’s documents name, those you added, and any other you gave a PDF or digested, listed as a reference manager lists them. Click a title to read it. Edit changes the library entry. Delete asks first or explains why the work must stay.',
		close: (work: string) => `Close ${work}`,
		/** A close's hover card; a work the list leaves out (`listed` false) opens again from a result's Uses. */
		closeHint: (listed: boolean) => `Close this work’s tab; it opens again from ${listed ? 'Works' : 'a result’s Uses'}.`
	},
	/** The list of works: its search, its columns and what a row says of how far the work is digested. */
	list: {
		search: 'Find a work by title, author or key',
		columns: { title: 'Title', authors: 'Authors', year: 'Year', holds: 'Holds', digested: 'Digested' },
		sort: (column: string) => `Sort by ${column.toLowerCase()}; click again to reverse`,
		/** The hover cards of the two columns whose values need saying, before how they sort. */
		holdsHint: 'What loom keeps of each work: its PDF, its TeX source, or both.',
		digestedHint: 'How many results loom has read from each work, then how many it knows of and has not read yet.',
		holds: (pdf: boolean, tex: boolean) => [pdf && 'PDF', tex && 'TeX'].filter(Boolean).join(' · '),
		digested: (results: number, stubs: number) => [results - stubs > 0 && plural(results - stubs, 'result', 'results'), stubs > 0 && `${stubs} not read`].filter(Boolean).join(' · '),
		empty: 'No works yet. Add one by its arXiv number, its DOI, its BibTeX entry or its PDF, or drop files here. Once a document of this quilt compiles, loom lists each work its bibliography names too.',
		none: 'No work matches.',
		problems: (n: number) => `${plural(n, 'file', 'files')} of the library did not read, and loom passes over ${n === 1 ? 'it' : 'them'}.`,
		rekeyed: (title: string, was: string, key: string) => `A bibliography has another work under the key ${was}, so “${title}”, which you added, is now ${key}.`,
		actions: 'Actions',
		edit: 'Edit',
		editLabel: (name: string) => `Edit details for ${name}`,
		delete: 'Delete',
		deleteLabel: (name: string) => `Delete ${name} from the library`,
		open: (work: string) => `Open ${work} in a tab of its own`
	},
	/** `add works…`, beside the list's search and in the empty list, and the panel it opens: its field and files, a row for each thing read, and what Add did. */
	add: {
		button: 'add works…',
		buttonHint: 'Add works by arXiv number, DOI, BibTeX or PDF. A file dropped in the Library, anywhere but on a work, does the same.',
		title: 'Add works',
		close: 'Close',
		closeHint: 'Close this; what you have not added is dropped',
		field: 'arXiv numbers, DOIs, links to either, or BibTeX entries',
		read: 'read',
		readHint: 'Read what you typed (Enter); what you paste is read at once',
		choose: 'choose files…',
		chooseHint: 'PDFs and .bib files',
		drop: 'PDFs and .bib files can be dropped here too. Nothing is kept until you add it.',
		nothingYet: 'Nothing is kept until you add it.',
		reading: 'Reading…',
		/** A row's second line: its key, and where its details came from. */
		key: (key: string) => `key ${key}`,
		from: { arxiv: 'from arXiv', doi: 'from doi.org', bibtex: 'from BibTeX', pdf: 'read from the PDF', hand: '', you: 'as you corrected it', agent: 'as an agent gave it' },
		looking: { arxiv: 'Looking it up at arXiv…', doi: 'Looking it up at doi.org…' },
		/** What a row says of its details: why they were not looked up or found (`said`), and what is left for the person. */
		note: (said: string, kind: 'arxiv' | 'doi' | undefined, untitled: boolean, pdf: boolean) => {
			const at = kind === 'arxiv' ? 'arXiv' : 'doi.org';
			const why =
				{
					off: `Asking ${at} is off in Settings › Library.`,
					missing: `${at} has no such ${kind === 'arxiv' ? 'number' : 'DOI'}.`,
					unanswered: `${at} gave no answer loom could read.`,
					serve: 'loom serve did not answer.',
					entry: 'This is not one BibTeX entry loom can read.',
					refused: 'Loom did not add it.'
				}[said] ?? '';
			return [why, said === 'entry' ? '' : untitled ? 'Fill in its title and the rest below.' : pdf ? 'Check its title and authors.' : ''].filter(Boolean).join(' ');
		},
		/** A row the library holds: which work, and how that shows; `has` where that work has a PDF already and the row brings another. */
		held: (work: string, by: string, has: boolean) =>
			`In the library already, as ${work}${by === 'pdf' ? ', with this very PDF' : (same[by] ?? '')}.${has ? ' It has a PDF.' : ''}`,
		/** A row that is the same work as an earlier one, by that row's file or title, and how that shows. */
		like: (name: string, by: string) => (by === 'pdf' ? `The same PDF as “${name}” above.` : `The same work as “${name}” above${same[by] ?? ''}.`),
		again: 'try again',
		againHint: 'Ask for its details again',
		give: 'give it this PDF',
		giveHint: (work: string) => `Keep this file as the PDF of ${work}`,
		another: 'add as another work',
		anotherHint: (key: string) => `Add it beside that one, with the key ${key}`,
		bibtex: 'BibTeX',
		hide: 'hide BibTeX',
		bibtexHint: 'The entry loom keeps, to correct',
		entryOf: (title: string) => `BibTeX of ${title}`,
		one: 'Add',
		addOne: (title: string) => `Add ${title}`,
		addHint: 'Add this work to the library',
		untitledHint: 'It needs a title first',
		all: (n: number) => (n > 1 ? `Add all ${n}` : 'Add all'),
		allHint: 'Add every work here that the library lacks and that has a title, each once',
		leave: (title: string) => `Leave out ${title}`,
		leaveHint: 'Leave this one out',
		/** A text as a row quotes it: its first line, cut where it is long. */
		first: (text: string) => (text.length > 80 || text.includes('\n') ? `${text.split('\n')[0].slice(0, 80)}…` : text),
		/** What could not be read, by `loom serve`'s code. */
		problem: (code: string, text: string) =>
			({
				unknown: `“${text.length > 400 ? `${text.slice(0, 400)}…` : text}” is no arXiv number, DOI or BibTeX entry.`,
				entry: 'This is no BibTeX entry loom can read. Correct it below.',
				empty: `${text} holds no BibTeX entry.`,
				neither: `${text} is neither a PDF nor a .bib file.`,
				'too-large': `${text || 'That text'} is too large for loom to read.`
			})[code] ?? `loom serve did not read ${text || 'it'}.`,
		/** What Add did; `lost` counts the PDFs that were not kept. */
		added: (n: number, first: string, lost: number) => `Added ${n === 1 ? first : `${n} works`} to the library.${lost ? ` ${plural(lost, 'PDF was', 'PDFs were')} not kept; drop ${lost === 1 ? 'it on its work' : 'each on its work'} again.` : ''}`
	},
	/** `edit details…`: the form that corrects a work's entry. */
	details: {
		title: 'Edit details',
		labels: { title: 'Title', author: 'Authors', editor: 'Editors', year: 'Year', key: 'Key', arxiv: 'arXiv', doi: 'DOI', entry: 'BibTeX' },
		people: 'One name a line, as Last, First',
		keyHint: 'What you cite it by. Loom makes it from the authors, title and year until you type one.',
		/** Why a key stays, by `loom serve`'s code. */
		fixed: { cited: 'Documents cite it by this key, so it stays.', bib: 'This key belongs to a bibliography, so it stays.', paper: 'Loom can only change the key of a work recorded as added by hand.' } as Record<string, string>,
		bib: 'The document’s own .bib file, which the paper prints from, is not changed.',
		kept: (key: string) => `The key stays ${key}.`,
		names: 'One name a line, as Last, First.',
		lookUp: 'look up',
		lookUpIn: (what: string) => `look up this ${what}`,
		lookUpHint: (at: string) => `Fill the form with what ${at} says of it. Nothing is kept until you save.`,
		filled: (at: string) => `Filled in from ${at}. Nothing is kept until you save.`,
		/** Why the form cannot be saved as it stands, by `loom serve`'s code; `work` names the one a key is of. */
		problem: (code: string, work = '') =>
			({
				entry: 'The BibTeX is not one entry loom can read.',
				title: 'A brace in the title has no partner.',
				people: 'A brace in the names has no partner.',
				year: 'A brace in the year has no partner.',
				arxiv: 'That is no arXiv number.',
				doi: 'That is no DOI.',
				key: 'A key has no spaces, commas, quotes or braces.',
				taken: `${work} has that key.`,
				'no-title': 'It needs a title.',
				serve: 'loom serve did not answer, so nothing was saved.'
			})[code] ?? 'Loom did not save it.',
		held: (work: string, by: string) => `The library has this work already, as ${work}${same[by] ?? ''}. Saving keeps both.`,
		cancel: 'Cancel',
		save: 'Save',
		unsaved: 'Leave without saving your changes?',
		discard: 'Discard them',
		stay: 'Keep editing'
	},
	/** The column beside the list: which works it shows, each with a hover card. */
	filters: {
		head: 'Works',
		yours: 'Your works',
		cited: 'Cited in this quilt',
		held: 'With a PDF or source',
		hints: {
			yours: 'The works the bibliographies of this quilt’s documents name, whether or not they are cited yet, those you added, and any other you gave a PDF or digested. A work only a digested work cites opens from a result’s Uses.',
			cited: 'Your works that a document of this quilt cites, as its last good compile read it.',
			held: 'Your works loom keeps a PDF or a TeX source of, so they can be read or digested here.'
		}
	},
	/** The column beside a work's tab: what loom holds of it, then its results in the paper's order. */
	work: {
		holds: (pdf: boolean, tex: boolean) => (pdf && tex ? 'PDF and TeX source' : pdf ? 'PDF' : tex ? 'TeX source' : 'entry only'),
		results: 'Results',
		/** What the column says of a work with no result yet; one the list leaves out (`listed` false) has none a document can cite. */
		noResults: (listed: boolean) => `Loom holds none of its results yet. Digest it${listed ? ', or cite one of them by number in a document' : ''}.`,
		result: (name: string, mark: string, placed: boolean) => `${name}: ${mark}${placed ? '' : ' Loom does not know where it stands on this PDF.'}`,
		/** Where a work has no PDF to read. */
		noPdf: 'Loom holds no PDF of this work.',
		noPdfTex: 'Digest it and loom keeps the PDF its compile of the TeX source makes.',
		noPdfArxiv: 'Loom can fetch its TeX source from arXiv and digest it, and then keeps the PDF that makes.',
		noPdfNone: 'Its entry names no arXiv number to fetch a source from.',
		/** Under any of those: how to give it one. */
		noPdfGive: 'Drop its PDF here from the Finder, or give it one of the quilt’s PDFs:',
		/** In place of the quilt's PDFs, where it holds none. */
		noQuiltPdfs: 'The quilt holds no PDF to give it.',
		unreadable: 'This PDF could not be read.',
		/** Atop the pages while the marks are on where loom cannot place them. */
		unplaced: 'Loom marks results only on the PDF the work’s TeX source compiled, so none on this one; the column lists them.'
	},
	/** The marks on a result, by the vocabulary every surface draws, and each one's words. */
	marks: {
		matches: 'matches the paper',
		compare: 'an agent’s copy, waiting for you to compare it with the paper',
		changed: 'changed since you confirmed it matched the paper',
		stub: 'not read yet'
	} as Record<Mark, string>,
	/** A mark's hover card on the page, its result's name before it. */
	mark: (name: string, said: string) => `${name}: ${said}. Click to open its page.`,
	/** The view menu in a work's head. */
	view: {
		hover: 'What the pages show: the digest marks, off unless you turn them on.',
		show: 'Show digest marks',
		hide: 'Hide digest marks',
		showHint: 'Mark each result loom holds of this work by its place on the page: filled where it matches the paper, a ring where an agent’s copy waits for you to compare it, ↻ where it changed since you confirmed it, dashed where it is not read yet. Click a mark for its page.',
		hideHint: 'Take the marks off the pages; the column still lists the results.'
	},
	/** The digest menu, on a work's row and in its tab's head: its button, its two parts, its items, and the line at its foot saying who does the work. */
	acts: {
		button: 'digest…',
		buttonHint: (work: string) => `Digest ${work}: loom reads its results from its TeX source itself, or you leave it for an agent to read from its pages. Its PDF and its details are changed here too.`,
		loom: 'Loom digests it, from its TeX source',
		agent: 'Or leave it for an agent',
		used: (n: number) => `what this quilt cites (${n})`,
		all: 'the whole work',
		fetch: 'fetch its TeX source from arXiv',
		askDigest: 'ask an agent to digest it',
		askStubs: (n: number) => `ask an agent to read the ${plural(n, 'result', 'results')} not read`,
		usedHint: 'The results this quilt’s documents cite by number and loom has not read, with what their statements point at in the same work, and its other results known and not read.',
		allHint: 'Every result its TeX source holds.',
		allRead: 'Loom has read every result its TeX source holds.',
		fetchHint: 'Fetch its TeX source and keep it, without digesting yet.',
		askHint: 'An agent reads it when you tell one “do the tasks I left you in loom”. It waits in Review, under Waiting for an agent.',
		noneUsed: 'None of its results cited in this quilt is left to read.',
		asked: 'An agent is asked this already; it waits in Review.',
		foot: {
			tex: 'Loom does this itself, now, reading each result exactly from the TeX source.',
			arxiv: (n: string) => `Loom first fetches its TeX source from arXiv (arXiv ${n}), then reads each result exactly.`,
			off: 'Fetching from arXiv is off in Settings › Library, so loom has no source to read it from.',
			none: 'Loom holds no TeX source of it and its entry names no arXiv number, so only an agent can digest it, from its pages.'
		},
		/** The menu's part that gives a work its PDF, each of the quilt's PDFs an item, and where a PDF dropped from the Finder gives it one: its row or its tab, or its tab alone where the list leaves the work out (`row`). */
		pdf: 'Its PDF',
		give: (has: boolean) => (has ? 'replace its PDF…' : 'give it its PDF…'),
		giveHint: (has: boolean, row: boolean) => `${has ? 'Replace the PDF it has with one of the quilt’s' : 'Keep one of the quilt’s PDFs as this work’s, to read it here'}. A PDF dropped from the Finder on ${row ? 'its row or its tab' : 'its tab'} does the same.`,
		noPdfs: (row: boolean) => `The quilt holds no PDF to give it; drop one from the Finder on ${row ? 'its row or its tab' : 'its tab'}.`,
		/** The menu's part on the entry itself: correcting it, copying it, and taking out a work added by hand, after confirmation. */
		entry: 'Its entry',
		edit: 'edit details…',
		editHint: 'Correct its title, authors, year, arXiv number, DOI or key, or anything else its BibTeX says',
		corrected: (w: string) => `Saved the details of ${w}.`,
		uncorrected: (w: string) => `Put back the details ${w} had.`,
		copy: 'copy its BibTeX entry',
		copyHint: 'For your own .bib file, which loom never writes',
		copied: (w: string) => `Copied the BibTeX entry of ${w}.`,
		notCopied: 'The browser did not let loom copy it.',
		remove: 'remove it from the library…',
		removeHint: 'Delete this work from the library…',
		blocked: (reason?: string) =>
			({
				cited: 'A document in this quilt cites this work. Loom keeps cited works in the library.',
				source: 'The library holds results or other material from this work.',
				linked: 'Another library entry refers to this work.',
				task: 'An agent has an open task for this work. You can drop the task in Review.',
				origin: 'Loom only deletes works recorded as added by hand. It keeps entries from bibliographies.'
			})[reason ?? ''] ?? 'Loom only deletes works added by hand that nothing else uses.',
		cannotDelete: 'Why can’t I delete this work?',
		confirmDelete: 'Delete from the library?',
		removing: (pdf: boolean, tex: boolean) => {
			const files = [pdf && 'PDF', tex && 'TeX source'].filter(Boolean).join(' and ');
			return `Loom will delete this entry${files ? ` and its stored ${files}. Files shared with other works stay in the library` : ''}. This cannot be undone.`;
		},
		close: 'Close',
		removed: (w: string) => `Removed ${w} from the library.`,
		/** The one message an act leaves, in the column's foot: while it runs, then what it did, until the next act or its ×. */
		busy: {
			digest: (w: string) => `Digesting ${w}…`,
			fetch: (w: string) => `Fetching the TeX source of ${w} from arXiv…`,
			remove: (w: string) => `Removing ${w}…`,
			ask: (w: string) => `Leaving ${w} for an agent…`,
			give: (w: string) => `Keeping the PDF of ${w}…`,
			uncorrect: (w: string) => `Putting back the details ${w} had…`
		} as Record<string, (work: string) => string>,
		/** What a digest read, `read` by name: one result by its name, else a count, the results the documents cite told apart from what their statements use, and the one asked for apart from what its statement uses; then what it could not read. */
		digested: (w: string, read: string[], asked: string, cited: number, chosen: string, waiting: string[]) => {
			const n = read.length;
			const said =
				n === 0
					? `Nothing new to read in ${w}.`
					: asked === 'one' && chosen && n > 1
						? `Read ${chosen} from ${w}, with ${plural(n - 1, 'result', 'results')} its statement uses.`
						: n === 1
							? `Read ${read[0]} from ${w}.`
							: asked === 'used' && cited === n
								? `Read the ${n} results this quilt cites from ${w}.`
								: asked === 'used' && cited > 0
									? `Read ${n} results from ${w}: the ${plural(cited, 'result', 'results')} this quilt cites, and ${n - cited} their statements use.`
									: `Read ${n} results from ${w}.`;
			return said + (waiting.length ? ` Not read: ${waiting.join(', ')}.` : '');
		},
		fetched: (w: string) => `Fetched the TeX source of ${w} from arXiv.`,
		askedDigest: (w: string) => `Left ${w} for an agent to digest; it waits in Review, under Waiting for an agent.`,
		askedStubs: (w: string) => `Left the results of ${w} not read for an agent to read; it waits in Review, under Waiting for an agent.`,
		given: (file: string, w: string) => `Kept ${file} as the PDF of ${w}.`,
		/** Asked before a PDF replaces the one a work's marks stand on, with the two answers; and said once one is put back. */
		unplaces: (file: string, w: string) => `${file} would replace the PDF of ${w} that its TeX source compiled, and its digest marks, which stand only on that one, would no longer show.`,
		replace: 'Replace',
		keep: 'Keep',
		replaceHint: 'Keep the new PDF as its own; the one it replaces can be put back from here',
		keepHint: 'Keep the PDF it has, and its marks',
		undo: 'Undo',
		undoHint: 'Leave it as it was before',
		restored: (w: string) => `Put back the PDF ${w} had.`,
		tookOff: (w: string) => `${w} has no PDF again.`,
		/** The message's ×. */
		dismiss: 'Clear this message'
	},
	/** The scan of the person's folder of PDFs: its button in the column, shown once a folder is named, while it reads and matches, and what it found or why it did not look, `folder` the setting as typed. */
	scan: {
		button: 'Find PDFs',
		buttonHint: (folder: string) => `Look through ${folder} for the PDFs of the works that lack one; each match waits in Review for you to copy or set aside. Loom only reads the folder.`,
		running: (phase: string, seen: number, total: number) => (phase === 'matching' ? `Read ${plural(total, 'file', 'files')}; matching them to the works…` : total ? `Reading your folder: ${seen} of ${plural(total, 'file', 'files')}…` : 'Reading your folder…'),
		said: (s: { folder?: string; files?: number; read?: number; pdfs?: number; proposed?: number; missing?: number; error?: string; message?: string }, folder: string) => {
			if (s.error === 'no-folder') return 'No folder of PDFs is named yet: name one in Settings › Library.';
			if (s.error === 'no-such-folder') return `${s.folder || folder} is not a folder on this computer, so loom looked at nothing.`;
			if (s.error) return s.error === 'unanswered' ? 'loom serve did not answer.' : `Loom could not finish reading your folder${s.message ? ` (${s.message})` : ''}; what it read is kept for the next look.`;
			const [files, read, pdfs, proposed, missing] = [s.files ?? 0, s.read ?? 0, s.pdfs ?? 0, s.proposed ?? 0, s.missing ?? 0];
			const looked = !files ? `${s.folder} holds no file.` : `Looked at ${plural(files, 'file', 'files')} in ${s.folder}${read === files ? '' : read ? `, ${read} new or changed since the last look` : ', none changed since the last look'}; ${pdfs === files ? (files === 1 ? 'it is a PDF' : 'all are PDFs') : `${pdfs} ${pdfs === 1 ? 'is a PDF' : 'are PDFs'}`}.`;
			const found = proposed ? `${plural(proposed, 'match waits', 'matches wait')} in Review, under Waiting for you.` : missing ? `${plural(missing, 'work lacks', 'works lack')} a PDF and none was found for ${missing === 1 ? 'it' : 'them'}.` : 'Every work the Library lists has its PDF already.';
			return [looked, found, proposed && missing ? `${plural(missing, 'other work lacks', 'other works lack')} a PDF and none was found for ${missing === 1 ? 'it' : 'them'}.` : ''].filter(Boolean).join(' ');
		}
	},
	/** Why loom refused an act, by its code; loom's own message is never shown. */
	refused: (code: string | undefined, status: number) =>
		({
			'fetch-off': 'Fetching from arXiv is off in Settings › Library.',
			'no-arxiv': 'Its entry names no arXiv number to fetch from.',
			'fetch-failed': 'arXiv did not give its TeX source.',
			compile: 'Its TeX source did not compile, so loom read nothing from it.',
			'no-main': 'Its TeX source holds no document loom can compile.',
			asked: 'An agent is asked this already.',
			'no-stubs': 'None of its cited results is left to read.',
			'no-such-work': 'This work is no longer in the library.',
			'not-removable': 'Something rests on it now, so loom keeps it.',
			'no-such-node': 'This result is no longer in the library.',
			'no-such-record': 'That confirmation is no longer there.',
			stub: 'It is not read yet, so there is nothing to confirm.',
			extracted: 'Loom extracted it from the TeX source, so it matches on its own.',
			unread: 'Lean’s latest check has not read its Lean as it stands.',
			'not-pdf': 'That file is no PDF.',
			'too-large': 'That PDF is too large for loom to keep.',
			'no-such-file': 'That file is no longer in the quilt.',
			changed: 'Its details were written again since, so loom left them.'
		})[code ?? ''] ?? (status ? 'Loom did not do it.' : 'loom serve did not answer.'),
	/** A result's page, beside its place on the page. */
	page: {
		close: 'Close',
		closeHint: 'Close this result’s page (Esc)',
		back: (name: string) => `Back to ${name}`,
		made: { extracted: 'extracted exactly from its TeX source', transcribed: 'transcribed by an agent from its pages', edited: 'edited since loom wrote it', 'another hand': 'written by another hand', stub: 'not read yet' } as Record<string, string>,
		page: (pages: string) => (pages.includes('-') ? `pages ${pages.replace('-', '–')}` : `page ${pages}`),
		rendered: 'Rendered',
		plain: 'Plain',
		renderedHint: 'As it prints, its formulas set with its paper’s own macros',
		plainHint: 'As loom keeps it: the LaTeX, each pointer by the result it names',
		notRead: (source: boolean) => (source ? 'Known from the TeX source and not read.' : 'Not read yet: loom knows it only from a citation.'),
		/** In a rendered statement, in place of a diagram the browser cannot draw. */
		diagram: '[a diagram: the page shows it drawn, and Plain its source]',
		digestIt: 'read this result',
		digestHint: 'Read it exactly from the work’s TeX source, with what its statement uses',
		askIt: 'ask an agent to read it',
		uses: 'Uses',
		usedBy: 'Used by',
		/** Where this quilt's documents cite it, as text: going there would leave the Library; with the document where several read the file it stands in (`of`). */
		usedHere: 'Cited in this quilt',
		citedAt: (file: string, line: number, within: { result: string; note: string; proof: boolean } | null, of = '') =>
			`${file}, line ${line}${of && `, in ${of}`}${within ? `, in ${within.proof ? 'the proof of ' : ''}${within.result}${within.note ? ` (${within.note.replace(/^\((.*)\)$/s, '$1')})` : ''}` : ''}`,
		go: 'show it on its page',
		goHint: 'Move the page to where it stands',
		elsewhere: (work: string) => `open ${work} at it`,
		elsewhereHint: 'Open its work in a tab of its own, at its page',
		/** "Matches the paper": asked only of a node an agent transcribed. */
		matches: {
			asks: 'Does loom’s copy match the paper?',
			yes: 'Yes, it matches',
			yesHint: 'Record that loom’s copy says what the paper says, as its text stands now',
			confirmed: (time: string) => `You confirmed it matches the paper on ${day(time)}.`,
			stale: 'Its text changed since you confirmed it matched the paper.',
			again: 'Confirm again',
			againHint: 'Record that its text as it stands now matches the paper'
		},
		/** Its Lean, where the person confirmed a declaration states it. */
		lean: {
			confirmed: (names: string[], time: string) => `You confirmed on ${day(time)} that its Lean, ${names.join(', ')}, states it.`,
			stale: (changed: string[]) => `Changed since you confirmed its Lean: ${changed.join('; ')}.`,
			again: 'Confirm again',
			againHint: 'Record that the same Lean states it, as both stand now'
		},
		withdraw: 'Withdraw',
		withdrawHint: 'Take this confirmation back, as made by mistake'
	}
};
