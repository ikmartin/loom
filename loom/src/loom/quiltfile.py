"""The quilt's own settings, shared and committed with it: `quilt.toml` at its top, read by every command and written by the viewer's Settings line by line (`person.write`), so the person's comments and order survive.

It holds the TeX engine, which a document's own `% !TEX program` line overrides, the folder New note writes in, the file the viewer opens the quilt on (`files.landing`), the https sites its HTML files may fetch from (`[widgets] sites`, each an origin as `SITE` has it), the prefix the library mints its ids under, which Settings does not show, the variants comments and suggestions may carry (`loom.variants`), who gets loom's orientation (`ORIENTED`), which agents' clients loom writes files for (`CLIENTS`), and where agents may not write: patterns as in `.gitignore`, from the quilt's top (`Pattern`), beside `quilt.toml` and loom's records in `.loom/`, which agents never write (`ALWAYS`); their own working files go in `.loom/agents/` (`WORKING`). Each change through loom rewrites, in the same act, Claude Code's project permission file (`claude`) and Codex's permission profile (`codex`) to match, for each client ticked, and the orientation tells every agent where to look. An agent may still suggest an edit to a file it may not write.

`[agents] scope`, patterns too, names the files loom's rules bind (`scope`), the whole quilt where it is empty: Claude Code loads the orientation only for work on them, and the orientation and Codex's block in `AGENTS.md` call the rest a plain repository. The deny binds wherever it points. `[files] ignore`, patterns again, names what loom leaves out of the quilt as though git ignored it (`ignore`, `loom.files.walk`); it keeps agents from nothing. `[widgets] read`, patterns once more, names what the quilt's HTML files may fetch though git or that ignore leaves it out of the tree (`reads`, `loom.widgets.listen`); it touches neither the tree nor agents.
"""

from __future__ import annotations

import contextlib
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
#: Every setting, by its table and key, with its default: pdfLaTeX, new notes in `notes/`, no file to open on, the library's own prefix (`library.store.PREFIX`), no place denied beyond `ALWAYS`, loom's rules binding the whole quilt, every agent given loom's orientation, files written for both clients, and nothing left out of the quilt beyond what git ignores.
DEFAULTS: dict[str, dict[str, Any]] = {
    "tex": {"engine": "pdflatex"},
    "notes": {"folder": "notes"},
    "viewer": {"open_on": ""},
    "widgets": {"sites": [], "read": []},
    "library": {"prefix": ""},
    "agents": {"deny": [], "scope": [], "orientation": "every", "clients": ["claude", "codex"]},
    "files": {"ignore": []},
}
#: A site a widget may fetch from, as an origin: `https://`, a host of letters, digits, dots and hyphens (no wildcard) and optionally a port; no path, query or `http`.
SITE = re.compile(r"https://[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?(?::[0-9]{1,5})?")
#: The settings that are lists of patterns as in `.gitignore` (`compile_pattern`), by table and key.
LISTS = (("agents", "deny"), ("agents", "scope"), ("files", "ignore"), ("widgets", "read"))
#: The agents' clients loom writes its orientation, modes and denies for, by their key in `[agents] clients`, with their names.
CLIENTS = {"claude": "Claude Code", "codex": "Codex"}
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
#: Codex's project config, quilt-relative, which it reads only once the person trusts the project, and loom's record of the lines it last wrote there, between `CODEX_BEGIN` and `CODEX_END`.
CODEX = Path(".codex") / "config.toml"
CODEX_RECORD = Path(".loom") / "codex-rules.json"
CODEX_BEGIN = "# loom wrote these lines from quilt.toml, and rewrites them with each change there"
CODEX_END = "# loom's lines end"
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
    if (table, key) in LISTS:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return "is a list of strings"
        return next(
            (
                f"holds an entry loom cannot use: {got}"
                for v in value
                if isinstance(got := compile_pattern(v, key), str)
            ),
            None,
        )
    if (table, key) == ("widgets", "sites"):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return "is a list of strings"
        return next((f"holds {json.dumps(v)}, which is no site: write https://, a host and, if it has one, :port, with no path, wildcard or http" for v in value if not _site(v)), None)  # fmt: skip
    if (table, key) == ("agents", "clients"):
        ok = isinstance(value, list) and all(v in CLIENTS for v in value)
        return None if ok else f"is a list of {', '.join(json.dumps(c) for c in CLIENTS)}"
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


def _site(text: str) -> bool:
    """Whether `text` is an origin a widget may fetch from (`SITE`), its port, where it has one, a real one."""
    return bool(SITE.fullmatch(text)) and int(text.rpartition(":")[2] if re.search(r":[0-9]+$", text) else 1) <= 65535


def save(quilt: Path, changes: dict[str, dict[str, Any]]) -> tuple[person.Read, str]:
    """Write `changes` into `quilt.toml`, every other line as it was, and the clients' permission files to match (`held`), in one act.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    changes : dict
        `{table: {key: value}}`, each a setting of `DEFAULTS` and a value `why_not` allows; a list of sites and each list of `LISTS` lose their repeats. Or `{"variants": [...]}`, every variant as `variants.save` takes them.

    Returns
    -------
    tuple of person.Read and str
        The settings as the file now holds them, and why a client's file was left behind them ('' where each holds them).

    Raises
    ------
    person.Refused
        A setting the quilt has not, a value it cannot be, or a file whose layout the edit would misread; nothing is written.
    """
    sites = changes.get("widgets")
    if isinstance(sites, dict) and isinstance(sites.get("sites"), list):
        changes = {**changes, "widgets": {**sites, "sites": list(dict.fromkeys(sites["sites"]))}}
    for table, key in LISTS:
        given = changes.get(table)
        if isinstance(given, dict) and isinstance(given.get(key), list):
            changes = {**changes, table: {**given, key: list(dict.fromkeys(given[key]))}}
            wrong = [got for v in given[key] if isinstance(v, str) and isinstance(got := compile_pattern(v, key), str)]
            if wrong:  # said as the person reads it, under the field they typed it in
                raise person.Refused(wrong[0])
    with _ACT:
        if "variants" in changes:
            changes = dict(changes)
            variants.save(path(quilt), changes.pop("variants"), FILE)
        if changes:
            person.write(path(quilt), changes, why_not, FILE)
        return read(quilt), held(quilt, create=True)


def held(quilt: Path, *, create: bool = False) -> str:
    """Bring Claude Code's permission file and Codex's profile into line with `quilt.toml` (`claude`, `codex`); why either was left, '' where neither was."""
    return "; ".join(why for why in (claude(quilt, create=create), codex(quilt, create=create)) if why)


def clients(quilt: Path) -> list[str]:
    """The clients the quilt's `[agents] clients` ticks, in `CLIENTS`' order."""
    ticked = read(quilt).settings["agents"]["clients"]
    return [c for c in CLIENTS if c in ticked]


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


def compile_pattern(text: str, key: str = "deny") -> Pattern | str:
    """`text` as a `Pattern` of the list `key` of `LISTS`, or why it is refused, in the person's words: negation (in the deny, a client's deny beats any allow, so none undoes it), a path that leaves the quilt, or nothing to match."""
    raw = text.strip()
    if raw.startswith("!") and key == "deny":
        return f"{raw} lets agents back in, which this list cannot do: an agent's app lets a refusal win over any permission"
    if raw.startswith("!"):
        return f"{raw} takes a pattern back, which this list cannot do: list only what it names"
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


def scope(read: person.Read) -> list[Pattern]:
    """`[agents] scope` as `read` holds it, compiled; empty where loom's rules bind the whole quilt."""
    return [p for v in read.settings["agents"]["scope"] if isinstance(p := compile_pattern(v, "scope"), Pattern)]


def ignore(read: person.Read) -> list[Pattern]:
    """`[files] ignore` as `read` holds it, compiled."""
    return [p for v in read.settings["files"]["ignore"] if isinstance(p := compile_pattern(v, "ignore"), Pattern)]


def reads(read: person.Read) -> list[Pattern]:
    """`[widgets] read` as `read` holds it, compiled."""
    return [p for v in read.settings["widgets"]["read"] if isinstance(p := compile_pattern(v, "read"), Pattern)]


def globs(p: Pattern) -> list[str]:
    """The entry as the globs of a Claude Code rule's `paths:`, from the quilt's top, which take a pattern's path and every file under it: an unanchored entry at any depth (`**/`), one ending in `/` as a folder alone; a brace, literal in `.gitignore` and a group to Claude Code, escaped."""
    at = re.sub(r"(?<!\\)([{}])", r"\\\1", p.body if p.anchored else f"**/{p.body}")
    return [f"{at}/**"] if p.directory else [at, f"{at}/**"]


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
    if not create and not file.parent.is_dir() or not file.exists() and "claude" not in clients(quilt):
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
        mine = [r for r in claude_rules(patterns(read(quilt))) if r not in theirs] if "claude" in clients(quilt) else []
        if denied == theirs + mine and before == mine:
            return ""
        data["permissions"] = {**allowed, "deny": theirs + mine}
        for at, said in ((file, data), (record, mine)):
            _replace(at, json.dumps(said, indent=2, ensure_ascii=False) + "\n")
    return ""


def codex_rules(quilt: Path, denying: list[Pattern]) -> list[str]:
    """The lines loom writes in Codex's config: a permission profile `loom`, the default, that reads everything and writes the project, `/tmp` and the temporary folder, but for `FILE`, `.loom/` outside `WORKING` and each entry, which it may read and not write.

    Codex takes a glob only to deny reading as well, so an unanchored entry or one with a glob names each file and folder of the quilt it hits now (`files.walk`), and the server writes the profile again when the quilt's files change.
    """
    from loom import files

    held = {".": "write", FILE: "read", ".loom": "read", WORKING.rstrip("/"): "write"}
    plain = [p for p in denying if exact(p)]
    held |= dict.fromkeys((p.body for p in plain), "read")
    if globbed := [p for p in denying if p not in plain]:
        found = files.walk(quilt)
        for rel in sorted(set(found.files) | set(found.folders)):
            parts = rel.split("/")
            prefixes = ("/".join(parts[:i]) for i in range(1, len(parts) + 1))
            if not any(at in held and held[at] == "read" for at in prefixes) and any(p.hits(rel, rel in found.folders) for p in globbed):  # fmt: skip
                held[rel] = "read"
    table = ", ".join(f"{json.dumps(at)} = {json.dumps(how)}" for at, how in held.items())
    profile = "permissions.loom.filesystem"
    return [CODEX_BEGIN, 'default_permissions = "loom"', f'{profile}.":root" = "read"', f'{profile}.":tmpdir" = "write"', f'{profile}.":slash_tmp" = "write"', f'{profile}.":workspace_roots" = {{ {table} }}', CODEX_END]  # fmt: skip


def exact(p: Pattern) -> bool:
    """Whether the entry names one path from the quilt's top, with no glob, which Codex's profile can name as it stands."""
    return p.anchored and not re.search(r"[*?\[\\]", p.body)


def codex(quilt: Path, *, create: bool = False) -> str:
    """Make Codex's project config hold loom's permission profile for `quilt.toml` as it stands (`codex_rules`), or none where Codex is not ticked, as `claude` does for Claude Code.

    Loom's lines stand first, as dotted keys, so no table of the person's swallows them; they are loom's while they read as its record says it wrote them (`CODEX_RECORD`). A file that does not read as TOML, lines of loom's the person edited, or a setting of the person's that would fight the profile (`default_permissions`, `sandbox_mode`, `[sandbox_workspace_write]`, `[permissions]`) leaves the file as it is, and the answer says why. A file that held only loom's lines goes with them.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    create : bool, default False
        Write the file where the quilt has no `.codex/` folder.

    Returns
    -------
    str
        '' where the file is as it should be; else why loom left it.
    """
    file, record = quilt / CODEX, quilt / CODEX_RECORD
    on = "codex" in clients(quilt)
    if not file.exists() and (not on or not create and not file.parent.is_dir()):
        return ""
    with _ACT:
        try:
            text = file.read_text(encoding="utf-8") if file.exists() else ""
            before = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
        except (OSError, ValueError):
            text, before = None, []
        lines = text.splitlines() if text is not None else []
        if CODEX_BEGIN in lines and CODEX_END in lines[lines.index(CODEX_BEGIN) :]:
            start = lines.index(CODEX_BEGIN)
            stop = lines.index(CODEX_END, start) + 1
            if lines[start:stop] != before:
                return f"{CODEX} holds lines of loom's that were edited, so loom left it as it is"
            lines[start:stop] = []
        elif not on:
            return ""
        theirs = "\n".join(lines).strip("\n")
        mine = codex_rules(quilt, patterns(read(quilt))) if on else []
        try:
            data = tomllib.loads(theirs) if text is not None else None
        except tomllib.TOMLDecodeError:
            data = None
        if data is None:
            return f"{CODEX} does not read as Codex's config, so loom left it as it is"
        fights = [
            k for k in ("default_permissions", "sandbox_mode", "sandbox_workspace_write", "permissions") if k in data
        ]
        if mine and fights:
            return f"{CODEX} sets {fights[0]} itself, so loom left it as it is"
        after = "\n".join(mine) + ("\n\n" if mine and theirs else "") + theirs + ("\n" if mine or theirs else "")
        if after == text and before == mine:
            return ""
        if after.strip():
            _replace(file, after)
        else:
            file.unlink(missing_ok=True)
            with contextlib.suppress(OSError):  # a folder holding something else stays
                file.parent.rmdir()
        _replace(record, json.dumps(mine, indent=2, ensure_ascii=False) + "\n")
    return ""


def _replace(at: Path, text: str) -> None:
    """Write `text` over `at` through a temporary file beside it and a rename."""
    at.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=at.parent, prefix=f".{at.stem}.")
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(text)
    os.replace(temporary, at)
