<script lang="ts">
	// An HTML file of the quilt, running, its pane the whole of it, under a bar that loads it again and opens it in a browser tab of its own. Its frame holds `loom serve`'s second origin, the only one the viewer's policy lets it frame, so it reads nothing of the viewer's and cannot leave for another site; it is there only while its tab is on screen, since a frame out of sight could still take what is typed in the viewer. Each time it is opened it is a load of its own, by which the server says what it loaded was saved (`saved`) and what sites it was kept from (`blocked`). A save loads it again from inside, by the line the server adds to it, so it keeps its scroll, its `?…` and its `#…`, and from outside where it does not answer or the person let widgets on the internet or took them off; files saved again and again are waited for. A page that takes the keyboard while the pointer is elsewhere gives it back, and one that takes it again and again is stopped. A link in it to a note, a PDF or a `.tex` file of the quilt, clicked, opens that file as the file tree does.
	import { onMount, untrack } from 'svelte';
	import type { Listing, State } from './api';
	import { hovercard, QUICK } from './hovercards.svelte';
	import Icon from './Icon.svelte';
	import { ui, type DocsTab } from './ui.svelte';
	import { docs } from './words/docs';

	const words = docs.widget;
	/** What the viewer and the page say to each other, as `loom.widgets` writes it into the page. */
	const AGAIN = 'loom:again';
	/** Milliseconds a save rests before the page loads again, in which others join it; how many loads for saves within `SPELL` are too many, after which the saves must rest for `REST`; how long the page has to answer; how soon after Tab it may take the keyboard, how often that is looked at, and the milliseconds within which taking it `MANY` times more stops the page. */
	const SOON = 200;
	const MANY = 3;
	const SPELL = 30_000;
	const REST = 10_000;
	const DEAF = 500;
	const TABBED = 400;
	const WATCH = 200;
	const GRABS = 2000;

	let { tab, now, listing = null }: { tab: DocsTab; now: State | null; listing?: Listing | null } = $props();
	let frame = $state<HTMLIFrameElement>();
	let bar = $state<HTMLElement>();
	let load = $state('');
	let src = $state('');
	/** The site the page tried to go to, which left its frame empty. */
	let left = $state('');
	/** Whether the page waits for its files to rest. */
	let waiting = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let answer: ReturnType<typeof setTimeout> | undefined;
	let loads: number[] = [];
	let seen = 0;
	let grabs: number[] = [];
	/** Whether the page was stopped for taking the keyboard. */
	let stopped = $state(false);

	const at = $derived(now?.widgets?.at ?? '');
	const internet = $derived(now?.widgets?.internet ?? false);
	const told = $derived(now?.widgets?.loads[load]);
	const saved = $derived(told?.saved ?? 0);
	const said = $derived(
		stopped ? words.stopped : left ? (moved() ? words.moved : words.left(left)) : told?.blocked.length ? words.blocked(told.blocked, internet) : waiting ? words.waiting : ''
	);

	/** Whether loom serve started again since this page of the viewer came, whose policy frames the widgets of the one before alone. */
	function moved(): boolean {
		const policy = document.querySelector<HTMLMetaElement>('meta[http-equiv="content-security-policy"]')?.content;
		return !!policy && !policy.includes(`${at}/`);
	}

	/** Open the page in a new frame. */
	function begin(): void {
		clearTimeout(timer);
		clearTimeout(answer);
		timer = undefined;
		left = '';
		stopped = waiting = false;
		grabs = [];
		seen = 0;
		load = Math.random().toString(36).slice(2, 12);
		src = `${at}/${load}/${tab.path.split('/').map(encodeURIComponent).join('/')}${tab.state ?? ''}`;
	}

	$effect(() => {
		void [internet, tab.path, tab.state];
		if (at) untrack(begin);
	});

	function decode(said: string): string {
		try {
			return decodeURIComponent(said);
		} catch {
			return '';
		}
	}

	/** Load the page again as it stands. */
	function again(): void {
		clearTimeout(timer);
		clearTimeout(answer);
		timer = undefined;
		waiting = false;
		if (left || stopped) return begin();
		answer = setTimeout(begin, DEAF);
		frame?.contentWindow?.postMessage(AGAIN, new URL(at).origin);
	}

	$effect(() => {
		if (saved <= seen) return;
		seen = saved;
		loads = loads.filter((t) => Date.now() - t < SPELL);
		const often = loads.length >= MANY;
		if (timer && !often) return;
		clearTimeout(timer);
		waiting = often;
		timer = setTimeout(() => (loads.push(Date.now()), again()), often ? REST : SOON);
	});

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
			if (grabs.length > MANY) [src, stopped] = ['', true];
		};
		const gone = () => setTimeout(taken);
		// Safari does not always say that the window lost the keyboard to the page
		const watch = setInterval(taken, WATCH);
		const heard = (e: MessageEvent) => {
			if (!frame || e.source !== frame.contentWindow) return;
			if (e.data === AGAIN) return clearTimeout(answer);
			// its word for a link is taken only just after the person clicked or pressed a key in it, which the browser vouches for, and only to show a listed file in a tab: never to start an application
			if (e.data?.loom !== 'open' || !inside || document.activeElement !== frame || !navigator.userActivation?.isActive) return;
			const f = listing?.files.find((x) => x.path === decode(String(e.data.path)));
			if (f?.opens && f.opens !== 'app' && f.opens !== 'widget') ui.choose(f, decode(String(e.data.anchor ?? '')) || null);
		};
		const refused = (e: SecurityPolicyViolationEvent) => e.effectiveDirective === 'frame-src' && (left = /^\w+:\/\/[^/]+/.exec(e.blockedURI)?.[0] ?? e.blockedURI);
		focused();
		document.addEventListener('focusin', focused);
		document.addEventListener('focusout', unfocused);
		document.addEventListener('keydown', key, true);
		document.addEventListener('securitypolicyviolation', refused);
		window.addEventListener('blur', gone);
		window.addEventListener('message', heard);
		return () => {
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
		<span class="said" role="status" use:hovercard={{ text: said, delay: QUICK, when: () => !!said }}>{said}</span>
		<button class="icon-button" aria-label={words.again} use:hovercard={{ text: words.againHint, delay: QUICK }} onclick={() => ((loads = []), again())}><Icon name="again" /></button>
		<a class="icon-button" href={`/api/widget?${new URLSearchParams({ path: tab.path, state: tab.state ?? '' })}`} target="_blank" rel="noopener" aria-label={words.out} use:hovercard={{ text: words.outHint, delay: QUICK }}><Icon name="out" /></a>
	</header>
	{#key src}{#if src}<iframe bind:this={frame} title={tab.path} {src} sandbox="allow-scripts allow-same-origin allow-forms"></iframe>{/if}{/key}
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
	/* light and dark are the computer's, as in a browser tab, whichever the viewer shows: Safari tells the page this scheme, and a page that names none stands on white */
	iframe {
		flex: 1;
		min-height: 0;
		border: 0;
		background: Canvas;
		color-scheme: light dark;
	}
</style>
