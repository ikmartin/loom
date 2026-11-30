"""Files the person moved outside loom, found again: links and records naming a path that is gone, matched to a file at another path by its name and, where loom holds it, its content.

`find` infers each move (a folder renamed or moved, a file moved) and what still names its old place; `plan` previews one mapping, a hand-placed file's lifted to the folder its siblings follow; `apply` follows a move in every link and record as one act through the door; `undo` puts that act back in one step. Plain mentions of an old path in prose are listed, never rewritten.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote

if TYPE_CHECKING:
    from loom.scan.scan import ScanResult

#: The act kinds, as the journal names them (`writes.KINDS`).
ACT = "moved"
UNDO = "moved-undo"
#: What a path a link or a record names must end in to be a file's: a suffix of letters and digits.
_SUFFIX = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,7}$")
#: A Markdown link's or image's relative address, as written: what follows `](`, up to its title, `#` or `?`.
_RELATIVE = re.compile(r"\]\(\s*<?([^)\s>#?]+)")
#: An address that is not a relative path: a scheme, a root path, a place or a query.
_NOT_RELATIVE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:|/|#|\?)")
#: What may follow a link's path where the link goes on or ends: a place, a query, the link's end, or a sentence's punctuation where nothing of a path follows it, so `notes/a.md` is never read inside `notes/a.md.txt`.
_ENDS = r"(?=[#?)\]>\s\"'`]|[.,;:!*_~=]+(?:[\s)\]>\"'`]|$)|$)"
#: The kinds of shown file whose text is read for links: Markdown, and plain text such as org.
_READ = frozenset({"markdown", "text"})
#: A file larger than this is not read for links.
_LARGEST = 2_000_000


class MoveRefused(Exception):
    """A move or its undo refused before anything was written; `code` is what the viewer says it by."""

    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Named:
    """A link in a shown file that names a path no file holds: its file, its line from 1, the path as written and the path it names."""

    file: str
    line: int
    written: str
    path: str
    quilt: bool


@dataclass(frozen=True)
class Marked:
    """An annotation whose target is a path no file holds, with the content hash of the PDF it was drawn on, where it has one."""

    id: str
    path: str
    artifact: str | None


@dataclass
class Move:
    """One mapping, `old` to `new` (two folders or two files), and what follows it: each link rewritten, each record retargeted, the mentions left in prose, and whether `[notes] dir` names the old folder."""

    old: str
    new: str
    folder: bool
    how: str  # content | name | placed
    links: list[tuple[str, int, str, str]] = field(default_factory=list)  # file, line, path before, path after
    records: list[tuple[str, str, str]] = field(default_factory=list)  # annotation, target before, target after
    mentions: list[tuple[str, int, str]] = field(default_factory=list)  # file, line, the line's words
    notes: bool = False

    def fields(self) -> dict[str, Any]:
        """As a Review row carries it: the mapping, how it was found, and how much still names the old place."""
        return {
            "old": self.old,
            "new": self.new,
            "folder": self.folder,
            "how": self.how,
            "links": len(self.links),
            "files": len({f for f, *_ in self.links}),
            "records": len(self.records),
            "notes": self.notes,
            "candidates": [],
        }

    def body(self) -> dict[str, Any]:
        """The preview: every file and link it changes, the records by the file they are on, and the mentions it leaves."""
        files: dict[str, list[dict[str, Any]]] = {}
        for f, line, before, after in self.links:
            files.setdefault(f, []).append({"line": line, "from": before, "to": after})
        on: dict[str, int] = {}
        for _id, _before, after in self.records:
            on[after] = on.get(after, 0) + 1
        return {
            "files": [{"path": f, "links": ls} for f, ls in sorted(files.items())],
            "records": [{"path": p, "count": n} for p, n in sorted(on.items())],
            "mentions": [{"path": f, "line": n, "text": t} for f, n, t in self.mentions],
        }


@dataclass
class Lost:
    """A path links or records name that no file holds, found by its name in more than one place, or in one whose content differs from what loom holds of it: loom cannot tell, so the person chooses or locates it."""

    old: str
    candidates: list[str]
    links: int
    records: int

    def fields(self) -> dict[str, Any]:
        return {
            "old": self.old,
            "new": None,
            "folder": False,
            "how": None,
            "links": self.links,
            "files": 0,
            "records": self.records,
            "notes": False,
            "candidates": self.candidates,
        }


@dataclass
class _Seen:
    """What one look at the quilt found: its files, the texts read for links, the links and records naming missing paths."""

    root: Path
    files: list[str]
    texts: dict[str, str]
    links: list[Named]
    marked: list[Marked]
    notes_dir: str

    def missing(self) -> dict[str, tuple[list[Named], list[Marked]]]:
        out: dict[str, tuple[list[Named], list[Marked]]] = {}
        for n in self.links:
            out.setdefault(n.path, ([], []))[0].append(n)
        for m in self.marked:
            out.setdefault(m.path, ([], []))[1].append(m)
        return out


def _filelike(path: str) -> bool:
    """Whether `path` reads as a file's quilt-relative path: a suffix, no place, inside the quilt, not a LaTeX file (linked by its document or keys)."""
    if not path or path.startswith("/") or "#" in path or ".." in path.split("/") or ":" in path:
        return False
    return bool(_SUFFIX.search(path)) and not path.lower().endswith(".tex")


def _gone(root: Path, path: str) -> bool:
    return _filelike(path) and not (root / path).exists()


def named_links(root: Path, rel: str, text: str) -> list[Named]:
    """Every link in `rel`'s text naming a file's path that no file holds: a `quilt:` link by its key, a Markdown link or image by its relative address. A link in a code span is read as one; a folder, a LaTeX file or a key is never a file's path."""
    from loom.links import raw_links

    out: list[Named] = []
    for line, href in raw_links(text):
        if not href.startswith("quilt:"):
            continue
        key = href[len("quilt:") :].split("#", 1)[0]
        path = unquote(key)
        if _gone(root, path):
            out.append(Named(rel, line, key, path, True))
    for n, line_text in enumerate(text.split("\n"), start=1):
        for m in _RELATIVE.finditer(line_text):
            written = m.group(1)
            to = None if _NOT_RELATIVE.match(written) else linked_path(rel, written)
            if to is not None and _gone(root, to):
                out.append(Named(rel, n, written, to, False))
    return out


def linked_path(rel: str, written: str) -> str | None:
    """The quilt-relative path a link in `rel` names, from its address as written: a `quilt:` link's key, a relative address joined to `rel`'s folder; None for any other address."""
    if written.startswith("quilt:"):
        return unquote(written[len("quilt:") :].split("#", 1)[0])
    if _NOT_RELATIVE.match(written):
        return None
    bare = re.split(r"[#?]", written, maxsplit=1)[0]
    return posixpath.normpath(posixpath.join(posixpath.dirname(rel), unquote(bare))) if bare else None


def _look(result: ScanResult) -> _Seen:
    """The quilt's shown files, the texts of those read for links, and every link and record naming a path that is gone."""
    from loom.files import Shown, kind_of
    from loom.records.annotations import load_records

    quilt = result.quilt
    root = quilt.root
    files = Shown.of(quilt).walk()
    masters = set(result.masters)
    texts: dict[str, str] = {}
    links: list[Named] = []
    for rel in files:
        if kind_of(root, rel, masters) not in _READ:
            continue
        try:
            if (root / rel).stat().st_size > _LARGEST:
                continue
            text = (root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        texts[rel] = text
        links.extend(named_links(root, rel, text))
    marked = [
        Marked(a.id, a.target_key, a.artifact)
        for record in load_records(root)[0]
        for a in record.annotations
        if a.target_key not in result.nodes and _gone(root, a.target_key)
    ]
    return _Seen(root, files, texts, links, marked, quilt.config.notes_dir)


def _sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def lift(root: Path, old: str, new: str) -> tuple[str, str]:
    """The mapping a file found at `new` in place of `old` gives its siblings: the two files where the folder `old` was in is still there or either sits at the quilt's top, else the two folders, taken up while their names agree and the old one is gone."""
    o, n = posixpath.dirname(old), posixpath.dirname(new)
    if not o or not n or not vacated(root, o) or posixpath.basename(old) != posixpath.basename(new):
        return old, new
    while (
        posixpath.basename(o) == posixpath.basename(n)
        and posixpath.dirname(o)
        and posixpath.dirname(n)
        and vacated(root, posixpath.dirname(o))
    ):
        o, n = posixpath.dirname(o), posixpath.dirname(n)
    return o, n


def vacated(root: Path, old: str) -> bool:
    """Whether the folder `old` is gone, so what was in it moved with it."""
    return not (root / old).is_dir()


def _under(path: str, old: str) -> str | None:
    """`path`'s rest below `old` ('' for `old` itself); None for a path elsewhere."""
    if path == old:
        return ""
    return path[len(old) :] if path.startswith(old + "/") else None


def _mapped(path: str, old: str, new: str) -> str | None:
    rest = _under(path, old)
    return None if rest is None else new + rest


def _infer(seen: _Seen) -> tuple[dict[str, tuple[str, str]], list[Lost]]:
    """Each mapping old -> (new, how) the missing paths give, and the paths named in more than one place by name that no mapping covers."""
    missing = seen.missing()
    by_name: dict[str, list[str]] = {}
    for rel in seen.files:
        by_name.setdefault(posixpath.basename(rel), []).append(rel)
    proposals: dict[str, dict[str, str]] = {}
    ambiguous: dict[str, list[str]] = {}
    # a path with content to match goes first, so the mapping it gives is the one its siblings by name follow
    order = sorted(missing, key=lambda p: (not any(m.artifact for m in missing[p][1]), p))
    for path in order:
        _links, marks = missing[path]
        found = [c for c in by_name.get(posixpath.basename(path), []) if c != path]
        how = "name"
        hashes = {m.artifact for m in marks if m.artifact}
        if hashes and found:
            # a file whose content loom knows is never taken by itself for another of its name whose content differs: the person chooses
            same = [c for c in found if _sha(seen.root / c) in hashes]
            if not same:
                ambiguous[path] = sorted(found)
                continue
            found, how = same, "content"
        if len(found) == 1:
            old, new = lift(seen.root, path, found[0])
            held = proposals.setdefault(old, {})
            if held.get(new) != "content":
                held[new] = how
        elif len(found) > 1:
            ambiguous[path] = sorted(found)
    maps = {old: next(iter(news.items())) for old, news in proposals.items() if len(news) == 1}
    lost = []
    for path, found in sorted(ambiguous.items()):
        if _cover(seen.root, path, maps) is None:
            ls, ms = missing[path]
            lost.append(Lost(path, found, len(ls), len(ms)))
    return maps, lost


def _cover(root: Path, path: str, maps: dict[str, tuple[str, str]]) -> str | None:
    """The most specific mapping's old place under which `path` is, where the file it maps to is there."""
    best = None
    for old, (new, _how) in maps.items():
        target = _mapped(path, old, new)
        if target is not None and (root / target).is_file() and (best is None or len(old) > len(best)):
            best = old
    return best


def _new_key(written: str, path: str, to: str) -> str:
    """A `quilt:` link's key for `to`, encoded as the old key was: as written where it was plain, else as `links.quilt_link` encodes."""
    return to if written == path else quote(to, safe="/:._-~")


def _new_relative(file: str, written: str, path: str, to: str) -> str:
    """A relative address from `file` to `to`."""
    rel = posixpath.relpath(to, posixpath.dirname(file) or ".")
    return rel if written == unquote(written) else quote(rel, safe="/._-~")


def _mentions(seen: _Seen, old: str, folder: bool) -> list[tuple[str, int, str]]:
    """Lines that name `old` in words rather than in a link, each once: listed for the person, never rewritten. A folder is named with its slash (`notes/`), so the word alone is not a mention."""
    end = "/" if folder else r"(?![\w.-])"
    pattern = re.compile(rf"(?<![\w./:%-]){re.escape(old)}{end}")
    out: list[tuple[str, int, str]] = []
    for rel, text in sorted(seen.texts.items()):
        for n, line in enumerate(text.split("\n"), start=1):
            if not pattern.search(line):
                continue
            # what is left once the links are cut out still names it; the words around it are what the person reads
            bare = re.sub(r"\[([^\]]*)\]\((?:quilt:)?[^)\s>]+\)|quilt:[^)\s>\]]+", r"\1", line)
            found = pattern.search(bare)
            if found:
                lo, hi = max(0, found.start() - 80), found.end() + 80
                out.append((rel, n, ("…" if lo else "") + bare[lo:hi].strip() + ("…" if hi < len(bare) else "")))
    return out


def _move(seen: _Seen, old: str, new: str, how: str) -> Move:
    """Everything the mapping `old` -> `new` changes, as `plan` and `find` preview it."""
    root = seen.root
    move = Move(old, new, (root / new).is_dir(), how)
    for n in seen.links:
        to = _mapped(n.path, old, new)
        if to is None or not (root / to).is_file():
            continue
        move.links.append((n.file, n.line, n.path, to))
    for m in seen.marked:
        to = _mapped(m.path, old, new)
        if to is not None and (root / to).is_file():
            move.records.append((m.id, m.path, to))
    move.links.sort()
    move.mentions = _mentions(seen, old, move.folder)
    move.notes = move.folder and seen.notes_dir.rstrip("/") == old
    return move


def find(result: ScanResult) -> tuple[list[Move], list[Lost]]:
    """Every move the quilt's missing link and record targets give, and the paths loom cannot place alone.

    Parameters
    ----------
    result : ScanResult
        The quilt as scanned.

    Returns
    -------
    tuple of (list of Move, list of Lost)
        One move for each mapping that something still names, with what it changes; one lost path for each named in several places by name that no move covers. A path whose name is nowhere stays a problem, as a link that goes nowhere.

    See Also
    --------
    plan : one mapping the person chose.
    """
    seen = _look(result)
    if not seen.links and not seen.marked:
        return [], []
    maps, lost = _infer(seen)
    moves = [_move(seen, old, new, how) for old, (new, how) in sorted(maps.items())]
    return [m for m in moves if m.links or m.records], lost


def explained(result: ScanResult) -> dict[tuple[str, int, str], str]:
    """Each link a pending move explains, as (file, line, path it names), to that move's old place: what Problems leaves out while Review's Moved files row follows it."""
    return {(f, line, before): move.old for move in find(result)[0] for f, line, before, _after in move.links}


def plan(result: ScanResult, old: str, new: str, *, how: str = "placed") -> Move:
    """What following `old` -> `new` changes, a file the person placed lifted to the folder its siblings follow (`lift`).

    Parameters
    ----------
    result : ScanResult
        The quilt as scanned.
    old : str
        The path that is gone, quilt-relative: a file's, or a folder's.
    new : str
        Where it is now, quilt-relative.
    how : str, default 'placed'
        How the mapping was found, for the row.

    Returns
    -------
    Move
        Empty of links and records where nothing names `old`.

    Raises
    ------
    MoveRefused
        `bad-field` for a path outside the quilt; `not-gone` where `old` is still there; `not-there` where `new` is not.
    """
    root = result.quilt.root
    for p in (old, new):
        if not p or p.startswith("/") or "\\" in p or ".." in p.split("/") or posixpath.normpath(p) in (".", ""):
            raise MoveRefused("bad-field", f"{p!r} is not a path in the quilt", status=400)
    old, new = posixpath.normpath(old), posixpath.normpath(new)
    if (root / old).exists():
        raise MoveRefused("not-gone", f"{old} is still there, so nothing moved")
    if not (root / new).exists():
        raise MoveRefused("not-there", f"{new} is not in the quilt")
    if (root / new).is_file():
        old, new = lift(root, old, new)
    return _move(_look(result), old, new, how)


def _rewrite(root: Path, rel: str, text: str, old: str, new: str) -> tuple[str, int]:
    """`text` with each link naming a gone path under `old` rewritten to name it under `new`, and how many; every other byte kept."""
    lines = text.split("\n")
    count = 0
    for n in named_links(root, rel, text):
        to = _mapped(n.path, old, new)
        if to is None or not (root / to).is_file():
            continue
        if n.quilt:
            pattern = re.compile(r"()quilt:" + re.escape(n.written) + _ENDS)
            put = "quilt:" + _new_key(n.written, n.path, to)
        else:
            pattern = re.compile(r"(\]\(\s*<?)" + re.escape(n.written) + r"(?=[#?)\s>])")
            put = _new_relative(rel, n.written, n.path, to)
        line = lines[n.line - 1]
        lines[n.line - 1], k = pattern.subn(lambda m: m.group(1) + put, line)  # noqa: B023 -- used at once, inside this turn
        count += k
    return "\n".join(lines), count


def _notes_dir(text: str | None) -> str:
    """Where new notes go by `config.toml`'s text now: its `[notes] dir`, else the default."""
    import tomllib

    from loom.scan.quilt import NOTES_DIR

    try:
        table = tomllib.loads(text or "").get("notes")
    except tomllib.TOMLDecodeError:
        return ""
    given = str(table.get("dir", "")).strip().rstrip("/") if isinstance(table, dict) else ""
    return given or NOTES_DIR


@dataclass
class Applied:
    """What one move's act wrote: its id, the files and links rewritten, the records retargeted, and whether `[notes] dir` was set."""

    act: str
    files: int
    links: int
    records: int
    notes: bool


def apply(result: ScanResult, old: str, new: str, *, notes: bool, writer: tuple[str, str]) -> Applied:
    """Follow the move `old` -> `new` in every link and record that names the old place, as one act through the door.

    Parameters
    ----------
    result : ScanResult
        The quilt as scanned; advisory, since every file is read again under the door's lock.
    old, new : str
        The mapping, as a row or `plan` gives it.
    notes : bool
        Also set `[notes] dir` to `new`, where it names `old`.
    writer : tuple of (str, str)
        The person's annotator kind and name (`cli.review._annotator`), for the records' lines.

    Returns
    -------
    Applied
        The act's id, which `undo` takes.

    Raises
    ------
    MoveRefused
        As `plan`; and `nothing-moved` where nothing names the old place now.
    WriteRefused
        From the door: a file changed at the last read, or is not UTF-8.
    """
    from loom import config_edit, writes
    from loom.clock import stamp
    from loom.config_edit import CONFIG
    from loom.paths import ANNOTATION_LOG
    from loom.records.annotations import load_records

    move = plan(result, old, new, how="placed")
    quilt = result.quilt
    root = quilt.root
    akind, aid = writer
    with writes.act(root, quilt.history_dir, ACT, aid) as w:
        files = links = 0
        for rel in sorted({f for f, *_ in move.links}):
            text = w.text(rel)
            if text is None:
                continue
            after, k = _rewrite(root, rel, text, move.old, move.new)
            if k:
                w.replace(rel, after.encode("utf-8"))
                files += 1
                links += k
        records = 0
        for record in load_records(root)[0]:
            for a in record.annotations:
                to = _mapped(a.target_key, move.old, move.new)
                if to is None or not _gone(root, a.target_key) or not (root / to).is_file():
                    continue
                w.log(
                    root / ANNOTATION_LOG,
                    {
                        "event": "edited",
                        "id": a.id,
                        "when": stamp(),
                        "author": aid,
                        "kind": akind,
                        "target": to,
                        "moved": {"act": w.id, "from": a.target_key},
                    },
                )
                records += 1
        set_notes = notes and move.folder and _notes_dir(w.text(CONFIG)) == move.old
        if set_notes:
            try:
                with writes.staging(w):
                    config_edit.set_values(quilt, {"notes.dir": move.new})
            except config_edit.ConfigRefused as exc:
                raise MoveRefused(
                    "config-refused", "config.toml cannot take where new notes go; nothing was changed"
                ) from exc
            if w.after.get(CONFIG) is None:
                set_notes = False
        if not files and not records and not set_notes:
            raise MoveRefused("nothing-moved", f"nothing names {move.old} now, so nothing was changed")
        act = w.id
    return Applied(act, files, links, records, set_notes)


def _begun(root: Path, act: str) -> dict[str, Any] | None:
    """The journal's `begin` line of `act` where the act is done; None where the journal holds no such act, or it was never finished."""
    from loom.paths import JOURNAL

    begin = None
    done = False
    try:
        lines = (root / JOURNAL).read_bytes().split(b"\n")
    except OSError:
        return None
    for raw in lines:
        if act.encode("utf-8") not in raw:
            continue
        try:
            entry = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(entry, dict) or entry.get("act") != act:
            continue
        if entry.get("event") == "begin":
            begin = entry
        elif entry.get("event") == "done":
            done = True
    return begin if begin is not None and done else None


def _moved_lines(root: Path, act: str) -> tuple[list[dict[str, Any]], bool]:
    """The annotation log's lines `act` wrote, and whether an undo of it is in the log already."""
    from loom.paths import ANNOTATION_LOG

    p = root / ANNOTATION_LOG
    out: list[dict[str, Any]] = []
    undone = False
    if not p.is_file():
        return out, undone
    for raw in p.read_text(encoding="utf-8").splitlines():
        if act not in raw:
            continue
        try:
            e = json.loads(raw)
        except json.JSONDecodeError:
            continue
        moved = e.get("moved") if isinstance(e, dict) else None
        if not isinstance(moved, dict):
            continue
        if moved.get("act") == act:
            out.append(e)
        elif moved.get("undid") == act:
            undone = True
    return out, undone


def undo(root: Path, history: Path, act: str, *, writer: tuple[str, str]) -> Applied:
    """Put back what the move `act` wrote, in one act: each file's bytes as they were before it, and each record it retargeted.

    Parameters
    ----------
    root : Path
        The quilt.
    history : Path
        Its history directory, whose store holds the bytes the move replaced.
    act : str
        The move's act id, as `apply` answered it.
    writer : tuple of (str, str)
        The person's annotator kind and name.

    Returns
    -------
    Applied
        The undo's own act id and what it put back.

    Raises
    ------
    MoveRefused
        `no-such-act` where no finished move has that id here; `undone` where it was undone already; `changed-since` where a file it wrote changed since, so nothing is put back.
    """
    from loom import writes
    from loom.clock import stamp
    from loom.paths import ANNOTATION_LOG
    from loom.records.annotations import load_records

    akind, aid = writer
    with writes.act(root, history, UNDO, aid) as w:
        entry = _begun(root, act)
        if entry is not None and entry.get("kind") != ACT:
            entry = None
        lines, undone = _moved_lines(root, act)
        if undone:
            raise MoveRefused("undone", "that move was undone already, so nothing was changed")
        if entry is None and not lines:
            raise MoveRefused("no-such-act", "loom holds no move by that id here, so nothing was undone", status=404)
        now = {a.id: a.target_key for record in load_records(root)[0] for a in record.annotations}
        back = [
            e for e in lines if isinstance(e["moved"].get("from"), str) and now.get(str(e.get("id"))) == e.get("target")
        ]
        files = 0
        if entry is not None:
            why = writes.untrusted(root, history, entry)
            if why:
                raise MoveRefused("no-such-act", f"that move's record cannot be used: {why}")
            written = writes._written(entry)
            if not back and written and all(writes.digest(w.read(rel)) == ab[0] for rel, ab in written.items()):
                raise MoveRefused("undone", "that move was undone already, so nothing was changed")
            for rel, ab in sorted(written.items()):
                before, after = ab
                if writes.digest(w.read(rel)) != after:
                    raise MoveRefused("changed-since", f"{rel} changed since the move, so nothing was undone")
                data = None if before is None else writes.fetch(history, before)
                if before is not None and data is None:
                    raise MoveRefused("changed-since", f"loom no longer holds {rel} as it was, so nothing was undone")
                w.replace(rel, data)
                files += 1
        records = 0
        for e in back:
            was = e["moved"]["from"]
            w.log(
                root / ANNOTATION_LOG,
                {
                    "event": "edited",
                    "id": e["id"],
                    "when": stamp(),
                    "author": aid,
                    "kind": akind,
                    "target": was,
                    "moved": {"undid": act},
                },
            )
            records += 1
        done = w.id
    return Applied(done, files, 0, records, False)
