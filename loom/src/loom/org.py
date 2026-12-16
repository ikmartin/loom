"""Org notes rendered through Emacs's own exporter (P17), with ids, citations and transclusions resolved from the quilt, as the site generator this is ported from resolves them.

Emacs runs `assets/org/export.el` under `-Q`, its HOME and XDG folders empty ones in loom's cache, and an environment holding nothing of the person's, so no configuration, org-id or org-roam database enters a render; Babel is off and nothing outside the quilt is read (the script says how), and on macOS Emacs runs inside the fence besides (`fence.emacs`), its temporary folder the run's own. A `#+transclude: [[id:…]]` line is replaced by the note it names before Emacs runs, its front matter dropped, its file links rebased, and a link back to it after; an `id:` link and a citation come out of Emacs as markers, which `resolve` turns into links from the quilt's notes. An export is kept in loom's cache under the hash of everything it was made from: the script, the Emacs, the text with its transclusions, and each file Emacs read for it. Where Emacs is absent a note is shown Verbatim (P8).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from bisect import bisect_right
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from html import escape
from itertools import accumulate
from pathlib import Path, PurePosixPath

from loom import allow, fence
from loom.blocks import starts
from loom.markup import Page, box_key, boxes, drawn, read

#: The exporter loom runs.
SCRIPT = Path(__file__).parent / "assets" / "org" / "export.el"
#: Seconds an export may run.
TIMEOUT = 60
#: How deep transclusions nest before the rest is linked, not spliced.
DEPTH = 16
#: Where Emacs is on a Mac when no `emacs` is on PATH.
MAC_EMACS = "/Applications/Emacs.app/Contents/MacOS/Emacs"

_HEADING = re.compile(r"^(\*+)\s+(.*?)\s*$")
_ID = re.compile(r"^\s*:ID:\s*(\S+)\s*$", re.I)
_KEYWORD = re.compile(r"^\s*#\+(\w+):\s*(.*?)\s*$")
_TRANSCLUDE = re.compile(r"^\s*#\+transclude:.*?\[\[id:([^\]]+)\]", re.I)
_VERBATIM = re.compile(r"^\s*#\+(begin|end)_(src|example|export|verse|comment)\b", re.I)
_FILE_LINK = re.compile(r"\[\[file:([^\]]+?)\]")
_IDREF = re.compile(r'<a class="idlink" data-id="([^"]*)" href="__IDREF__[^"]*">(.*?)</a>', re.S)
_CITEREF = re.compile(r'<span class="citeref" data-key="([^"]*)" data-suffix="([^"]*)">__CITEREF__</span>')
_DATA_LINE = re.compile(r'data-line="(\d+)"')


def emacs() -> str | None:
    """The Emacs to export with: `emacs` on PATH, else the Mac application's, else None."""
    return shutil.which("emacs") or (MAC_EMACS if os.access(MAC_EMACS, os.X_OK) else None)


def heading_slug(title: str) -> str:
    """A heading's anchor, as `export.el` writes it: its title without a TODO keyword or tags, lower-cased, each run of other than a letter or digit one hyphen."""
    title = re.sub(r"\s+:[\w@#%:]+:\s*$", "", title.strip())
    title = re.sub(r"^(?:TODO|DONE)\s+", "", title)
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "section"


@dataclass(frozen=True)
class Note:
    """Where an id, or a citekey, leads: the note's file, the heading's anchor (None for the note itself) and the title to show."""

    file: str
    anchor: str | None
    title: str


@dataclass(frozen=True)
class Notes:
    """The quilt's Org notes by `:ID:` (lower-cased) and by `#+citekey:`, a citekey's title its `#+citelabel:`."""

    ids: dict[str, Note]
    citekeys: dict[str, Note]


_parsed: dict[tuple[str, int, int], tuple[list[tuple[str, Note]], list[tuple[str, Note]]]] = {}


def notes(quilt: Path, listed: Collection[str]) -> Notes:
    """Every `.org` file of `listed` read for its ids and citekeys; a file read once for each time and size it has."""
    ids: dict[str, Note] = {}
    citekeys: dict[str, Note] = {}
    for rel in sorted(f for f in listed if f.endswith(".org")):
        try:
            st = (quilt / rel).stat()
            key = (str(quilt / rel), st.st_mtime_ns, st.st_size)
            if key not in _parsed:
                _parsed[key] = _read(rel, (quilt / rel).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        for k, n in _parsed[key][0]:
            ids.setdefault(k, n)
        for k, n in _parsed[key][1]:
            citekeys.setdefault(k, n)
    return Notes(ids, citekeys)


def _read(rel: str, text: str) -> tuple[list[tuple[str, Note]], list[tuple[str, Note]]]:
    """A note's ids, of the file and of each heading, and its citekey."""
    title, label, citekey = PurePosixPath(rel).stem, "", ""
    heading: tuple[str, str] | None = None
    found: list[tuple[str, str | None, str]] = []  # (id, anchor, heading title)
    slugs: dict[str, int] = {}
    for line in text.splitlines():
        if m := _HEADING.match(line):
            base = heading_slug(m[2])
            slugs[base] = slugs.get(base, 0) + 1
            heading = (base if slugs[base] == 1 else f"{base}-{slugs[base]}", m[2])
        elif m := _ID.match(line):
            found.append((m[1].lower(), heading[0] if heading else None, heading[1] if heading else ""))
        elif heading is None and (m := _KEYWORD.match(line)):
            key = m[1].lower()
            if key == "title" and m[2]:
                title = m[2]
            elif key == "citekey":
                citekey = m[2]
            elif key == "citelabel":
                label = m[2]
    ids = [(i, Note(rel, anchor, name or title)) for i, anchor, name in found]
    return ids, ([(citekey, Note(rel, None, label or citekey))] if citekey else [])


def splice(quilt: Path, rel: str, text: str, known: Notes, stack: tuple[str, ...] = ()) -> tuple[str, list[int]]:
    """The note's text with each `#+transclude: [[id:…]]` outside a verbatim block replaced by the note it names, and for each line of the result the line of `text` it stands for.

    The target's leading keywords and drawers are dropped, its relative file links rebased to `rel`'s folder, and a link back to it follows; one the quilt does not hold, one already open above (a cycle) and one `DEPTH` deep are a link alone.
    """
    out: list[str] = []
    lines: list[int] = []
    inside = None
    for n, line in enumerate(text.splitlines(), start=1):
        if m := _VERBATIM.match(line):
            inside = m[2].lower() if m[1].lower() == "begin" else None
        hit = _TRANSCLUDE.match(line) if inside is None else None
        if hit is None:
            out.append(line)
            lines.append(n)
            continue
        uuid = hit[1].strip().lower()
        target = known.ids.get(uuid)
        body = ""
        if target is not None and target.file not in (rel, *stack) and len(stack) < DEPTH:
            try:
                raw = (quilt / target.file).read_text(encoding="utf-8", errors="replace")
            except OSError:
                raw = ""
            body = _rebase(_strip_front(raw), posixpath.dirname(target.file), posixpath.dirname(rel))
            body, _ = splice(quilt, rel, body, known, (*stack, rel, target.file))
        back = f'#+begin_export html\n<p class="transclusion-source"><a class="idlink" data-id="{escape(uuid)}" href="__IDREF__{escape(uuid)}">__IDDESC__</a></p>\n#+end_export'
        added = ["", *body.rstrip().splitlines(), *back.splitlines()] if body else back.splitlines()
        out += added
        lines += [n] * len(added)
    return "\n".join(out) + "\n", lines


def _strip_front(text: str) -> str:
    """`text` without its leading blank lines, keywords and drawers; a keyword that is content (a caption, a name, a transclusion) ends them."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        key = _KEYWORD.match(lines[i])
        if not line or (
            key
            and key[1].lower() not in ("caption", "name", "header", "results", "transclude")
            and not key[1].lower().startswith("attr_")
        ):
            i += 1
        elif re.fullmatch(r":[\w-]+:", line) and line.upper() != ":END:":
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip().upper() == ":END:"), None)
            if end is None:
                break
            i = end + 1
        else:
            break
    return "\n".join(lines[i:])


def _rebase(text: str, source: str, host: str) -> str:
    """Each relative `[[file:…]]` of a note in folder `source` rewritten to resolve from folder `host`."""
    if source == host:
        return text

    def moved(m: re.Match[str]) -> str:
        path = m[1]
        if re.match(r"^(?:[a-z][\w+.-]*:|/|~)", path, re.I):
            return m[0]
        return f"[[file:{posixpath.relpath(posixpath.join(source, path), host or '.')}]"

    return _FILE_LINK.sub(moved, text)


@dataclass
class Exported:
    """What Emacs made of a note: its body `html`, or None with Emacs's `message`; the files it `read` and those it `refused`; whether it came from the cache; and what begins its checkboxes' markers (`box`, `markup.boxes`)."""

    html: str | None
    message: str = ""
    read: list[str] | None = None
    refused: list[str] | None = None
    cached: bool = False
    box: str = ""


def export(quilt: Path, rel: str, text: str, program: str) -> Exported:
    """`text`, the note `rel` with its transclusions spliced, exported by `program`, from loom's cache where every file it read is unchanged; a failed export is never kept."""
    folder = fence.cache_dir() / "org"
    stat = Path(program).stat()
    key = hashlib.sha256(
        b"\0".join(
            [SCRIPT.read_bytes(), f"{program}|{stat.st_mtime_ns}|{stat.st_size}|{quilt}|{rel}".encode(), text.encode()]
        )
    ).hexdigest()
    entry, box = folder / f"{key}.json", box_key(key)
    with contextlib.suppress(OSError, ValueError, KeyError):
        kept = json.loads(entry.read_text(encoding="utf-8"))
        if all(_digest(Path(p)) == d for p, d in kept["read"].items()):
            return Exported(kept["html"], read=list(kept["read"]), refused=kept["refused"], cached=True, box=box)
    home = fence.cache_dir() / "emacs-home"
    home.mkdir(parents=True, exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LANG": "en_US.UTF-8"}
    env |= {f"XDG_{k}_HOME": str(home / k.lower()) for k in ("CONFIG", "DATA", "STATE", "CACHE")}
    with tempfile.TemporaryDirectory(prefix="loom-org-") as tmp:
        given, made = Path(tmp) / "note.org", Path(tmp) / "note.html"
        given.write_text(text, encoding="utf-8")
        env["TMPDIR"] = tmp
        argv = [
            program,
            "-Q",
            "--batch",
            "-l",
            str(SCRIPT),
            str(quilt),
            str(given),
            str((quilt / rel).parent),
            str(made),
            box,
        ]
        argv = fence.emacs(argv, quilt=quilt, script=SCRIPT, home=home, run=Path(tmp))
        try:
            done = subprocess.run(
                argv, env=env, cwd=tmp, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return Exported(None, f"Emacs did not run: {exc}")
        said = done.stderr.decode("utf-8", errors="replace").splitlines()
        read = [line[11:] for line in said if line.startswith("loom-read: ")]
        refused = list(dict.fromkeys(_shown(quilt, line[14:]) for line in said if line.startswith("loom-refused: ")))
        if done.returncode != 0 or not made.is_file():
            other = [line for line in said if line.strip() and not line.startswith("loom-")]
            return Exported(None, other[-1] if other else f"Emacs exited with {done.returncode}", read, refused)
        html = made.read_text(encoding="utf-8", errors="replace")
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        part = entry.with_suffix(f".{os.getpid()}.part")
        part.write_text(
            json.dumps({"html": html, "read": {p: _digest(Path(p)) for p in read}, "refused": refused}),
            encoding="utf-8",
        )
        part.replace(entry)
    return Exported(html, read=read, refused=refused, box=box)


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _shown(quilt: Path, path: str) -> str:
    """A path Emacs refused, quilt-relative where it is in the quilt, `~/…` where the note named its home, which Emacs read as the empty one it is given, else as Emacs gave it."""
    real = Path(path)
    with contextlib.suppress(ValueError):
        return real.relative_to(quilt.resolve()).as_posix()
    with contextlib.suppress(ValueError):
        return "~/" + real.relative_to(Path(os.path.realpath(fence.cache_dir() / "emacs-home"))).as_posix()
    return path


def resolve(html: str, rel: str, known: Notes, lines: list[int], box: str = "") -> str:
    """The markers of an export of `rel` as links into the quilt, and each `data-line`, with each checkbox's line after `box`, as the line of the note itself.

    An id the quilt holds links to its note, or its heading, by a path from `rel`'s folder, a bare link showing the note's title; a citekey a note declares links to it as `[label, locator]`. What the quilt does not hold is kept as words, its `data-why` saying so.
    """
    folder = posixpath.dirname(rel)

    def to(note: Note) -> str:
        path = "" if note.file == rel else posixpath.relpath(note.file, folder or ".")
        return escape(path + (f"#{note.anchor}" if note.anchor else ""), quote=True)

    def idlink(m: re.Match[str]) -> str:
        note = known.ids.get(m[1])
        text = m[2]
        if note is None:
            return f'<span class="idlink" data-why="no-id">{m[1] if text == "__IDDESC__" else text}</span>'
        return f'<a class="idlink" href="{to(note)}">{escape(note.title) if text == "__IDDESC__" else text}</a>'

    def cite(m: re.Match[str]) -> str:
        note = known.citekeys.get(m[1])
        words = f"[{escape(note.title) if note else m[1]}{', ' + m[2] if m[2] else ''}]"
        if note is None:
            return f'<span class="citeref" data-why="no-cite">{words}</span>'
        return f'<a class="citeref" href="{to(note)}">{words}</a>'

    def line(n: str) -> str:
        return str(lines[int(n) - 1]) if 0 < int(n) <= len(lines) else n

    html = _IDREF.sub(idlink, html)
    html = _CITEREF.sub(cite, html)
    html = html.replace('<span class="loom-macro"></span>', '<span class="loom-macro" data-why="macro">…</span>')
    if box:
        html = re.sub(box + r"([oxh])(\d+)e", lambda m: f"{box}{m[1]}{line(m[2])}e", html)
    return _DATA_LINE.sub(lambda m: f'data-line="{line(m[1])}"', html)


def placed(html: str, key: str, text: str, lines: list[int], at: list[int]) -> str:
    """Each place an export says words stand at (`places`), in characters of the spliced `text`, as characters of the note itself, whose lines begin `at`; words of a transcluded note as another file's."""
    begins = [0, *accumulate(len(line) + 1 for line in text.split("\n"))]
    stands = Counter(lines)

    def spot(n: int) -> tuple[int, int, int]:
        """The spliced line of character `n`, the note's line it is, 0 for another file's, and where in the note the character stands."""
        line = bisect_right(begins, n) - 1
        own = lines[line] if line < len(lines) and stands[lines[line]] == 1 else 0
        return line, own, at[own - 1] + n - begins[line] if own else 0

    def one(m: re.Match[str]) -> str:
        (first, own, a), (last, ends, b) = spot(int(m[1])), spot(int(m[2]) - 1)
        return f"{key}{a}-{b + 1}" if own and ends and ends - own == last - first else f"{key}~"

    return re.sub(re.escape(key) + r"(\d+)-(\d+)", one, html)


def render(quilt: Path, rel: str, listed: Collection[str], heads: dict[str, str]) -> Page:
    """The Org note `rel` as a page: spliced, exported, resolved (its links to results against `heads`, `notes.links`) and cleaned; Verbatim where Emacs is absent or failed."""
    from loom.notes import links

    program = emacs()
    if program is None:
        return Page(None, "no-emacs")
    known = notes(quilt, listed)
    written, digest, raw = read(quilt / rel)
    text, lines = splice(quilt, rel, written, known)
    done = export(quilt.resolve(), rel, text, program)
    if done.html is None:
        return Page(None, "failed", done.message, done.refused or [])
    html = resolve(done.html, rel, known, lines, done.box)

    def draw(said: bool) -> str:
        at = placed(html, done.box, text, lines, starts(raw, rel)) if said else html
        return allow.clean(links(at, heads), rel, listed, done.box, raw if said else "")

    return Page(boxes(drawn(draw, rel), done.box, written, rel), refused=done.refused or [], digest=digest)
