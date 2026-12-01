// After a fragment is injected: references become routes, images point at the build directory, inclusions become links the viewer can expand. A citation is left as the publisher drew it, plain text: nothing the manifest says names the work it cites.
import { anchorId, masterUrl, keyTarget, keyUrl, nodeUrl } from '$lib/nav';
import { dataUrl } from '$lib/paths';
import { taxonTone } from '$lib/taxonomy';
import { toneClass } from '$lib/state';
import type { Annotation, Manifest } from '$lib/manifest/types';
import { lookProps, lookVars, styleOf, typeOf } from '$lib/review/annotationTypes';

/** The changes a piece of changed words stands for: one, or several merged into it. */
const changeIdsOf = (el: HTMLElement): string[] => (el.dataset.change ?? '').split(/\s+/).filter(Boolean);

export interface WireOptions {
	/** The master being read, when the fragment is part of a whole document: a reference to a node the same document reaches becomes an in-page jump rather than a navigation. */
	master?: string;
	/** Renders the Stacks-project heading affordance: a node's own link, revealed on hover. Off on a node page, where the heading is already the page. */
	headingLinks?: boolean;
	/** Renders the read view's margin column: the key and its state beside every node. */
	margins?: boolean;
	/** Which of a node's annotations without a mark of its own are drawn as a mark on its label. */
	comments?: (key: string) => CommentSlot[];
	/** A fragment with no node identity (a landmark): its references are the publisher's own in-page anchors and must be left alone, and nothing in it is a key to look up. */
	keyless?: boolean;
	/** Opens an annotation's popup: a mark calls this with the annotations it stands for. */
	expand?: (trigger: HTMLElement, ids: string[]) => void;
	/** Every annotation hidden, as the pane the fragment stands in asks: its marks read as plain text, and none goes on a label. */
	hide?: boolean;
	/** Whether the filter shows an annotation; one it leaves out is not drawn, as if its pane hid it. */
	shows?: (a: Annotation) => boolean;
	/** How a pending change's words are shown: as the view says (`live`), as kept, or as the text was before it (`off`): discarded a moment ago, or left out by the filter. */
	changeState?: (id: string) => 'live' | 'kept' | 'off';
	/** Wire only these elements and what they hold, the blocks a patch put in: the rest of the root stands as the last pass over it left it, from a manifest that differs from this one in nothing wiring reads. */
	within?: Element[];
}

/** The elements of `root` matching `sel`, or, given `within`, those of its elements and of what they hold. */
function each<T extends Element>(root: HTMLElement, sel: string, within?: Element[]): Iterable<T> {
	if (!within) return root.querySelectorAll<T>(sel);
	const out: T[] = [];
	for (const w of within) {
		if (w.matches(sel)) out.push(w as T);
		out.push(...w.querySelectorAll<T>(sel));
	}
	return out;
}

/** One annotation with no mark of its own (no quote, or one that no longer resolves), drawn as a mark on its node's label, which opens its popup like any mark. */
export interface CommentSlot {
	id: string;
	where: 'label';
}

export function labelFor(manifest: Manifest | null, key: string): string {
	const n = manifest?.nodes[key];
	if (!n) return key;
	const num = manifest?.masters.find((m) => m.default)?.path;
	const number = num ? n.numbers[num]?.number : undefined;
	return `${n.taxon}${number ? ' ' + number : ''}${n.title ? ' (' + n.title + ')' : ''}`;
}

/** What a wired root is working under now: its options, the manifest it was wired from, and the two callbacks its elements call. */
interface Live extends WireOptions {
	manifest: Manifest | null;
	select: (id: string) => void;
	include: (el: HTMLElement, key: string) => void;
}

/**
 * Each wired root's current options, by root.
 *
 * A mark's and an inclusion's handlers are bound once and look this up when they fire, from the nearest wired root above them, so a re-wire changes what they do without re-rendering, and markup that outlives the call that wired it — kept through a patch, or moved into a new fragment — still answers to the fragment it is in now.
 */
const LIVE = new WeakMap<HTMLElement, Live>();

/** The nearest wired root at or above `el`, with what it is working under; null outside any. */
function liveAt(el: HTMLElement): { root: HTMLElement; now: Live } | null {
	for (let at: HTMLElement | null = el; at; at = at.parentElement) {
		const now = LIVE.get(at);
		if (now) return { root: at, now };
	}
	return null;
}

/** Set an attribute only when it differs: a wiring pass runs on every new manifest over the whole document, and a write of the same value still makes the browser restyle what it touches. */
function set(el: Element, name: string, value: string): void {
	if (el.getAttribute(name) !== value) el.setAttribute(name, value);
}

/** Of the annotations a mark stands for, the one to select and to take the look from: an open one with a card of its own, since a reply is shown inside its parent. */
function leadOf(manifest: Manifest | null, ids: string[]): string {
	const leads = ids.filter((i) => manifest?.annotations[i] && !manifest.annotations[i].in_reply_to);
	return leads.find((i) => !settled(manifest?.annotations[i])) ?? leads[0] ?? ids[0] ?? '';
}

/** Take out the label marks, so `wire` can put them back as the annotations now stand without the fragment being rebuilt. A label mark is unwrapped: its words are the label's and go back where they were. */
export function resetComments(root: HTMLElement): void {
	for (const mark of root.querySelectorAll<HTMLElement>('mark.annotation-label')) {
		while (mark.firstChild) mark.parentNode?.insertBefore(mark.firstChild, mark);
		mark.remove();
	}
	for (const el of root.querySelectorAll<HTMLElement>('[data-wired-comments]')) delete el.dataset.wiredComments;
}

/** Whether an annotation is settled, that is resolved, so its mark is not drawn at rest. */
export function settled(a: { status: string } | undefined): boolean {
	return !!a && a.status !== 'open';
}

/** The change whose words hold `el`, while they are drawn in Markup and so answer a click: its words are the change's to open. */
export function liveChange(el: HTMLElement): HTMLElement | null {
	const span = el.closest<HTMLElement>('span.change[data-change]');
	return span && span.closest('.changes-markup') && !span.classList.contains('ch-kept') && !span.classList.contains('ch-off') ? span : null;
}

/** Give a wired root's handlers `manifest` to read when they fire, wiring nothing: for a new manifest that differs from the one it was wired from in nothing wiring reads (`wiring.ts`). */
export function rebind(root: HTMLElement, manifest: Manifest | null): void {
	const now = LIVE.get(root);
	if (now) LIVE.set(root, { ...now, manifest });
}

/** Whether a mark is not drawn, so it is nothing to click, open or tab to: settled with the settled control off, hidden with every annotation in its pane, or drawn again on a change's new words while those words are the change's. */
export function inert(mark: HTMLElement): boolean {
	return mark.classList.contains('hidden') || (mark.classList.contains('settled') && !mark.closest('.show-settled')) || (mark.classList.contains('moved') && !!liveChange(mark));
}

/**
 * Wire a fragment's markup: references, tones, images, margins, comment placements, marks, heading links and inclusions.
 *
 * Every pass re-reads what the manifest decides (hrefs, tones, margin states, mark classes); listeners and inserted elements are added once, flagged on the element.
 */
export function wire(
	root: HTMLElement,
	manifest: Manifest | null,
	expand: (el: HTMLElement, key: string) => void,
	select: (id: string) => void = () => {},
	opts: WireOptions = {}
): void {
	LIVE.set(root, { ...opts, within: undefined, manifest, select, include: expand });
	const among = <T extends Element>(sel: string) => each<T>(root, sel, opts.within);
	for (const a of among<HTMLAnchorElement>('a.ref[data-target]')) {
		const target = a.dataset.target ?? '';
		if (a.dataset.contextDocument) {
			a.href = masterUrl(a.dataset.contextDocument) + '#' + (a.dataset.contextAnchor ?? '');
			a.title = 'Reference in saved paper context';
			continue;
		}
		if (opts.keyless) continue;
		if (a.classList.contains('ref-dangling')) {
			a.removeAttribute('href');
			set(a, 'title', `dangling reference to ${target}`);
			continue;
		}
		const region = manifest?.regions[target];
		// the publisher's element ids are `slug(key)`, and a region's key is `container#label`; building the hash from the bare label is why equation references landed on nothing
		const key = region ? region.key : target;
		const owner = region ? region.container : target;
		const here = opts.master ? manifest?.nodes[owner]?.reached_by?.includes(opts.master) : false;
		set(a, 'href', here ? '#' + anchorId(key) : keyUrl(manifest, owner) + (region ? '#' + anchorId(key) : ''));
	}
	// One palette, two surfaces: the accent down an environment's edge and the node in the graph are the same colour because both ask `$lib/taxonomy` for it, rather than each keeping a list of taxon names.
	for (const env of among<HTMLElement>('.env[data-taxon]')) {
		const tone = taxonTone(manifest, env.dataset.taxon);
		if (env.style.getPropertyValue('--taxon-tone') !== tone) env.style.setProperty('--taxon-tone', tone);
	}
	for (const img of among<HTMLImageElement>('img[src]')) {
		const src = img.getAttribute('src') ?? '';
		if (!/^(\/|https?:)/.test(src)) img.src = dataUrl(src);
	}
	if (opts.margins) {
		// read again on every pass, since a node's state moves with the manifest; the margin is made once and changed only where it differs
		for (const el of among<HTMLElement>('div.env[data-key], details.env-proof[data-key]')) {
			const key = el.dataset.key ?? '';
			const entry = manifest?.keys[key];
			const label = manifest?.states.labels[entry?.state ?? ''];
			let margin = el.querySelector<HTMLElement>(':scope > span.node-margin');
			if (!margin) {
				margin = document.createElement('span');
				margin.className = 'node-margin';
				const idEl = document.createElement('a');
				idEl.className = 'mid';
				idEl.textContent = el.dataset.id ?? key;
				margin.appendChild(idEl);
				el.prepend(margin);
			}
			// the key's own page, a cited result's too: the margin and the heading link name the record, not the place it is read
			set(margin.querySelector<HTMLElement>('a.mid')!, 'href', keyTarget(manifest, key) ?? nodeUrl(key));
			let st = margin.querySelector<HTMLElement>('span.mstate');
			if (!entry) {
				st?.remove();
				continue;
			}
			if (!st) {
				st = document.createElement('span');
				margin.appendChild(st);
			}
			set(st, 'class', 'mstate ' + toneClass(label?.color));
			const text = label?.label ?? entry.state;
			if (st.textContent !== text) st.textContent = text;
		}
	}
	if (opts.comments) {
		for (const el of among<HTMLElement>('div.env[data-key], details.env-proof[data-key], section[data-key], section[data-id]')) {
			if (el.dataset.wiredComments) continue;
			const key = el.dataset.key ?? el.dataset.id ?? '';
			const placements = key && !opts.hide ? opts.comments(key) : [];
			if (!placements.length) continue;
			el.dataset.wiredComments = '1';
			// **One annotation, one mark**. An annotation with no mark of its own -- no quote, or one that no longer resolves -- is a mark on the node's label, in its look, opening its popup like any mark; several share one label mark. The label's own words are moved into the mark, so the underline is under them and nothing is added to the text; the heading link a heading carries stays outside it.
			const onLabel = placements.filter((p) => p.where === 'label').map((p) => p.id);
			const label = el.querySelector<HTMLElement>(':scope > p.env-label, :scope > summary.env-label, :scope > :is(h1,h2,h3,h4,h5,h6)');
			if (onLabel.length && label && !label.querySelector('mark.annotation-label')) {
				const mark = document.createElement('mark');
				mark.className = 'annotation annotation-label';
				mark.dataset.annotation = onLabel.join(' ');
				mark.dataset.labelFor = key;
				for (const child of [...label.childNodes]) if (!(child instanceof Element && child.classList.contains('heading-link'))) mark.appendChild(child);
				label.prepend(mark);
			}
		}
	}
	// Every mark, the publisher's and the label marks made above, and the empty one loom leaves where an annotation's words were (`gone`). What a mark looks like is its lead annotation's look, as inline variables and an `ann-<style>` class that theme.css draws, with `settled` for one whose annotation is resolved and `hidden` while the pane hides annotations or the filter leaves its annotations out. The look and classes are read from the manifest on every wire, since a restyle, a resolve or a filter change lands here without the fragment being rebuilt; the handlers are bound once.
	for (const mark of among<HTMLElement>('mark.annotation[data-annotation], .annotation-block[data-annotation]')) {
		const ids = (mark.dataset.annotation ?? '').split(/\s+/).filter(Boolean);
		// several annotations can share one phrase, and the mark lists them in no particular order
		const leads = ids.filter((i) => manifest?.annotations[i] && !manifest.annotations[i].in_reply_to);
		const lead = leadOf(manifest, ids);
		const first = manifest?.annotations[lead];
		const judged = (leads.length ? leads : ids).map((i) => manifest?.annotations[i]).filter((a) => !!a);
		// a block mark answers every rule a phrase's does: its look, settled and hidden are all keyed on `.annotation`
		const want = new Set(['annotation', 'ann-' + styleOf(first?.look)]);
		if (first) {
			const named = typeOf(manifest, first)?.name;
			set(mark, 'title', `${named ? named + ': ' : ''}${first.author.label ?? first.author.id}`);
			// set only when it changed, as `set` does for an attribute
			const vars = lookVars(first.look);
			if (mark.dataset.look !== vars) {
				mark.dataset.look = vars;
				for (const [name, value] of Object.entries(lookProps(first.look))) mark.style.setProperty(name, value);
			}
		}
		if (judged.length > 0 && judged.every(settled)) want.add('settled');
		if (judged.length > 0 && (opts.hide || (opts.shows && !judged.some(opts.shows)))) want.add('hidden');
		for (const c of [...mark.classList]) if (/^ann-(underline|highlight|strike)$|^(settled|hidden)$/.test(c) && !want.has(c)) mark.classList.remove(c);
		for (const c of want) if (!mark.classList.contains(c)) mark.classList.add(c);
		set(mark, 'tabindex', inert(mark) ? '-1' : '0');
		if (mark.dataset.wiredMark) continue;
		mark.dataset.wiredMark = '1';
		mark.setAttribute('role', 'button');
		mark.setAttribute('aria-expanded', 'false');
		if (mark.classList.contains('gone')) mark.setAttribute('aria-label', 'An annotation whose words were here');
		const go = (e: Event) => {
			// on a change's words drawn in Markup, the change answers, as the click reaches it
			if (inert(mark) || liveChange(mark)) return;
			// inside a proof's summary a click on the label would also fold the proof; a click that ends a selection is the selection's
			if (mark.classList.contains('annotation-label')) e.preventDefault();
			if (!window.getSelection()?.isCollapsed) return;
			const at = liveAt(mark);
			if (!at) return;
			if (at.now.expand) return at.now.expand(mark, ids);
			at.now.select(leadOf(at.now.manifest, ids));
		};
		// A click opens; hovering never does (plan 0.13 §7). The pointer used to open a box after a beat, which made passing over a marked line flash boxes, could not be read without holding the pointer still, and could not be clicked into at all -- a box that appears under the pointer and vanishes when it moves toward the box.
		mark.addEventListener('click', go);
		mark.addEventListener('keydown', (e) => e.key === 'Enter' && go(e));
	}
	// A pending change's words, old and new (`fragments/changes/`): shown as the view says, or as kept or as before it (`ch-kept`, `ch-off`), read afresh on every pass; while drawn in Markup a click or Enter opens its popup, the first of the changes a merged piece stands for. The handlers are bound once.
	for (const span of among<HTMLElement>('span.change[data-change]')) {
		const ids = changeIdsOf(span);
		const id = ids[0] ?? '';
		const states = ids.map((i) => opts.changeState?.(i) ?? 'live');
		const state = states.every((x) => x === states[0]) ? (states[0] ?? 'live') : 'live';
		if (span.classList.contains('ch-kept') !== (state === 'kept')) span.classList.toggle('ch-kept', state === 'kept');
		if (span.classList.contains('ch-off') !== (state === 'off')) span.classList.toggle('ch-off', state === 'off');
		set(span, 'tabindex', liveChange(span) ? '0' : '-1');
		if (span.dataset.wiredChange) continue;
		span.dataset.wiredChange = '1';
		span.setAttribute('role', 'button');
		span.setAttribute('aria-expanded', 'false');
		span.title = span.dataset.side === 'old' ? 'Words a pending change takes out' : 'Words a pending change puts in';
		const go = (e: Event) => {
			if (!liveChange(span) || !window.getSelection()?.isCollapsed) return;
			const at = liveAt(span);
			if (!at?.now.expand) return;
			// an annotation round the change's words would open too
			e.stopPropagation();
			at.now.expand(span, ids);
		};
		span.addEventListener('click', go);
		span.addEventListener('keydown', (e) => {
			if (e.key !== 'Enter' && e.key !== ' ') return;
			e.preventDefault();
			go(e);
		});
	}
	// An element a change not merged into the text is marked on (`data-change-at`): marked (`change-at`) while one of its changes is shown as the view says; it opens nothing itself, its margin icon does.
	for (const at of among<HTMLElement>('[data-change-at]')) {
		const live = (at.dataset.changeAt ?? '').split(/\s+/).filter(Boolean).some((i) => (opts.changeState?.(i) ?? 'live') === 'live');
		if (at.classList.contains('change-at') !== live) at.classList.toggle('change-at', live);
	}
	if (opts.headingLinks) {
		for (const el of among<HTMLElement>('section[data-id] > :is(h1,h2,h3,h4,h5,h6), div.env[data-id] > p.env-label')) {
			if (el.dataset.wiredHead) continue;
			el.dataset.wiredHead = '1';
			const key = (el.parentElement as HTMLElement | null)?.dataset.id ?? '';
			if (!key) continue;
			const a = document.createElement('a');
			a.className = 'heading-link';
			a.href = keyTarget(manifest, key) ?? nodeUrl(key);
			a.textContent = '¶';
			a.title = key;
			a.setAttribute('aria-label', `the page for ${key}`);
			el.appendChild(a);
		}
	}
	for (const inc of among<HTMLElement>('div.include[data-key]')) {
		if (inc.dataset.wired) continue;
		inc.dataset.wired = '1';
		const key = inc.dataset.key ?? '';
		const a = document.createElement('a');
		a.href = nodeUrl(key);
		a.textContent = labelFor(manifest, key);
		const btn = document.createElement('button');
		btn.type = 'button';
		btn.textContent = 'show';
		btn.addEventListener('click', () => liveAt(inc)?.now.include(inc, key));
		inc.append(a, ' ', btn);
	}
}
