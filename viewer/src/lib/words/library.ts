// The Library's words: its tabs, the list of works and the column beside it, a work's tab and its View ▾, the marks on a result and what each says, the digest menu and what each of its acts says when done or refused, and a result's page.
import type { Mark } from '../library';
import { day } from './docs';

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export const library = {
	/** The view's accessible name, and what shows before loom serve has answered. */
	name: 'Library',
	loading: 'reading the library',
	/** The tabs over the view: the list of works, leftmost and always there, then a tab for each work opened. */
	tabs: {
		label: 'Works and the works open',
		works: 'Works',
		worksHint: 'Every work your document’s bibliography names, listed as a reference manager lists them. Click one to read it in a tab of its own.',
		close: (work: string) => `Close ${work}`,
		closeHint: 'Close this work’s tab; it opens again from Works.'
	},
	/** The list of works: its search, its columns and what a row says of how far the work is digested. */
	list: {
		search: 'Find a work by title, author or key',
		columns: { title: 'Title', authors: 'Authors', year: 'Year', digested: 'Digested' },
		sort: (column: string) => `Sort by ${column.toLowerCase()}; click again to reverse`,
		digested: (results: number, stubs: number) => [results - stubs > 0 && plural(results - stubs, 'result', 'results'), stubs > 0 && `${stubs} not read`].filter(Boolean).join(' · '),
		empty: 'No works yet. After your document’s next good compile, loom lists each work its bibliography names here.',
		none: 'No work matches.',
		problems: (n: number) => `${plural(n, 'file', 'files')} of the library did not read, and loom passes over ${n === 1 ? 'it' : 'them'}.`,
		open: (work: string) => `Open ${work} in a tab of its own`
	},
	/** The column beside the list: which works it shows, each with a hover card. */
	filters: {
		head: 'Works',
		yours: 'Your works',
		cited: 'Cited in your document',
		theirs: 'Cited by works you digested',
		none: 'No PDF or source',
		hints: {
			yours: 'The works your document’s bibliography names, whether or not it cites them yet.',
			cited: 'The works your document cites, as its last good compile read it.',
			theirs: 'The works the bibliographies of the works you digested name, kept apart from yours: each result you digested points at them.',
			none: 'Works loom holds only the entry of: neither a PDF nor a TeX source. Where the entry names an arXiv number, loom can fetch the source.'
		}
	},
	/** The column beside a work's tab: what loom holds of it, then its results in the paper's order. */
	work: {
		holds: (pdf: boolean, tex: boolean) => (pdf && tex ? 'PDF and TeX source' : pdf ? 'PDF' : tex ? 'TeX source' : 'entry only'),
		results: 'Results',
		noResults: 'Loom holds none of its results yet. Digest it, or cite one of them by number in your document.',
		result: (name: string, mark: string, placed: boolean) => `${name}: ${mark}${placed ? '' : ' Loom does not know where it stands on this PDF.'}`,
		/** Where a work has no PDF to read. */
		noPdf: 'Loom holds no PDF of this work.',
		noPdfTex: 'Digest it and loom keeps the PDF its compile of the TeX source makes.',
		noPdfArxiv: 'Loom can fetch its TeX source from arXiv and digest it, and then keeps the PDF that makes.',
		noPdfNone: 'Its entry names no arXiv number to fetch a source from; an agent can read it from a PDF you give it.',
		unreadable: 'This PDF could not be read.',
		/** Atop the pages while the marks are on where loom cannot place them. */
		unplaced: 'Loom knows where each result stands only on the PDF its own compile of the work’s TeX source made, so it marks none on this one. The column lists them.'
	},
	/** The marks on a result, by the vocabulary every surface draws, and each one's words. */
	marks: {
		matches: 'matches the paper',
		compare: 'an agent’s copy, waiting for you to compare it with the paper',
		changed: 'changed since you confirmed it matched the paper',
		stub: 'cited, and not read yet'
	} as Record<Mark, string>,
	/** A mark's hover card on the page, its result's name before it. */
	mark: (name: string, said: string) => `${name}: ${said}. Click to open its page.`,
	/** The view menu in a work's head. */
	view: {
		hover: 'What the pages show: the digest marks, off unless you turn them on.',
		show: 'Show digest marks',
		hide: 'Hide digest marks',
		showHint: 'Mark each result loom holds of this work by its place on the page: filled where it matches the paper, a ring where an agent’s copy waits for you to compare it, ↻ where it changed since you confirmed it, dashed where it is cited and not read. Click a mark for its page.',
		hideHint: 'Take the marks off the pages; the column still lists the results.'
	},
	/** The digest menu, on a work's row and in its tab's head: its button, its two parts, its items, and the line at its foot saying who does the work. */
	acts: {
		button: 'digest…',
		buttonHint: (work: string) => `Digest ${work}: loom reads its results from its TeX source itself, or you leave it for an agent to read from its pages.`,
		loom: 'Loom digests it, from its TeX source',
		agent: 'Or leave it for an agent',
		used: (n: number) => `what my document uses (${n})`,
		all: 'the whole work',
		fetch: 'fetch its TeX source from arXiv',
		askDigest: 'ask an agent to digest it',
		askStubs: (n: number) => `ask an agent to read the ${plural(n, 'result', 'results')} not read`,
		usedHint: 'The results your document cites by number, and what their statements point at in the same work.',
		allHint: 'Every result its TeX source holds.',
		fetchHint: 'Fetch its TeX source and keep it, without digesting yet.',
		askHint: 'An agent reads it when you tell one “do the tasks I left you in loom”. It waits in Review, under Waiting for an agent.',
		noneUsed: 'Your document cites none of its results by number.',
		asked: 'An agent is asked this already; it waits in Review.',
		foot: {
			tex: 'Loom does this itself, now: it compiles the TeX source, fenced, and reads each result exactly.',
			arxiv: (n: string) => `Loom first fetches its TeX source from arXiv (arXiv ${n}), then reads each result exactly.`,
			off: 'Fetching from arXiv is off in Settings › Library, so loom has no source to read it from.',
			none: 'Loom holds no TeX source of it and its entry names no arXiv number, so only an agent can digest it, from its pages.'
		},
		/** While an act runs, in its work's row or head, where nothing moves. */
		busy: { digest: 'digesting…', fetch: 'fetching its TeX source…', ask: 'asking…' } as Record<string, string>,
		/** What an act did, said where it was asked. */
		digested: (n: number, waiting: string[]) =>
			(n ? `Read ${plural(n, 'result', 'results')} exactly from its TeX source.` : 'Nothing new to read: the library holds each result asked for.') + (waiting.length ? ` Not read: ${waiting.join(', ')}.` : ''),
		fetched: 'Fetched its TeX source from arXiv.',
		askedDigest: 'Left for an agent to digest. It waits in Review, under Waiting for an agent.',
		askedStubs: 'Left for an agent to read. It waits in Review, under Waiting for an agent.'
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
			'no-such-node': 'This result is no longer in the library.',
			'no-such-record': 'That confirmation is no longer there.',
			stub: 'It is not read yet, so there is nothing to confirm.',
			extracted: 'Loom extracted it from the TeX source, so it matches on its own.',
			unread: 'Lean’s latest check has not read its Lean as it stands.'
		})[code ?? ''] ?? (status ? 'Loom did not do it.' : 'loom serve did not answer.'),
	/** A result's page, beside its place on the page. */
	page: {
		close: 'Close',
		closeHint: 'Close this result’s page (Esc)',
		back: (name: string) => `Back to ${name}`,
		made: { extracted: 'extracted exactly from its TeX source', transcribed: 'transcribed by an agent from its pages', edited: 'edited since loom wrote it', 'another hand': 'written by another hand', stub: 'cited, and not read yet' } as Record<string, string>,
		page: (pages: string) => (pages.includes('-') ? `pages ${pages.replace('-', '–')}` : `page ${pages}`),
		rendered: 'Rendered',
		plain: 'Plain',
		renderedHint: 'As it prints, its formulas set with its paper’s own macros',
		plainHint: 'As loom keeps it: the LaTeX, each pointer by the result it names',
		notRead: 'Not read yet: loom knows it only from a citation.',
		/** In a rendered statement, in place of a diagram the browser cannot draw. */
		diagram: '[a diagram: the page shows it drawn, and Plain its source]',
		digestIt: 'digest it',
		digestHint: 'Read it exactly from the work’s TeX source, with what your document uses of it',
		askIt: 'ask an agent to read it',
		uses: 'Uses',
		usedBy: 'Used by',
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
		withdrawHint: 'Take this confirmation back, as made by mistake',
	}
};
