"""Where each comment and suggestion on a document stands once the document has changed: comments forgiving, edits exact.

Plain data in and out, no TeX: the statements of two versions of a document, as TeX's report and the source reader give them, and the records filed on the earlier one. A comment stays on its statement, found again by its label or by the most similar text near its old place, or, rewritten past likeness, by its quote standing whole in the one new statement left at its old place; its quote is drawn on the best-matching run of the statement's words, or on the whole statement when no run matches. A suggestion holds only where its old text stands exactly once in its statement, at its own place; otherwise it is stale. Where two statements are equally likely, neither is taken. A document's results, their proofs and its prose are followed together (`place`), a proof only among its result's and a paragraph only within its section. A Markdown or Org note is prose alone, its headings (`HEADING`) and the blocks under them (`BLOCK`), whose writer renames and reorders them freely: a heading is also known by its `:ID:`, or, renamed, by standing alone where it stood, and a block by its very words wherever it was moved.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import NamedTuple

#: The share of a quote's tokens a run must hold in order, and of a statement's tokens a candidate must share, to match.
THRESHOLD = 0.5

#: Fewer tokens than this, and a statement is followed only to a place beside one of its old neighbours.
SHORT = 8

#: The kind (`Statement.env`) of a note's heading, and of a block under one.
HEADING, BLOCK = "heading", "block"

_TOKEN = re.compile(r"(%[^\n]*|\\label\s*\{[^{}]*\})|(\\[A-Za-z@]+|\\.|[^\W\d_]+|\d+|[^\s{}$])", re.S)

Token = tuple[str, int, int]


@dataclass(frozen=True)
class Statement:
    """One statement of a version: a result, a proof, a section, or a paragraph of prose.

    `key` names it within its version only and `position` orders the version for reading. `section` is the key of the section a paragraph of prose sits in, '' for none; a statement is looked for again only among those in that section's match, or in none.
    """

    key: str
    env: str
    text: str
    position: int
    label: str = ""
    section: str = ""


@dataclass(frozen=True)
class Comment:
    """A comment on a statement of the earlier version.

    `quote` is the words originally chosen, as source, '' for the whole statement; `span` is where it was drawn in that version, None for the whole statement.
    """

    id: str
    statement: str
    quote: str = ""
    span: tuple[int, int] | None = None


@dataclass(frozen=True)
class Edit:
    """A suggestion on a statement of the earlier version: `old`, standing at offset `at` of its text, to become `new`."""

    id: str
    statement: str
    old: str
    new: str
    at: int


@dataclass(frozen=True)
class Version:
    """One version of a document as `place` follows it: its results, each result's proofs in order by the result's key, and its prose, sections and paragraphs, each paragraph keyed to its section. Keys are unique across the three, and positions one reading order."""

    results: Sequence[Statement]
    proofs: Mapping[str, Sequence[Statement]] = field(default_factory=dict)
    prose: Sequence[Statement] = ()


@dataclass(frozen=True)
class Placement:
    """Where a record stands in the later version.

    `state` is `placed` (at `span` of `statement`), `whole` (a comment on its statement as a whole), `stale` (an edit whose old text is not exactly once at its place), `removed` (its statement is gone) or `ambiguous` (two statements equally likely; loom does not guess).
    """

    id: str
    state: str
    statement: str | None = None
    span: tuple[int, int] | None = None


def follow(
    before: Iterable[Statement],
    after: Iterable[Statement],
    comments: Iterable[Comment] = (),
    edits: Iterable[Edit] = (),
    *,
    threshold: float = THRESHOLD,
) -> dict[str, Placement]:
    """Place each record filed on `before` in `after`.

    Parameters
    ----------
    before : iterable of Statement
        The version the records were filed on.
    after : iterable of Statement
        The version to place them in.
    comments : iterable of Comment, default ()
        Comments on statements of `before`.
    edits : iterable of Edit, default ()
        Suggestions on statements of `before`.
    threshold : float, default 0.5
        The share of a quote's tokens a run must hold in order, and of a statement's tokens a candidate must share.

    Returns
    -------
    dict of str to Placement
        Each record's placement, by its id.

    See Also
    --------
    place_quote : a quote's run in one text, for a comment filed now.
    """
    match = _Matcher(before, after, threshold)
    out: dict[str, Placement] = {}
    records: list[Comment | Edit] = [*comments, *edits]
    for record in records:
        old, new = match.old.at.get(record.statement), match.find(record.statement)
        if old is not None and new == "removed" and isinstance(record, Comment) and record.quote:
            new = match.by_quote(old, record.quote) or new
        if old is None or isinstance(new, str):
            out[record.id] = Placement(record.id, new if isinstance(new, str) else "removed")
        else:
            out[record.id] = within(old, new, record, threshold=threshold)
    return out


def place(
    before: Version,
    after: Version,
    comments: Iterable[Comment] = (),
    edits: Iterable[Edit] = (),
    *,
    threshold: float = THRESHOLD,
) -> dict[str, Placement]:
    """Place each record filed on `before` in `after`, its results, proofs and prose followed together in reading order.

    Each is found as `follow` finds a statement, a proof only among the proofs of its result's match and a paragraph only among those of its section's, so a record never moves to a proof of another result or to prose in another section. A record on a proof that is not found stays on the proof at its index of its result's match, while that result has as many proofs as it had.

    Parameters
    ----------
    before : Version
        The version the records were filed on, its statements' positions one reading order across the three layers.
    after : Version
        The version to place them in, likewise.
    comments : iterable of Comment, default ()
        Comments on statements of `before`, of any layer.
    edits : iterable of Edit, default ()
        Suggestions on statements of `before`, of any layer.
    threshold : float, default 0.5
        As `follow` takes it.

    Returns
    -------
    dict of str to Placement
        Each record's placement, by its id, on a statement of `after`.
    """
    records: list[Comment | Edit] = [*comments, *edits]
    proved = {p.key: (r, k) for r, ps in before.proofs.items() for k, p in enumerate(ps)}
    probes = [Comment("\0" + r, r) for r in {proved[x.statement][0] for x in records if x.statement in proved}]
    found = follow(
        _flat(before),
        _flat(after),
        [*(x for x in records if isinstance(x, Comment)), *probes],
        [x for x in records if isinstance(x, Edit)],
        threshold=threshold,
    )
    for x in records:
        if x.statement in proved and found[x.id].statement is None:
            of, k = proved[x.statement]
            old, new = before.proofs[of], after.proofs.get(found["\0" + of].statement or "", ())
            if len(new) == len(old):
                found[x.id] = within(old[k], new[k], x, threshold=threshold)
    return {x.id: found[x.id] for x in records}


def _flat(v: Version) -> list[Statement]:
    """A version's three layers as one, each proof in its result's keeping as a paragraph is in its section's."""
    return [*v.results, *(replace(p, section=r) for r, ps in v.proofs.items() for p in ps), *v.prose]


def within(old: Statement, new: Statement, record: Comment | Edit, *, threshold: float = THRESHOLD) -> Placement:
    """A record on `old` placed in `new`, the statement `old` is now: a comment on the run of words best matching its quote near its old place, else on the statement whole; an edit where its old text stands once at its own place, else stale.

    Parameters
    ----------
    old : Statement
        The statement it was filed on.
    new : Statement
        That statement in the later version.
    record : Comment or Edit
        The record.
    threshold : float, default 0.5
        As `place_quote` takes it.

    Returns
    -------
    Placement
        `placed`, `whole` or `stale`, on `new`.
    """
    if isinstance(record, Edit):
        span = _exact(record, old.text, new.text)
        return Placement(record.id, "placed" if span else "stale", new.key, span)
    if record.span and old.text == new.text:
        span = record.span
    else:
        near = _carry_offset(old.text, new.text, record.span[0]) if record.span else None
        span = place_quote(record.quote, new.text, near=near, threshold=threshold) if record.quote else None
    return Placement(record.id, "placed" if span else "whole", new.key, span)


def place_quote(
    quote: str, text: str, *, near: int | None = None, threshold: float = THRESHOLD
) -> tuple[int, int] | None:
    """The span of `text` where the run of tokens best matching `quote` stands.

    A run is at most twice the quote's length and matches when it holds at least `threshold` of the quote's tokens (words, control sequences and formula symbols) in order; the best holds the most, then starts nearest `near`, then is shortest.

    Parameters
    ----------
    quote : str
        The words originally chosen, as source.
    text : str
        The statement's source text.
    near : int, optional
        The offset in `text` of the quote's old place; default no preference.
    threshold : float, default 0.5
        The share of the quote's tokens a run must hold.

    Returns
    -------
    tuple of int, or None
        The run's start and end offsets in `text`; None when no run matches, so the comment marks the whole statement.
    """
    want = [t for t, _, _ in _tokens(quote)]
    have = _tokens(text)
    if not want:
        return None
    masks: dict[str, int] = {}
    for k, t in enumerate(want):
        masks[t] = masks.get(t, 0) | 1 << k
    full = (1 << len(want)) - 1
    best: tuple[tuple[int, int, int, int], int, int] | None = None
    for i, (first, start, _) in enumerate(have):
        if first not in masks:
            continue
        # rest: the quote's tokens a longest in-order match leaves unmatched, kept as bits (Hyyrö's bit-parallel count)
        rest, got = full, 0
        for j in range(i, min(len(have), i + 2 * len(want))):
            hit = rest & masks.get(have[j][0], 0)
            rest = ((rest + hit) | (rest - hit)) & full
            shared = len(want) - rest.bit_count()
            if shared > got:
                got = shared
                rank = (-shared, abs(start - near) if near is not None else 0, j - i, i)
                if best is None or rank < best[0]:
                    best = (rank, start, have[j][2])
    if best is None or -best[0][0] < threshold * len(want):
        return None
    return best[1], best[2]


def _tokens(text: str) -> list[Token]:
    """The words, control sequences and formula symbols of a source text, with their offsets.

    Comments, `\\label{…}`, braces and `$` are left out, so a label moved or a formula delimited otherwise changes no token.
    """
    return [(m.group(2), m.start(), m.end()) for m in _TOKEN.finditer(text) if m.group(2)]


def _holds(words: Sequence[str], want: Sequence[str]) -> bool:
    """Whether `want` stands whole, token after token, in `words`."""
    n = len(want)
    return any(tuple(words[i : i + n]) == tuple(want) for i in range(len(words) - n + 1))


def _opcodes(a: Sequence[Token], b: Sequence[Token]) -> Sequence[tuple[str, int, int, int, int]]:
    """The diff of two token lists, autojunk off so that common words still align."""
    return SequenceMatcher(None, [t for t, _, _ in a], [t for t, _, _ in b], autojunk=False).get_opcodes()


def _carry(ops: Sequence[tuple[str, int, int, int, int]], k: int) -> tuple[int, bool]:
    """Token `k` of the old text carried to the new: its index there, and whether it is the same token unchanged."""
    for tag, i1, i2, j1, _ in ops:
        if i1 <= k < i2:
            return (j1 + k - i1, True) if tag == "equal" else (j1, False)
    return (ops[-1][4] if ops else 0), False


def _first_at(tokens: Sequence[Token], offset: int) -> int:
    """The index of the first token ending after `offset`; len(tokens) when none does."""
    return next((k for k, (_, _, end) in enumerate(tokens) if end > offset), len(tokens))


def _carry_offset(old: str, new: str, offset: int) -> int:
    """An offset of the old text carried to the new one through the diff of their tokens."""
    a, b = _tokens(old), _tokens(new)
    k, _ = _carry(_opcodes(a, b), _first_at(a, offset))
    return b[k][1] if k < len(b) else len(new)


def _exact(edit: Edit, old: str, new: str) -> tuple[int, int] | None:
    """The span of an edit's old text in the new statement, when it stands there exactly once and at its own place.

    Its own place is where the diff of the two texts carries its first token, unchanged; a lone occurrence anywhere else is a guess, and the edit is stale.
    """
    if not edit.old.strip() or old[edit.at : edit.at + len(edit.old)] != edit.old:
        return None
    found = [m.start() for m in re.finditer(f"(?={re.escape(edit.old)})", new)]
    if len(found) != 1:
        return None
    a, b = _tokens(old), _tokens(new)
    ka, kb = _first_at(a, edit.at), _first_at(b, found[0])
    if ka >= len(a) or kb >= len(b) or a[ka][1] >= edit.at + len(edit.old):
        return None
    if _carry(_opcodes(a, b), ka) != (kb, True):
        return None
    return found[0], found[0] + len(edit.old)


class _Version:
    """One version's statements in reading order, with their tokens and neighbours."""

    def __init__(self, statements: Iterable[Statement]) -> None:
        self.order = sorted(statements, key=lambda s: s.position)
        self.at = {s.key: s for s in self.order}
        self.words = {s.key: tuple(t for t, _, _ in _tokens(s.text)) for s in self.order}
        self.texts = Counter(self.words.values())
        self.bags = {k: Counter(w) for k, w in self.words.items()}
        self.index = {s.key: i for i, s in enumerate(self.order)}
        self.by_env: dict[str, list[Statement]] = {}
        for s in self.order:
            self.by_env.setdefault(s.env, []).append(s)
        self.labels = Counter(s.label for s in self.order if s.label)
        keys: list[str | None] = [None, *self.at, None]
        self.beside = {k: (keys[i], keys[i + 2]) for i, k in enumerate(keys[1:-1])}


class _Claim(NamedTuple):
    """How well a statement of the later version stands for one of the earlier."""

    exact: bool  # the very text
    same: bool  # its label and its very text
    kept: int  # old neighbours standing beside it
    label: bool  # its label
    like: float  # likeness of the texts

    def choice(self, distance: int) -> tuple[bool, int, bool, int, float]:
        """The order a statement chooses among its candidates by: neighbours before likeness, and nearer before farther."""
        return self.same, self.kept, self.label, -distance, self.like

    def claim(self) -> tuple[bool, bool, int, bool, float]:
        """The order two statements claim one candidate by: its very text first, and no distance, which says nothing of which statement a place holds."""
        return self.exact, self.same, self.kept, self.label, self.like


class _Matcher:
    """Finds statements of the earlier version in the later one, caching each answer for one call of `follow`.

    A candidate has the statement's environment and shares at least `threshold` of its tokens, and stands beside one of its old neighbours, or bears its label, or, long enough, is almost the same text; a label counts only while one statement bears it in each version. A statement takes its best candidate (`_Claim.choice`) unless another statement of the earlier version claims it better (`_Claim.claim`), and then tries its next. A tie, between two candidates or two claims, is never settled by a guess.
    """

    def __init__(self, before: Iterable[Statement], after: Iterable[Statement], threshold: float) -> None:
        self.old, self.new = _Version(before), _Version(after)
        self.threshold, self.far = threshold, (1 + threshold) / 2
        self.found: dict[str, Statement | str] = {}
        self.likes: dict[tuple[str, str], float] = {}
        self.homes: dict[str, str | None] = {}
        ops = SequenceMatcher(
            None, [*self.old.words.values()], [*self.new.words.values()], autojunk=False
        ).get_opcodes()
        self.carried = {k: _carry(ops, i)[0] for k, i in self.old.index.items()}

    def find(self, key: str) -> Statement | str:
        """The statement of the later version that `key` is now; `removed` or `ambiguous` when there is none to name."""
        if key not in self.found:
            self.found[key] = self._find(self.old.at[key]) if key in self.old.at else "removed"
        return self.found[key]

    def _find(self, s: Statement) -> Statement | str:
        """`s` found again: as it was where the diff carries it, else its best candidate no other statement claims as well."""
        near = self.carried[s.key]
        if near < len(self.new.order) and self._untouched(s, self.new.order[near]):
            return self.new.order[near]
        ranked = sorted(
            (
                (r.choice(abs(self.new.index[c.key] - near)), r, c)
                for c in self.new.by_env.get(s.env, ())
                if (r := self._rank(s, c))
            ),
            key=lambda x: x[0],
            reverse=True,
        )
        for n, (order, mine, c) in enumerate(ranked):
            if n + 1 < len(ranked) and ranked[n + 1][0] == order:
                return "ambiguous"
            rival = max(
                (r.claim() for o in self.old.by_env[s.env] if o is not s and (r := self._rank(o, c))), default=None
            )
            if rival is None or rival < mine.claim():
                return c
            if rival == mine.claim():
                return "ambiguous"
        return "removed"

    def by_quote(self, s: Statement, quote: str) -> Statement | None:
        """`s`, removed by likeness, found again by a comment's quote: the one statement left where `s` stood that holds the quote whole; None where there is none, or two.

        Where `s` stood is between the places its nearest found neighbours have now. The statement must be of `s`'s kind (and section), a text the earlier version did not have, and one no other statement of the earlier version could stand for, so a look-alike or a moved twin is never taken.
        """
        want = tuple(t for t, _, _ in _tokens(quote))
        i = self.old.index[s.key]
        lo = next((f for o in reversed(self.old.order[:i]) if isinstance(f := self.find(o.key), Statement)), None)
        hi = next((f for o in self.old.order[i + 1 :] if isinstance(f := self.find(o.key), Statement)), None)
        gap = self.new.order[self.new.index[lo.key] + 1 if lo else 0 : self.new.index[hi.key] if hi else None]
        holding = [c for c in gap if want and _holds(self.new.words[c.key], want)]
        if len(holding) != 1:
            return None
        c = holding[0]
        if c.env != s.env or c.section != self._section(s) or self.new.words[c.key] in self.old.texts:
            return None
        if any(self.find(o.key) is c or self._rank(o, c) for o in self.old.by_env[s.env] if o is not s):
            return None
        return c

    def _rank(self, s: Statement, c: Statement) -> _Claim | None:
        """How well `c` of the later version stands for `s` of the earlier; None when it cannot."""
        if s.env != c.env or (c.section != self._section(s) and not self._moved(s, c)):
            return None
        label = bool(s.label) and s.label == c.label and self.old.labels[s.label] == self.new.labels[s.label] == 1
        a, b = self.old.words[s.key], self.new.words[c.key]
        like = self._likeness(s.key, c.key, 0.0 if label else self.threshold)
        if like < self.threshold and not label:
            return None
        kept = sum(self._alike(p, q) for p, q in zip(self.old.beside[s.key], self.new.beside[c.key], strict=True))
        if like >= self.threshold and (kept or label or (like >= self.far and len(a) >= SHORT)):
            return _Claim(a == b, label and a == b, kept, label, like)
        return _Claim(False, False, kept, label, like) if label and kept else None

    def _untouched(self, s: Statement, c: Statement) -> bool:
        """Whether `c` is `s` left as it was, where the diff carries it: its text, unique in both versions, its label and both its neighbours' texts unchanged, which no other candidate can beat."""
        a = self.old.words[s.key]
        if a != self.new.words[c.key] or s.label != c.label or self.old.texts[a] != 1 or self.new.texts[a] != 1:
            return False
        if s.env != c.env or c.section != self._section(s):
            return False
        return all(
            (p is None and q is None) or (p is not None and q is not None and self.old.words[p] == self.new.words[q])
            for p, q in zip(self.old.beside[s.key], self.new.beside[c.key], strict=True)
        )

    def _section(self, s: Statement) -> str | None:
        """The key in the later version of the section `s` sits in, '' for none; None when that section was not found."""
        if not s.section:
            return ""
        if s.section not in self.homes:
            self.homes[s.section] = self._home(self.old.at[s.section])
        return self.homes[s.section]

    def _home(self, h: Statement) -> str | None:
        """The key in the later version of the section `h`; a note's heading by its `:ID:` first, and last, renamed past likeness, as the one new heading where it alone is missing between the headings found either side."""
        if h.env == HEADING and h.label:
            same = [c.key for c in self.new.by_env.get(HEADING, ()) if c.label == h.label]
            if len(same) == 1 and self.old.labels[h.label] == 1:
                return same[0]
        found = self.find(h.key)
        if isinstance(found, Statement) or h.env != HEADING:
            return found.key if isinstance(found, Statement) else None
        old, new = self.old.by_env[HEADING], self.new.by_env.get(HEADING, [])
        at = [f.key if isinstance(f := self.find(o.key), Statement) else None for o in old]
        places = {c.key: j for j, c in enumerate(new)}
        i = old.index(h)
        if (i > 0 and at[i - 1] is None) or (i + 1 < len(old) and at[i + 1] is None):
            return None
        lo = places[str(at[i - 1])] + 1 if i else 0
        hi = places[str(at[i + 1])] if i + 1 < len(old) else len(new)
        return new[lo].key if hi - lo == 1 and new[lo].key not in at else None

    def _moved(self, s: Statement, c: Statement) -> bool:
        """Whether `c` is a note's block `s` moved under another heading: the same words, long enough and standing once in each version."""
        a = self.old.words[s.key]
        return (
            s.env == BLOCK
            and a == self.new.words[c.key]
            and len(a) >= SHORT
            and self.old.texts[a] == self.new.texts[a] == 1
        )

    def _alike(self, p: str | None, q: str | None) -> bool:
        """Whether an old neighbour and a new one are the same: both the document's edge, the same text, or, when the old text stands nowhere now, texts sharing the threshold."""
        if p is None or q is None:
            return p is q
        a, b = self.old.words[p], self.new.words[q]
        if a == b:
            return True
        return a not in self.new.texts and self._likeness(p, q, self.threshold) >= self.threshold

    def _likeness(self, p: str, q: str, floor: float) -> float:
        """How alike an old statement and a new one are, twice the tokens they share in order over their total; 0.0 for any value the tokens they share in any order put below `floor`."""
        a, b = self.old.words[p], self.new.words[q]
        if a == b:
            return 1.0
        if (p, q) not in self.likes:
            if 2 * (self.old.bags[p] & self.new.bags[q]).total() < floor * (len(a) + len(b)):
                return 0.0
            # the common head and tail first, so that a long statement touched in one place is cheap to compare
            n, head, tail = min(len(a), len(b)), 0, 0
            while head < n and a[head] == b[head]:
                head += 1
            while tail < n - head and a[-1 - tail] == b[-1 - tail]:
                tail += 1
            middle = SequenceMatcher(None, a[head : len(a) - tail], b[head : len(b) - tail], autojunk=False)
            shared = head + tail + sum(m.size for m in middle.get_matching_blocks())
            self.likes[p, q] = 2 * shared / (len(a) + len(b))
        return self.likes[p, q]
