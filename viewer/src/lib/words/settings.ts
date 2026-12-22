// Settings' words: its window, its sections and every setting's name, what it does and each choice's hover card. The leader's own words, and the reader's marks, zoom and review copy, are the frame's (`frame.settings`).

/** Settings' sections, in the order the window lists them: the person's own, then the quilt's. */
export const SECTIONS = ['profile', 'appearance', 'files', 'reader', 'library', 'widgets', 'notes', 'updates'] as const;
export const QUILT_SECTIONS = ['documents', 'agents', 'variants', 'github'] as const;
export type Section = (typeof SECTIONS)[number] | (typeof QUILT_SECTIONS)[number];

export const settings = {
	/** The window's accessible name and the head of its column. */
	title: 'Settings',
	signedIn: 'Loom signs your comments, suggestions and decisions with this name.',
	owner: 'Owner',
	coauthor: 'Coauthor',
	updates: {
		where: 'Desktop releases follow successful CI checks on Loom’s main branch.',
		installed: 'Installed version',
		updated: 'Last successful update',
		checked: 'Last checked',
		never: 'Never',
		auto: 'Automatic updates',
		interval: 'Check every 15 minutes and install passing releases. If a release fails its health checks, Loom restores the previous one.',
		check: 'Check for updates',
		update: 'Update now',
		rollback: 'Roll back',
		previous: 'Previous release',
		current: 'Loom is up to date.',
		available: (sha: string) => `Update available · ${sha}`,
		confirm: 'Install and restart',
		back: 'Roll back and pause updates',
		cancel: 'Cancel',
		restart: 'This restarts Loom for everyone. Save any drafts first, then reload once the server returns.',
		pause: 'Rolling back pauses automatic updates until you turn them on again.',
		reload: 'Reload Loom',
		unavailable: 'The update service is unavailable. If Loom is restarting, this panel will reconnect.',
		activity: { checking: 'Checking GitHub…', building: 'Building the new release…', switching: 'Restarting and checking Loom…' },
		errors: {
			busy: 'Another update is in progress.',
			changed: 'The release changed. Check for updates again.',
			writing: 'A save or Git operation was in progress. Try again when it finishes.',
			failed: 'Could not check or build this release. The installed version is unchanged.',
			reverted: 'The new release failed verification. The previous version is running again.',
			recovery: 'Could not verify the previous version. Check the desktop update service.'
		}
	},
	github: {
		where: 'Local checkpoints are automatic. Only a push sends changes to GitHub.',
		desktop: 'Desktop history',
		published: 'Last published commit',
		timing: 'Loom saves a checkpoint after a minute without edits, or every five minutes while you work.',
		branch: 'main',
		waiting: 'Checking desktop history…',
		saving: 'Preparing a snapshot…',
		pushing: 'Pushing to GitHub…',
		updated: 'No changes since the last published commit.',
		dirty: 'Changes waiting for a checkpoint',
		ready: 'Changes ready to review',
		check: 'Check again',
		failed: 'Loom could not confirm the result. Check desktop history before trying again.',
		uncertain: 'The last push needs verification. Review changes to check GitHub.',
		review: 'Review changes',
		push: 'Push to GitHub',
		diff: 'View diff',
		cancel: 'Cancel',
		message: 'Commit message',
		defaultMessage: 'Update quilt documents and annotations',
		truncated: 'The diff is too large to show in full. Check the complete snapshot on the desktop before pushing.',
		snapshot: (id: string, count: number) => `Snapshot ${id} · ${count} changed ${count === 1 ? 'file' : 'files'}`,
		notice: 'One commit will be sent. Later edits stay on the desktop for the next push.',
		success: (id: string) => `Pushed commit ${id} to GitHub.`,
		binary: 'Binary',
		lines: (add: string, remove: string) => `+${add} / −${remove}`
	},
	restart: {
		button: 'Restart server',
		hint: 'Restart Loom on the same port and reload this tab.',
		warning: 'This restarts Loom for everyone viewing this quilt. Reloading this tab will discard unsent drafts.',
		cancel: 'Cancel',
		confirm: 'Restart and reload',
		waiting: 'Restarting Loom…',
		busy: 'Loom is busy or has already restarted. Try again in a moment.',
		failed: 'Couldn’t confirm the restart. Check the terminal where you started Loom.'
	},
	/** The group the sections stand under, and its hover card. */
	loom: 'Loom',
	loomHint: 'Your own settings, on this computer: every quilt you open with loom reads them, in any browser.',
	/** The quilt's group, and its hover card. */
	quilt: 'Quilt',
	quiltHint: 'This quilt’s own settings, in quilt.toml at its top: shared and committed with it, for everyone who opens it. No agent may change them.',
	/** Under each section's title: where its settings are kept, `where` the file's path. */
	where: (where: string) => `Kept for you on this computer in ${where}, for every quilt.`,
	whereQuilt: (where: string) => `Kept in this quilt’s ${where}, shared and committed with it, for everyone who opens it. No agent may change it.`,
	/** The × at the window's corner, and its hover card. */
	close: 'Close settings',
	closeHint: 'Close settings (Esc). Each change is saved as you make it.',
	/** Said above a section where loom passed over lines of the person's file, each line after it. */
	problems: 'loom passed over these in your file, and uses its own default for each:',
	/** Said where loom serve did not write a change; the setting shows what is kept. */
	refused: (message: string) => `Not saved: ${message}`,
	unsaved: 'Not saved: loom serve did not answer.',
	/** Each section: its name in the column, the hover card on that name. */
	sections: {
		updates: { name: 'Software updates', hint: 'Check, install or roll back desktop releases.' },
		github: { name: 'GitHub', hint: 'Review desktop changes and push a snapshot to GitHub.' },
		profile: { name: 'Profile', hint: 'Your name, which loom writes beside what you file and decide.' },
		appearance: { name: 'Appearance', hint: 'The theme, how rendered text reads in Markdown and Org pages and on the cards over the page, and whether the PDF’s pages turn dark.' },
		files: { name: 'Files', hint: 'Which of the quilt’s files Docs lists, the editor Open in starts for a text file, and the folders loom leaves out of the quilt.' },
		reader: { name: 'Reader', hint: 'The leader key and what each key after it does, and how the reader opens: the marks, the zoom and the review copy.' },
		library: { name: 'Library', hint: 'Whether loom may ask arXiv and doi.org about a work, and the folder where it looks for your PDFs.' },
		widgets: { name: 'Web connections', hint: 'Which websites the quilt’s HTML files may fetch from or send to while they run, any https site or only the sites this quilt lists, and which of its folders they may read though Docs leaves them out.' },
		notes: { name: 'Notes', hint: 'The command loom runs when you choose New note, to start a note of your own in your own editor, and the quilt’s notes folder, where New note writes.' },
		documents: { name: 'Documents', hint: 'The file this quilt opens on, and the TeX engine its documents compile with.' },
		agents: { name: 'Agents', hint: 'Which agents’ apps loom writes for, which agents start with loom’s orientation, where its rules bind, where agents may not write in this quilt, and how each agent is held to it.' },
		variants: { name: 'Variants', hint: 'The variants a comment or a suggestion may carry to tell marks apart: each a name, a look, and a line telling agents when to use it.' }
	} as Record<Section, { name: string; hint: string }>,
	/** Library's switches for arXiv and for doi.org. */
	fetch: 'Fetch from arXiv',
	fetchWhat: 'Where a work’s entry names an arXiv number, loom fetches its TeX source from arXiv to digest it exactly, when you or an agent digests that work; it asks arXiv for the details of a number you add to the library; and it fetches the PDF of a work an agent proposed when you add it from Review. It fetches nothing else.',
	fetchHint: (on: boolean) => (on ? 'Loom fetches a work’s TeX source when it is digested, the details of a number you add, and the PDF of a proposed work you add. Click to stop it.' : 'Loom asks arXiv for nothing; a work is digested only from a source it already holds. Click to let it fetch from arXiv.'),
	doi: 'Look up DOIs at doi.org',
	doiWhat: 'When you add a work by its DOI, or a PDF that states one, loom asks doi.org for its title, authors and the rest. It sends the DOI and nothing else.',
	doiHint: (on: boolean) => (on ? 'Loom asks doi.org about a DOI you add. Click to stop it.' : 'Loom asks doi.org for nothing; you fill in the details yourself. Click to let it ask.'),
	/** Web connections' reason for its limits, atop the page, and its switch for every https site, which a widget's bar names. */
	webWhy: 'A quilt’s HTML files can read every file the quilt lists, and the folders it names below, and run as code, so a page from a quilt you did not write could send your papers and notes to any website. Until you allow it, loom lets them reach no site outside the quilt.',
	widgets: 'Allow any https site',
	widgetsWhat: 'With this off, the browser keeps a page from loading anything from a website or sending anything to one, but for the sites this quilt lists below; a page written to get round that could still send things out. With it on, every page can load from and send to any https site, in every quilt you open. To let one quilt reach one site, list the site below and leave this off.',
	widgetsHint: (on: boolean) => (on ? 'Pages may load from and send to any https site. Click to stop them; a page already open may go on reaching websites until its tab is closed or loaded again.' : 'Pages reach nothing but their own quilt’s files and the sites it lists. Click to let them use any https site; one open in loom loads again with it.'),
	/** The list for this quilt alone: the line above its card, its row, field, buttons and what each says. */
	widgetsQuilt: 'For this quilt alone, in its quilt.toml:',
	sites: 'Sites this quilt’s pages may fetch from',
	sitesWhat: 'Each is a site as `https://host`, with `:port` where it has one: no path, no wildcard and no http. A page may fetch and send data to exactly these sites, by `fetch`, XHR and WebSocket, and load nothing else from them: no script, image, frame or style. No other quilt gets them. A site that does not answer with the right CORS headers still refuses the page, whatever is listed here.',
	sitesNone: 'No site is listed: this quilt’s pages fetch from nothing outside it.',
	sitesMoot: 'Every https site is let through above, so this list changes nothing for now.',
	sitesPlaceholder: 'https://status.example.ts.net',
	sitesLabel: 'A site to allow',
	siteAdd: 'Allow',
	siteAddHint: 'Let this quilt’s pages fetch from this site. A host typed without https:// gets it, and a trailing / is dropped.',
	siteRemove: (site: string) => `Stop allowing ${site}`,
	siteRemoveHint: 'Keep this quilt’s pages from fetching from this site again.',
	read: 'Folders this quilt’s pages may read',
	readWhat: 'Patterns as in `.gitignore`, from the quilt’s top. A page may fetch each file they name by relative path though git, or Folders loom leaves out in Settings › Files, keeps it out of Docs, and a folder’s address ending in / answers what it holds in JSON: each name, whether it is a folder, its size and when it was last saved. Never a name starting with a dot, nor a link leading out of them. Docs still does not list them, and agents are held as before.',
	readNone: 'None: this quilt’s pages read only the files Docs lists.',
	readPlaceholder: 'data/pipeline/',
	readLabel: 'A pattern pages may read',
	readAddHint: 'Let this quilt’s pages read every file this pattern names, wherever Docs leaves it out.',
	readRemove: (pattern: string) => `Stop pages reading ${pattern}`,
	readRemoveHint: 'This quilt’s pages read what this pattern names only where Docs lists it.',
	sitesClear: 'Remove all',
	sitesClearHint: 'Stop allowing every site listed here; this quilt’s pages fetch from nothing outside it, unless every https site is let through above.',
	/** Library's folder of PDFs: its field, and Find PDFs beside it, whose hover card is the Library's own (`library.scan.buttonHint`). */
	pdfFolder: 'Your folder of PDFs',
	pdfFolderWhat: 'A folder on this computer holding your papers’ PDFs, such as Zotero’s storage folder. Loom only reads it, when you ask: each PDF whose arXiv number or DOI is a work’s, or whose first page heads with a work’s whole title and first author, waits in Review for you to copy into the library or set aside. Its files’ names are never read as evidence.',
	pdfFolderPlaceholder: '~/Zotero/storage',
	pdfFolderHint: 'Type the folder’s path; leaving the field saves it, and Enter saves it and looks through it.',
	look: 'Find PDFs',
	/** Notes' one setting: the field, Set…, Clear, and under them what is kept, that loom's dialog waits, or why the command was not set. */
	command: 'New-note command',
	commandWhat: 'Run when you choose New note, with no shell. Write `{link}`, `{quote}`, `{title}`, `{dir}` or `{quilt}` where each goes, or `{request}` for the path of a JSON file holding all five, which an editor that evaluates what it is given, such as `emacsclient -e`, must use. With none, loom writes the note in the quilt’s notes folder itself and opens it here.',
	commandPlaceholder: 'emacsclient -n -e \'(my-new-note "{request}")\'',
	commandHint: 'Type the command, then Set it.',
	commandSet: 'Set…',
	commandWaiting: 'Confirm in loom’s dialog…',
	commandSetHint: 'Set this command. loom asks you to confirm it in a dialog of its own, outside the browser, which no page or agent can answer.',
	commandClear: 'Clear',
	commandClearHint: 'Remove the command: loom then writes each new note itself and opens it here.',
	commandKept: (command: string) => (command ? `Set: loom runs ${command}` : 'None set: loom writes each new note itself.'),
	/** Notes' row for the quilt's notes folder, the one setting there that is the quilt's. */
	folder: 'Notes folder',
	folderWhat: 'Where New note writes a note, a folder inside this quilt, made with its first note. A note loom writes is Org where the folder’s notes are mostly Org, else Markdown.',
	folderHint: 'Type a folder inside this quilt, then press Enter or leave the field to save it.',
	/** Under the folder's field, keeping what was typed, where it names no folder inside the quilt. */
	folderOutside: 'The notes folder must be inside this quilt.',
	/** Above the folder's row: where it is kept, unlike the rest of Notes. */
	folderQuilt: 'This one setting is the quilt’s, not yours: kept in its quilt.toml under [notes] folder, shared and committed with it, for everyone who opens it.',
	/** Profile's one setting. */
	name: 'Your name',
	nameWhat: 'Shown on what you file and do. Without it, they say “person”.',
	nameHint: 'Type your name, then press Enter or leave the field to save it.',
	/** Appearance's settings: each one's name, what it does, and each choice's words and hover card. */
	theme: 'Theme',
	themeWhat: 'Auto follows this computer’s light or dark setting.',
	themes: { auto: ['Auto', 'Light or dark as this computer is set'], light: ['Light', 'Always light'], dark: ['Dark', 'Always dark'] },
	typeface: 'Typeface',
	typefaceWhat: 'The face of rendered text, headings and all, on Markdown and Org pages and the cards over the page. Formulas keep their own.',
	typefaces: { serif: ['Serif', 'Palatino, or the nearest serif this computer has'], sans: ['Sans', 'The plain face loom’s own controls are set in'] },
	size: 'Size',
	sizeWhat: 'How large rendered text is.',
	sizes: { small: ['S', 'Small'], medium: ['M', 'Medium, as loom starts'], large: ['L', 'Large'] },
	width: 'Width',
	widthWhat: 'How far a page’s lines run before they wrap, and how wide a card over the page opens.',
	widths: { narrow: ['Narrow', 'Lines up to about 600 pixels'], medium: ['Medium', 'Lines up to about 780 pixels, as loom starts'], wide: ['Wide', 'Lines across the whole pane'] },
	/** A sentence set as rendered text is, under Appearance's text settings. */
	sample: 'Every group of prime order is cyclic: it is generated by any of its elements other than the identity.',
	sampleLabel: 'How rendered text reads',
	darkPages: 'Dark pages',
	darkPagesWhat: 'Under the dark theme, the PDF’s pages turn dark with light ink. Red in the review copy stays red, and the marks still show.',
	/** After Dark pages' words while the theme shows light. */
	darkPagesIdle: 'It acts under the dark theme, and the theme is light now.',
	darkPagesHint: (on: boolean) => (on ? 'The PDF’s pages turn dark under the dark theme. Click to show them as they print.' : 'The PDF’s pages show as they print. Click to turn them dark under the dark theme.'),
	/** Files' settings. */
	hideAux: 'Hide aux LaTeX files',
	hideAuxWhat: 'Leave out what a compile writes beside a document for its next run: `.aux`, `.log`, `.synctex.gz`, `.bbl` and the rest. The PDF stays.',
	hideAuxHint: (on: boolean) => (on ? 'LaTeX’s own files are left out of Docs’ list. Click to list them.' : 'LaTeX’s own files are listed. Click to leave them out.'),
	/** Files' editor: the field, Set…, Clear, and under them what is kept, that loom's dialog waits, or why the command was not set. */
	editor: 'Editor',
	editorWhat: 'Run when you choose Open in on a text file, with no shell. Write `{path}` where the file’s path goes; without it the path is added last. Anything else opens in its own application. With none, a Mac opens the file in its text editor.',
	editorPlaceholder: 'emacsclient -n {path}',
	editorClearHint: 'Remove the command: a Mac then opens a text file in its text editor.',
	editorKept: (command: string) => (command ? `Set: loom runs ${command}` : 'None set: a Mac opens text in its text editor.'),
	hideAgents: 'Hide agent config files',
	hideAgentsWhat: 'Leave out the files an agent’s app reads its instructions from: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and the like, wherever they stand.',
	hideAgentsHint: (on: boolean) => (on ? 'Agents’ config files are left out of Docs’ list. Click to list them.' : 'Agents’ config files are listed. Click to leave them out.'),
	/** The quilt's folders loom leaves out, beneath Files' own settings. */
	ignoreQuilt: 'This setting is the quilt’s, not yours: kept in its quilt.toml under [files] ignore, shared and committed with it, for everyone who opens it.',
	ignore: 'Folders loom leaves out',
	ignoreWhat: 'Patterns as in `.gitignore`, from the quilt’s top. Loom never enters what they name, as though git ignored it: Docs does not list it, no widget is served it unless Settings › Web connections lets pages read it, it is no note or document, and no change in it is watched. It keeps agents from nothing; Settings › Agents says where they may not write.',
	ignoreNone: 'Nothing beyond what git ignores.',
	ignorePlaceholder: 'dev/  or  runs/',
	ignoreLabel: 'A pattern loom leaves out',
	ignoreAddHint: 'Leave every file this pattern names out of the quilt.',
	ignoreRemove: (pattern: string) => `Take ${pattern} back into the quilt`,
	ignoreRemoveHint: 'Loom lists and watches what this pattern names again.',
	/** Documents' settings: the file the quilt opens on, its field, and under it why no tab shows the file named. */
	openOn: 'Open on',
	openOnWhat: 'The file shown in front when this quilt opens in a new browser tab or window, or after loom is started again: a document, a note, a PDF or an HTML page. The other tabs stay as they were, and a reload keeps your place. With none, the quilt opens on the tab last in front.',
	openOnPlaceholder: 'index.html',
	openOnHint: 'Type a file’s path from the quilt’s top, or choose one, then press Enter or leave the field to save it. Empty it for none.',
	openOnWhy: (file: string, why: 'missing' | 'outside' | 'hidden' | 'kind') =>
		({
			missing: `${file} is not in this quilt: it was deleted, moved or renamed, or its path is misspelled.`,
			outside: `${file} is not inside this quilt: name a file by its path from the quilt’s top.`,
			hidden: `${file} is left out of Docs’ file tree, so no tab opens it.`,
			kind: `${file} is of a kind no tab shows.`
		})[why],
	engine: 'TeX engine',
	engineWhat: 'What compiles this quilt’s documents, for everyone who opens it. A document’s own `% !TEX program` line wins over it.',
	/** Each document that names its own engine. */
	engineOwn: (document: string, engine: string) => `${document} names ${engine}.`,
	engines: {
		pdflatex: ['pdfLaTeX', 'pdfLaTeX, as loom starts: TeX Live’s usual engine, the quickest'],
		xelatex: ['XeLaTeX', 'XeLaTeX: Unicode input, and this computer’s fonts by name through fontspec'],
		lualatex: ['LuaLaTeX', 'LuaLaTeX: Unicode input, fonts through fontspec, and Lua; the first compile lists the fonts once']
	},
	/** Agents' settings. */
	/** Who starts with loom's orientation: the three choices, what each does, the files it does not reach, and the quilt's roles, each with the line of its file that says so. */
	orientation: {
		name: 'Loom’s orientation',
		what: 'A page that tells an agent how to work in this quilt: loom’s commands, where its findings and its edits go, and what only you do. Where agents may write stays as set below.',
		choices: {
			every: ['Every agent', 'Every agent starts with the page.'],
			except: ['Every agent except those I choose', 'Every agent starts with the page, but for the roles you switch off.'],
			request: ['Only on request', 'An agent starts with one line about the page, and reads it when it needs it.']
		},
		does: {
			every: 'Claude Code gives the page to every agent as it starts, except its own helpers Explore and Plan. This suits most quilts; the others are for roles that should start with less.',
			except: 'Claude Code gives the page to every agent but its own helpers Explore and Plan and the roles you switch off below. A role switched off also starts without your `CLAUDE.md` instructions: Claude Code leaves out both or neither. Run as the main session, not as a helper of another, it gets them all the same.',
			request: 'An agent starts with one line about the page, and reads it when its work needs it or you type `/loom`. A role you switch on starts with the whole page; run as the main session, not as a helper of another, it starts with the line too and reads the rest when it needs it.'
		},
		absent: 'This quilt does not hold the page yet, so no agent gets it. `loom add-modes`, run in the quilt’s folder, puts it there as chosen here.',
		/** The files of loom's the person edited, which loom keeps, so the choice does not reach them: the page itself, and the modes. */
		kept: (path: string) => `You edited \`${path}\`, so loom keeps it and this choice does not reach it: ${path.startsWith('.claude/rules/') ? 'every agent still starts with it' : 'agents can still read it on request'}, until you delete it.`,
		modes: (names: string[]) => `You edited ${names.map((n) => `\`${n}\``).join(', ')} in \`.claude/skills/\`, so loom keeps ${names.length > 1 ? 'them' : 'it'} and this choice does not reach ${names.length > 1 ? 'them' : 'it'}. To have loom’s own again, delete ${names.length > 1 ? 'them' : 'it'} and run \`loom add-modes\` in the quilt’s folder.`,
		/** Where every agent is to have the page: a role whose own file opts it out, and one whose file may. */
		out: (role: string, line: string) => `${role} starts without it all the same, as its own file says \`${line}\`.`,
		may: (file: string, why: string, line: string) => `\`${file}\` may start without it: ${why}.${line ? ` Loom wrote its line \`${line}\`; take it out there.` : ''}`,
		stale: (file: string, line: string) => `\`${file}\` still holds \`${line}\`, which loom wrote for another choice. Choose again here to have it taken out.`,
		roles: 'This quilt’s roles',
		rolesWhat: 'A role is an agent with a name and a task of its own, a file in `.claude/agents/`. A switch changes one line among the settings at the top of that file. Another choice above takes back the lines loom wrote, and the switches start afresh.',
		rolesNone: 'This quilt has none. A role is an agent with a name and a task of its own, which you or Claude Code write as a file in `.claude/agents/`; each one there is listed here.',
		role: (file: string, line: string) => `\`${file}\` says \`${line}\`.`,
		/** A role's line once switched here: what it was and what it is. */
		changed: (file: string, was: string, now: string) => `\`${file}\`: ${was ? `was \`${was}\`` : 'had no line about it'}, ${now ? `now \`${now}\`` : 'now has none'}.`,
		unread: (file: string, why: string, line: string) => `Loom leaves \`${file}\` alone: ${why}.${line ? ` Loom wrote its line \`${line}\`.` : ''}`,
		/** A role Claude Code shows no skill, loom's among them, where the page is one. */
		mute: 'Its tools leave out Skill, so it gets nothing of loom’s unless you switch it on.',
		toggle: (role: string) => `${role} starts with loom’s orientation`,
		toggleHint: (on: boolean, was: string, now: string) => `This role starts ${on ? 'with the page' : 'without the page'}. Click to change that: loom ${!was ? `adds the line ${now}` : !now ? `takes out the line ${was}` : `changes the line ${was} to ${now}`}.`
	},
	/** Which agents' apps loom writes its files for, each with what it writes, and what of the orientation's choice Codex cannot follow. */
	clients: {
		name: 'Clients',
		what: 'The agents’ apps loom writes its orientation, its modes and where agents may not write for. Switching one off takes back what loom wrote for it, but for a file of it you edited.',
		claude: ['Claude Code', 'Loom writes `.claude/rules/loom.md`, the skills in `.claude/skills/` and its denies in `.claude/settings.json`.'],
		codex: ['Codex', 'Loom writes the skills in `.agents/skills/`, a few lines between its marks in `AGENTS.md`, and a permission profile in `.codex/config.toml`, which Codex reads only once you trust this quilt’s folder.'],
		toggle: (name: string) => `Loom writes files for ${name}`,
		toggleHint: (name: string, on: boolean) => (on ? `Loom writes ${name}’s files. Click to take back what it wrote.` : `Loom writes nothing for ${name}. Click to have it write them.`),
		/** What the orientation's choice does in Codex, which has no rules and no roles. */
		codexDoes: {
			every: 'Codex: loom’s lines in `AGENTS.md`, which every Codex session reads, send it to the page, the skill `loom`.',
			except: 'Codex has no roles to switch off: loom’s lines in `AGENTS.md` reach every Codex session, as with Every agent.',
			request: 'Codex: no lines in `AGENTS.md`; an agent reads the skill `loom` when its work needs it, or when you type `$loom`.'
		}
	},
	scope: 'Where loom’s rules bind',
	scopeWhat: 'Patterns as in `.gitignore`, from the quilt’s top, naming your text: the files loom’s orientation and its rule that a change to your text is a suggestion are for. Claude Code then gives an agent the orientation only once it works on a file here, and Codex’s lines in `AGENTS.md` call the rest a plain repository. With none, they bind the whole quilt. Where agents may not write holds wherever it points.',
	scopeNone: 'The whole quilt.',
	scopePlaceholder: 'docs/  or  research/',
	scopeLabel: 'A pattern loom’s rules bind',
	scopeAddHint: 'Bind loom’s rules to every file this pattern names, and to no file outside the list.',
	scopeRemove: (pattern: string) => `Stop binding loom’s rules to ${pattern}`,
	scopeRemoveHint: 'Loom’s rules stop binding here; with no pattern left, they bind the whole quilt.',
	deny: 'Where agents may not write',
	denyWhat: 'Patterns as in `.gitignore`, from the quilt’s top. Docs’ file tree marks each such file and folder with a slashed AI, and a click on a file’s or folder’s own mark adds or removes it here. An agent may still suggest an edit there.',
	denyNone: 'Nothing beyond what is always kept from them.',
	denyPlaceholder: 'notes/  or  *.bib',
	denyLabel: 'A pattern agents may not write',
	add: 'Add',
	addHint: 'Keep agents out of every file this pattern names.',
	remove: (pattern: string) => `Let agents write ${pattern} again`,
	removeHint: 'Let agents write here again.',
	always: 'Always',
	alwaysWhat: 'This quilt’s settings and loom’s own records, which no agent writes.',
	alwaysHint: (path: string) => (path === 'quilt.toml' ? 'The quilt’s settings: only you change them, here.' : 'loom’s own records of comments, suggestions and confirmations: agents add to them only through loom’s commands. Their own working files go in .loom/agents/, which they may write.'),
	told: 'How agents are held to it',
	toldWhat: 'Claude Code: loom rewrites its permission file, `.claude/settings.json`, with each change, beside your own rules there; a script it runs is held only with its sandbox on. Codex: loom rewrites its permission profile in `.codex/config.toml`, which its sandbox enforces once you trust this quilt’s folder, and not when Codex is started with `--sandbox` or in full access. Other agents: loom’s orientation tells them to read this list. `loom status` says what holds each.',
	/** Where a client's file could not be written to match. */
	lags: (why: string) => `An agent is not held to this list: ${why}.`,
	/** Variants' page: a card for each kind, each variant's fields, and their hover cards. */
	variants: {
		kinds: { comment: 'Comments', suggestion: 'Suggestions' },
		what: {
			comment: 'A comment may carry one of these, chosen when you file it; an agent names one with `--variant`. A comment without one is drawn yellow.',
			suggestion: 'A suggestion may carry one of these, chosen when you file it; an agent names one with `--variant`. A suggestion without one is drawn orange.'
		},
		none: (kind: 'comment' | 'suggestion') => `No variant for ${kind}s: each is drawn in the plain look.`,
		name: 'Name',
		namePlaceholder: 'Its name, as Question',
		nameHint: 'The variant’s name, shown when you file and on each mark’s card. Renaming keeps what carries it.',
		remove: (name: string) => `Remove ${name}`,
		removeHint: (kind: 'comment' | 'suggestion') => `Remove this variant. Each ${kind} that carries it is drawn in the plain look; Undo brings it back while this page is open.`,
		/** A variant removed, its row held until the page is left, and the Undo that gives it back. */
		removed: 'Removed',
		undo: 'Undo',
		undoHint: 'Give this variant back, where it stood; what carries it is drawn in its look again.',
		colour: 'Colour',
		colours: { yellow: 'Yellow', orange: 'Orange', red: 'Red', pink: 'Pink', purple: 'Purple', blue: 'Blue', green: 'Green', grey: 'Grey' } as Record<string, string>,
		style: 'Style',
		styles: { highlight: ['Highlight', 'A band behind the words'], underline: ['Underline', 'A line under the words'], strike: ['Strike', 'A line through the words'] } as Record<string, [string, string]>,
		thickness: 'Thickness',
		thick: (n: number) => `A line ${n} pixel${n === 1 ? '' : 's'} thick; a highlight draws none`,
		when: 'For agents',
		whenPlaceholder: 'When an agent should use it',
		whenHint: 'One line telling agents when to use this variant; loom’s orientation lists it with the name.',
		add: 'Add a variant',
		addHint: (kind: 'comment' | 'suggestion') => `Add a variant for ${kind}s, then name it.`,
		untitled: (kind: 'comment' | 'suggestion') => (kind === 'comment' ? 'New comment variant' : 'New suggestion variant')
	},
	/** Reader's settings beyond the frame's: the list of the leader's keys, and each choice's hover card. */
	keys: 'After the leader',
	keysWhat: 'Each key runs its command once the leader is pressed; the list shows a moment after the leader, with those the view on screen offers.',
	recordHint: 'Click, then press the chord you want as the leader.',
	resetHint: 'Put back the leader loom starts with.',
	marksHints: ['Comments and suggestions are marked on their words', 'The marks are hidden; their cards still open from the reader’s arrows'],
	zoomHints: (zoom: string) => ['New tabs fit the pages to the pane’s width', `New tabs open at ${zoom}, as you last gave it`],
	besideHints: ['The review copy opens in the paper’s place', 'The review copy opens beside the paper where the pane is wide enough'],
	/** Each command in the list of the leader's keys, where the frame's own words name it by what it would do now. */
	commands: {
		view: 'Rendered or Verbatim',
		tree: 'hide or show the column'
	}
};
