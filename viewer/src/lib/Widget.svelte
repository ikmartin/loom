<script module lang="ts">
	/** When a website last opened on a click that the browser held to be fresh still, whichever widget it was in; the next address that soon goes to the bar. */
	let opened = 0;
</script>

<script lang="ts">
	// An HTML file of the quilt, running, its pane the whole of it, under a bar that loads it again and opens it in a browser tab of its own. Its frame holds `loom serve`'s second origin, the only one the viewer's policy lets it frame, so it reads nothing of the viewer's and cannot leave for another site; it is there only while its tab is on screen, since a frame out of sight could still take what is typed in the viewer. Each time it is opened it is a load of its own, by which the server says what it loaded was saved (`saved`) and what sites it was kept from (`blocked`). A save loads it again from inside, by the line the server adds to it, so it keeps its scroll, its `?…` and its `#…`, and from outside where it does not answer or the person let widgets on the internet or took them off; files saved again and again load it every ten seconds. A page that takes the keyboard while the pointer is elsewhere gives it back, and one that takes it again and again is stopped. One that never finished loading, as where its script runs without end, which in Safari holds the whole viewer, opens stopped. A link in it, clicked, to a file of the quilt opens that file as a note's link does, or the bar says why none opens; one to a website opens in a new browser tab where the person lets widgets on the internet, and otherwise the bar gives its address, for the person to open it. The page writes that address, so the bar shows it set apart from loom's words and percent-encoded, keeps its height whatever it holds, and opens nothing for a moment after it comes. A run it asks for, at a click or a key pressed in it, shows over the page and outside its frame (`RunCard`), the page out of reach meanwhile, and is left for an agent only as the person says so there; once they dismissed one, the next waits in the bar, with Show, until they leave one or load the page again. One click gives one of these, an address or a run.
	import { onMount, untrack } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { asked as read, type Run } from './run';
	import RunCard from './RunCard.svelte';
	import { forget, keep, kept, ui, type DocsTab } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.widget;
	/** What the viewer and the page say to each other, as `loom.widgets` writes it into the page. */
	const AGAIN = 'loom:again';
	/** Milliseconds a save rests before the page loads again, in which others join it; how many loads for saves within `SPELL` are too many, after which it loads once each `REST` until that long passes with no save; how long the page has to answer; how soon after Tab it may take the keyboard, how often that is looked at, and the milliseconds within which taking it `MANY` times more stops the page. */
	const SOON = 200;
	const MANY = 3;
	const SPELL = 30_000;
	const REST = 10_000;
	const DEAF = 2000;
	const TABBED = 400;
	const WATCH = 200;
	const GRABS = 2000;
	const MADE = 'made';
	/** Milliseconds a press counts in the browser as just made, at the most. */
	const FRESH = 5000;
	/** Milliseconds a page runs past its load before it counts as started. */
	const SETTLED = 1000;
	/** Milliseconds Open stays still once its address is there, so that no click or key already under way opens it; for how long after one address the page gives no other, longer than a browser holds a click to be fresh, so one click gives one address; and the longest address taken, in characters. */
	const STILL = 1000;
	const CLICK = 5500;
	const LONGEST = 8000;

	let { tab, now, listing = null }: { tab: DocsTab; now: State | null; listing?: Listing | null } = $props();
	let frame = $state<HTMLIFrameElement>();
	let bar = $state<HTMLElement>();
	let load = $state('');
	let src = $state('');
	/** The site the page tried to go to, which left its frame empty, or `MADE` for an address with no site, as a `blob:` is, of which each browser gives something else. */
	let left = $state('');
	/** What the bar says of the link last clicked that opened nothing: loom's words, its address, and, of one to a website, the site and what Open opens; or of a run the page asks for or the person left, and the run that waits for Show; `ready` once Open may open it, and `given` when it came. */
	let link = $state<{ says: string; address?: string; host?: string; href?: string; run?: Run } | null>(null);
	let ready = $state(false);
	let given = 0;
	let arming: ReturnType<typeof setTimeout> | undefined;
	/** The run on screen, as read once from the page's message; when the page last asked for one, and whether the person dismissed the last. */
	let run = $state.raw<Run | null>(null);
	let requested = 0;
	let hushed = false;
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
		link ? [link.says, link.host, link.address].filter(Boolean).join(' ') : stopped ? stopped : left ? (moved() ? words.moved : words.left(left === MADE ? null : left)) : told?.blocked.length ? words.blocked(told.blocked, internet) : waiting ? words.waiting : ''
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
		void [internet, tab.path, tab.state];
		if (!at) return;
		untrack(() => {
			if (!src && kept(starting)) stopped = words.unfinished;
			else begin();
		});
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

	/** Give a link's address in the bar after `says`, percent-encoded so that it reads as nothing of loom's; `site` where it is a website's, which Open then opens. Refused while an address the same click may have given stands, so none takes its place as the person goes to Open. */
	function give(says: string, address: string, site?: URL): void {
		if (Date.now() - given < CLICK) return;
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
		else if (!f.opens || f.opens === 'app') give(words.untabbed, asked);
		else ui.choose(f, f.opens === 'widget' ? to.search + to.hash || null : decode(to.hash.slice(1)) || null);
	}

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
		hushed = false;
		again();
	}

	/** Show the run the page asks for, or, after one dismissed, have it wait in the bar, in place of one waiting; one it may not ask for is said there. Refused where the same click may have given an address. */
	function ask(said: object): void {
		if (Date.now() - Math.max(given, opened) < CLICK) return;
		const got = read(said);
		if (typeof got === 'string') link = { says: words.run.wrong[got] };
		else if (hushed) [link, requested] = [{ says: words.run.again, run: got }, Date.now()];
		else show(got);
	}
	function show(got: Run): void {
		link = null;
		run = got;
		requested = Date.now();
	}
	function ended(filed: boolean): void {
		run = null;
		requested = 0;
		hushed = !filed;
		if (filed) link = { says: words.run.filed };
		bar?.focus();
	}

	/** Use up a press just made in the viewer, which the browser counts as the page's too, where the browser can (Safari can't): a message that delegates a right does so, here to the viewer itself. */
	function spend(): void {
		try {
			window.postMessage(null, { targetOrigin: location.origin, delegate: 'fullscreen' } as WindowPostMessageOptions);
		} catch {
			/* none was left */
		}
	}

	onMount(() => {
		let last: HTMLElement | null = null;
		let tabbed = 0;
		/** When the person last pressed anything in the viewer; a press opened this tab. */
		let pressedAt = Date.now();
		/** Whether the person went into the page, by a click or Tab, and is there still. */
		let inside = false;
		const focused = () => {
			if (document.activeElement === frame) return;
			last = document.activeElement as HTMLElement | null;
			inside = false;
		};
		const unfocused = () => setTimeout(focused);
		const press = () => (pressedAt = Date.now());
		const key = (e: KeyboardEvent) => {
			press();
			if (e.key === 'Tab') tabbed = Date.now();
			if (frame?.matches(':hover')) setTimeout(spend);
		};
		const entered = (e: Event) => e.target === frame && Date.now() - pressedAt < FRESH && spend();
		const taken = () => {
			if (inside || !frame || document.activeElement !== frame) return;
			if (Date.now() - tabbed < TABBED) spend(); // the Tab that went into it was pressed in the viewer
			else if (!frame.matches(':hover')) return back();
			inside = true;
		};
		const back = () => {
			if (!frame) return;
			frame.blur();
			last?.focus();
			if (document.activeElement === frame) bar?.focus(); // Safari lets it go only to something else
			grabs = [...grabs.filter((t) => Date.now() - t < GRABS), Date.now()];
			if (grabs.length > MANY) ([src, stopped, link] = ['', words.stopped, null]), started();
		};
		const gone = () => setTimeout(taken);
		// Safari does not always say that the window lost the keyboard to the page
		const watch = setInterval(taken, WATCH);
		const heard = (e: MessageEvent) => {
			if (!frame || e.source !== frame.contentWindow) return;
			if (e.data === AGAIN) return clearTimeout(answer);
			// its word is taken only while the keyboard is in it and a click or key of the person's is fresh, which the browser vouches for without saying where it fell: in the page, or, in Safari, in loom just before the pointer came to rest on the page (`spend`). So it is taken only to show a listed file, an address or a run or, with the internet on, a website in a tab: never to start an application, nor to leave a run for an agent
			if (run || !inside || document.activeElement !== frame || !navigator.userActivation?.isActive) return;
			if (e.data?.loom === 'open' && Date.now() - requested >= CLICK) follow(e.data.href);
			if (e.data?.loom === 'run') ask(e.data);
		};
		const refused = (e: SecurityPolicyViolationEvent) => e.effectiveDirective === 'frame-src' && ([left, link] = [/^\w+:\/\/[^/]+/.exec(e.blockedURI)?.[0] ?? MADE, null]);
		focused();
		document.addEventListener('focusin', focused);
		document.addEventListener('focusout', unfocused);
		document.addEventListener('keydown', key, true);
		document.addEventListener('pointerdown', press, true);
		document.addEventListener('pointerenter', entered, true);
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
			document.removeEventListener('pointerdown', press, true);
			document.removeEventListener('pointerenter', entered, true);
			document.removeEventListener('securitypolicyviolation', refused);
			window.removeEventListener('blur', gone);
			window.removeEventListener('message', heard);
		};
	});
</script>

<div class="one" data-tab={tab.path}>
	<header bind:this={bar} tabindex="-1">
		<span class="said" role="status" use:hovercard={{ text: said, delay: QUICK, when: () => !!said }}>
			{#if link?.address}{link.says} {#if link.host}<b>{cut(link.host, HOST)}</b>{' '}{/if}<code>{cut(link.address, SHOWN)}</code>{:else}{said}{/if}
		</span>
		{#if link?.href}
			{#if ready}
				<!-- a key held since before it was here repeats, and opens nothing -->
				<a class="open" href={link.href} target="_blank" rel="noopener noreferrer" use:hovercard={{ text: words.openHint, delay: QUICK }} onkeydown={(e) => e.repeat && e.preventDefault()} onclick={() => setTimeout(dismiss)}>{words.open}</a>
			{:else}
				<span class="open" role="link" aria-disabled="true">{words.open}</span>
			{/if}
		{/if}
		{#if link?.run}<button class="open" onclick={() => link?.run && show(link.run)}>{words.run.show}</button>{/if}
		<button class="icon-button" aria-label={words.again} use:hovercard={{ text: words.againHint, delay: QUICK }} onclick={asked}><Icon name="again" /></button>
		<a class="icon-button" href={`/api/widget?${new URLSearchParams({ path: tab.path, state: tab.state ?? '' })}`} target="_blank" rel="noopener" aria-label={words.out} use:hovercard={{ text: words.outHint, delay: QUICK }}><Icon name="out" /></a>
	</header>
	<div class="page">
		{#if run}<RunCard file={tab.path} {run} onend={ended} />{/if}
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
