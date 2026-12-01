"""Annotation marks in fragments: a resolved quote becomes `<mark class="annotation" data-annotation="ID">` inside the block whose data-src covers its source span.

The quote is TeX and the block is HTML, so both are compared as the page prints them, except in a block shown as its source (`pre.source`), where the quote stands at its own offsets: the quote, a formula's TeX and the command a reference or citation carries in `data-tex` all read through `selectors.project`; printed text reads as it is, other tags as nothing. A formula is never cut: a mark takes a whole `span.math` or none of it, and a quote inside a displayed formula marks the display as a block, since a tag inside TeX stops MathJax from reading it. A quote that still cannot be found marks its whole block.

An annotation whose quoted words are gone draws an empty `<mark class="annotation gone" data-annotation="ID">` where they were (`versions.py`): after the words its entry quotes, or before them when it `lead`s; at its offset in a `pre.source`; at the start of its block when the words are not found, and before a displayed formula, which a tag inside would break.
"""

from __future__ import annotations

import hashlib
import html as htmllib
import re
from dataclasses import astuple, dataclass
from html.parser import HTMLParser
from typing import Any

from loom.records.selectors import project
from loom.scan.memo import Memo


@dataclass
class MarkEntry:
    ann_id: str
    quote: str
    file: str
    start: int
    end: int
    #: the document this mark is drawn in, or None for every fragment that holds the node (plan 0.15, decision 9)
    in_doc: str | None = None
    #: an empty mark where the annotation's words were: just after the words `quote` holds, or just before them when `lead`
    gone: bool = False
    lead: bool = False
    #: drawn again on a change's new words, which the annotation's words touch (`render/pending.py`): `mark.annotation.moved`
    moved: bool = False
    #: `quote` is the page's words already, compared as they are rather than as TeX prints them: a Markdown file's (`render.build._marks_by_file`)
    plain: bool = False
    #: which occurrence of `quote` in its block the mark goes on, from 0, where the same words stand earlier in it (`records.mdtext.on_page`)
    nth: int = 0


@dataclass
class _Block:
    tag: str
    file: str
    start: int
    end: int
    open_start: int
    open_end: int
    close_start: int = -1


class _Index(HTMLParser):
    VOID = {"br", "img", "hr", "meta", "input", "link"}

    def __init__(self, html: str) -> None:
        super().__init__()
        self.html = html
        self.line_starts = [0] + [i + 1 for i, ch in enumerate(html) if ch == "\n"]
        self.blocks: list[_Block] = []
        self.stack: list[_Block | None] = []

    def _off(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        start = self._off()
        end = self.html.index(">", start) + 1
        blk: _Block | None = None
        src = a.get("data-src")
        m = re.match(r"^(.*):(\d+):(\d+)$", src) if src else None
        if m:
            blk = _Block(tag, m.group(1), int(m.group(2)), int(m.group(3)), start, end)
            self.blocks.append(blk)
        if tag not in self.VOID and not self.html[start:end].endswith("/>"):
            self.stack.append(blk)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        while self.stack:
            blk = self.stack.pop()
            if blk is not None:
                blk.close_start = self._off()
            break


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def place_marks(html: str, entries: list[MarkEntry]) -> str:
    """Return the fragment with marks inserted; entries whose block cannot be found are left unmarked (the manifest still lists them).

    Made once for each fragment and entries in use (`_placed`): a served quilt marks the same version previews and fragments on every build.
    """
    if not entries:
        return html
    return _placed.get(_placing(html, entries), lambda: _place(html, entries))


def _placing(html: str, entries: list[MarkEntry]) -> tuple[bytes, tuple[tuple[Any, ...], ...]]:
    """What a placement is made from: the fragment, by its digest, and every field of every entry, in order."""
    return hashlib.blake2b(html.encode("utf-8"), digest_size=16).digest(), tuple(astuple(e) for e in entries)


#: Each placement in use, by `_placing`: a long fragment is named by its digest and not held as the key.
_placed: Memo[tuple[bytes, tuple[tuple[Any, ...], ...]], str] = Memo(built=True)


def _place(html: str, entries: list[MarkEntry]) -> str:
    idx = _Index(html)
    idx.feed(html)
    edits: list[tuple[int, int, str]] = []
    block_level: dict[int, list[str]] = {}
    spans: dict[tuple[int, int], list[str]] = {}
    points: list[tuple[int, str]] = []
    moved: set[tuple[int, int]] = set()  # the ranges marked for an entry drawn again on a change's new words
    for e in entries:
        candidates = [
            b
            for b in idx.blocks
            if b.file == e.file
            and b.start <= e.start
            and e.end <= b.end
            and b.close_start > 0
            and b.tag not in ("section", "details", "div")
            or (
                b.file == e.file
                and b.start <= e.start
                and e.end <= b.end
                and b.close_start > 0
                and b.tag == "div"
                and ("math" in html[b.open_start : b.open_end] or _is_paragraph(html[b.open_start : b.open_end]))
            )
        ]
        if not candidates:
            candidates = [
                b
                for b in idx.blocks
                if b.file == e.file and b.start <= e.start and e.end <= b.end and b.close_start > 0
            ]
        if not candidates:
            continue
        if e.gone:
            # a place where one block ends and the next begins is in the block that holds the words it is found by
            inner = [b for b in candidates if (b.start <= e.start < b.end if e.lead else b.start < e.start <= b.end)]
            candidates = inner or candidates
        blk = min(candidates, key=lambda b: b.end - b.start)
        if e.gone:
            points.append((_point(html, blk, e), e.ann_id))
            continue
        placed = False
        # a paragraph a displayed formula split stands as several blocks of one range: the words are in one of them
        twins = [b for b in candidates if (b.start, b.end) == (blk.start, blk.end)]
        if len(twins) > 1:
            blk = next(
                (
                    b
                    for b in twins
                    if not _is_math(html[b.open_start : b.open_end])
                    and _locate(html, b.open_end, b.close_start, e.quote, e.plain)
                ),
                blk,
            )
        if _is_source(html[blk.open_start : blk.open_end]):
            found = _at_offsets(html, blk.open_end, blk.close_start, e.start - blk.start, e.end - blk.start)
            if found is not None:
                # a change's side marked into the source is taken in whole where the range opens or closes it
                found = _widen(html, *found)
                spans.setdefault(found, []).append(e.ann_id)
                if e.moved:
                    moved.add(found)
                placed = True
        elif not _is_math(html[blk.open_start : blk.open_end]):
            for a_, b_ in _locate(html, blk.open_end, blk.close_start, e.quote, e.plain, e.nth):
                spans.setdefault((a_, b_), []).append(e.ann_id)
                if e.moved:
                    moved.add((a_, b_))
                placed = True
        if not placed:
            block_level.setdefault(blk.open_start, []).append(e.ann_id)
    # Two comments on the same words are one mark carrying both ids, which is the shape the viewer already reads; two edits over one range would otherwise be applied one inside the other and emit the tag as text. A span that overlaps a kept one without matching it joins that mark rather than cutting it.
    kept: list[tuple[int, int, list[str], list[bool]]] = []
    for (a_, b_), ids in sorted(spans.items()):
        hit = next((k for k in kept if a_ < k[1] and k[0] < b_), None)
        if hit is None:
            kept.append((a_, b_, list(ids), [(a_, b_) in moved]))
        else:
            hit[2].extend(ids)
            hit[3].append((a_, b_) in moved)
    for a_, b_, ids, flags in kept:
        joined_ids = " ".join(dict.fromkeys(ids))
        kind = "annotation moved" if all(flags) else "annotation"
        edits.append((a_, b_, f'<mark class="{kind}" data-annotation="{joined_ids}">{html[a_:b_]}</mark>'))
    for open_start, ids in block_level.items():
        tag_end = html.index(">", open_start)
        open_tag = html[open_start:tag_end]
        joined = " ".join(ids)
        existing = re.search(r'data-annotation="([^"]*)"', open_tag)
        if existing:
            new_tag = (
                open_tag[: existing.start()]
                + f'data-annotation="{existing.group(1)} {joined}"'
                + open_tag[existing.end() :]
            )
        else:
            new_tag = open_tag + f' data-annotation="{joined}"'
        cls = re.search(r'class="([^"]*)"', new_tag)
        if cls:
            new_tag = new_tag[: cls.start()] + f'class="{cls.group(1)} annotation-block"' + new_tag[cls.end() :]
        else:
            new_tag += ' class="annotation-block"'
        edits.append((open_start, tag_end, new_tag))
    # after every other edit, so one at the same offset is applied first and the empty mark stands before it, and reversed, so two at one place stand in the order given; never inside a mark
    for at, ann_id in reversed(points):
        at = next((b_ for a_, b_, _, _f in kept if a_ < at < b_), at)
        edits.append((at, at, f'<mark class="annotation gone" data-annotation="{ann_id}"></mark>'))
    out = html
    for a, b, rep in sorted(edits, key=lambda x: x[0], reverse=True):
        out = out[:a] + rep + out[b:]
    return out


def _point(html: str, blk: _Block, e: MarkEntry) -> int:
    """Where a gone entry's empty mark stands in `blk`: beside the words it quotes, at its offset in a `pre.source`, else at the block's start.

    A displayed formula takes it before the block opens, since a tag inside TeX stops MathJax reading it.
    """
    open_tag = html[blk.open_start : blk.open_end]
    if _is_source(open_tag):
        at = e.start - blk.start
        found = _at_offsets(html, blk.open_end, blk.close_start, at - 1, at) if at > 0 else None
        return found[1] if found else blk.open_end
    if _is_math(open_tag):
        return blk.open_start
    ranges = _locate(html, blk.open_end, blk.close_start, e.quote) if e.quote else []
    if not ranges:
        return blk.open_end
    return ranges[0][0] if e.lead else ranges[-1][1]


def _norm_positions(text: str) -> tuple[str, list[int]]:
    out: list[str] = []
    idx: list[int] = []
    in_space = False
    for i, ch in enumerate(text):
        if ch.isspace():
            if not in_space and out:
                out.append(" ")
                idx.append(i)
            in_space = True
        else:
            out.append(ch)
            idx.append(i)
            in_space = False
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


_MATH_OPEN = re.compile(r'^<(span|div)\b[^>]*\bclass="[^"]*\bmath\b')
_ENTITY = re.compile(r"&(#\d+|#x[0-9a-fA-F]+|[A-Za-z]+);")
#: An element that carries the source of the command it draws (`convert._said`): a reference, a citation.
_SAID = re.compile(r'^<([A-Za-z][\w-]*)\b[^>]*\bdata-tex="([^"]*)"')


def _is_source(open_tag: str) -> bool:
    """A `pre.source`, whose text is exactly the span its `data-src` names (`sourceview`)."""
    return open_tag.startswith("<pre") and bool(re.search(r'class="[^"]*\bsource\b', open_tag))


def _at_offsets(html: str, a: int, b: int, start: int, end: int) -> tuple[int, int] | None:
    """Where the characters `start` to `end` of the text in html[a:b] stand, entities read as the characters they are and tags as none; None when they are not all there."""
    if start < 0 or end <= start:
        return None
    count = 0
    lo = hi = None
    i = a
    while i < b:
        if html[i] == "<":
            # a tag marked into the source (a change's side) is no character of it
            i = html.index(">", i) + 1
            continue
        if count == start and lo is None:
            lo = i
        m = _ENTITY.match(html, i)
        i = m.end() if m else i + 1
        count += 1
        if count == end:
            hi = i
            break
    return (lo, hi) if lo is not None and hi is not None else None


def _is_math(open_tag: str) -> bool:
    return bool(_MATH_OPEN.match(open_tag))


def _is_paragraph(open_tag: str) -> bool:
    """A `div.paragraph`, a paragraph holding a display, which takes marks as a `p` does."""
    return bool(re.match(r'<div\b[^>]*\bclass="[^"]*\bparagraph\b', open_tag))


def _units(html: str, a: int, b: int, plain: bool = False) -> list[tuple[int, int, str, bool]]:
    """The block's content between `a` and `b` as (start, end, projected text, atomic): text runs, and each math element whole; with `plain`, a formula as its TeX between dollars, unprojected."""
    out: list[tuple[int, int, str, bool]] = []
    pos = a
    said_at: str | None = None
    while pos < b:
        if html.startswith("<", pos):
            end = html.index(">", pos) + 1
            tag = html[pos:end]
            said = _SAID.match(tag)
            if said and not _is_math(tag):
                # a reference or a citation reads as the command the quote was copied from, not as the number the reader sees;
                # a command drawn as several elements shares its `data-at`, and is read once
                close = _close_of(html, end, b, said.group(1))
                stop = html.index(">", close) + 1
                at = (re.search(r'\bdata-at="([^"]*)"', tag) or [None, None])[1]
                text = "" if at is not None and at == said_at else project(htmllib.unescape(said.group(2)))[0]
                said_at = at
                out.append((pos, stop, text, True))
                pos = stop
                continue
            if _is_math(tag):
                name = _MATH_OPEN.match(tag).group(1)  # type: ignore[union-attr]
                close = _close_of(html, end, b, name)
                inner = re.sub(r"<[^>]+>", "", html[end:close])
                tex = htmllib.unescape(inner).strip()
                display = name == "div" or tex.startswith("\\[")
                if tex[:2] in ("\\(", "\\["):
                    tex = tex[2:]
                if tex[-2:] in ("\\)", "\\]"):
                    tex = tex[:-2]
                tex = tex.strip()
                d = "$$" if display else "$"
                stop = html.index(">", close) + 1
                out.append((pos, stop, f"{d}{tex}{d}" if plain else project(f"{d}{tex}{d}")[0], True))
                pos = stop
            else:
                pos = end
            continue
        nxt = html.find("<", pos, b)
        nxt = b if nxt < 0 else nxt
        out.append((pos, nxt, html[pos:nxt], False))
        pos = nxt
    return out


def _close_of(html: str, start: int, limit: int, name: str) -> int:
    """Where the element opened just before `start` closes: the offset of its closing tag."""
    depth = 1
    for m in re.finditer(rf"<(/?){name}\b[^>]*>", html[start:limit]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return start + m.start()
    return limit


def _locate(html: str, a: int, b: int, quote: str, plain: bool = False, nth: int = 0) -> list[tuple[int, int]]:
    """Where `quote` falls in html[a:b], as the ranges to wrap: one range when it is balanced markup, else one per run of text or formula. With `plain` the quote is the page's words already, compared as they are; `nth` takes that occurrence of it, from 0, the last there is where there are fewer."""
    target = _norm(quote if plain else project(quote)[0])
    if not target:
        return []
    chars: list[str] = []
    where: list[tuple[int, int]] = []
    units = _units(html, a, b, plain)
    for u0, u1, text, atomic in units:
        if atomic:
            for ch in text:
                chars.append(ch)
                where.append((u0, u1))
            continue
        i = 0
        while i < len(text):
            m = _ENTITY.match(text, i)
            if m:
                chars.append(htmllib.unescape(m.group(0)))
                where.append((u0 + i, u0 + m.end()))
                i = m.end()
            else:
                chars.append(text[i])
                where.append((u0 + i, u0 + i + 1))
                i += 1
    flat, idx = _norm_positions("".join(chars))
    k = flat.find(target)
    if k < 0:
        return []
    for _ in range(nth):
        later = flat.find(target, k + 1)
        if later < 0:
            break
        k = later
    lo = where[idx[k]][0]
    hi = where[idx[k + len(target) - 1]][1]
    lo, hi = _widen(html, lo, hi)
    if _balanced(html[lo:hi]):
        return [(lo, hi)]
    return [(max(lo, u0), min(hi, u1)) for u0, u1, text, _ in units if u0 < hi and lo < u1 and text.strip()]


def _widen(html: str, lo: int, hi: int) -> tuple[int, int]:
    """Take in the tags at either edge that the range opens or closes, so `open</em>` becomes `<em>open</em>` inside the mark."""
    while True:
        opened, stray = _imbalance(html[lo:hi])
        if opened and (m := re.match(r"</[^>]+>", html[hi:])):
            hi += m.end()
        elif stray and (m := re.search(r"<[^/!][^>]*>$", html[:lo])):
            lo = m.start()
        else:
            return lo, hi


def _imbalance(s: str) -> tuple[int, int]:
    """(elements opened and not closed, closes with no open) within `s`."""
    depth = stray = 0
    for m in re.finditer(r"<(/?)([A-Za-z][\w-]*)[^>]*?(/?)>", s):
        if m.group(1):
            if depth:
                depth -= 1
            else:
                stray += 1
        elif not m.group(3) and m.group(2).lower() not in _Index.VOID:
            depth += 1
    return depth, stray


def _balanced(s: str) -> bool:
    return _imbalance(s) == (0, 0)
