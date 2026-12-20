<script module lang="ts">
	/** When a website last opened on a click that the browser held to be fresh still, whichever widget it was in; the next address that soon goes to the bar. */
	let opened = 0;
	/** The frame of the page the person went into, by a click or Tab, and is in still; null for none. */
	let inside: HTMLIFrameElement | null = null;
</script>

<script lang="ts">
	// An HTML file of the quilt, running, its pane the whole of it, under a bar that loads it again and opens it in a browser tab of its own. Its frame holds `loom serve`'s second origin, the only one the viewer's policy lets it frame, so it reads nothing of the viewer's and cannot leave for another site; it is there only while its tab is on screen, since a frame out of sight could still take what is typed in the viewer. Each time it is opened it is a load of its own, by which the server says what it loaded was saved (`saved`) and what sites it was kept from (`blocked`). A save loads it again from inside, by the line the server adds to it, so it keeps its scroll, its `?…` and its `#…`, and from outside where it does not answer or the person let widgets on the internet or took them off; files saved again and again load it every ten seconds. A page that takes the keyboard gives it back, to loom or to the page in the other pane, unless the pointer is on it and the person just pressed there, for all the browser tells; one that takes it again and again is stopped. One that never finished loading, as where its script runs without end, which in Safari holds the whole viewer, opens stopped. A link in it, clicked, to a file of the quilt opens that file as a note's link does, one to a result (`loom:LABEL`) shows it in its document as a note's link does, and one to a work (`cited:KEY`, a key or an id, with `?page=N` or `#page=N`) opens the library's copy as Docs' Library does, or the bar says why none opens; the page's `window.loom.open` (`widgets._LOOM`) gives an address as such a click does, under the same rules; one to a website opens in a new browser tab where the person lets widgets on the internet, and otherwise the bar gives its address, for the person to open it. The page writes that address, so the bar shows it set apart from loom's words and percent-encoded, keeps its height whatever it holds, and opens nothing for a moment after it comes. A run it asks for, at a click or a key pressed in it, waits in the bar, where no page can draw, until the person presses Show there, the last it asked in place of the one before; from then on it is fixed, and stands in the page's place (`RunCard`) under the bar's line, the page covered and out of reach, and is left for an agent only as the person says so. One click gives one of these, an address or a run. The page is told the viewer's theme when it asks, as it starts, and at each change: light or dark, and the viewer's colours and faces (`COLOURS`, `FACES`), resolved.
	import { onMount, untrack } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { settled } from './documents';
	import { shelfOf, short } from './library';
	import { mine } from './mine.svelte';
	import { asked as read, type Run } from './run';
	import { shared } from './quilt.svelte';
	import RunCard from './RunCard.svelte';
	import { forget, keep, kept, ui, type DocsTab } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.widget;
	/** What the viewer and the page say to each other, as `loom.widgets` writes it into the page. */
	const AGAIN = 'loom:again';
	const BACK = 'loom:back';
	const THEME = 'loom:theme';
	/** The viewer's tokens a page is told, each as `--loom-NAME`: colours resolved for the theme shown, then faces and the text's size as they stand. */
	const COLOURS = ['paper', 'leaf', 'sheet', 'rule', 'rule-strong', 'ink', 'ink-soft', 'ink-faint', 'link', 'accent', 'state-accepted', 'state-stale', 'state-incomplete'];
	const FACES = ['serif', 'sans', 'mono', 'text-face', 'text-size'];
	/** Milliseconds a save rests before the page loads again, in which others join it; how many loads for saves within `SPELL` are too many, after which it loads once each `REST` until that long passes with no save; how long the page has to answer; how soon after Tab it may take the keyboard, how long after a press or a key in loom a browser may still hold it to be fresh, how often that is looked at, and the milliseconds within which taking it `MANY` times more stops the page. */
	const SOON = 200;
	const MANY = 3;
	const SPELL = 30_000;
	const REST = 10_000;
	const DEAF = 2000;
	const TABBED = 400;
	const FRESH = 5500;
	const WATCH = 200;
	const GRABS = 2000;
	const MADE = 'made';
	/** Milliseconds a page runs past its load before it counts as started. */
	const SETTLED = 1000;
	/** Milliseconds Open stays still once its address is there, so that no click or key already under way opens it; for how long after one address the page gives no other, longer than a browser holds a click to be fresh, so one click gives one address; and the longest address taken, in characters. */
	const STILL = 1000;
	const CLICK = 5500;
	const LONGEST = 8000;

	let { tab, now, listing = null, onuse = () => {} }: { tab: DocsTab; now: State | null; listing?: Listing | null; /** The person went into the page. */ onuse?: () => void } = $props();
	let frame = $state<HTMLIFrameElement>();
	let bar = $state<HTMLElement>();
	let load = $state('');
	let src = $state('');
	/** The site the page tried to go to, which left its frame empty, or `MADE` for an address with no site, as a `blob:` is, of which each browser gives something else. */
	let left = $state('');
	/** What the bar says of the link last clicked that opened nothing: loom's words, its address, and, of one to a website, the site and what Open opens; or of a run: one the page asks for, which waits for Show, one it may not ask for, or one just left for an agent; `ready` once Open may open it, and `given` when it came. */
	let link = $state.raw<{ says: string; address?: string; host?: string; href?: string; run?: Run } | null>(null);
	let ready = $state(false);
	let given = 0;
	let arming: ReturnType<typeof setTimeout> | undefined;
	/** The run on screen; the one the bar tells of, on screen or waiting for Show; and when the page last asked for one. */
	let run = $state.raw<Run | null>(null);
	const asking = $derived(run ?? link?.run);
	let requested = 0;
	/** Whether the page loads once each `REST`, its files saved again and again, and whether one was saved since it last did. */
	let waiting = $state(false);
	let dirty = false;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let answer: ReturnType<typeof setTimeout> | undefined;
	let loads: number[] = [];
	let seen = 0;
	let grabs: number[] = [];
	/** Why the page was stopped, in the bar's words: for taking the keyboard, or since it never finished loading when it was last opened. */
	let stopped = $state('');

	const at = $derived(now?.widgets?.at ?? '');
	const internet = $derived(now?.widgets?.internet ?? false);
	const told = $derived(now?.widgets?.loads[load]);
	const saved = $derived(told?.saved ?? 0);
	const said = $derived(
		asking ? `${asking.file} ${words.run.asks}` : link ? [link.says, link.host, link.address].filter(Boolean).join(' ') : stopped ? stopped : left ? (moved() ? words.moved : words.left(left === MADE ? null : left)) : told?.blocked.length ? words.blocked(told.blocked, internet) : waiting ? words.waiting : ''
	);

	/** Whether loom serve started again since this page of the viewer came, whose policy frames the widgets of the one before alone. */
	function moved(): boolean {
		const policy = document.querySelector<HTMLMetaElement>('meta[http-equiv="content-security-policy"]')?.content;
		return !!policy && !policy.includes(`${at}/`);
	}

	/** Where the browser holds that the page is starting, which stays where the viewer was closed or killed with it hung: in this browser and not its tab, since a hung tab is closed and loom opened in another. */
	const starting = $derived(`loom.widget-starting:${now?.quilt}:${tab.path}`);
	let settling: ReturnType<typeof setTimeout> | undefined;
	function start(): void {
		clearTimeout(settling);
		keep(starting, '1');
	}
	const started = () => forget(starting);

	/** Open the page in a new frame. */
	function begin(): void {
		start();
		clearTimeout(answer);
		left = '';
		link = null;
		stopped = '';
		grabs = [];
		seen = 0;
		load = Math.random().toString(36).slice(2, 12);
		src = `${at}/${load}/${tab.path.split('/').map(encodeURIComponent).join('/')}${tab.state ?? ''}`;
	}

	$effect(() => {
		void [internet, shared.settings.widgets.sites.join(' '), tab.path];
		if (!at) return;
		untrack(() => {
			if (!src && kept(starting)) stopped = words.unfinished;
			else begin();
		});
	});

	// a link followed again in the other pane opens what it names again
	let named = untrack(() => ui.anchor);
	$effect(() => {
		const link = ui.anchor;
		if (link?.tab !== tab || link === named) return;
		named = link;
		untrack(begin);
	});

	/** At most `most` characters of an address: its beginning, or, of a site's name, its end, where whose it is stands. */
	const cut = (s: string, most: number) => (s.length <= Math.abs(most) ? s : most > 0 ? `${s.slice(0, most)}…` : `…${s.slice(most)}`);
	const SHOWN = 100;
	const HOST = -40;

	function decode(said: string): string {
		try {
			return decodeURIComponent(said);
		} catch {
			return '';
		}
	}

	/** Give a link's address in the bar after `says`, percent-encoded so that it reads as nothing of loom's; `site` where it is a website's, which Open then opens. Refused while an address the same click may have given stands, or a run waits, so none takes its place as the person goes to Open or Show. */
	function give(says: string, address: string, site?: URL): void {
		if (link?.run || Date.now() - given < CLICK) return;
		link = { says, address: address.replace(/[^!-~]/gu, encodeURIComponent), host: site?.host, href: site?.href };
		if (!site) return;
		given = Date.now();
		ready = false;
		clearTimeout(arming);
		arming = setTimeout(() => (ready = true), STILL);
	}

	/** Let the address in the bar go, at the person's word. */
	function dismiss(): void {
		link = null;
		given = requested = 0;
	}

	/** Open what a link clicked in the page leads to, or say in the bar why nothing opens. */
	function follow(href: unknown): void {
		if (typeof href !== 'string' || href.length > LONGEST || !URL.canParse(href)) return;
		const to = new URL(href);
		if (to.protocol === 'loom:') return void result(decode(to.pathname), to.href);
		if (to.protocol === 'cited:') return void work(to);
		if (!/^https?:$/.test(to.protocol)) return give(words.unopened, to.href);
		if (![new URL(at).origin, location.origin].includes(to.origin)) {
			if (internet && Date.now() - opened >= CLICK) {
				window.open(to.href, '_blank', 'noopener,noreferrer');
				opened = navigator.userActivation.isActive ? Date.now() : 0; // Safari does not count the click as used, and would open a tab for each address the page gives
			} else give(words.site, to.href, to);
			return;
		}
		const own = `${at}/${load}/`;
		const asked = to.href.startsWith(own) ? to.pathname.split('/').slice(3).join('/') : to.pathname;
		let path = decode(asked);
		if (!path || path.endsWith('/')) path += 'index.html';
		const f = listing?.files.find((x) => x.path === path);
		if (!f) give(words.unlisted, asked);
		else if (f.opens === 'app') give(words.untabbed, asked);
		else ui.choose(f, f.opens === 'widget' ? to.search + to.hash || null : decode(to.hash.slice(1)) || null, tab);
	}

	/** Show the result labelled `label` in the one document that holds it, or the one of those the person has open, as a note's link does; or say in the bar why none shows. */
	async function result(label: string, href: string): Promise<void> {
		const holders: [string, string][] = await fetch(`/api/holders?${new URLSearchParams({ label })}`).then((r) => (r.ok ? r.json() : []), () => []);
		const document = settled(holders.map(([d]) => d), ui.documents, ui.document);
		if (!document) return give(holders.length ? words.several(holders.map(([d]) => d)) : words.unheld, href);
		ui.open(document, true, null, tab);
		ui.goal = { document, label };
	}

	/** Open the library's work `to` names by its key or id, at its page where it gives one; or say in the bar that the library holds none. */
	async function work(to: URL): Promise<void> {
		const key = decode(to.pathname);
		const w = (await shelfOf().catch(() => null))?.works.find((x) => x.key === key || x.id === key);
		if (!w) return give(words.unworked, to.href);
		ui.openWork(w.id, short(w));
		const page = Number(/(?:^[?#]|&)page=(\d+)/.exec(to.search)?.[1] ?? /^#page=(\d+)$/.exec(to.hash)?.[1]);
		if (page) ui.goal = { document: `/library/${w.id}.pdf`, page };
	}

	/** Tell the page the theme shown and the viewer's tokens, resolved: a colour as the browser computes it on this page, a face as it stands. */
	function paint(): void {
		const win = frame?.contentWindow;
		if (!win || !at || !bar) return;
		const probe = bar.appendChild(document.createElement('i'));
		const vars: Record<string, string> = {};
		for (const c of COLOURS) {
			probe.style.color = `var(--${c})`;
			vars[c] = getComputedStyle(probe).color;
		}
		probe.remove();
		const root = getComputedStyle(document.documentElement);
		for (const f of FACES) vars[f] = root.getPropertyValue(`--${f}`).trim();
		win.postMessage({ loom: 'theme', theme: mine.dark ? 'dark' : 'light', vars }, new URL(at).origin);
	}

	// after <html> takes the theme's attributes, which the frame around sets as it changes
	$effect(() => {
		void [mine.dark, mine.settings.appearance.typeface, mine.settings.appearance.size];
		const soon = setTimeout(paint);
		return () => clearTimeout(soon);
	});

	/** Load the page again as it stands. */
	function again(): void {
		clearTimeout(answer);
		if (left || stopped) return begin();
		start();
		answer = setTimeout(begin, DEAF);
		frame?.contentWindow?.postMessage(AGAIN, new URL(at).origin);
	}

	$effect(() => {
		if (saved <= seen) return;
		seen = saved;
		dirty = true;
		if (timer) return;
		loads = loads.filter((t) => Date.now() - t < SPELL);
		waiting = loads.length >= MANY;
		timer = setTimeout(due, waiting ? REST : SOON);
	});

	/** Load what was saved, and, while saves come again and again, look again in `REST`. */
	function due(): void {
		timer = undefined;
		if (dirty) {
			dirty = false;
			loads.push(Date.now());
			again();
			if (waiting) timer = setTimeout(due, REST);
		} else waiting = false;
	}

	/** Load again at the person's word, what went before forgotten. */
	function asked(): void {
		clearTimeout(timer);
		timer = undefined;
		dirty = waiting = false;
		loads = [];
		dismiss();
		again();
	}

	/** Have the run the page asks for wait in the bar, as it stands now and in place of one that waits, or say there why it may ask for none. Refused where the same click may have given an address. */
	function ask(said: object): void {
		if (Date.now() - Math.max(given, opened) < CLICK) return;
		const got = read(tab.path, said);
		requested = Date.now();
		link = typeof got === 'string' ? { says: words.run.wrong[got] } : { says: '', run: got };
	}
	function ended(left: boolean): void {
		run = null;
		if (left) link = { says: words.run.left };
		bar?.focus();
	}

	onMount(() => {
		let last: HTMLElement | null = null;
		let tabbed = 0;
		/** When the person last pressed a key or the pointer in loom, and when the pointer last came onto the page. */
		let pressed = 0;
		let came = 0;
		const focused = () => {
			const on = document.activeElement as HTMLElement | null;
			// nor is another page's taking it the person's going there, until that one's own watch says so
			if (on === frame || (on?.tagName === 'IFRAME' && on !== inside)) return;
			last = on;
			if (inside === frame) inside = null;
		};
		const unfocused = () => setTimeout(focused);
		const key = (e: Event) => ((pressed = Date.now()), (e as KeyboardEvent).key === 'Tab' && (tabbed = Date.now()));
		const over = (e: PointerEvent) => e.target === frame && (came = Date.now());
		/** Whether the browser holds a press to be fresh that was not made in loom, so in the page, the pointer being on it: while one in loom may be fresh too, the pointer has come onto the page since. */
		const pressedThere = () => navigator.userActivation?.isActive !== false && (came > pressed || Date.now() - pressed > FRESH);
		const taken = () => {
			if (inside === frame || !frame || document.activeElement !== frame) return;
			// nor does Safari always take the pointer to have left a page the card covers
			if (!run && ((frame.matches(':hover') && pressedThere()) || Date.now() - tabbed < TABBED)) return ((inside = frame), onuse());
			frame.blur();
			// another page's window rather than its frame, which would go on reading as the one focused whatever took the keyboard next; the box typed in there is that page's own to find
			if (last instanceof HTMLIFrameElement) last.contentWindow?.focus(), last.contentWindow?.postMessage(BACK, '*');
			else last?.focus();
			if (document.activeElement === frame) bar?.focus(); // Safari lets it go only to something else
			grabs = [...grabs.filter((t) => Date.now() - t < GRABS), Date.now()];
			if (grabs.length > MANY) ([src, stopped, link] = ['', words.stopped, null]), started();
		};
		const gone = () => setTimeout(taken);
		// Safari does not always say that the window lost the keyboard to the page
		const watch = setInterval(() => (focused(), taken()), WATCH);
		const heard = (e: MessageEvent) => {
			if (e.data === BACK) return focused(), taken(); // whichever page lost it, this one may have taken it
			if (!frame || e.source !== frame.contentWindow) return;
			if (e.data === AGAIN) return clearTimeout(answer);
			if (e.data === THEME) return paint();
			taken(); // the click it tells of may come before the browser says that the page has the keyboard
			// its word is taken only while the keyboard is in it and a click or key of the person's is fresh, which the browser vouches for without saying where it fell: in the page, or in loom just before the pointer came to rest on the page. So it is taken only to show a listed file, an address or that it asks for a run, or, with the internet on, a website in a tab: never to start an application, show a run or leave one for an agent
			if (run || inside !== frame || document.activeElement !== frame || !navigator.userActivation?.isActive) return;
			if (e.data?.loom === 'open' && Date.now() - requested >= CLICK) follow(e.data.href);
			if (e.data?.loom === 'run') ask(e.data);
		};
		const refused = (e: SecurityPolicyViolationEvent) => e.effectiveDirective === 'frame-src' && ([left, link] = [/^\w+:\/\/[^/]+/.exec(e.blockedURI)?.[0] ?? MADE, null]);
		focused();
		document.addEventListener('focusin', focused);
		document.addEventListener('focusout', unfocused);
		document.addEventListener('keydown', key, true);
		document.addEventListener('pointerdown', key, true);
		document.addEventListener('pointerover', over, true);
		document.addEventListener('securitypolicyviolation', refused);
		window.addEventListener('blur', gone);
		window.addEventListener('message', heard);
		const leave = () => src && started();
		window.addEventListener('pagehide', leave);
		return () => {
			clearTimeout(settling);
			clearTimeout(arming);
			leave();
			window.removeEventListener('pagehide', leave);
			clearInterval(watch);
			clearTimeout(timer);
			clearTimeout(answer);
			document.removeEventListener('focusin', focused);
			document.removeEventListener('focusout', unfocused);
			document.removeEventListener('keydown', key, true);
			document.removeEventListener('pointerdown', key, true);
			document.removeEventListener('pointerover', over, true);
			if (inside === frame) inside = null;
			document.removeEventListener('securitypolicyviolation', refused);
			window.removeEventListener('blur', gone);
			window.removeEventListener('message', heard);
		};
	});
</script>

<div class="one" data-tab={tab.path}>
	<header bind:this={bar} tabindex="-1">
		<span class="said" class:asks={link?.run} role="status" use:hovercard={{ text: said, delay: QUICK, when: () => !!said && !run }}>
			{#if asking}<b>{cut(asking.file.split('/').pop() ?? '', HOST)}</b> {words.run.asks}{:else if link?.address}{link.says} {#if link.host}<b>{cut(link.host, HOST)}</b>{' '}{/if}<code>{cut(link.address, SHOWN)}</code>{:else}{said}{/if}
		</span>
		{#if link?.run}<button class="open" onclick={() => ([run, link] = [link?.run ?? null, null])}>{words.run.show}</button>{/if}
		{#if link?.href}
			{#if ready}
				<!-- a key held since before it was here repeats, and opens nothing -->
				<a class="open" href={link.href} target="_blank" rel="noopener noreferrer" use:hovercard={{ text: words.openHint, delay: QUICK }} onkeydown={(e) => e.repeat && e.preventDefault()} onclick={() => setTimeout(dismiss)}>{words.open}</a>
			{:else}
				<span class="open" role="link" aria-disabled="true">{words.open}</span>
			{/if}
		{/if}
		<button class="icon-button" aria-label={words.again} use:hovercard={{ text: words.againHint, delay: QUICK }} onclick={asked}><Icon name="again" /></button>
		<a class="icon-button" href={`/api/widget?${new URLSearchParams({ path: tab.path, state: tab.state ?? '' })}`} target="_blank" rel="noopener" aria-label={words.out} use:hovercard={{ text: words.outHint, delay: QUICK }}><Icon name="out" /></a>
	</header>
	<div class="page">
		{#if run}<RunCard {run} onend={ended} />{/if}
		{#key src}{#if src}<iframe bind:this={frame} title={tab.path} {src} onload={() => (clearTimeout(settling), (settling = setTimeout(started, SETTLED)))} inert={!!run} sandbox="allow-scripts allow-same-origin allow-forms"></iframe>{/if}{/key}
	</div>
</div>

<style>
	.one {
		position: absolute;
		inset: 0;
		display: flex;
		flex-direction: column;
	}
	header {
		display: flex;
		align-items: center;
		gap: var(--gap-tight);
		flex: none;
		box-sizing: border-box;
		height: 36px;
		padding: 0 var(--gap) 0 var(--gap-wide);
		border-bottom: 1px solid var(--rule);
		background: var(--paper);
		outline: none;
	}
	.said {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 12.5px;
		color: var(--state-stale);
	}
	/* Show stands right after the words */
	.said.asks {
		flex: 0 1 auto;
	}
	/* the page's words, set apart from loom's */
	.said b,
	.said code {
		font-family: var(--mono);
		font-size: 12px;
		color: var(--ink);
	}
	.said code {
		padding: 2px 5px;
		background: var(--neutral-wash);
		border-radius: var(--rad-control);
	}
	.open {
		flex: none;
		padding: 3px 10px;
		font-size: 12.5px;
		color: var(--ink);
		text-decoration: none;
		border: 1px solid var(--rule);
		border-radius: var(--rad-control);
	}
	.open[aria-disabled] {
		color: var(--ink-faint);
		cursor: default;
	}
	button.open {
		margin-right: auto;
		font-family: inherit;
		background: none;
		cursor: pointer;
	}
	.page {
		position: relative;
		flex: 1;
		min-height: 0;
	}
	a.open:hover,
	button.open:hover {
		background: var(--neutral-wash);
	}
	/* light and dark are the computer's, as in a browser tab, whichever the viewer shows: Safari tells the page this scheme, and a page that names none stands on white */
	iframe {
		display: block;
		width: 100%;
		height: 100%;
		border: 0;
		background: Canvas;
		color-scheme: light dark;
	}
</style>
