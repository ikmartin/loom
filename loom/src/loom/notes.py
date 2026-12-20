"""The person's own notes: the quilt's Markdown and Org files, the results they link to, the notes they link to, and New note, which runs the person's command or writes a note in the quilt's notes folder.

A note links to a result, or to anything else a document labels, by its label, `loom:LABEL`, which Org carries as `[[loom:lem:main][Lemma 3.2]]` and Markdown as `[Lemma 3.2](loom:lem:main)`; a page resolves it from the labels of the quilt's documents, where one document is meant, as `org.py` resolves an `id:` (`links`). A note links to another by an Org `id:` or a relative file link. Only the files the quilt lists are read, so a folder outside it, `~/notes` among them, never is.

The new-note command is the person's, `[notes] command` in their own settings (`person`), and is set only once they choose Set in a dialog loom opens outside the browser (`confirm`), which neither a page nor an agent can answer. It is split as a shell splits it and run with no shell, each `{link}`, `{quote}`, `{title}`, `{dir}`, `{quilt}` and `{request}` replaced inside its own argument; `{request}` is the path of a JSON file holding the other five, for an editor that evaluates what it is passed (`emacsclient -e`). With none set, loom writes the note in the folder, Org where the folder's notes are mostly Org, else Markdown.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from html import escape, unescape
from pathlib import Path, PurePosixPath
from urllib.parse import quote as urlquote

from loom import person, quiltfile
from loom.markup import MARKUP

#: The placeholders a command may hold, and the keys of the request file, which holds all but itself.
PLACEHOLDERS = ("link", "quote", "title", "dir", "quilt", "request")
REQUEST_KEYS = PLACEHOLDERS[:-1]
#: The longest quoted words and title taken: a selection, not a document.
MAX_QUOTE, MAX_TITLE = 20_000, 500
#: Seconds loom waits for the command to say how it went before leaving it running.
WAIT = 5.0
#: Seconds the confirmation stays up before it counts as Cancel.
CONFIRM_WAIT = 120
#: A label as a link and a new `\label` may carry it.
LABEL = re.compile(r"[\w:.\-]{1,128}")
#: A link to a result, as any note writes it; what a sentence puts after it is not part of it (`_TRAILING`).
LINK = re.compile(r"(?<![\w/])loom:([^\s\]\[)(<>\"'|]+)")
_TRAILING = ".,;:!?*_~=`"
_PLACEHOLDER = re.compile(r"\{(" + "|".join(PLACEHOLDERS) + r")\}")
_ORG_ID = re.compile(r"^\s*:ID:\s*(\S+)\s*$", re.I | re.M)
_ORG_TITLE = re.compile(r"^\s*#\+title:\s*(.+?)\s*$", re.I | re.M)
_HEADING = {True: re.compile(r"^\*+\s+(.+?)\s*$", re.M), False: re.compile(r"^#{1,6}\s+(.+?)\s*$", re.M)}
_ID_LINK = re.compile(r"\[\[id:([^\]]+)\]")
_FILE_LINK = re.compile(r"\[\[file:([^\]:]+?)(?:::[^\]]*)?\]|\]\(<?([^)\s>#:]+?)(?:#[^)>]*)?>?\)")
#: A link to a result as Markdown and `export.el` write it, before the allowlist; the text a bare link or an autolink carries is its head once resolved.
_ANCHOR = re.compile(r'<a href="loom:([^"]*)"( data-at="[^"]*")?>(.*?)</a>', re.S)
#: A result's label prefix, by its environment, as authors commonly write them.
PREFIXES = {"theorem": "thm", "lemma": "lem", "proposition": "prop", "corollary": "cor", "definition": "def", "remark": "rem", "example": "ex", "conjecture": "conj"}  # fmt: skip
#: Words a proposed label leaves out, beside those of two letters or fewer.
_SLIGHT = frozenset("the and let for then that this with are its there such suppose".split())


class Refused(Exception):
    """A new note loom will not make, a command it will not keep, or a label it will not suggest, with a code for the viewer."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Note:
    """A note of the quilt: its path, its title, its Org ids, the labels of the results it links to, and the notes it links to."""

    path: str
    title: str
    ids: tuple[str, ...]
    labels: tuple[str, ...]
    links: tuple[str, ...]


_read: dict[tuple[str, int, int], tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {}


def index(quilt: Path, listed: Collection[str]) -> list[Note]:
    """Every Markdown and Org file the quilt lists in its notes folder (`folder`), read as a note; a file elsewhere, an `AGENTS.md` among them, is none.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    listed : collection of str
        The quilt's files, quilt-relative, as the viewer lists them.

    Returns
    -------
    list of Note
        In path order; a file is read again only when its time or size changes.
    """
    raw, inside = {}, folder(quilt) + "/"
    for rel in sorted(f for f in listed if f.startswith(inside) and PurePosixPath(f).suffix.lower() in MARKUP):
        try:
            st = (quilt / rel).stat()
            key = (str(quilt / rel), st.st_mtime_ns, st.st_size)
            if key not in _read:
                _read[key] = _parse(rel, (quilt / rel).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        raw[rel] = _read[key]
    owner = {i: rel for rel, got in raw.items() for i in got[1]}
    out = []
    for rel, (title, ids, labels, refs, files) in raw.items():
        here = posixpath.dirname(rel)
        linked = [owner[i] for i in refs if i in owner]
        linked += [p for f in files if (p := posixpath.normpath(posixpath.join(here, f))) in raw]
        out.append(Note(rel, title, ids, labels, tuple(dict.fromkeys(p for p in linked if p != rel))))
    return out


def _parse(rel: str, text: str) -> tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """A note's title, Org ids, result labels, `id:` targets and relative file links.

    The title is Org's `#+title:`, else the first heading, else the file's name.
    """
    org = rel.lower().endswith(".org")
    named = (_ORG_TITLE.search(text) if org else None) or _HEADING[org].search(text)
    labels = (m[1].rstrip(_TRAILING) for m in LINK.finditer(text))
    files = (unescape(m[1] or m[2]) for m in _FILE_LINK.finditer(text))
    return (
        named[1] if named else PurePosixPath(rel).stem,
        tuple(dict.fromkeys(m[1].lower() for m in _ORG_ID.finditer(text))) if org else (),
        tuple(dict.fromkeys(x for x in labels if x)),
        tuple(m[1].strip().lower() for m in _ID_LINK.finditer(text)) if org else (),
        tuple(f for f in files if PurePosixPath(f).suffix.lower() in MARKUP and not f.startswith(("/", "~"))),
    )


def linking(notes: list[Note], label: str = "", path: str = "") -> list[Note]:
    """The notes that link to the result `label`, or to the note `path`."""
    return [n for n in notes if (label and label in n.labels) or (path and path in n.links)]


def links(html: str, heads: dict[str, str]) -> str:
    """A rendered page's links to labels, before the allowlist: one to a label of `heads` (label to what it prints, a result's head or `Section 3.1`, '' where nothing prints yet or several documents print it differently) keeps its words, a bare one or an autolink showing the head, else the label, and carries the head as its `title`, which the viewer shows in its hover card; one to no label is its words, `data-why` saying so."""

    def one(m: re.Match[str]) -> str:
        label, at, words = unescape(m[1]), m[2] or "", m[3]
        bare = re.sub(r"<[^>]*>", "", words) in ("__LOOMDESC__", f"loom:{m[1]}")
        if label not in heads:
            return f'<span class="loomlink" data-why="no-label"{at}>{escape(label) if bare else words}</span>'
        return f'<a href="loom:{m[1]}" title="{escape(heads[label], quote=True)}"{at}>{escape(heads[label] or label) if bare else words}</a>'

    return _ANCHOR.sub(one, html)


def found(notes: list[Note], query: str) -> list[Note]:
    """The notes `query` names: by an Org id, a title (quotes and case aside) or a path."""
    q = query.strip().strip("\"'“”")
    return [n for n in notes if q.lower() in n.ids or q.casefold() == n.title.casefold() or q == n.path]


def described(note: Note, notes: list[Note], held: dict[str, dict[str, str]]) -> str:
    """What `loom resolve` prints for a note: its path and title, its ids, what it links to, a label several documents hold (`documents.held`) with its head in each, and what links to it."""
    lines = [f"{note.path}: {note.title}", *(f"  id {i}" for i in note.ids)]
    for x in note.labels:
        by = held.get(x, {})
        if len(by) > 1:
            each = ", ".join(f"{d} ({head})" if head else d for d, head in by.items())
            lines.append(f"  links to {x}, a label of {len(by)} documents: {each}")
        elif by:
            lines.append(f"  links to {head} ({x})" if (head := next(iter(by.values()))) else f"  links to {x}")
        else:
            lines.append(f"  links to {x}, a label no result here has")
    titles = {n.path: n.title for n in notes}
    lines += [f"  links to {p}: {titles[p]}" for p in note.links]
    lines += [f"  linked from {n.path}: {n.title}" for n in linking(notes, path=note.path)]
    return "\n".join([*lines, "A note is the person's own file: read it with your own tools. It links to a result, or to any other label of a document, as loom:LABEL."])  # fmt: skip


def folder(quilt: Path) -> str:
    """The quilt's notes folder, quilt-relative, as `quilt.toml` names it."""
    return str(quiltfile.read(quilt).settings["notes"]["folder"]).strip("/")


def command() -> str:
    """The person's new-note command, '' where none is set."""
    return str(person.read().settings["notes"]["command"]).strip()


def check_command(command: str) -> list[str]:
    """`command` split as a shell splits it, or Refused (`bad-command`) where it cannot be."""
    if any(ord(c) < 32 or ord(c) == 127 for c in command):
        raise Refused("bad-command", "the command is one line, with no control characters")
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise Refused("bad-command", f"the command cannot be split into arguments: {exc}") from exc
    if not argv:
        raise Refused("bad-command", "the command is empty")
    return argv


#: The dialog that confirms a new command, given the command as data (`on run argv`), never spliced into the script: Cancel is the default and the answer to Escape, closing it or letting it time out.
_DIALOG = (
    "on run argv",
    'set msg to "Set the command loom runs when you choose " & item 2 of argv & "?" & return & return & item 1 of argv & return & return & "Choose Cancel unless you have just set this in loom\'s Settings."',
    f'set answer to display dialog msg with title ("loom: " & item 2 of argv) buttons {{"Cancel", "Set"}} default button "Cancel" cancel button "Cancel" with icon caution giving up after {CONFIRM_WAIT}',
    'if gave up of answer then return "no"',
    "return button returned of answer",
    "end run",
)


def ask_in_dialog(command: str, what: str = "New note", setting: str = "[notes] command") -> bool:
    """Whether the person chose Set in a dialog showing the exact command, which loom opens outside the browser; Cancel, Escape, closing it or `CONFIRM_WAIT` passing is no.

    `what` names the act the command serves in the dialog, `setting` the key a person edits by hand where there is no dialog. Refused (`no-dialog`) where loom has no dialog to show (no `osascript`).
    """
    if shutil.which("osascript") is None:
        raise Refused("no-dialog", f"loom cannot ask you outside the browser on this computer; set {setting} in {person.shown()} yourself")  # fmt: skip
    argv = ["osascript", *(part for line in _DIALOG for part in ("-e", line)), command, what]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=CONFIRM_WAIT + 30, check=False)
    except subprocess.TimeoutExpired:
        return False
    except OSError as exc:
        raise Refused("no-dialog", f"loom could not show its dialog: {exc}") from exc
    return done.returncode == 0 and done.stdout.strip() == "Set"


#: What a new or changed command must pass before it is kept; the tests stand in for it, and never raise a real dialog.
confirm = ask_in_dialog


def set_command(value: str) -> person.Read:
    """Keep `value` as the person's new-note command; '' removes it.

    Parameters
    ----------
    value : str
        The command, as Settings › Notes takes it.

    Returns
    -------
    person.Read
        The person's settings as their file now holds them.

    Raises
    ------
    Refused
        A command that does not split (`bad-command`), or a new or changed one the person did not Set in loom's dialog (`not-confirmed`); removing it, or saving it unchanged, asks nothing.
    """
    value = value.strip()
    if value:
        check_command(value)
    if value and value != command() and not confirm(value):
        raise Refused("not-confirmed", "the command was not set: it is set only when you choose Set in the dialog loom opens")  # fmt: skip
    person.write(person.path(), {"notes": {"command": value}}, person.why_not, person.shown())
    return person.read()


@dataclass(frozen=True)
class Request:
    """What a new note is given: the link back (`loom:LABEL`, `file:PATH` from the notes folder for words of a Markdown or Org file, '' where there is no label), the quoted source, its title, and the notes folder and the quilt, both absolute."""

    link: str
    quote: str
    title: str
    dir: str
    quilt: str

    def as_dict(self) -> dict[str, str]:
        return {k: getattr(self, k) for k in REQUEST_KEYS}


def request(quilt: Path, label: str, quote: str = "", title: str = "", file: str = "") -> Request:
    """The request for a new note linking to the result `label`, or to the quilt's `file` ('' for none), checked: a label as `LABEL` takes it, words and title of bounded length and no NUL."""
    if label and not LABEL.fullmatch(label):
        raise Refused("bad-field", f"{label!r} cannot stand in a link; give the result a label of letters, digits and :.-_")  # fmt: skip
    if len(quote) > MAX_QUOTE or len(title) > MAX_TITLE or "\x00" in quote + title:
        raise Refused("bad-field", "the words or the title are too long for a note, or hold a NUL")
    return Request(
        f"loom:{label}" if label else f"file:{posixpath.relpath(file, folder(quilt))}" if file else "",
        quote,
        " ".join(title.split()),
        str((quilt / folder(quilt)).resolve()),
        str(quilt.resolve()),
    )


def argv_for(command: str, req: Request, request_file: str) -> list[str]:
    """The command's arguments with each placeholder replaced inside its own argument; nothing is split after replacing."""
    values = {**req.as_dict(), "request": request_file}
    return [_PLACEHOLDER.sub(lambda m: values[m[1]], arg) for arg in check_command(command)]


@dataclass(frozen=True)
class Outcome:
    """How a new note went: `ran` the person's command (with what it said), or `wrote` a note at `path`, quilt-relative."""

    how: str
    said: str = ""
    path: str = ""


def run(quilt: Path, req: Request, listed: Collection[str]) -> Outcome:
    """Make a new note: run the person's command, or with none set write it in the notes folder.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    req : Request
        What the note is given (`request`).
    listed : collection of str
        The quilt's files, whose notes say whether a note written is Org or Markdown.

    Returns
    -------
    Outcome
        The command runs with no shell in the quilt, loom waiting `WAIT` seconds for it and leaving one still running; a note written is never written over another.

    Raises
    ------
    Refused
        A command that is no program here or stops with a status (`command-failed`), or a note the folder cannot take (`not-written`).
    """
    kept = command()
    if not kept:
        return _write(quilt, req, listed)
    argv = argv_for(kept, req, str(_request_file(req)) if "{request}" in kept else "")
    with tempfile.TemporaryFile() as out:
        name = Path(argv[0]).name
        try:
            proc = subprocess.Popen(argv, cwd=quilt, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)  # fmt: skip
        except FileNotFoundError as exc:
            raise Refused("command-failed", f"Your new-note command did not run: {name} is not a program on this computer.") from exc  # fmt: skip
        except OSError as exc:
            raise Refused("command-failed", f"Your new-note command did not run: {name} could not start.") from exc
        try:
            code = proc.wait(timeout=WAIT)
        except subprocess.TimeoutExpired:
            return Outcome("ran", "still running")
        out.seek(0)
        said = out.read(4000).decode("utf-8", errors="replace").strip()
    if code != 0:
        raise Refused("command-failed", f"Your new-note command stopped with an error (status {code}). Run it in a terminal to see what it says.")  # fmt: skip
    return Outcome("ran", said)


def _request_file(req: Request) -> Path:
    """The request as JSON in the temporary folder, readable by this user alone; left for the editor to read."""
    fd, name = tempfile.mkstemp(prefix="loom-note-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(req.as_dict(), out, ensure_ascii=False)
    return Path(name)


def text(req: Request, org: bool) -> str:
    """The note loom writes with no command set: an Org note with an `:ID:`, as org-roam writes one, or a Markdown one; its title, the quoted source and the link back, bare (`[[loom:LABEL]]`, `<loom:LABEL>`), so its page shows the result's head as it prints now, never a number the paper may change; a file's shows its name."""
    to = PurePosixPath(req.link.removeprefix("file:")) if req.link.startswith("file:") else None
    head = req.title or "A note"
    if org:
        lines = [f" {x}" if x.startswith(("*", "#")) else x for x in req.quote.strip().splitlines()]
        quoted = "#+begin_quote\n" + "\n".join(lines) + "\n#+end_quote\n\n" if req.quote.strip() else ""
        back = f"[[{req.link}][{to.name}]]\n" if to else f"[[{req.link}]]\n" if req.link else ""
        return f":PROPERTIES:\n:ID:       {uuid.uuid4()}\n:END:\n#+title: {head}\n\n{quoted}{back}"
    quoted = "".join(f"> {x}\n" for x in req.quote.strip().splitlines()) + "\n" if req.quote.strip() else ""
    back = f"[{to.name}]({urlquote(str(to))})\n" if to else f"<{req.link}>\n" if req.link else ""
    return f"# {head}\n\n{quoted}{back}"


def _write(quilt: Path, req: Request, listed: Collection[str]) -> Outcome:
    """Write `text` as a new file in the notes folder, named by the day and its title."""
    where = folder(quilt)
    mine = [f for f in listed if f.startswith(f"{where}/")] or list(listed)
    org = sum(f.endswith(".org") for f in mine) > sum(f.endswith((".md", ".markdown")) for f in mine)
    stem = f"{date.today().isoformat()}-{re.sub(r'[^a-z0-9]+', '-', req.title.lower()).strip('-')[:60].rstrip('-') or 'note'}"
    body = text(req, org).encode("utf-8")
    try:
        (quilt / where).mkdir(parents=True, exist_ok=True)
        if not (quilt / where).resolve().is_relative_to(quilt.resolve()):
            raise Refused("not-written", f"{where} leads out of the quilt, so loom writes no note there")
        for n in range(1, 1000):
            rel = f"{where}/{stem}{'' if n == 1 else f'-{n}'}.{'org' if org else 'md'}"
            try:
                with (quilt / rel).open("xb") as out:
                    out.write(body)
                return Outcome("wrote", path=rel)
            except FileExistsError:
                continue
    except OSError as exc:
        raise Refused(
            "not-written", f"loom could not write a note in {where}: {(exc.strerror or 'it refused').lower()}."
        ) from exc
    raise Refused("not-written", f"{where} already holds a thousand notes named {stem}")


def named(note: str, cites: dict[str, str]) -> str:
    """A result's own name as its head prints it, from its note's source: a citation as its label in brackets (`cites`, citekey to label), other commands to their words, the parentheses and closing period around it gone."""

    def cite(m: re.Match[str]) -> str:
        keys = ", ".join(cites.get(k.strip(), k.strip()) for k in m[2].split(","))
        return f"[{keys}{', ' + m[1] if m[1] else ''}]"

    words = re.sub(r"\\cite[a-zA-Z]*\*?\s*(?:\[([^\]]*)\])?\s*\{([^{}]*)\}", cite, note)
    words = re.sub(r"\\[A-Za-z]+\*?\s*\{([^{}]*)\}", r"\1", words)
    words = re.sub(r"\\[A-Za-z]+\*?|[{}~]", " ", words)
    return " ".join(words.split()).strip("()").rstrip(".").strip()


def waiting(quilt: Path, document: str, fingerprint: str) -> str:
    """The label a pending suggestion gives the result whose text has `fingerprint`, '' for none: one loom proposed earlier, which New note links to again rather than proposing another."""
    from loom import records

    for s in records.read(quilt).suggestions.values():
        found = re.search(r"\\label\{([^{}]+)\}", s.new)
        if (
            found
            and s.pending
            and s.document == document
            and s.on.fingerprint == fingerprint
            and "\\label{" not in s.old
        ):
            return found[1]
    return ""


def proposed(env: str, note: str, statement: str, taken: Collection[str]) -> str:
    """A label for a result that has none: a prefix for its environment, then its note's words, else its statement's first words, made unique against `taken`."""
    prefix = PREFIXES.get(env.rstrip("*").lower()) or re.sub(r"[^a-z]", "", env.lower())[:4] or "res"
    plain = re.sub(r"\$[^$]*\$|\\\(.*?\\\)|\\[A-Za-z]+\*?|\[[^\]]*\]|[{}]", " ", statement)
    words = [w for w in re.findall(r"[a-z0-9]+", (note or plain).lower()) if len(w) > 2 and w not in _SLIGHT][:4]
    base = f"{prefix}:{'-'.join(words) or 'result'}"[:60]
    label, n = base, 2
    while label in taken:
        label, n = f"{base}-{n}", n + 1
    return label


def label_edit(statement: str, label: str, taken: Collection[str]) -> tuple[str, str]:
    """The suggestion that gives a result `\\label{label}`: old text standing once at its head, and new text with the label before it, or after its optional argument.

    Refused (`bad-label`) for a label that cannot stand in a link or one the document already has, and (`no-place`) where no words at its head stand once.
    """
    if not LABEL.fullmatch(label) or label.startswith("loom:"):
        raise Refused("bad-label", f"{label!r} cannot be a label: use letters, digits and :.-_")
    if label in taken:
        raise Refused("bad-label", f"the document already has the label {label}")
    note = re.match(r"\s*(\[[^\]\n]*\])", statement)
    if note and statement.count(note[1]) == 1:
        return note[1], f"{note[1]}\\label{{{label}}}"
    line = next((x.strip() for x in statement.splitlines() if x.strip()), "")
    for cut in [m.start() for m in re.finditer(r"\s", line) if m.start() >= 12] + [len(line)]:
        old = line[:cut]
        whole = old.count("$") % 2 == 0 and old.count("\\(") == old.count("\\)")  # no formula cut in two
        if old and whole and statement.count(old) == 1:
            return old, f"\\label{{{label}}} {old}"
    raise Refused("no-place", "no words at the head of this result stand once, so loom cannot place a label exactly")
