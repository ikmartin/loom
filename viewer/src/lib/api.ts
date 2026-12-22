// What `loom serve` says of its document, and following it as it changes.
import type { Names } from './tex';

/** How a compile ended: TeX's own message, with the file and line it stopped at, where it failed. */
export type Last = { ok: boolean; seconds: number; message: string; file: string | null; line: number | null };

/** How an open document stands: whether it compiles now or waits its turn, how its last compile ended, the version of its last good PDF (null before one), that of the source and suggestions a review copy stands for, and why it is a document no longer (`missing`, or a file that begins none now), null while it is one. */
export type Doc = { compiling: boolean; pdf: number | null; review: number; gone: 'missing' | 'not-document' | null; last: Last | null };

/** `/api/state`: the quilt, by a key of its own; the run of `loom serve` that answers (`run`), another once loom is started again, and whether this viewer can restart it; each document this viewer or another has open, by its path (`docs`); and the version of the quilt's list of files, that of its markup files, that of its comments, suggestions, tasks and confirmations, that of what the library's answers are read from, and that of the person's own settings; and how often each text file and image it served was saved since (`texts`). */
export type State = { version: number; quilt: string; run?: string; restartable?: boolean; release?: string; history?: boolean; account?: {name: string; owner: boolean}; docs: Record<string, Doc>; files?: number; pages?: number; records?: number; library?: number; settings?: number; texts?: Record<string, number>; widgets?: Widgets };

/** The quilt's HTML files as they run: where they are served (`at`), whether the person lets them on the internet, and, by each load the viewer named, how often a file it loaded was saved and which sites it was kept from. */
export type Widgets = { at: string; internet: boolean; loads: Record<string, { saved: number; blocked: string[] }> };

/** A query naming `document`, then each of `more`. */
export const about = (document: string, more: Record<string, string | number> = {}): string => new URLSearchParams({ document, ...Object.fromEntries(Object.entries(more).map(([k, v]) => [k, String(v)])) }).toString();

/** A point on a PDF page: the page counted from 1, then PDF points from its lower left. */
export type Point = { page: number; x: number; y: number };

/** A result as TeX placed it: what its head prints, its labels and source lines, its head's baseline (`start`) and where it ends (`stop`). */
export type Result = {
	id: number;
	env: string;
	printed: string;
	number: string;
	note: string;
	labels: string[];
	file: string;
	lines: [number, number | null];
	start: Point;
	stop: Point | null;
};

/** A place whose labels name no result, as TeX placed it: what a reference to it prints ('' for nothing), its number alone, the title of the heading it names (`note`), and where the view goes for it. */
export type Labelled = Pick<Result, 'labels' | 'printed' | 'number' | 'note' | 'start'>;

/** The text block in PDF points: the PDF page's height, the block's left edge and width, its top edge measured down from the page's, and its height. */
export type Block = { paper: number; left: number; width: number; top: number; height: number };

/** `/api/report`: the results of one PDF as TeX placed them, its other labels, what it prints for each label and citation key, and each command the paper uses that loom defined because the paper left it undefined (`provided`). */
export type Report = { block: Block | null; results: Result[]; labels?: Labelled[]; printed?: Names; provided?: string[] };

/** The report of PDF `version` of `document`; throws once a newer compile has replaced it, as the server then answers 409. */
export async function report(document: string, version: number, get: typeof fetch = fetch): Promise<Report> {
	const res = await get(`/api/report?${about(document, { v: version })}`, { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Report;
}

/** This page's name for itself, by which `loom serve` knows its documents from another page's. */
export const VIEWER = Math.random().toString(36).slice(2);

/**
 * Hand `told` each state of the server as it changes, until `signal` aborts: each request asks for a state newer than the last one, which the server answers as soon as there is one. A request that fails is told as null, and the next waits `retry` ms and asks for the state as it is. The function returned says which documents this page has open, which of them is on screen in the pane in use and which file, a document or another, beside it, told to the server at once and with each request after it, so that it compiles those alone.
 */
export function follow(told: (state: State | null) => void, signal: AbortSignal, get: typeof fetch = fetch, retry = 1000): (open: string[], shown: string[], beside?: string[]) => void {
	let since: number | null = null;
	let has = '';
	let said = 0;
	let turn = new AbortController();
	signal.addEventListener('abort', () => turn.abort());
	void (async () => {
		while (!signal.aborted) {
			turn = new AbortController();
			try {
				const query = [since === null ? '' : `since=${since}`, has].filter(Boolean).join('&');
				const res = await get(query ? `/api/state?${query}` : '/api/state', { signal: turn.signal, cache: 'no-store' });
				if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
				const state = (await res.json()) as State;
				if (state.version !== since) told(state);
				since = state.version;
			} catch {
				if (signal.aborted) return;
				if (turn.signal.aborted) continue;
				since = null;
				told(null);
				await new Promise((done) => setTimeout(done, retry));
			}
		}
	})();
	return (open, shown, beside = []) => {
		said = Math.max(said + 1, Date.now());
		has = new URLSearchParams([['viewer', VIEWER], ['said', String(said)], ...open.map((d) => ['open', d]), ...shown.map((d) => ['shown', d]), ...beside.map((d) => ['beside', d])]).toString();
		turn.abort();
	};
}

/** How the viewer opens a file of the quilt: a document as its PDF; a `.tex` file documents read (`part`) in the one it is read in; any other as its source; a Markdown or Org file as its page; a PDF in loom's reader; an image as itself; a file in its own application; any other as its source, where it is text. */
export type Opens = 'document' | 'part' | 'source' | 'markup' | 'widget' | 'pdf' | 'image' | 'app' | 'text';

/** Why agents may not write a file or folder of the tree: the entry of `quilt.toml`'s list that keeps them out (or `quilt.toml` itself), whether nothing in Settings changes that (`always`), and whether a click on its mark lets them back (`own`), as no entry keeping them out names anything else listed; a folder agents may write that holds what they may not lists those, from inside it (`partial`), and a click keeps agents out of it whole. */
export type Mark = { by: string; always: boolean; own: boolean; partial?: string[] };

/** A file of the quilt as it lists it: how it opens, and, of a `part`, the documents that read it. */
export type Listed = { path: string; opens: Opens; read_by?: string[] };
/** The file the quilt is set to open on, and why no tab shows it, null where one does. */
export type Landing = { path: string; why: 'missing' | 'outside' | 'hidden' | 'kind' | null };
/** `/api/files`: the quilt's name, each file it lists, each folder holding none of them (`empty` where nothing at all is in it), each file and folder agents may not write, and the file it is set to open on, null for none. */
export type Listing = { quilt: string; files: Listed[]; folders?: { path: string; empty: boolean }[]; denied?: Record<string, Mark>; open_on?: Landing | null };

/** `/api/page`: a markup file rendered, or null with why it shows Verbatim (`no-emacs`, `failed`, with Emacs's message); what the render would have read outside the quilt; and the file's digest, by which a click on one of its checkboxes is known to be on the file as it stands; and, for each label the page links to, each document with a result of that label and the head it prints there, '' where none is known (`labels`). */
export type Page = { labels?: Record<string, [string, string][]>; html: string | null; why: 'no-emacs' | 'failed' | null; message: string; refused: string[]; digest?: string };

/** The rendered page of the quilt's markup file `path`, its links to results read with the documents `open` in tabs. */
export async function page(path: string, open: string[] = [], get: typeof fetch = fetch): Promise<Page> {
	const res = await get(`/api/page?${new URLSearchParams([['path', path], ...open.map((d) => ['open', d])])}`, { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Page;
}

/** The files directly in `folders` of the quilt, '' being its top, that open as text and hold none. */
export async function unshown(folders: string[], get: typeof fetch = fetch): Promise<string[]> {
	const res = await get(`/api/unshown?${new URLSearchParams(folders.map((f) => ['in', f || '.']))}`, { cache: 'no-store' }).catch(() => null);
	return res?.ok ? ((await res.json()) as string[]) : [];
}

/** The quilt's file `path` as it stands, with the bytes it holds whole where only its beginning is given (`whole`); in place of its text, where loom serve gives none, the status it answered with (`refused`). */
export async function source(path: string, get: typeof fetch = fetch): Promise<{ text: string; digest: string; whole?: number; shown?: number; refused?: number }> {
	const res = await get(`/api/source?path=${encodeURIComponent(path)}`, { cache: 'no-store' });
	if (!res.ok) return { text: '', digest: '', refused: res.status };
	const raw = await res.arrayBuffer();
	return { text: new TextDecoder('utf-8', { ignoreBOM: true }).decode(raw), digest: res.headers.get('X-Loom-Digest') ?? '', whole: Number(res.headers.get('X-Loom-Whole')) || undefined, shown: raw.byteLength };
}

/** The `.tex` file and line SyncTeX gives at height `y` (PDF points from the foot) of `page` of `document`'s PDF; null where it does not say. */
export async function sourceAt(document: string, page: number, y: number, get: typeof fetch = fetch): Promise<{ file: string; line: number } | null> {
	const res = await get(`/api/place?${about(document, { page, y: y.toFixed(1) })}`, { cache: 'no-store' }).catch(() => null);
	return res?.ok ? ((await res.json()) as { file: string; line: number }) : null;
}

/** The page and height at which `document`'s PDF sets line `line` of `file`; null where SyncTeX does not say. */
export async function pdfAt(document: string, file: string, line: number, get: typeof fetch = fetch): Promise<{ page: number; y: number } | null> {
	const res = await get(`/api/place?${about(document, { file, line })}`, { cache: 'no-store' }).catch(() => null);
	return res?.ok ? ((await res.json()) as { page: number; y: number }) : null;
}

/** The quilt's files as `loom serve` lists them. */
export async function listing(get: typeof fetch = fetch): Promise<Listing> {
	const res = await get('/api/files', { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Listing;
}

/** Where a PDF of the quilt is served. */
export function fileUrl(path: string): string {
	return `/api/file?path=${encodeURIComponent(path)}`;
}

/** Ask `loom serve` to open the quilt's file `path` outside loom, a text file in the person's editor and any other in its own application: null once it has, else the server's reason (`no-such-file`, `not-openable`, `no-editor`, `bad-command`, `unsupported`, or why it did not start). */
export async function openOutside(path: string, get: typeof fetch = fetch): Promise<string | null> {
	try {
		const res = await get('/api/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }) });
		if (res.ok) return null;
		return ((await res.json()) as { error?: string }).error ?? 'did-not-start';
	} catch {
		return 'did-not-start';
	}
}

/** Where a record's words print: the page, then left, bottom, right and top in PDF points. */
export type Box = [number, number, number, number, number];

/** One reply in a record's flat thread: who wrote it (`by`, and the person's `name` beside it where they had given one), when, its words, and its own `id`, which names it to take it back; an agent's, what it calls itself (`called`) and its client where loom knew it (`client`). A comment's resolution by an agent is given so too, its words the reason, and stands in the thread so once the comment is open in spite of it (`closed`). */
export type Reply = { by: string; name?: string; called?: string; client?: string; time: string; body: string; id: string; closed?: boolean };

/** A record as `/api/records` gives it: who filed it (`by`, and the person's `name` beside it where they had given one, or what an agent calls itself, `called`, and its client, `client`), the variant it carries by its id ('' for none), its `thread` of replies, oldest first, with the task left for an agent to answer the person's last (`answering`, null for none), `state` (`placed`, `whole`, `stale`, `removed`, `ambiguous`, `kept`), the result it stands on, or whose proof it stands on, by its id in `/api/report` (null for prose), its span in its source, the source standing there now, where what it stands on begins on the page (`at`), and where its words print; on a Markdown or Org file, where nothing prints, the characters of the file its block and its words stand at (`block`, `place`), null where they stand nowhere now. */
type Spot = { block?: [number, number] | null; place?: [number, number] | null; id: string; by: string; name?: string; called?: string; client?: string; variant?: string; thread?: Reply[]; answering?: string | null; time: string; body: string; state: string; result: number | null; span: [number, number] | null; now: string; at?: { page: number; y: number } | null; boxes: Box[] };
/** A comment, and whether it is for agents to settle (`agents`), not the person. */
export type Comment = Spot & { quote: string; agents?: boolean };
/** The suggestion one was filed to replace, a redo or a revision answering the person's reply: its id, old and new text, why, and its thread. */
export type Revised = { id: string; old: string; new: string; body: string; thread: Reply[] };
/** A suggestion, with the open task asking an agent to redo it (`task`), where it has one, stale, whether its new text already stands (`made`), the suggestion it replaced (`revises`), and, kept, the person's text its Keep wrote in place of the agent's (`edited`, null where it wrote the agent's). */
export type Suggestion = Spot & { old: string; new: string; task?: string | null; made?: boolean; revises?: Revised | null; edited?: string | null };
/** A declaration a result's `\lean` names: Lean's latest verdict on it, in the Lean check's words; its statement as lean/ writes it ('' where lean/ does not hold it); and each of the project's own declarations that statement names. */
export type Declared = { name: string; said: string; text: string; uses: { name: string; text: string }[] };
/** A part of a confirmation that changed since it was made: its statement, a result it uses (`name` its head, `via` the head of the result through which it uses it, '' where directly), a declaration its `\lean` names, or one of the project's that declaration's statement names (`meant`); its text as confirmed and now, '' where it is gone. */
export type Part = { kind: 'statement' | 'result' | 'lean' | 'meant'; name: string; via: string; was: string; now: string };
/** A result whose `\lean` names its Lean, by its id in `/api/report`: how the person's confirmation that the Lean states what it states stands (`unconfirmed`; `confirmed`, Lean not yet accepting it on its standard axioms; `formalized`; `stale` with what `changed` since, part by part in `parts`; or `blocked` by each `\todo` in its statement, `todos`), the confirmation's `id` and `time` (null for none), why Confirm would be refused now (`unready`, '' for not), its statement's source and each result it uses with its head and source, its Lean, and whether that Lean states a proof (`proof`, false for definitions alone). */
export type Confirmation = { result: number; state: 'unconfirmed' | 'confirmed' | 'formalized' | 'stale' | 'blocked'; id: string | null; time: string | null; changed: string[]; parts: Part[]; todos: Todo[]; unready: string; statement: string; uses: Used[]; lean: Declared[]; proof: boolean };
/** A result a statement uses: its head and its source. */
export type Used = { head: string; text: string };

/** `/api/records`: the document's comments and suggestions on one PDF, each comment an agent resolved by its id with that resolution (`closed`), each result whose `\lean` names its Lean, and each library node an id in their words names, by its head (`nodes`). */
export type Records = { comments: Comment[]; closed?: Record<string, Reply>; suggestions: Suggestion[]; confirmations?: Confirmation[]; problems: string[]; digest?: string; nodes?: Record<string, string> };

/** The records of PDF `version` of `document`, throwing once a newer compile has replaced it; or, with no version, those of a Markdown or Org file as it stands, its `digest` saying of which text. */
export async function records(document: string, version: number | null = null, get: typeof fetch = fetch): Promise<Records> {
	const res = await get(`/api/records?${about(document, version === null ? {} : { v: version })}`, { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Records;
}

/** A `\todo` in a result: its file, line and words. */
export type Todo = { file: string; line: number; text: string };

/** One thing waiting for the person, as `/api/waiting` lists it: the document it stands in ('' for the library's), its kind and id (a task's own; `record` is its suggestion's), its state, and what it stands on: its head, its source in the last good compile and the span of its words there, its file and lines; null and '' where that is gone, `gone` then saying what it was filed on. A comment carries its quote and words, a suggestion (and a task) its old and new text and why, either its thread of replies (and so a task to answer the person's reply, `asks` a `reply`), a confirmation what changed since it was made and its result's Lean (`lean`), with why Confirm waits (`unready`), a to-do or a confirmation its result's id in `/api/report`, and a to-do its proofs' source. */
export type Item = {
	author?: string;
	decidedBy?: string;
	kind: 'suggestion' | 'task' | 'comment' | 'confirmation' | 'todo' | 'pdf' | 'work';
	document: string;
	id: string;
	state: string;
	head: string;
	text: string;
	span: [number, number] | null;
	file: string;
	lines: [number, number] | null;
	by?: string;
	/** A comment: what the agent that filed it calls itself, whether it is for agents to settle, and, where an agent resolved it, that. */
	called?: string;
	/** An agent's comment or suggestion: its client, where loom knew it. */
	client?: string;
	agents?: boolean;
	closing?: Reply;
	variant?: string;
	time?: string | null;
	record?: string;
	gone?: { env: string; label: string };
	quote?: string;
	now?: string;
	body?: string;
	old?: string;
	new?: string;
	/** A suggestion kept with the person's edit: the text it wrote in place of the agent's `new`. */
	edited?: string | null;
	result?: number | null;
	proofs?: string[];
	changed?: string[];
	todos?: Todo[];
	lean?: Declared[];
	uses?: Used[];
	unready?: string;
	proof?: boolean;
	thread?: Reply[];
	/** A library's task: what it asks of an agent, and of which work, by its entry's fields; or a task to answer the person's reply in its record's thread; or a run, with the words and values of the HTML file that asked for it, its head, and, once an agent closed it, that answer (`closing`). */
	asks?: 'digest' | 'stubs' | 'reply' | 'run';
	says?: string;
	values?: Record<string, string>;
	work?: { id: string; key: string; title: string; author: string; year: string };
	/** A PDF the scan of the person's folder proposes for `work`: its hash, the file it was found at inside the folder, its title as it prints or its title field gives it, its pages and arXiv version, how it matched and what, the other works that file matches and how many other files match this work; one set aside has its work and hash alone. */
	pdf?: string;
	found?: string;
	heading?: string;
	pages?: number;
	version?: string;
	how?: 'arxiv' | 'doi' | 'title';
	what?: string;
	also?: { id: string; key: string; title: string; author: string; year: string }[];
	rivals?: number;
	/** A work an agent proposed: the row the add panel would show of the entry the agents gave, what to look its details up by, each use (`usage`), which PDF it gets (the quilt's `file`, `pdf_file`, arXiv's, `off` while fetching from arXiv is, or `none`), the works it is likely to be, the one the library holds it as by now ('' for none), why the person declined it before where it was proposed again; decided, why it was declined (`reason`), its `work` where it was added or is the library's. */
	row?: ProposedRow;
	lookup?: ['arxiv' | 'doi', string];
	usage?: Use[];
	gets?: 'file' | 'arxiv' | 'off' | 'none';
	pdf_file?: string;
	likely?: { id: string; key: string; title: string; author: string; year: string }[];
	held?: string;
	again?: string;
	reason?: string;
	/** An added work that lacks the PDF it gets, which Decided offers to keep again. */
	unkept?: boolean;
	/** Where its head prints; a stale edit's `made` (its new text stands already), and an edit's `redoes` (the edit it replaced, '' for none) and that edit (`revises`); a stale confirmation's changed `parts`; a decided one's `done` and when (`decided`). */
	at?: { page: number; y: number } | null;
	made?: boolean;
	redoes?: string;
	revises?: Revised | null;
	parts?: Part[];
	done?: string;
	decided?: string;
};

/** The entry a proposed work's card shows, as the add panel would keep it: its text, where it came from, its key, title, authors and year, and whether it names no title yet. */
export type ProposedRow = { entry: string; from: string; key: string; title: string; authors: string; year: string; untitled: boolean };
/** One agent's use of a proposed work: when, who and its client, why, what it read of the work, where in it, where in the quilt, and the PDF of the quilt it named. */
export type Use = { time: string; by: string; client: string; why: string; checked: string; where: string; at: string; file: string };

/** Everything that waits for the person on every document, what they decided in the last seven days, the version of each document's PDF they were read against with what it prints for each label and citation key (`pdfs`), and how many records stand on each document no compile here has placed (`unplaced`) and on each the quilt no longer has (`gone`), with how many of those are for agents and how many comments agents resolved there lately (`unlisted`); and each library node an id in the items names, by its head (`nodes`). */
export type Waiting = { pdfs: Record<string, { v: number; printed: Names }>; items: Item[]; decided: Item[]; nodes?: Record<string, string>; unplaced?: Record<string, number>; gone?: Record<string, number>; unlisted?: Record<string, { agents: number; resolved: number }> };

/** What waits, as `loom serve` lists it now. */
export async function waiting(get: typeof fetch = fetch): Promise<Waiting> {
	const res = await get('/api/waiting', { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Waiting;
}

/** `/api/selection`: where a selection came from: a result by its id, with the index of its proof where the words are in one, or a paragraph of prose by its index (all null for words no source holds, as a running head), and, on a Markdown or Org file, the version of the text it read (`v`); how the filing box names it (`head`); the span of its source and that source (`quote`, '' for it whole), and whether a display was taken whole. */
export type Picked = { result: number | null; proof?: number | null; paragraph?: number | null; head?: string; span: [number, number] | null; quote: string; display: boolean; chosen?: object; v?: string };

/** What `loom serve` answered a POST: `ok` when it did what was asked, and its JSON; status 0 where the request failed. */
export type Answer = { ok: boolean; status: number; body: { error?: string; message?: string } & Record<string, unknown> };

/** POST `body` as JSON to `path` of `loom serve`. */
export async function send(path: string, body: object, get: typeof fetch = fetch, keepalive = false): Promise<Answer> {
	try {
		const res = await get(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive });
		return { ok: res.ok, status: res.status, body: await res.json().catch(() => ({})) };
	} catch {
		return { ok: false, status: 0, body: {} };
	}
}

/** Post a file's bytes as they are. */
export async function sendFile(path: string, file: File): Promise<Answer> {
	try {
		const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file });
		return { ok: res.ok, status: res.status, body: await res.json().catch(() => ({})) };
	} catch {
		return { ok: false, status: 0, body: {} };
	}
}

/** One of the person's notes, as `/api/notes` gives it: its path, its title, its Org ids, the labels of the results it links to (`loom:LABEL`), and the notes it links to. */
export type Note = { path: string; title: string; ids: string[]; labels: string[]; links: string[] };
/** `/api/notes`: the folder New note writes in, and every Markdown and Org file of the quilt as a note. */
export type Notes = { folder: string; notes: Note[] };

/** The person's notes as `loom serve` reads them now. */
export async function notes(get: typeof fetch = fetch): Promise<Notes> {
	const res = await get('/api/notes', { cache: 'no-store' });
	if (!res.ok) throw new Error(`loom serve answered ${res.status}`);
	return (await res.json()) as Notes;
}

/** What became of each pending suggestion in a review copy: those in red, those applied without it, and each left out with why (`stale`, `overlaps`, `breaks`, or another of Keep's refusals) and the server's words; where each applied one prints (`at`: its page, then the top and bottom of its words and, where known, their left and right, in PDF points from the page's lower left), and each page it prints on with its top and bottom there (`spans`); `basis` is the state's `review` it stands for. */
export type Reviewed = { basis: number; red: string[]; unmarked: string[]; left: { id: string; why: string; message: string }[]; at?: Record<string, number[]>; spans?: Record<string, [number, number, number][]> };

/** Ask `loom serve` to compile `document`'s review copy, the pending suggestions applied in red, those the person is editing as `edits` has them by id: its PDF and what became of each, or why there is none, `answered` where loom serve said so rather than the request failing or being stopped by `signal`. */
export async function review(document: string, signal?: AbortSignal, get: typeof fetch = fetch, edits: Record<string, string> = {}): Promise<{ pdf: Uint8Array; said: Reviewed } | { error: string; answered: boolean }> {
	try {
		const res = await get('/api/review', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document, edits }), signal });
		if (!res.ok) return { error: ((await res.json().catch(() => ({}))) as { message?: string }).message ?? 'loom serve did not answer.', answered: true };
		return { pdf: new Uint8Array(await res.arrayBuffer()), said: JSON.parse(res.headers.get('X-Loom-Review') ?? '') as Reviewed };
	} catch {
		return { error: 'loom serve did not answer.', answered: false };
	}
}

/** Ask only the run the person saw. A long poll may still be waiting for an old version, so check the new run directly before reloading. */
export async function restartServer(quilt: string, run: string): Promise<{ run: string } | 'busy' | 'failed'> {
	const signal = AbortSignal.timeout(20000);
	const answer = await send('/api/restart', { run }, (url, init) => fetch(url, { ...init, signal }));
	if (!answer.ok) return answer.status === 409 ? 'busy' : 'failed';
	while (!signal.aborted) {
		await new Promise((done) => setTimeout(done, 400));
		try {
			const res = await fetch('/api/state', { signal, cache: 'no-store' });
			if (!res.ok) continue;
			const next = (await res.json()) as State;
			if (next.quilt !== quilt) break;
			if (next.run && next.run !== run) return { run: next.run };
		} catch {
			// The listener closes briefly while loom starts again.
		}
	}
	return 'failed';
}
