"""The quilt's own settings, shared and committed with it: `quilt.toml` at its top, read by every command and written by the viewer's Settings line by line (`person.write`), so the person's comments and order survive.

It holds the TeX engine, which a document's own `% !TEX program` line overrides, the folder New note writes in, the file the viewer opens the quilt on (`files.landing`), the prefix the library mints its ids under, which Settings does not show, the variants comments and suggestions may carry (`loom.variants`), who gets loom's orientation (`ORIENTED`), and where agents may not write: patterns as in `.gitignore`, from the quilt's top (`Pattern`), beside `quilt.toml` and loom's records in `.loom/`, which agents never write (`ALWAYS`); their own working files go in `.loom/agents/` (`WORKING`). Each change through loom rewrites Claude Code's project permission file to match in the same act (`claude`), and the orientation tells every agent where to look. An agent may still suggest an edit to a file it may not write.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import tomllib
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from loom import person, variants

#: The file, at the quilt's top.
FILE = "quilt.toml"
#: Every setting, by its table and key, with its default: pdfLaTeX, new notes in `notes/`, no file to open on, the library's own prefix (`library.store.PREFIX`), no place denied beyond `ALWAYS`, every agent given loom's orientation.
DEFAULTS: dict[str, dict[str, Any]] = {
    "tex": {"engine": "pdflatex"},
    "notes": {"folder": "notes"},
    "viewer": {"open_on": ""},
    "library": {"prefix": ""},
    "agents": {"deny": [], "orientation": "every"},
}
#: Each engine, by its name in the file and in `% !TEX program`, with the flag latexmk runs it by.
ENGINES = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}
#: Who gets loom's orientation: every agent, as a rule; every agent but the roles whose files opt out of it; or none until it asks, the orientation then a skill, which the roles naming it start with (`loom.modes`, `loom.roles`).
ORIENTED = ("every", "except", "request")
#: What no agent writes, whatever the list says: this file and loom's own folder, but for what is in `WORKING`.
ALWAYS = (FILE, ".loom/")
#: The one folder of `.loom/` agents write, for their working files.
WORKING = ".loom/agents/"
#: The rest of `.loom/` as Claude Code's rules name it, no allow of `WORKING` beating a deny of the whole: the files at its top, each with an extension, and each of loom's folders, v0.1's `records` among them. A record loom gains elsewhere in `.loom/` is added here.
RECORDS = (".loom/*.*", *(f".loom/{folder}/**" for folder in ("library", "local", "cache", "records")))
#: Claude Code's project permission file, quilt-relative, and loom's record of the rules it last wrote there, so a rule of the person's is never taken out.
CLAUDE = Path(".claude") / "settings.json"
RECORD = Path(".loom") / "claude-rules.json"
#: A document's own engine, as TeXShop and TeXworks read it from its first lines.
_PROGRAM = re.compile(r"^%\s*!\s*TEX\s+(?:TS-)?program\s*=\s*([A-Za-z]+)", re.I | re.M)
#: Held from reading the deny list to writing Claude Code's file, so two clicks at once lose neither.
_ACT = threading.RLock()


def around(folder: Path) -> Path:
    """The quilt `folder` stands in: the nearest folder from it upward that holds `quilt.toml` or `.loom/`, a git repository inside a quilt being the quilt's; `folder` itself where none does.

    The search stops below the person's home folder and the filesystem's root, neither of which is taken for a quilt.
    """
    folder, home = folder.resolve(), Path.home().resolve()
    for at in (folder, *folder.parents):
        if at in (home, at.parent):
            break
        if (at / FILE).is_file() or (at / ".loom").is_dir():
            return at
    return folder


@dataclass(frozen=True)
class Pattern:
    """One entry of `[agents] deny`, as `.gitignore` reads it: the text as written, its `body` without the `/` at either end and the regex that is, from the quilt's top where `anchored` (a `/` before or inside it), else at any depth; `directory` where it ends in `/` and so names a folder alone."""

    text: str
    body: str
    anchored: bool
    directory: bool
    regex: re.Pattern[str]

    def hits(self, rel: str, folder: bool = False) -> bool:
        """Whether this entry keeps agents from the quilt-relative `rel` (a folder where `folder`): it names `rel`, or a folder `rel` is in."""
        parts = rel.split("/")
        for i in range(1, len(parts) + 1):
            if (folder or i < len(parts) or not self.directory) and self.regex.fullmatch("/".join(parts[:i])):
                return True
        return False


def path(quilt: Path) -> Path:
    """The quilt's `quilt.toml`, which need not exist."""
    return quilt / FILE


def stamp(quilt: Path) -> tuple[int, int] | None:
    """The file's time and size, a change in which is a change of the quilt's settings; None where there is none."""
    try:
        st = path(quilt).stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def read(quilt: Path) -> person.Read:
    """The quilt's settings as `quilt.toml` holds them now.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    person.Read
        Every setting, a default where the file holds none or one loom cannot use; `problems` names each of those and each the quilt has not, and the variants by id under `variants` (`variants.read`); a file that does not read gives the defaults and says so.
    """
    settings, problems = copy.deepcopy(DEFAULTS), []
    try:
        data = tomllib.loads(path(quilt).read_text(encoding="utf-8")) if stamp(quilt) else {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
        data = {}
        problems.append(("", f"{FILE} does not read ({unread}); loom uses its defaults and writes nothing there"))
    for table, keys in DEFAULTS.items():
        held = data.get(table, {})
        if not isinstance(held, dict):
            problems.append((table, f"{table} is not a table; ignored"))
            continue
        for key in [*(k for k in keys if k in held), *(k for k in held if k not in keys)]:
            why = why_not(table, key, held[key])
            if why:
                problems.append((table, f"{table}.{key} {why}; ignored"))
            else:
                settings[table][key] = held[key]
    settings["variants"], passed = variants.read(data.get("variants"))
    return person.Read(settings, problems + passed)


def why_not(table: str, key: str, value: Any) -> str | None:
    """Why `value` cannot be `table.key` of a quilt, said after its name; None where it can."""
    if key not in DEFAULTS.get(table, {}):
        return "is no setting of the quilt's"
    if (table, key) == ("agents", "deny"):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return "is a list of strings"
        return next(
            (f"holds an entry loom cannot use: {got}" for v in value if isinstance(got := compile_pattern(v), str)),
            None,
        )
    if not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f]", value):
        return "is a string on one line"
    if key == "prefix" and value and not re.fullmatch(r"[A-Za-z0-9]+", value):
        return "is letters and digits"
    if key == "folder":
        parts = PurePosixPath(value.strip("/")).parts
        if not parts or value.startswith(("/", "~")) or any(p == ".." or p.startswith(".") for p in parts):
            return "names a folder inside the quilt, such as notes"
    if key == "orientation" and value not in ORIENTED:
        return f"is one of {', '.join(json.dumps(o) for o in ORIENTED)}"
    if key == "engine" and value not in ENGINES:
        return f"is one of {', '.join(json.dumps(e) for e in ENGINES)}"
    return None


def save(quilt: Path, changes: dict[str, dict[str, Any]]) -> tuple[person.Read, str]:
    """Write `changes` into `quilt.toml`, every other line as it was, and Claude Code's permission file to match, in one act.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    changes : dict
        `{table: {key: value}}`, each a setting of `DEFAULTS` and a value `why_not` allows; a deny list loses its repeats. Or `{"variants": [...]}`, every variant as `variants.save` takes them.

    Returns
    -------
    tuple of person.Read and str
        The settings as the file now holds them, and why Claude Code's file was left behind them ('' where it holds them).

    Raises
    ------
    person.Refused
        A setting the quilt has not, a value it cannot be, or a file whose layout the edit would misread; nothing is written.
    """
    agents = changes.get("agents")
    if isinstance(agents, dict) and isinstance(agents.get("deny"), list):
        changes = {**changes, "agents": {**agents, "deny": list(dict.fromkeys(agents["deny"]))}}
        wrong = [got for v in agents["deny"] if isinstance(v, str) and isinstance(got := compile_pattern(v), str)]
        if wrong:  # said as the person reads it, under the field they typed it in
            raise person.Refused(wrong[0])
    with _ACT:
        if "variants" in changes:
            changes = dict(changes)
            variants.save(path(quilt), changes.pop("variants"), FILE)
        if changes:
            person.write(path(quilt), changes, why_not, FILE)
        return read(quilt), claude(quilt, create=True)


def engine(quilt: Path, document: str) -> str:
    """The engine a document compiles with.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.

    Returns
    -------
    str
        One of `ENGINES`: the document's own `% !TEX program` line's (`program`) where it names one, else `[tex] engine`.
    """
    return program(quilt, document) or str(read(quilt).settings["tex"]["engine"])


def program(quilt: Path, document: str) -> str | None:
    """The engine `document`'s own `% !TEX program` line names in its first 20 lines, where it is one of `ENGINES`; None otherwise."""
    try:
        with (quilt / document).open(encoding="utf-8", errors="replace") as f:
            head = "".join(f.readline() for _ in range(20))
    except OSError:
        return None
    found = _PROGRAM.search(head)
    return found[1].lower() if found and found[1].lower() in ENGINES else None


def compile_pattern(text: str) -> Pattern | str:
    """`text` as a `Pattern`, or why it is refused, in the person's words: negation (a client's deny beats any allow, so none undoes it), a path that leaves the quilt, or nothing to match."""
    raw = text.strip()
    if raw.startswith("!"):
        return f"{raw} lets agents back in, which this list cannot do: an agent's app lets a refusal win over any permission"
    body = raw.strip("/")
    if not body or raw.startswith(("//", "~")) or ".." in PurePosixPath(body).parts:
        return f"{raw or 'An empty pattern'} names no place in this quilt"
    anchored = raw.startswith("/") or "/" in body
    return Pattern(raw, body, anchored, raw.endswith("/"), re.compile(("" if anchored else "(?:.*/)?") + _glob(body)))


def _glob(body: str) -> str:
    """A gitignore glob as a regex: `*` and `?` stop at `/`, `**` crosses folders, `[...]` is a class, and a backslash takes the next character as itself."""
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            out.append(re.escape(body[i + 1]))
            i += 2
        elif body.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif body.startswith("**", i):
            out.append(".*")
            i += 2
        elif c in "*?":
            out.append("[^/]*" if c == "*" else "[^/]")
            i += 1
        elif c == "[" and (close := body.find("]", i + 2)) != -1:
            inner = body[i + 1 : close]
            out.append("[" + ("^" + inner[1:] if inner.startswith("!") else inner).replace("\\", "\\\\") + "]")
            i = close + 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


def patterns(read: person.Read) -> list[Pattern]:
    """`[agents] deny` as `read` holds it, compiled."""
    return [p for v in read.settings["agents"]["deny"] if isinstance(p := compile_pattern(v), Pattern)]


def keeps(quilt: Path, path: Path) -> str | None:
    """What keeps agents from writing `path`, a file in the quilt or out of it: `quilt.toml`, `.loom/` outside `WORKING`, or the first entry of the list naming it; None where agents may write it, and for any path outside the quilt."""
    real = Path(os.path.realpath(path))
    if not real.is_relative_to(top := Path(os.path.realpath(quilt))):
        return None
    rel = real.relative_to(top).as_posix()
    if rel == FILE or (rel.startswith(".loom/") and not rel.startswith(WORKING)):
        return FILE if rel == FILE else ".loom/"
    return next((p.text for p in patterns(read(quilt)) if p.hits(rel)), None)


def marks(quilt: Path, files: list[str], bare: Collection[str] = ()) -> dict[str, dict[str, Any]]:
    """What the file tree marks: each listed file, and each folder, that agents may not write.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    files : list of str
        The files the tree lists, quilt-relative.
    bare : collection of str, default ()
        The folders it shows that hold none of them.

    Returns
    -------
    dict
        By quilt-relative path: `by`, the entry that keeps agents out, or `quilt.toml` itself; `always` where nothing in Settings changes that; `own` where a click on its mark lets agents write it again, as every entry keeping them out names nothing listed outside it. A folder agents may write that holds what they may not says `partial`, the outermost of those from inside it, and a click keeps agents out of it whole. A path agents may write, holding nothing kept from them, is absent.
    """
    denying = patterns(read(quilt))
    reach = {p.text: [*(f for f in files if p.hits(f)), *(d for d in bare if p.hits(d, True))] for p in denying}
    folders = sorted({str(PurePosixPath(f).parents[i]) for f in files for i in range(f.count("/"))} | set(bare))
    out: dict[str, dict[str, Any]] = {}
    for rel, folder in [*((f, False) for f in files), *((d, True) for d in folders)]:
        if rel == FILE:
            out[rel] = {"by": FILE, "always": True, "own": False}
            continue
        hits = [p.text for p in denying if p.hits(rel, folder)]
        if hits:
            own = all(f == rel or f.startswith(f"{rel}/") for h in hits for f in reach[h])
            out[rel] = {"by": hits[0], "always": False, "own": own}
    for d in (d for d in folders if d not in out):  # a folder agents may write, holding what they may not
        inside = [
            p
            for p in out
            if p.startswith(f"{d}/") and "partial" not in out[p] and PurePosixPath(p).parent.as_posix() not in out
        ]
        if inside:
            out[d] = {"by": "", "always": False, "own": True, "partial": [p.removeprefix(f"{d}/") for p in inside]}
    return out


def toggle(
    quilt: Path, rel: str, folder: bool, files: list[str], bare: Collection[str] = ()
) -> tuple[person.Read, str]:
    """Keep agents out of a file or folder they may write, or let them back into one they may not, as a click on its mark in the file tree does.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    rel : str
        The file or folder, quilt-relative.
    folder : bool
        Whether `rel` is a folder.
    files : list of str
        The files the tree lists, against which `marks` judges.
    bare : collection of str, default ()
        The folders it shows that hold none of them.

    Returns
    -------
    tuple of person.Read and str
        What `save` returns. Keeping agents out adds `/rel`, or `/rel/` for a folder, its glob characters escaped; letting them back removes every entry that keeps them out.

    Raises
    ------
    person.Refused
        `rel` is always kept from agents, or an entry keeping them out names more than it (`marks`' `own`); nothing is written.
    """
    with _ACT:
        mark = marks(quilt, files, bare).get(rel)
        deny = list(read(quilt).settings["agents"]["deny"])
        if mark is None or "partial" in mark:
            deny.append("/" + re.sub(r"([*?\[\]\\])", r"\\\1", rel) + ("/" if folder else ""))
        elif mark["always"] or not mark["own"]:
            raise person.Refused(f"{rel} is kept from agents by {mark['by']}, which a click here does not change")
        else:
            deny = [v for v in deny if not (isinstance(p := compile_pattern(v), Pattern) and p.hits(rel, folder))]
        return save(quilt, {"agents": {"deny": deny}})


def claude_rules(denying: list[Pattern]) -> list[str]:
    """Claude Code's `Edit` denies for `FILE`, `RECORDS` and each entry, from the quilt's top: an unanchored entry at any depth, an entry without `/` at its end as a file and as a folder."""
    rules = [f"Edit(/{at})" for at in (FILE, *RECORDS)]
    for p in denying:
        at = f"/{p.body}" if p.anchored else f"/**/{p.body}"
        rules += [f"Edit({at}/**)"] if p.directory else [f"Edit({at})", f"Edit({at}/**)"]
    return rules


def claude(quilt: Path, *, create: bool = False) -> str:
    """Make Claude Code's project permission file deny agents just the places `quilt.toml` keeps them from (`claude_rules`).

    The person's own rules and settings in the file are kept: loom's rules are those its record says it wrote (`RECORD`), so a rule the person wrote before loom wrote the same is never taken out.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    create : bool, default False
        Write the file where the quilt has no `.claude/` folder; otherwise such a quilt is left as it is.

    Returns
    -------
    str
        '' where the file holds those rules now, written or already so; else why loom left it, as for a file that does not read as Claude Code's settings.
    """
    file, record = quilt / CLAUDE, quilt / RECORD
    if not create and not file.parent.is_dir():
        return ""
    with _ACT:
        try:
            data = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
            before = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
        except (OSError, ValueError):
            data, before = None, []
        allowed = data.get("permissions", {}) if isinstance(data, dict) else None
        denied = allowed.get("deny", []) if isinstance(allowed, dict) else None
        if not isinstance(data, dict) or not isinstance(allowed, dict) or not isinstance(denied, list):
            return f"{CLAUDE} does not read as Claude Code's settings, so loom left it as it is"
        before = before if isinstance(before, list) else []
        theirs = [r for r in denied if r not in before]
        mine = [r for r in claude_rules(patterns(read(quilt))) if r not in theirs]
        if denied == theirs + mine and before == mine:
            return ""
        data["permissions"] = {**allowed, "deny": theirs + mine}
        for at, said in ((file, data), (record, mine)):
            at.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(dir=at.parent, prefix=f".{at.stem}.")
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(json.dumps(said, indent=2, ensure_ascii=False) + "\n")
            os.replace(temporary, at)
    return ""
