// Bringing a fragment's markup up to date in place: only the blocks whose markup changed are replaced, so every formula already typeset, and what the reader has open, stays where it is. An annotation's new mark changes one paragraph; replacing the whole document for it meant typesetting every formula again.

/** Attributes that carry source offsets: an edit earlier in a file moves them on every later block without changing what the block says. */
const OFFSETS = ['data-src', 'data-at', 'id'];
const OFFSET_TEXT = /\s(?:data-src|data-at|id)="[^"]*"/g;

const blocks = (root: ParentNode): HTMLElement[] => [...root.querySelectorAll<HTMLElement>('[data-src]')];
const plain = (html: string): string => html.replace(OFFSET_TEXT, '');

/** Published markup as a detached tree, for comparing against the next version. */
export function parse(html: string): DocumentFragment {
	const t = document.createElement('template');
	t.innerHTML = html;
	return t.content;
}

/** The markup of `nodes` with every block among them, at any depth, cut down to a placeholder: what is outside the blocks. */
function outside(nodes: NodeListOf<ChildNode>): string {
	let out = '';
	for (const n of nodes) {
		if (n.nodeType === Node.TEXT_NODE) out += n.textContent ?? '';
		else if (n instanceof Element) out += n.hasAttribute('data-src') ? '<b/>' : n.querySelector('[data-src]') ? shell(n) + outside(n.childNodes) : n.outerHTML;
	}
	return out;
}

/** An element's opening tag, with its attributes in order. */
function shell(el: Element): string {
	let out = '<' + el.tagName;
	for (const a of el.attributes) out += ` ${a.name}="${a.value}"`;
	return out + '>';
}

/** A block's own markup, its descendant blocks cut out, so a change inside a child is not a change to it. */
const own = (el: Element): string => shell(el) + outside(el.childNodes);

/** The elements carrying offsets in a block, the block first: all of them, or those of its own text only. What wiring and the reader's boxes put in a live block carries none, but a box's card may, so those are left out. */
function offsetBearers(block: HTMLElement, deep: boolean): HTMLElement[] {
	const inner = [...block.querySelectorAll<HTMLElement>('[data-src], [data-at]')].filter((e) => !e.closest('aside.comment-slot, .node-margin'));
	return [block, ...(deep ? inner : inner.filter((e) => !e.hasAttribute('data-src') && e.parentElement?.closest('[data-src]') === block))];
}

function sync(live: HTMLElement[], next: HTMLElement[]): void {
	for (let k = 0; k < live.length; k++)
		for (const a of OFFSETS) {
			const v = next[k].getAttribute(a);
			if (v === null) live[k].removeAttribute(a);
			else if (live[k].getAttribute(a) !== v) live[k].setAttribute(a, v);
		}
}

/** `at` is a block's place among the drawn blocks, `to` its partner's among the next. */
type Step = { at: number; to: number; does: 'replace' } | { at: number; to: number; does: 'sync'; deep: boolean };

/** A patch worked out and not yet made (`plan`, then `apply`). */
export interface Plan {
	root: HTMLElement;
	/** The drawn blocks it was worked out against, in order. */
	live: HTMLElement[];
	next: HTMLElement[];
	/** `after` parsed, to patch against next time. */
	tree: DocumentFragment;
	steps: Step[];
	/** For each block whose offsets alone moved, the elements bearing them, drawn and next. */
	pairs: [HTMLElement[], HTMLElement[]][];
}

/**
 * Work out how to patch `root`, which holds the markup `before` was parsed from as it was drawn (typeset and wired since), so that it holds `after`; nothing is changed (`apply` makes it).
 *
 * Blocks are matched by position among the `[data-src]` elements, since `data-src` repeats (an inclusion and the section it wraps, a file included twice). A block whose markup is unchanged is left alone; one that differs only in its offsets has them copied in; one whose own markup is unchanged is looked into; any other takes the new one's attributes and content (`renew`), and the comment slot wiring put after it goes. A statement or proof whose blocks changed in number, one edited and made again, is replaced whole where both sides name it alike, and the blocks after it are matched past it. `parsed`, where given, is `after` already parsed, and is used in its place. Null when the two differ in structure, or the live markup has blocks of its own (an expanded inclusion, a comparison's swap), and the fragment should be drawn again whole.
 */
export function plan(root: HTMLElement, before: DocumentFragment, after: string, parsed?: DocumentFragment): Plan | null {
	if (root.querySelector('.expanded, .compare-swap')) return null;
	const now = parsed ?? parse(after);
	const old = blocks(before);
	const next = blocks(now);
	const live = blocks(root);
	if (live.length !== old.length) return null;
	if (plain(outside(before.childNodes)) !== plain(outside(now.childNodes))) return null;

	const steps: Step[] = [];
	let i = 0;
	let j = 0;
	while (i < old.length && j < next.length) {
		if (old[i].tagName !== next[j].tagName || old[i].tagName !== live[i].tagName) return null;
		const span = old[i].querySelectorAll('[data-src]').length;
		const spanNext = next[j].querySelectorAll('[data-src]').length;
		if (span !== spanNext) {
			// a container whose own markup is unchanged (an inclusion, a section) is looked into; a statement or proof is replaced whole
			const node = old[i].classList.contains('env');
			if (!node && plain(own(old[i])) === plain(own(next[j]))) {
				steps.push({ at: i, to: j, does: 'sync', deep: false });
				i += 1;
				j += 1;
				continue;
			}
			const key = (e: Element) => e.getAttribute('data-key') ?? e.getAttribute('data-id');
			if (!node || !key(old[i]) || key(old[i]) !== key(next[j])) return null;
			steps.push({ at: i, to: j, does: 'replace' });
			i += span + 1;
			j += spanNext + 1;
			continue;
		}
		const a = old[i].outerHTML;
		const b = next[j].outerHTML;
		if (a === b) {
			i += span + 1;
			j += span + 1;
		} else if (plain(a) === plain(b)) {
			steps.push({ at: i, to: j, does: 'sync', deep: true });
			i += span + 1;
			j += span + 1;
		} else if (span && plain(own(old[i])) === plain(own(next[j]))) {
			steps.push({ at: i, to: j, does: 'sync', deep: false });
			i += 1;
			j += 1;
		} else {
			steps.push({ at: i, to: j, does: 'replace' });
			i += span + 1;
			j += span + 1;
		}
	}
	if (i !== old.length || j !== next.length) return null;

	// everything checked before anything is changed
	const pairs: [HTMLElement[], HTMLElement[]][] = [];
	for (const s of steps) {
		if (s.does !== 'sync') continue;
		const l = offsetBearers(live[s.at], s.deep);
		const n = offsetBearers(next[s.to], s.deep);
		if (l.length !== n.length || l.some((e, k) => e.tagName !== n[k].tagName)) return null;
		pairs.push([l, n]);
	}
	return { root, live, next, tree: now, steps, pairs };
}

/**
 * Make a patch `plan` worked out, if the drawn markup still has the blocks it was worked out against.
 *
 * Returns the blocks put in, for the caller to typeset and wire, and the tree to patch against next time; null where the drawn blocks are no longer those, and the patch must be worked out again or the fragment drawn whole.
 */
export function apply(p: Plan): { put: HTMLElement[]; tree: DocumentFragment } | null {
	const { live, next, steps, pairs } = p;
	const now = blocks(p.root);
	if (now.length !== live.length || now.some((e, k) => e !== live[k]) || pairs.some(([l]) => l.some((e) => !e.isConnected))) return null;
	for (const [l, n] of pairs) sync(l, n);
	const put: HTMLElement[] = [];
	for (const s of steps) {
		if (s.does !== 'replace') continue;
		const gone = live[s.at];
		const slot = gone.nextElementSibling;
		if (slot?.matches('aside.comment-slot[data-slot-for]')) slot.remove();
		const fresh = document.importNode(next[s.to], true);
		if (BOUND.some((a) => gone.hasAttribute(a))) {
			gone.replaceWith(fresh);
			put.push(fresh);
		} else {
			renew(gone, fresh);
			put.push(gone);
		}
	}
	return { put, tree: p.tree };
}

/** The flags wiring leaves on an element it bound a handler to: such a block is replaced, since its handlers would be bound a second time. */
const BOUND = ['data-wired-mark', 'data-wired-change'];

/**
 * Give `block` the attributes and the content of `fresh`, keeping the element.
 *
 * A block put in as a new element makes the browser match every element of the section holding it against the rules that depend on the order of children (its own `:nth-child`, and those it ships for MathML), which in a long paper was most of a republish; a block whose content changes in place is matched alone.
 */
function renew(block: HTMLElement, fresh: HTMLElement): void {
	for (const a of [...block.attributes]) if (!fresh.hasAttribute(a.name)) block.removeAttribute(a.name);
	for (const a of fresh.attributes) if (block.getAttribute(a.name) !== a.value) block.setAttribute(a.name, a.value);
	block.replaceChildren(...fresh.childNodes);
}
