"""`loom build`: scan, read records, read numbering, render, write the manifest, publish.

Rendering is cached by an input hash per fragment (`_input_hash`): a node's is its own text, the numbers and references it shows and the preamble it is read under, never where it stands, so a build after a one-line edit re-renders that node and its masters and moves the offsets of the blocks after it (`_moved`). The hash carries loom's version, and in a checkout — whose version does not move between edits — a fingerprint of loom's own code, so changing the converter does not leave yesterday's HTML on disk. `--force` renders everything regardless.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

from loom import own
from loom.history.ledger import load_history
from loom.lifetimes import BuildIndex, in_cache, read_index, rendering, write_index
from loom.paths import (
    BLOCK_PREVIEWS,
    BLOCKS,
    BUILD_INDEX,
    SITE,
    SITE_SVG,
    SNIPPETS,
    document_build,
    document_name,
)
from loom.records.lastseen import freeze_moved
from loom.records.store import Records
from loom.render.attach import ATTACH, Attaching
from loom.render.canon import CanonRenderer, canon_fragment_path, load_canon
from loom.render.fragments import FragmentRenderer, RenderPlan
from loom.render.keys import aux_bytes, code_hash
from loom.render.manifest import build_manifest
from loom.render.marks import MarkEntry, place_marks
from loom.render.publish import publish
from loom.render.uses import noting
from loom.render.versions import Gone, attach_versions, gone_annotations, gone_marks
from loom.scan.memo import forget, reading
from loom.scan.model import Diagnostic
from loom.scan.nodes import NodeRec
from loom.scan.quilt import Quilt
from loom.scan.scan import ScanResult, scan
from loom.tex.aux import AuxNumber, read_cite_labels, read_numbers
from loom.version import __version__


@dataclass
class BuildReport:
    result: ScanResult
    manifest: dict[str, Any]
    rendered: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    #: The fragments whose words stood still while their offsets moved, written again with the offsets as they stand (`_moved`), not rendered.
    moved: list[str] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    #: The digest of the index this build wrote (`lifetimes.write_index`): a sweep after it sweeps the cache only while that index is the one on disk.
    index: str = ""

    def kept(self) -> BuildReport:
        """This report without its manifest, which is on disk once published: what a server holds between builds, where a large quilt's manifest runs to tens of megabytes as objects."""
        return replace(self, manifest={})


def _write_source(result: ScanResult, fragments: dict[str, str], files: dict[str, Any]) -> None:
    """One file per key holding its own LaTeX, for the viewer's verbatim toggle (specs/manifest.md §1).

    Beside the manifest rather than inside it: the manifest is loaded whole on every poll and already runs to hundreds of kilobytes, while source is wanted one key at a time and only when a reader asks to see it.
    """
    from loom.tex.bundle import region_text

    for key, n in result.nodes.items():
        if n.kind not in ("environment", "section") and not (n.kind == "proof" and n.id):
            continue
        try:
            text = region_text(result, key)
        except (KeyError, IndexError):
            continue
        rel = f"source/{quote(key, safe='')}.tex"
        fragments[f"source:{key}"] = rel
        files[rel] = text


def fragment_path(result: ScanResult, key: str) -> str:
    n = result.nodes[key]
    if n.kind == "master":
        return f"fragments/masters/{document_name(key)}.html"
    if n.id:
        return f"fragments/nodes/{n.id}.html"
    from urllib.parse import quote

    return f"fragments/keys/{quote(key, safe='')}.html"


#: An argument as a command takes it, `{...}` or `[...]`, holding no group of its own: where a label or a citation key a block names stands, whichever command names it, a macro of the preamble's included.
_ARGS = re.compile(r"[{\[]([^{}\[\]]*)[}\]]")


@dataclass
class _Keying:
    """What every fragment's key reads that one build shares: the numbering, each document's preamble and each file's text hashed once, the citations by key and by file, and each page's digest and edited lines.

    `aux` is `keys.aux_bytes` over `numbers` and `cite_labels`, which a master's key hashes whole.
    """

    numbers: dict[str, dict[str, AuxNumber]] = field(default_factory=dict)
    cite_labels: dict[str, dict[str, str]] = field(default_factory=dict)
    aux: bytes = b""
    equations: set[str] = field(default_factory=set)
    pages: dict[str, Any] = field(default_factory=dict)
    texts: dict[str, str] = field(default_factory=dict)
    preambles: dict[str, str] = field(default_factory=dict)
    cites: dict[str, list[Any]] | None = None
    targets: dict[str, list[tuple[str, str]]] | None = None
    lines: dict[str, list[int]] = field(default_factory=dict)
    blank: dict[str, list[bool]] = field(default_factory=dict)

    def file_hash(self, result: ScanResult, f: str) -> str:
        """`f`'s text with what each citation in it reaches (a stub made since, or a node digested, changes a citation's `data-target` though the text has not)."""
        if f not in self.texts:
            reached = sorted((c.offset, c.citekey, c.postnote or "", c.target or "") for c in self.in_file(result, f))
            self.texts[f] = hashlib.sha256(
                result.files[f].text.encode("utf-8", errors="replace") + repr(reached).encode()
            ).hexdigest()
        return self.texts[f]

    def in_file(self, result: ScanResult, f: str) -> list[Any]:
        if self.cites is None:
            self.cites = {}
            for c in result.edges.cites:
                self.cites.setdefault(c.file, []).append(c)
        return self.cites.get(f, [])

    def reached(self, result: ScanResult, citekey: str) -> list[tuple[str, str]]:
        """What each citation of `citekey` anywhere reaches, by its postnote: a block's citation takes the first target any citation with its key and note has (`FragmentRenderer.cite_target`)."""
        if self.targets is None:
            self.targets = {}
            for c in result.edges.cites:
                if c.target:
                    self.targets.setdefault(c.citekey, []).append((c.postnote or "", c.target))
        return self.targets.get(citekey, [])

    def preamble(self, result: ScanResult, master: str | None) -> str:
        """The preamble a text of `master`'s is read under, as written and as its closure gathers it from local files; for no document, the quilt's theorems."""
        key = master or ""
        if key not in self.preambles:
            h = hashlib.sha256()
            src = result.files.get(master) if master else None
            if master is None or src is None:
                h.update(repr(sorted((env, getattr(t, "name", env)) for env, t in result.taxa.items())).encode())
            else:
                begin = _BEGIN_DOCUMENT.search(src.clean)
                h.update(src.text[: begin.start() if begin else len(src.text)].encode("utf-8", errors="replace"))
                closure = result.closures.get(master)
                if closure is not None:
                    h.update(closure.raw_text().encode("utf-8", errors="replace"))
            self.preambles[key] = h.hexdigest()
        return self.preambles[key]

    def span(self, result: ScanResult, f: str, a: int, b: int) -> tuple[int, int]:
        """The lines `[a, b)` of `f` stand on, widened over the blank and comment lines either side to the line beyond them: a block made again on a page made before a save is set after the last block before it (`fromhtml._set_in`), and TeX dates a heading by a line or two before it, so a block made again there may land in this fragment."""
        if f not in self.lines:
            text = result.files[f].text
            self.lines[f] = [m.start() for m in re.finditer("\n", text)]
            self.blank[f] = [not line.strip() or line.lstrip().startswith("%") for line in text.split("\n")]
        blank = self.blank[f]
        first, last = bisect_left(self.lines[f], a) + 1, bisect_left(self.lines[f], b) + 1
        while first > 1 and blank[first - 2]:
            first -= 1
        while last < len(blank) and blank[last]:
            last += 1
        return max(1, first - 1), min(len(blank), last + 1)


_BEGIN_DOCUMENT = re.compile(r"\\begin\s*\{document\}")


def _regions(result: ScanResult, n: NodeRec) -> list[tuple[str, int, int]]:
    """The stretches of source a node's fragment is made of, each `(file, start, end)`: its own text, a statement's proofs, which its fragment holds, and whole every other file its text runs through or its children stand in."""
    out = [(n.file, n.start, n.end)]
    if n.kind == "environment":
        for p in n.proofs:
            pn = result.nodes.get(p)
            if pn is not None and pn.file in result.files:
                out.append((pn.file, pn.start, pn.end))
    others: set[str] = set()
    for master, (a, b) in n.exp_ranges.items():
        expansion = result.expansions.get(master)
        if expansion is not None:
            others.update(seg.file for seg in expansion.segments if seg.exp_start < b and seg.exp_end > a)
    todo = list(n.claimants)
    while todo:
        child = result.nodes.get(todo.pop())
        if child is not None:
            others.add(child.file)
            todo.extend(child.claimants)
    out += [(f, 0, len(result.files[f].text)) for f in sorted(others - {r[0] for r in out}) if f in result.files]
    return out


def _input_hash(
    result: ScanResult, key: str, keying: _Keying | None = None, reach: list[list[str]] | None = None
) -> tuple[str, list[tuple[str, int, int]]]:
    """The cache key of a node or master fragment, and the regions of source whose places its offsets name: its own (`_regions`) and those its last rendering reached into (`reach`, `_extents`); none for a master.

    A master's key is loom's version and code, the text of every file it reaches, what each of its citations reaches in the library (`library.citations`), the numbering (`keys.aux_bytes`) and its page's digest. A node's is what its fragment says apart from where it stands: loom's version and code, the node as the scan reads it, its regions' text and their citations, the preamble of each document reaching it, the numbers, labels and citation labels its text names, and for each document reaching it the digest of its page as TeX made it and which of its lines, or the lines beside them, changed since (`_Keying.span`); so a save makes again only the blocks whose own text, a number or reference they show, or the preamble changed, and moves the offsets of the rest (`_moved`).
    """
    keying = keying or _Keying()
    n = result.nodes[key]
    h = hashlib.sha256()
    h.update(__version__.encode())
    h.update(code_hash().encode())
    if n.kind in ("master", "file"):
        files = {n.file}
        for exp in result.expansions.values():
            if exp.master == key:
                files |= set(exp.reached)
        for ck in n.claimants:
            files.add(result.nodes[ck].file)
        for f in sorted(files):
            h.update(f.encode())
            h.update(keying.file_hash(result, f).encode())
        h.update(keying.aux)
        page = keying.pages.get(key)
        h.update(f"{key}:{page.digest if page is not None else '-'}".encode())
        return h.hexdigest(), []
    from loom.scan.owntext import own_text

    regions = _regions(result, n) + _extents(result, reach or [])
    h.update(
        repr(
            (key, n.kind, n.id, n.env, n.taxon, n.style, n.level, n.title, n.labels, n.of, n.reached_by, n.external)
        ).encode()
    )
    h.update(own_text(result, n).encode("utf-8", errors="replace"))
    names = {n.id or "", *n.labels}
    for f, a, b in regions:
        text = result.files[f].text[a:b]
        h.update(f"{f}|{b - a}|".encode())
        h.update(text.encode("utf-8", errors="replace"))
        names.update(t.strip() for m in _ARGS.finditer(text) for t in m[1].split(","))
        cites = sorted(
            (c.offset - a, c.citekey, c.postnote or "", c.target or "")
            for c in keying.in_file(result, f)
            if a <= c.offset < b
        )
        h.update(repr(cites).encode())
    names.discard("")
    labels = result.assembly.labels
    for name in sorted(names):
        said = [f"{m}={keying.numbers[m][name].number}" for m in sorted(keying.numbers) if name in keying.numbers[m]]
        said += [
            f"{m}~{keying.cite_labels[m][name]}" for m in sorted(keying.cite_labels) if name in keying.cite_labels[m]
        ]
        target = labels.get(name)
        if said or target is not None or keying.reached(result, name):
            h.update(repr((name, said, target, target in keying.equations, keying.reached(result, name))).encode())
    for m in n.reached_by or [result.default_master or ""]:
        h.update(keying.preamble(result, m or None).encode())
    for m in n.reached_by:
        page = keying.pages.get(m)
        h.update(f"{m}:{page.digest if page is not None else '-'}".encode())
        if page is None:
            continue
        # a page made before a file last changed has the lines changed since made again as snippets (`DocumentHtml._remake`)
        for f, a, b in regions:
            if not page.edited.get(f):
                continue
            first, last = keying.span(result, f, a, b)
            touched = [
                (max(x, first) - first, min(y, last) - first) for x, y in page.edited[f] if x <= last and first <= y
            ]
            if touched:
                h.update(repr(touched).encode())
    return h.hexdigest(), regions


#: A tag of a fragment as `fromhtml.html_of` writes it, its attribute values escaped.
_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)([^>]*)>")
_VOID = frozenset({"br", "hr", "img", "input", "meta", "link", "wbr", "col", "area", "source"})
#: The offsets a tag carries: a block's `data-src`, a command's `data-at`, and a reference's `id`, `cite-FILE-OFFSET-TARGET`.
_PLACED = re.compile(r'\b(?:data-src="([^"]*):(\d+):(\d+)"|data-at="(\d+)"|id="cite-([^"]*)")')

#: A place a fragment carries: its file (None for a `data-at` outside every block), and the stretch, a point for a command.
Place = tuple[str | None, int, int]


def _places(
    html: str, change: Callable[[str | None, re.Match[str]], str | None] | None = None
) -> tuple[list[Place], str]:
    """Every offset `html` carries, each `data-at` read in the file of the block round it; and `html` with each offset `change` rewrote (None leaves it)."""
    out: list[Place] = []
    pieces: list[str] = []
    files: list[str | None] = []
    pos = 0
    for tag in _TAG.finditer(html):
        if tag[1]:
            if files:
                files.pop()
            continue
        file = files[-1] if files else None
        own = re.search(r'\bdata-src="([^"]*):\d+:\d+"', tag[3])
        if own is not None:
            file = own[1]
        for m in _PLACED.finditer(tag[3]):
            if m[1] is not None:
                out.append((m[1], int(m[2]), int(m[3])))
            elif m[4] is not None:
                out.append((file, int(m[4]), int(m[4])))
            if change is not None and (said := change(file, m)) is not None:
                at = tag.start(3) + m.start()
                pieces.append(html[pos:at] + said)
                pos = tag.start(3) + m.end()
        if not tag[3].rstrip().endswith("/") and tag[2].lower() not in _VOID:
            files.append(file)
    pieces.append(html[pos:])
    return out, "".join(pieces)


def _moved(html: str, was: list[tuple[str, int, int]], now: list[tuple[str, int, int]]) -> str | None:
    """`html`, a fragment made from regions standing at `was`, with each offset it carries moved to where the same regions stand `now`; None where one lies in no region, or in two that moved apart.

    `was` and `now` hold the same regions in order, each the same length in both, as equal keys (`_input_hash`) guarantee.
    """
    if [(f, b - a) for f, a, b in was] != [(f, b - a) for f, a, b in now]:
        return None
    shifts = [(f, a, b, c - a) for (f, a, b), (_g, c, _d) in zip(was, now, strict=True)]

    def by(f: str | None, *at: int) -> int | None:
        found = {d for g, a, b, d in shifts if (f is None or g == f) and all(a <= x <= b for x in at)}
        return found.pop() if len(found) == 1 else None

    failed = False

    def one(file: str | None, m: re.Match[str]) -> str | None:
        nonlocal failed
        if m[1] is not None:
            d = by(m[1], int(m[2]), int(m[3]))
            if d is None:
                failed = True
                return None
            return f'data-src="{m[1]}:{int(m[2]) + d}:{int(m[3]) + d}"'
        if m[4] is not None:
            d = by(file, int(m[4]))
            if d is None:
                failed = True
                return None
            return f'data-at="{int(m[4]) + d}"'
        from loom.render.markup import slug

        for g, _a, _b, _d in shifts:
            head = f"{slug(g)}-"
            rest = m[5][len(head) :] if m[5].startswith(head) else ""
            at = re.match(r"(\d+)-", rest)
            if at is not None and (file is None or file == g) and (d := by(g, int(at[1]))) is not None:
                return f'id="cite-{head}{int(at[1]) + d}{rest[at.end(1) :]}"'
        failed = True
        return None

    _, out = _places(html, one)
    return None if failed else out


def _reach(result: ScanResult, n: NodeRec, html: str) -> list[list[str]]:
    """Where a fragment holds text outside its node's own regions (`_regions`), as `[file, from, to]`, each end the key of the node it begins at, '' for the file's own: a section TeX's page runs on past a heading whose words it set otherwise, into an `appendix`, or over footnotes TeX prints at the page's end; a command matched after its block's end.

    Each place is widened to the nodes round it and places whose stretches meet are one; kept beside the fragment's key, so the next build's key takes that text in (`_extents`).
    """
    own = _regions(result, n)
    outside: dict[str, list[tuple[int, int]]] = {}
    for f, a, b in _places(html)[0]:
        if f is not None and f in result.files and not any(g == f and x <= a and b <= y for g, x, y in own):
            outside.setdefault(f, []).append((a, b))
    reach = []
    for f, places in sorted(outside.items()):
        starts = sorted((m.start, k) for k, m in result.nodes.items() if m.file == f and m.kind != "master")
        at = [x for x, _k in starts]
        spans: list[list[int]] = []
        for a, b in sorted(places):
            lo, hi = bisect_right(at, a) - 1, bisect_left(at, max(b, a + 1))
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], hi)
            else:
                spans.append([lo, hi])
        reach += [[f, starts[lo][1] if lo >= 0 else "", starts[hi][1] if hi < len(starts) else ""] for lo, hi in spans]
    return reach


def _extents(result: ScanResult, reach: list[list[str]]) -> list[tuple[str, int, int]]:
    """The stretches a fragment's reach (`_reach`) names, as the scan places them now: from the start of its first node, or the file's, to the start of its last, or the file's end."""
    out = []
    for f, lo, hi in reach:
        if f not in result.files:
            continue
        a = result.nodes[lo].start if lo in result.nodes and result.nodes[lo].file == f else 0
        b = result.nodes[hi].start if hi in result.nodes and result.nodes[hi].file == f else len(result.files[f].text)
        out.append((f, a, max(a, b)))
    return out


def _canon_hash(doc, root: Path) -> str:  # type: ignore[no-untyped-def]
    """The cache key of a landmark's fragment: loom's version and code, the landmark's text, its closure's, and the `.aux` and `.bbl` it reads, its own or its live document's."""
    h = hashlib.sha256()
    h.update(__version__.encode())
    h.update(code_hash().encode())
    h.update(doc.path.encode())
    h.update(doc.src.text.encode("utf-8", errors="replace"))
    h.update(doc.closure.raw_text().encode("utf-8", errors="replace"))
    for path in filter(None, (doc.path, doc.live)):
        out = root / document_build(path)
        for p in sorted([*out.glob("*.aux"), *out.glob("*.bbl")]):
            h.update(p.read_bytes())
    return h.hexdigest()


def _marks_hash(
    marks: dict[str, list[MarkEntry]], key: str, result: ScanResult, regions: list[tuple[str, int, int]] | None = None
) -> str:
    """What a fragment's marks add to its key: each mark's place counted from the start of the region holding it (`_regions`), so a fragment that only moved keeps its key."""
    n = result.nodes[key]
    keys = [key] if n.kind != "master" else [k for k, node in result.nodes.items() if key in node.reached_by]
    h = hashlib.sha256()
    for k in sorted(keys):
        for m in marks.get(k, []):
            base = next((a for f, a, b in regions or () if f == m.file and a <= m.start and m.end <= b), 0)
            h.update(
                f"{m.ann_id}|{m.start - base}|{m.end - base}|{m.in_doc or ''}|{m.gone}|{m.lead}|{m.quote if m.gone else ''}".encode()
            )
    return h.hexdigest()[:16]


def _marks_by_node(result: ScanResult, records: Records, gone: list[Gone] | None = None) -> dict[str, list[MarkEntry]]:
    """Mark entries grouped by the node whose fragment shows them: a proof's marks under its statement, and on the proof's own page.

    A comment on an equation with no quote (a box drawn round it) marks the display itself, found by the offset of its label. An annotation whose words are gone marks where they were with an empty mark (`versions.gone_marks`), from `gone` when the caller has it.
    """
    out: dict[str, list[MarkEntry]] = gone_marks(gone_annotations(result, records) if gone is None else gone)
    for res in records.resolved(result):
        # a note whose version is gone is not pinned to the text that replaced it; it is counted beside its key instead
        if not res.recorded:
            continue
        a = res.annotation
        region = result.assembly.regions.get(res.target)
        if res.span is None and a.selector is None and region is not None and a.in_reply_to is None:
            host = result.nodes.get(region.container)
            if host is not None:
                entry = MarkEntry(a.id, "", region.file, region.offset, region.offset, res.in_doc)
                owner = host.of if host.kind == "proof" and host.of else host.key
                out.setdefault(owner, []).append(entry)
                if owner != host.key:
                    out.setdefault(host.key, []).append(entry)
            continue
        if res.span is None:
            continue
        n = result.nodes.get(res.target)
        if n is None:
            n = result.nodes.get(region.container) if region else None
        if n is None:
            continue
        own, pieces = Records.own_pieces(result, n)
        if res.span[0] == res.span[1]:
            # a point where its words were removed, carried there by a kept change: drawn as the empty mark a gone annotation's place is
            from loom.render.versions import _beside, _file_point

            at = _file_point(pieces, res.span[0])
            if at is None:
                continue
            words, lead = _beside(own, res.span[0])
            entry = MarkEntry(a.id, words, n.file, at, at, res.in_doc, gone=True, lead=lead)
        else:
            span = Records.to_file_span(pieces, res.span)
            if span is None:
                continue
            # `in` as the history's moves leave it, so a note read in a document is drawn in whatever that document became
            entry = MarkEntry(a.id, a.selector.exact if a.selector else "", n.file, span[0], span[1], res.in_doc)
        owner = n.of if n.kind == "proof" and n.of else n.key
        out.setdefault(owner, []).append(entry)
        # a labelled proof has a page of its own too, and its marks belong on it as well as under its statement
        if owner != n.key:
            out.setdefault(n.key, []).append(entry)
    return out


def _marks_by_file(result: ScanResult, records: Records) -> dict[str, list[MarkEntry]]:
    """Mark entries for the annotations on Markdown files, by path: each on its words' place in the file, placed by the blocks' `data-src`, which give the words as the page prints them and which occurrence of them it is (`files.attach_files`)."""
    from loom.records.mdtext import is_markdown, printed, text_of

    out: dict[str, list[MarkEntry]] = {}
    texts: dict[str, str | None] = {}
    for res in records.resolved(result):
        a = res.annotation
        if res.span is None or not res.recorded or a.target_key in result.nodes or not is_markdown(a.target_key):
            continue
        text = texts.setdefault(a.target_key, text_of(result.quilt.root, a.target_key))
        if text is None:
            continue
        lo, hi = res.span
        out.setdefault(a.target_key, []).append(
            MarkEntry(a.id, printed(text[lo:hi])[0], a.target_key, lo, hi, plain=True)
        )
    return out


def _write_transcripts(root: Path, files: dict[str, str | bytes]) -> set[str]:
    """Every session's transcript as pages under `transcripts/<id>/<n>.json`, so a viewer with no publisher running still reads the chat; returns the pages of sessions nobody wrote in since this process last published them, which are on disk as they should be, for `publish` to keep.

    Out of the manifest, which every viewer polls: a long conversation would make every poll pay for it.
    """
    from loom.mailbox import inbox_path, pages
    from loom.sessions import sessions

    kept: set[str] = set()
    for sid in sessions(root):
        inbox = inbox_path(root, sid)
        try:
            stamp: tuple[int, int] | None = (inbox.stat().st_mtime_ns, inbox.stat().st_size)
        except OSError:
            stamp = None
        known = _TRANSCRIPTS.get(inbox)
        if stamp is not None and known is not None and known[0] == stamp:
            if all((root / SITE / rel).is_file() for rel in known[1]):
                kept.update(known[1])
                continue
        made = {
            f"transcripts/{sid}/{n}.json": json.dumps(page, ensure_ascii=False, indent=1, sort_keys=True)
            for n, page in pages(root, sid).items()
        }
        if stamp is not None:
            _TRANSCRIPTS[inbox] = (stamp, frozenset(made))
        files.update(made)
    return kept


#: Each session's transcript pages as last published, by its inbox's modification time and size: a session nobody wrote in since is neither rendered nor held again by a server that rebuilds on every change.
_TRANSCRIPTS: dict[Path, tuple[tuple[int, int], frozenset[str]]] = {}


#: The fragments' input hashes and regions for the last scan built from, by key and the reach each was hashed with, what else they were hashed with (the numbering, each page's digest and edited lines), and what the hashing shared; a build from the same scan (`reuse`) reads them rather than hashing every file again.
_INPUT_HASHES: tuple[
    ScanResult | None, bytes, dict[tuple[str, str], tuple[str, list[tuple[str, int, int]]]], _Keying
] = (
    None,
    b"",
    {},
    _Keying(),
)


def build(
    quilt: Quilt,
    keys: list[str] | None = None,
    records: Records | None = None,
    force: bool = False,
    reuse: ScanResult | None = None,
    progress: Callable[[str, str, int, int | None], None] | None = None,
    tex: bool = True,
    early: Callable[[], None] | None = None,
) -> BuildReport:
    """Scan, read the records, render what changed and publish the build directory.

    Parameters
    ----------
    quilt : Quilt
        The quilt to build.
    keys : list of str, optional
        Render only these keys, their proofs and the documents reaching them; default every fragment.
    records : Records, optional
        Records already read; default read here.
    force : bool, default False
        Render every fragment again, and retry every figure that failed before.
    reuse : ScanResult, optional
        A scan of this quilt to build from instead of scanning again. Only a caller that knows no scan input changed passes one: `loom serve`, after a change to records alone or a version kept, whose landmark is read again here.
    progress : callable, optional
        Told `(stage, item, n, total)` as the build moves: `scanning`, `rendering` once per fragment with its place in the count, `recording`, `publishing`; what a caller shows as progress (T6).
    tex : bool, default True
        Whether TeX may run for text no compile makes (snippets, pictures); without it that text comes from the cache or shows as its source.
    early : callable, optional
        Given, a build that rendered any fragment publishes once before the section drafts' saved context and Review's previews are made, its manifest marked `preparing` and those previews' files left out, then calls this; the whole publication follows as usual. Default: one publication.

    Returns
    -------
    BuildReport
        The scan, the manifest, and what was rendered and skipped.

    Notes
    -----
    The scan, the records, the history and the landmarks are read holding the door's lock (`writes.held`, which settles what a crash left first), so they show each act whole or not at all; it is let go before anything is rendered, so an act, in this process or another, waits at most for that reading. What the attaching reads of loom's own logs afterwards may already show an act that landed since, which the next build publishes whole.

    A build is one `memo.reading`, so what the scan and the rendering after it derive from a file's text is kept for the next build while the file is unchanged, and let go once it has changed. A build from `reuse` reads no file of the quilt's and keeps what the last build derived, letting go only what it made itself. Every memo is emptied first when the index on disk is not the one this process last wrote: another process has built the quilt since, and a forced build there made again what the memos stand in for.
    """
    if quilt.root in _INDEXED and _index_stamp(quilt.root) != _INDEXED[quilt.root]:
        # another process built this quilt since this one last did, a `--force` in a terminal among them: what it made again is not what this process remembers
        forget()
    # held while it writes what a build makes, so a sweep in another process leaves that alone meanwhile
    with rendering(quilt.root), reading(keep=reuse is not None, build=True), noting() as beside:
        return _build(quilt, keys, records, force, reuse, progress, tex, early, beside)


#: The build's index as this process last wrote it, by quilt: its inode, modification time and size. One that differs was written by a build in another process, or is gone.
_INDEXED: dict[Path, tuple[int, int, int] | None] = {}


def _index_stamp(root: Path) -> tuple[int, int, int] | None:
    """The build index's inode, modification time and size as it is on disk; None when there is none."""
    try:
        st = (root / BUILD_INDEX).stat()
    except OSError:
        return None
    return st.st_ino, st.st_mtime_ns, st.st_size


def _build(
    quilt: Quilt,
    keys: list[str] | None,
    records: Records | None,
    force: bool,
    reuse: ScanResult | None,
    progress: Callable[[str, str, int, int | None], None] | None,
    tex: bool,
    early: Callable[[], None] | None,
    beside: set[str],
) -> BuildReport:
    root = quilt.root
    build_dir = root / SITE
    cache_dir = root / BLOCKS

    def told(stage: str, item: str = "", n: int = 0, total: int | None = None) -> None:
        if progress is not None:
            progress(stage, item, n, total)

    told("scanning")
    from loom.library.gather import gather
    from loom.library.stubs import make as make_stubs
    from loom.writes import held as door

    # what an act writes is read under the door's lock, so the build sees each act whole or not at all; the lock goes before any rendering, so an act waits for this reading and never for TeX
    with door(root, quilt.history_dir):
        result = reuse if reuse is not None else scan(quilt)
        if reuse is not None:
            from loom.scan.scan import landmark_documents

            # a version kept since (a keep's, a recorded one) adds a landmark and nothing else the scan reads
            result.canon_files = landmark_documents(quilt)
        # the references the drafts' entries want and the stubs their citations want, made before any fragment is drawn, so each citation's target is what this build publishes
        gathered = gather(result)
        make_stubs(result)
        records = records or Records(root, quilt.history_dir)
        # the one moment loom can still see both the text an annotation was written against and the text that replaced it
        freeze_moved(result, records.records)
        history = load_history(quilt.history_dir)
        canon_docs = load_canon(quilt, result, history)
        # the person's look, carried to a new name or brought to the `[agents] deny` list in force, is written here if at all, so no act's look is written over by what the attaching reads later
        from loom.looks import read_look
        from loom.pending import reviewer

        if who := reviewer(result):
            read_look(root, who)
    gone = gone_annotations(result, records)
    marks = _marks_by_node(result, records, gone)
    numbers = {m: read_numbers(root, m) for m in result.masters}
    cite_labels = {m: read_cite_labels(root, m) for m in result.masters}
    from loom.render.fromhtml import page_for

    # each document's page as TeX made it, where one is current with its sources; the rest show as their source
    pages = {m: page_for(result, m) for m in result.masters}
    plan = RenderPlan(
        result=result,
        numbers=numbers,
        cite_labels=cite_labels,
        cache=cache_dir,
        svg_out=root / SITE_SVG,
        pages=pages,
        tex=tex,
    )
    if force:
        # a text TeX refused may have been refused for the machine's sake, a package since installed; --force tries each once more, and nothing this process remembers stands in for it
        for failed in [*(root / SNIPPETS).glob("*.failed"), *(root / BLOCK_PREVIEWS).glob("*.html")]:
            own.unlink(failed, root=root)
        forget()
    renderer = FragmentRenderer(plan)
    before = read_index(root)
    # each fragment's input hash, and what it was made from, as the last build left them; a fragment rendered here replaces both, and `force` only stops a wanted one being skipped as unchanged, so a forced build of some keys leaves the rest as they were
    index: dict[str, str] = dict(before.fragments)
    uses: dict[str, list[str]] = dict(before.uses)
    fragments: dict[str, str] = {}
    files: dict[str, str | bytes] = {}
    report = BuildReport(result=result, manifest={})
    wanted: set[str] | None = None
    if keys:
        wanted = set()
        for k in keys:
            n = result.nodes.get(k)
            if n is None:
                continue
            wanted.add(k)
            wanted |= set(n.proofs)
            wanted |= set(n.reached_by)
    targets: list[tuple[str, str]] = []
    for key, n in result.nodes.items():
        if n.kind in ("environment", "section") or (n.kind == "proof" and n.id):
            targets.append((key, "node"))
        elif n.kind == "master":
            targets.append((key, "master"))

    def render_one(key: str, kind: str) -> str:
        # a mark that names a document is drawn in that document and nowhere else (plan 0.15, decision 9)
        if kind == "node":
            return place_marks(renderer.node_fragment(key), [m for m in marks.get(key, []) if m.in_doc is None])
        return place_marks(
            renderer.master_fragment(key),
            [m for k, ms in marks.items() for m in ms if key in result.nodes[k].reached_by and m.in_doc in (None, key)],
        )

    jobs: list[tuple[str, str, str, str]] = []
    # the regions each node rendered here was keyed over, written beside its key with where its text reached
    placing: dict[str, list[tuple[str, int, int]]] = {}
    aux = aux_bytes(numbers, cite_labels)
    seen = (
        aux + repr(sorted((m, p.digest, sorted(p.edited.items())) for m, p in pages.items() if p is not None)).encode()
    )
    global _INPUT_HASHES
    if _INPUT_HASHES[0] is not result or _INPUT_HASHES[1] != seen:
        keying = _Keying(numbers, cite_labels, aux, renderer.equations, pages)
        _INPUT_HASHES = (result, seen, {}, keying)
    hashes, keying = _INPUT_HASHES[2], _INPUT_HASHES[3]
    for key, kind in targets:
        rel = fragment_path(result, key)
        label = key if kind == "node" else f"{kind}:{key}"
        fragments[label] = rel
        stored = index.get(rel, "")
        digest_was, _, said = stored.partition("@")
        try:
            placed = json.loads(said) if said else [[], []]
            was = [(str(f), int(x), int(y)) for f, x, y in placed[0]]
            reach = [[str(x) for x in r] for r in placed[1]]
        except (ValueError, TypeError, IndexError):
            was, reach = [], []
        memo = (key, json.dumps(reach))
        if memo not in hashes:
            hashes[memo] = _input_hash(result, key, keying, reach)
        what, regions = hashes[memo]
        digest = what + _marks_hash(marks, key, result, regions)
        existing = build_dir / rel
        if (wanted is not None and key not in wanted) or (
            not force and digest_was == digest and was == regions and existing.exists()
        ):
            report.skipped.append(key)
            continue
        if not force and regions and digest_was == digest and existing.exists():
            # the same words, numbers and marks standing elsewhere in their files: the offsets moved, nothing else did
            try:
                moved = _moved(existing.read_text(encoding="utf-8"), was, regions)
            except OSError:
                moved = None
            if moved is not None:
                files[rel] = moved
                index[rel] = f"{digest}@{json.dumps([regions, reach], separators=(',', ':'))}"
                report.moved.append(key)
                continue
        jobs.append((key, kind, rel, digest))
        placing[rel] = regions
    canon_renderer = CanonRenderer(renderer)
    canon_entries: list[dict[str, Any]] = []
    canon_jobs: list[tuple[Any, str, str]] = []
    from loom.render.canon import canon_entry

    for doc in canon_docs:
        rel = canon_fragment_path(doc)
        digest = _canon_hash(doc, root)
        if (wanted is not None) or (not force and index.get(rel) == digest and (build_dir / rel).exists()):
            report.skipped.append(f"canon:{doc.path}")
        else:
            canon_jobs.append((doc, rel, digest))
        fragments[f"canon:{doc.path}"] = rel
        canon_entries.append(canon_entry(doc, rel, digest))
    # What no compile makes, nodes no document reaches, is made by TeX first, in one batch, so the pool below only cuts fragments.
    renderer.prepare([key for key, _kind, _rel, _digest in jobs])
    # Rendered on a pool, assembled in order. The expensive part is waiting on TeX, a landmark's snippets or a page's diagrams, and waiting on a subprocess releases the GIL, so threads overlap exactly that.
    # Landmarks share the pool and are submitted first: each is one long job, so started last it would run alone after every node had finished.
    from concurrent.futures import ThreadPoolExecutor
    from functools import partial

    tasks = [partial(canon_renderer.fragment, doc) for doc, _rel, _digest in canon_jobs]
    tasks += [partial(render_one, key, kind) for key, kind, _rel, _digest in jobs]

    def render_job(task: Any) -> tuple[str, list[Any], set[str]]:
        # what the job read and made in the cache, which the index keeps as what its fragment was made from
        with renderer.collecting() as diags, noting() as noted:
            return task(), diags, noted

    names = [doc.path for doc, _rel, _digest in canon_jobs] + [key for key, _kind, _rel, _digest in jobs]
    told("rendering", "", 0, len(tasks))
    done: list[tuple[str, list[Any], set[str]]] = []
    with ThreadPoolExecutor(max_workers=max(1, os.cpu_count() or 1)) as pool:
        for n, out in enumerate(pool.map(render_job, tasks), 1):
            done.append(out)
            told("rendering", names[n - 1], n, len(tasks))
    canon_done, node_done = done[: len(canon_jobs)], done[len(canon_jobs) :]
    # every job's diagnostics, nodes then landmarks, each in job order: the order a single thread would have produced, whatever order they finished
    for _, diags, _noted in node_done + canon_done:
        plan.diagnostics.extend(diags)
    for (key, _kind, rel, digest), (html_out, _, noted) in zip(jobs, node_done, strict=True):
        files[rel] = html_out
        index[rel] = digest
        if placing.get(rel):
            # a node's: the places its offsets are counted from, and where its text reached past its node (`_reach`), which the next build's key takes in
            reached = _reach(result, result.nodes[key], html_out)
            index[rel] = f"{digest}@{json.dumps([placing[rel], reached], separators=(',', ':'))}"
        uses[rel] = in_cache(root, noted)
        report.rendered.append(key)
    for (doc, rel, digest), (html_out, _, noted) in zip(canon_jobs, canon_done, strict=True):
        files[rel] = html_out
        index[rel] = digest
        uses[rel] = in_cache(root, noted)
        report.rendered.append(f"canon:{doc.path}")
    from loom.render.compiles import compile_problems

    # what the documents' last compiles say, read from their logs, beside what the scan and the rendering found
    report.diagnostics = list(result.lint) + plan.diagnostics + compile_problems(result)
    manifest = build_manifest(
        result, numbers, fragments, report.diagnostics, canon=canon_docs, canon_entries=canon_entries, history=history
    )
    told("recording")
    records.apply(result, manifest, build_dir)
    from loom.files import BODIES
    from loom.render.pending import DIFFS

    prune = ("fragments/", "source/", "transcripts/", f"{BODIES}/", f"{DIFFS}/") if wanted is None else ()
    if wanted is None:
        for rel in list(index):
            if rel not in fragments.values():
                index.pop(rel)
    if early is not None and (jobs or canon_jobs):
        # the documents first: the section drafts' context and Review's previews, each a run of TeX, follow in the publication below
        ahead, waiting = copy.deepcopy(manifest), dict(files)
        _attach(result, records, renderer, ahead, waiting, marks, gone, gathered, context=False)
        renderer.previews.drop()
        held = {rel for rel, data in waiting.items() if data == "" and rel not in files}
        shown, _ = _finish(result, records, fragments, ahead, waiting)
        ahead["preparing"] = True
        told("publishing")
        keep = {rel for rel in fragments.values() if rel not in waiting} | shown | held
        publish(build_dir, {rel: data for rel, data in waiting.items() if rel not in held}, ahead, prune, keep=keep)
        # a large quilt's manifest runs to tens of megabytes as objects, and the previews below need the room
        del ahead, waiting
        early()
        told("recording")
    _attach(result, records, renderer, manifest, files, marks, gone, gathered, context=True)
    # every preview asked for above, made by TeX together, one batch per preamble
    renderer.previews.make()
    transcripts, report.diagnostics = _finish(result, records, fragments, manifest, files)
    report.manifest = manifest
    # a fragment the cache skipped, or a transcript nobody wrote in since, is already on disk as it should be: kept from the prune, not read back and rewritten
    told("publishing")
    keep = {rel for rel in fragments.values() if rel not in files} | transcripts
    publish(build_dir, files, manifest, prune, keep=keep)
    own.mkdir(cache_dir, root=root)
    uses = {rel: uses.get(rel, []) for rel in index}
    read_beside = in_cache(root, beside)
    shared = {n[1:] for said in [*uses.values(), read_beside] for n in said if n.startswith("@")}
    # a group made in this build is as this build made it; one no fragment rendered here took from is as the build that made it left it
    groups = {
        g: in_cache(root, renderer.groups[g]) if g in renderer.groups else before.groups.get(g, []) for g in shared
    }
    report.index = write_index(root, BuildIndex(index, uses, groups, read_beside, sorted({*files, *keep})))
    _INDEXED[root] = _index_stamp(root)
    return report


def _attach(
    result: ScanResult,
    records: Records,
    renderer: FragmentRenderer,
    manifest: dict[str, Any],
    files: dict[str, str | bytes],
    marks: dict[str, list[MarkEntry]],
    gone: list[Gone],
    gathered: Any,
    context: bool,
) -> None:
    """Add to a manifest whose records are applied everything published beside the fragments, asking the renderer for the previews it draws, in the order each part may rely on.

    `context` False leaves out the section drafts' saved context, the one part here that runs TeX itself; their documents then show as the fragments drew them.
    """
    from loom.draft_lifecycle import attach_closed

    attach_closed(result, manifest, files)
    if context:
        from loom.section_drafts import attach_context

        attach_context(result, manifest, files, marks)
    from loom.render.review_compare import attach_comparisons

    attach_comparisons(result, records, renderer, manifest, files)
    from loom.render.incoming import attach_adoptions

    attach_adoptions(result, renderer, manifest, files)
    from loom.render.pending import attach_pending

    # every change waiting on the person, each drawn in its block, and the suggested edits' record
    attach_pending(result, records, renderer, manifest, files, marks)
    attach_versions(result, records, renderer, manifest, files, gone)
    # what the other parts of loom publish, each by its own function (`render/attach.py`)
    for attach in ATTACH:
        attach(Attaching(result, records, renderer, manifest, files, gathered))


def _finish(
    result: ScanResult,
    records: Records,
    fragments: dict[str, str],
    manifest: dict[str, Any],
    files: dict[str, str | bytes],
) -> tuple[set[str], list[Diagnostic]]:
    """Add what follows the previews: the unresolved rows, the source and transcript pages, the files' list, the published config, and every diagnostic stamped with whose it is to fix.

    Returns the transcript pages already on disk as they should be (`_write_transcripts`), and the diagnostics as stamped.
    """
    from loom.review_queue import rows_for

    manifest["unresolved"] = rows_for(result, manifest)
    _write_source(result, fragments, files)
    transcripts = _write_transcripts(result.quilt.root, files)
    from loom.files import attach_files
    from loom.scan.lint import link_words_missing, markdown_links

    # a Markdown file's links are judged on the page just drawn of it
    drawn = attach_files(result, manifest, files, _marks_by_file(result, records))
    manifest["diagnostics"] += [d.to_dict() for d in markdown_links(result, drawn, moved=True)]
    manifest["diagnostics"] += [d.to_dict() for d in link_words_missing(result, manifest.get("backlinks", []))]
    from loom.render.threads import last_active

    for s in manifest.get("sessions", []):
        s["last"] = last_active(result.quilt.root, s["id"], manifest)
    from loom.config_edit import published as published_config

    manifest["config"] = published_config(result)
    from loom.overleaf import published as published_overleaf

    manifest["overleaf"] = published_overleaf(result.quilt.root)
    # every diagnostic, lint's, the renderer's and the records', whole and with whose it is to fix
    from loom.scan.diagnostics import stamped

    diagnostics = stamped(result, [Diagnostic.from_dict(d) for d in manifest["diagnostics"]])
    manifest["diagnostics"] = [d.to_dict() for d in diagnostics]
    return transcripts, diagnostics
