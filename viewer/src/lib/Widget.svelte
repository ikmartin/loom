<script lang="ts">
	// An HTML file of the quilt, running, its pane the whole of it, under a bar that loads it again and opens it in a browser tab of its own. Its frame holds `loom serve`'s second origin, the only one the viewer's policy lets it frame, so it reads nothing of the viewer's and cannot leave for another site; it is there only while its tab is on screen, since a frame out of sight could still take what is typed in the viewer. Each time it is opened it is a load of its own, by which the server says what it loaded was saved (`saved`) and what sites it was kept from (`blocked`). A save loads it again from inside, by the line the server adds to it, so it keeps its scroll, its `?…` and its `#…`, and from outside where it does not answer or the person let widgets on the internet or took them off; files saved again and again load it every ten seconds. A page that takes the keyboard while the pointer is elsewhere gives it back, and one that takes it again and again is stopped. One that never finished loading, as where its script runs without end, which in Safari holds the whole viewer, opens stopped. A link in it, clicked, to a file of the quilt opens that file as a note's link does, or the bar says why none opens; one to a website opens in a new browser tab where the person lets widgets on the internet, and otherwise the bar gives its address, for the person to open it.
	import { onMount, untrack } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { ui, type DocsTab } from './ui.svelte';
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
	/** Milliseconds a page runs past its load before it counts as started. */
	const SETTLED = 1000;

	let { tab, now, listing = null }: { tab: DocsTab; now: State | null; listing?: Listing | null } = $props();
	let frame = $state<HTMLIFrameElement>();
	let bar = $state<HTMLElement>();
	let load = $state('');
	let src = $state('');
	/** The site the page tried to go to, which left its frame empty, or `MADE` for an address with no site, as a `blob:` is, of which each browser gives something else. */
	let left = $state('');
	/** What the bar says of the link last clicked that opened nothing, and, of one to a website, its address. */
	let link = $state<{ says: string; href?: string } | null>(null);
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
		stopped ? stopped : left ? (moved() ? words.moved : words.left(left === MADE ? null : left)) : link ? link.says : told?.blocked.length ? words.blocked(told.blocked, internet) : waiting ? words.waiting : ''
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
		localStorage.setItem(starting, '1');
	}
	const started = () => localStorage.removeItem(starting);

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
			if (!src && localStorage.getItem(starting)) stopped = words.unfinished;
			else begin();
		});
	});

	function decode(said: string): string {
		try {
			return decodeURIComponent(said);
		} catch {
			return '';
		}
	}

	/** Open what a link clicked in the page leads to, or say in the bar why nothing opens. */
	function follow(href: string): void {
		if (!URL.canParse(href)) return;
		const to = new URL(href);
		link = null;
		if (![new URL(at).origin, location.origin].includes(to.origin)) {
			if (!/^https?:$/.test(to.protocol)) return;
			if (internet) window.open(to.href, '_blank', 'noopener,noreferrer');
			else link = { says: words.site(to.href), href: to.href };
			return;
		}
		const own = `${at}/${load}/`;
		let path = decode(to.href.startsWith(own) ? to.pathname.split('/').slice(3).join('/') : to.pathname);
		if (!path || path.endsWith('/')) path += 'index.html';
		const f = listing?.files.find((x) => x.path === path);
		if (!f) link = { says: words.unlisted(path) };
		else if (!f.opens || f.opens === 'app') link = { says: words.untabbed(path) };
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
		link = null;
		again();
	}

	onMount(() => {
		let last: HTMLElement | null = null;
		let tabbed = 0;
		/** Whether the person went into the page, by a click or Tab, and is there still. */
		let inside = false;
		const focused = () => {
			if (document.activeElement === frame) return;
			last = document.activeElement as HTMLElement | null;
			inside = false;
		};
		const unfocused = () => setTimeout(focused);
		const key = (e: KeyboardEvent) => e.key === 'Tab' && (tabbed = Date.now());
		const taken = () => {
			if (inside || !frame || document.activeElement !== frame) return;
			if (frame.matches(':hover') || Date.now() - tabbed < TABBED) return (inside = true);
			frame.blur();
			last?.focus();
			if (document.activeElement === frame) bar?.focus(); // Safari lets it go only to something else
			grabs = [...grabs.filter((t) => Date.now() - t < GRABS), Date.now()];
			if (grabs.length > MANY) ([src, stopped] = ['', words.stopped]), started();
		};
		const gone = () => setTimeout(taken);
		// Safari does not always say that the window lost the keyboard to the page
		const watch = setInterval(taken, WATCH);
		const heard = (e: MessageEvent) => {
			if (!frame || e.source !== frame.contentWindow) return;
			if (e.data === AGAIN) return clearTimeout(answer);
			// its word for a link is taken only just after the person clicked or pressed a key in it, which the browser vouches for, and only to show a listed file or, with the internet on, a website in a tab: never to start an application
			if (e.data?.loom === 'open' && inside && document.activeElement === frame && navigator.userActivation?.isActive) follow(String(e.data.href));
		};
		const refused = (e: SecurityPolicyViolationEvent) => e.effectiveDirective === 'frame-src' && (left = /^\w+:\/\/[^/]+/.exec(e.blockedURI)?.[0] ?? MADE);
		focused();
		document.addEventListener('focusin', focused);
		document.addEventListener('focusout', unfocused);
		document.addEventListener('keydown', key, true);
		document.addEventListener('securitypolicyviolation', refused);
		window.addEventListener('blur', gone);
		window.addEventListener('message', heard);
		const leave = () => src && started();
		window.addEventListener('pagehide', leave);
		return () => {
			clearTimeout(settling);
			leave();
			window.removeEventListener('pagehide', leave);
			clearInterval(watch);
			clearTimeout(timer);
			clearTimeout(answer);
			document.removeEventListener('focusin', focused);
			document.removeEventListener('focusout', unfocused);
			document.removeEventListener('keydown', key, true);
			document.removeEventListener('securitypolicyviolation', refused);
			window.removeEventListener('blur', gone);
			window.removeEventListener('message', heard);
		};
	});
</script>

<div class="one" data-tab={tab.path}>
	<header bind:this={bar} tabindex="-1">
		<span class="said" class:whole={link && said === link.says} role="status" use:hovercard={{ text: said, delay: QUICK, when: () => !!said && said !== link?.says }}>{said}</span>
		{#if link?.href && said === link.says}
			<a class="open" href={link.href} target="_blank" rel="noopener noreferrer" use:hovercard={{ text: words.openHint, delay: QUICK }} onclick={() => setTimeout(() => (link = null))}>{words.open}</a>
		{/if}
		<button class="icon-button" aria-label={words.again} use:hovercard={{ text: words.againHint, delay: QUICK }} onclick={asked}><Icon name="again" /></button>
		<a class="icon-button" href={`/api/widget?${new URLSearchParams({ path: tab.path, state: tab.state ?? '' })}`} target="_blank" rel="noopener" aria-label={words.out} use:hovercard={{ text: words.outHint, delay: QUICK }}><Icon name="out" /></a>
	</header>
	{#key src}{#if src}<iframe bind:this={frame} title={tab.path} {src} onload={() => (clearTimeout(settling), (settling = setTimeout(started, SETTLED)))} sandbox="allow-scripts allow-same-origin allow-forms"></iframe>{/if}{/key}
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
		min-height: 36px;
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
	/* a link's address is given whole, however long */
	.whole {
		max-height: 8em;
		margin: 6px 0;
		overflow: auto;
		overflow-wrap: anywhere;
		white-space: normal;
		user-select: text;
		color: var(--ink);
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
	.open:hover {
		background: var(--neutral-wash);
	}
	/* light and dark are the computer's, as in a browser tab, whichever the viewer shows: Safari tells the page this scheme, and a page that names none stands on white */
	iframe {
		flex: 1;
		min-height: 0;
		border: 0;
		background: Canvas;
		color-scheme: light dark;
	}
</style>
