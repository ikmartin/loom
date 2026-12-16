"""Loom's check of the quilt's Lean project, `lean/`, which loom runs itself at two speeds, and its results, one line each in a log loom owns.

The incremental speed builds the project with Lake as an agent's own `lake build` would, reusing what is built (only the modules that last held the declarations named, where those still hold them), and reads each declaration from that build with loom's probe (`assets/lean/Probe.lean`); the record speed has Lake delete the project's own build, builds it again from clean, and has the probe replay every declaration of the project in Lean's kernel. Every run of Lake or Lean is fenced (`fence.lean`): it reads the project, its packages and the toolchain, writes only Lake's output for the project itself and loom's folder for the run in its cache, and reaches no network; where the fence cannot be put up, as off macOS, loom refuses rather than run Lean unfenced. Lake's output stays in the project's own `.lake/`, less its packages, where Lake puts it and every Lean project keeps it out of git: Lake decides where its build goes (P17), its traces rebuild whatever a source changed, so nothing left there steers a check, and the agent's builds and its editor's share it.

Each check appends one line to `LOG`: the declarations read, each with its statement's hash, the axioms it rests on and Lean's verdict; the toolchain; the hash of the Lake manifest and of each pinned dependency; the speed. Its words are Lean's verdict, never "verified" and never the person's. Fetching what the project pins uses the network and is the person's act alone (`fetch`), never part of a check.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, fence

#: The quilt's Lake project, quilt-relative.
LEAN = Path("lean")
#: The log of Lean's results, quilt-relative.
LOG = Path(".loom") / "lean.jsonl"
#: The fields of its one event, `ran`; written down here alone.
FIELDS = ("id", "event", "time", "by", "speed", "toolchain", "dependencies", "sources", "build", "replay", "errors", "declarations")  # fmt: skip
#: Loom's probe, run with `lean --run` inside the fence.
PROBE = Path(__file__).parent / "assets" / "lean" / "Probe.lean"
#: The axioms `#print axioms` takes as a proof's own: any other, `sorryAx` among them, is named in a verdict.
STANDARD = ("propext", "Classical.choice", "Quot.sound")
#: A toolchain of Lean's own releases, as `lean-toolchain` names it: the only kind elan is asked to fetch.
OFFICIAL = re.compile(r"leanprover/lean4:v\d+\.\d+\.\d+(-rc\d+)?")
#: The project's files that say what Lake builds, besides its modules.
CONFIG = ("lakefile.toml", "lakefile.lean", "lean-toolchain", "lake-manifest.json")
#: The longest a step may run, in seconds: a rebuild of a project whose Mathlib is whole, on a loaded machine.
TIMEOUT = 3600
#: How many fetches git may have started for itself at once in one run of Lake: a partial clone fetches an object it lacks so, one at a time.
NESTED = 5
#: The most of Lean's errors, and of a failed replay's output, a record keeps.
KEPT = 40
_ERROR = re.compile(r"^error: (?:\./)?\S+\.lean:\d+:\d+: ")
#: What Lake says when the fence refused it a file, and when it reached for a dependency.
_DENIED = re.compile(r"operation not permitted", re.I)
_FETCHING = re.compile(
    r"/\.lake/packages/|\bgit (clone|fetch|checkout)\b|fetching revision|failed to fetch|unable to access|could not resolve|failed to connect",
    re.I,
)
_ENDS = ("error:", "warning:", "info:", "trace:", "✖", "⚠", "✔", "Some required", "Build ", "- ")


class Refused(Exception):
    """Loom did not run Lean, in a sentence for the person or the agent; nothing was recorded."""


@dataclass(frozen=True)
class Project:
    """The quilt's Lake project as a run needs it: its folder, its toolchain's name and folder, its package's name and libraries, and loom's folder for its runs."""

    quilt: Path
    folder: Path
    toolchain: str
    tools: Path
    name: str
    libraries: tuple[str, ...]
    run: Path


def check(quilt: Path, names: tuple[str, ...] = (), *, record: bool = False, say: Callable[[str], None] = lambda _: None) -> dict[str, Any]:  # fmt: skip
    """Build the quilt's Lean project inside the fence, read what Lean built, and append the result to `LOG`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    names : tuple of str, default ()
        The declarations to read; () for every one of the project's own.
    record : bool, default False
        The record speed: Lake deletes the project's build, builds it from clean, and every declaration is replayed in Lean's kernel. Default the incremental speed, which reuses what is built and replays nothing.
    say : callable, optional
        Told each step as it starts, in words.

    Returns
    -------
    dict
        The record as appended, `FIELDS` its keys.

    Raises
    ------
    Refused
        Off macOS, where the fence cannot be put up, where the project or what it pins is missing, while loom already runs Lean for the quilt, and where the Lean changed while loom read it.
    """
    p = _project(quilt)
    missing = [n for n, e in _pinned(p.folder).items() if not e["here"]]
    if missing:
        raise Refused(f"lean/ pins {', '.join(missing)}, which is not fetched here; the person runs loom lean fetch")
    # an incremental check of named declarations builds only the modules Lean last found them in, and the whole project where one is not there now
    hint = {r["name"]: r.get("module") for r in latest(quilt)} if names and not record else {}
    with _running(p):
        before = (_sources(p.folder), _pinned(p.folder))
        if record:
            say("deleting the project's build, for a build from clean")
            _lake(p, ["clean", p.name])
        mods = [m for row in _query(p, [f"{lib}:modules" for lib in p.libraries]) for m in row]
        aim = sorted({str(hint.get(n)) for n in names}) if names and all(hint.get(n) in mods for n in names) else []
        while True:
            say(f"building {', '.join(aim) if aim else 'the project'}" + (" from clean" if record else ", reusing what is built"))  # fmt: skip
            built, errors, failed, good = _build(p, mods, aim)
            say("replaying every declaration in Lean's kernel" if record else "reading what Lean built")
            found = _probe(p, good, names, record) if good else {"replay": None, "declarations": []}
            if not aim or set(names) <= {d["name"] for d in found["declarations"]}:
                break
            aim = []
        if (_sources(p.folder), _pinned(p.folder)) != before:
            raise Refused("the Lean changed while loom read it; check again once it is still")
    entry = {
        "event": "ran",
        "by": "loom",
        "speed": "record" if record else "incremental",
        "toolchain": p.toolchain,
        "dependencies": dependencies(p.folder, before[1]),
        "sources": before[0],
        "build": built.returncode,
        "replay": found["replay"],
        "errors": errors[:KEPT],
        "declarations": _verdicts(found, names, bool(failed)),
    }
    with door.lock(quilt):
        made = door.draw("l", {r["id"] for r in read(quilt)[0]})
        entry = {"id": made, "time": datetime.now(UTC).isoformat(timespec="seconds"), **entry}
        door.append(quilt / LOG, {k: entry[k] for k in FIELDS})
    return entry


def read(quilt: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """The quilt's Lean results in the order loom ran them, and each line of `LOG` that does not read.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.

    Returns
    -------
    tuple of list of dict and list of str
        A line with other fields than `FIELDS`, or an id made twice, is a problem and not a result.
    """
    out: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    try:
        lines = door.lines(quilt / LOG)
    except FileNotFoundError:
        lines = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            e = json.loads(line)
            if not isinstance(e, dict) or set(e) != set(FIELDS) or e["event"] != "ran":
                raise ValueError("an unknown event or field")
            if not re.fullmatch(r"l-[a-z2-7]{8}", str(e["id"])) or e["id"] in out:
                raise ValueError(f"a malformed or repeated id {e['id']!r}")
            out[e["id"]] = e
        except (ValueError, KeyError, TypeError) as why:
            problems.append(f"{LOG.as_posix()} line {n}: {why}")
    return list(out.values()), problems


def latest(quilt: Path, built: bool = False) -> list[dict[str, Any]]:
    """Lean's latest verdict on each declaration loom has read, by name, each row with its record's `id`, `time` and `speed`, and `current`: whether the project's sources and what it pins are as that record read them (P3: computed, never stored).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    built : bool, default False
        Only rows of checks in which Lean built the declaration, so read its statement: what it states and names as Lean last knew it, which a failed build or a missing name does not erase.

    Returns
    -------
    list of dict
        One row for each declaration, in name order.
    """
    results, _ = read(quilt)
    folder = quilt / LEAN
    now = (_sources(folder), dependencies(folder)["hash"]) if folder.is_dir() else None
    rows: dict[str, dict[str, Any]] = {}
    for r in results:
        current = now == (r["sources"], r["dependencies"]["hash"])
        for d in (d for d in r["declarations"] if not built or "statement" in d):
            rows[d["name"]] = {**d, "id": r["id"], "time": r["time"], "speed": r["speed"], "current": current}
    return [rows[n] for n in sorted(rows)]


def said(row: dict[str, Any], speed: str) -> str:
    """One declaration's verdict as loom prints it and an agent repeats it: Lean's, never verified and never the person's.

    Parameters
    ----------
    row : dict
        A row of a record's `declarations`, or of `latest`.
    speed : str
        The record's speed, `incremental` or `record`.

    Returns
    -------
    str
        One sentence, without its final stop.
    """
    name, replayed = row["name"], " on its kernel's replay" if speed == "record" else ""
    standard = ", ".join(a for a in row.get("axioms", []) if a in STANDARD) or "no axiom"
    beyond = ", ".join(a for a in row.get("beyond", []) if a != "sorryAx")
    return {
        "accepted": f"Lean accepted {name}{replayed}, resting on {standard}",
        "sorry": f"Lean accepted {name}{replayed} only with sorry: it rests on sorryAx"
        + (f", and on {beyond} beyond Lean's standard three" if beyond else ""),
        "axioms": f"Lean accepted {name}{replayed}, resting on {beyond} beyond Lean's standard three",
        "failed": f"Lean did not build {name}: its module, or one it imports, failed, or it does not exist",
        "rejected": f"Lean's kernel rejected the build holding {name} on replay",
        "missing": f"Lean's build of lean/ holds no declaration {name}",
    }[row["verdict"]]


def fetch(quilt: Path, say: Callable[[str], None] = lambda _: None) -> list[str]:
    """Fetch what the quilt's Lean project pins, on the person's word: its toolchain through elan, each dependency at the revision its manifest pins, Mathlib's build from Mathlib's cache, and the build of what the project imports.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    say : callable, optional
        Told each step as it starts, in words.

    Returns
    -------
    list of str
        What was fetched or built, in words.

    Raises
    ------
    Refused
        Off macOS, where the fence cannot be put up, without elan, and where a step fails.

    Notes
    -----
    The network is opened for this act alone. elan installs a toolchain of Lean's own releases (`OFFICIAL`) unfenced, as the person's own elan would; every run of Lake, whose configurations are programs, is fenced with the network open, writing only the project's `.lake/` and Mathlib's cache folder. The manifest is never rewritten: a revision it does not pin is never fetched, and no Lake update runs.
    """
    _fenceable()
    folder = quilt / LEAN
    name = _toolchain(folder)
    done: list[str] = []
    if not (_elan_home() / "toolchains" / _folder_of(name) / "bin" / "lake").is_file():
        elan = shutil.which("elan") or str(_elan_home() / "bin" / "elan")
        if not os.access(elan, os.X_OK):
            raise Refused(
                "elan, Lean's toolchain manager, is not installed; install it, then run loom lean fetch again"
            )
        say(f"installing the toolchain {name} with elan")
        got = subprocess.run([elan, "toolchain", "install", name], capture_output=True, text=True, errors="replace", check=False)  # fmt: skip
        if got.returncode != 0:
            raise Refused(f"elan could not install {name}:\n" + _tail(got.stdout + got.stderr))
        done.append(f"the toolchain {name}")
    p = _project(quilt)
    with _running(p):
        manifest = _digest(folder / "lake-manifest.json")
        if "mathlib" in _pinned(folder):
            say("fetching each pinned dependency and Mathlib's build from Mathlib's cache")
            got = _lake(p, ["exe", "cache", "get"], fetching=True)
            if got.returncode != 0:
                raise Refused("Mathlib's cache could not be fetched:\n" + _tail(got.stdout + got.stderr))
            done.append("Mathlib's build, from its cache")
        say("fetching each pinned dependency and building what the project imports from them")
        mods = [m for row in _query(p, [f"{lib}:modules" for lib in p.libraries], fetching=True) for m in row]
        outside = sorted({i for row in _query(p, [f"+{m}:imports" for m in mods], fetching=True) for i in row} - set(mods))  # fmt: skip
        # only what the project imports from its dependencies: a build of its own modules is a check's, and runs with the network shut
        built = _lake(p, ["build", *(f"+{m}" for m in outside)], fetching=True) if outside else None
        if built is not None and built.returncode != 0:
            raise Refused("Lake could not build what lean/ imports:\n" + _tail(built.stdout + built.stderr))
        if _digest(folder / "lake-manifest.json") != manifest:
            raise Refused("Lake rewrote lean/lake-manifest.json while fetching; loom fetches only what it pins")
    return [*done, *(f"{n} at {e['rev'][:12]}" for n, e in _pinned(folder).items()), *(f"the build of {m}" for m in outside)]  # fmt: skip


def _project(quilt: Path) -> Project:
    """The quilt's Lake project, refused (`Refused`) where loom cannot run Lean on it here: off macOS, without the fence, without a project, its toolchain, or with a folder of it that is a link."""
    _fenceable()
    folder = quilt / LEAN
    for f in (folder, folder / ".lake", folder / ".lake" / "build"):
        if f.is_symlink() or (f.exists() and not f.is_dir()):
            raise Refused(f"{f.relative_to(quilt)} is not a folder of the project's own; remove it and ask again")
    if not any((folder / c).is_file() for c in CONFIG[:2]):
        raise Refused(f"the quilt has no Lake project in {LEAN}/")
    name = _toolchain(folder)
    tools = _elan_home() / "toolchains" / _folder_of(name)
    if not (tools / "bin" / "lake").is_file():
        raise Refused(f"the toolchain {name} is not installed here; the person runs loom lean fetch")
    run = fence.cache_dir() / "lean" / hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:16]
    p = Project(quilt, folder.resolve(), name, tools.resolve(), "", (), run)
    if fence.lean_leaks([p.folder, p.tools]):
        raise Refused(
            "the Lean project or its toolchain lies in a folder that holds your own files, which the sandbox would open"
        )
    config = _config(p)
    libs = config.get("lean_lib", [])
    libraries = tuple(str(lib["name"]) for lib in (libs if isinstance(libs, list) else []) if isinstance(lib, dict) and "name" in lib)  # fmt: skip
    if not libraries or not isinstance(config.get("name"), str):
        raise Refused(f"{LEAN}/'s Lake configuration names no package or no Lean library loom could build")
    return Project(quilt, p.folder, name, p.tools, config["name"], libraries, run)


def _pinned(folder: Path) -> dict[str, dict[str, Any]]:
    """Each package the project's manifest pins, by name: its revision, whether it is fetched here, and its hash, of its manifest entry, its checkout's commit and its own Lake configuration, so that a new revision or an edit to its manifest changes it."""
    try:
        manifest = json.loads((folder / "lake-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    packages = manifest.get("packages", []) if isinstance(manifest, dict) else []
    where = _packages(folder)
    out: dict[str, dict[str, Any]] = {}
    for e in packages if isinstance(packages, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str):
            continue
        pkg = where / e["name"]
        try:
            head: str | None = (pkg / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        except OSError:
            head = None
        own = {c: _digest(pkg / c) for c in CONFIG}
        out[e["name"]] = {"rev": str(e.get("rev", "")), "here": pkg.is_dir(), "hash": _hash([e, head, own])}
    return out


def _packages(folder: Path) -> Path:
    """The folder the project's packages are fetched into: its manifest's `packagesDir`, else Lake's `.lake/packages`."""
    try:
        manifest = json.loads((folder / "lake-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = None
    return folder / str((manifest.get("packagesDir") if isinstance(manifest, dict) else None) or ".lake/packages")


def dependencies(folder: Path, packages: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """What a record says of what the project pins.

    Parameters
    ----------
    folder : Path
        The Lake project.
    packages : dict, optional
        Its packages as `_pinned` reads them; default read now.

    Returns
    -------
    dict
        `manifest`, the hash of `lake-manifest.json`; `packages`, each package's pinned revision and hash; `hash`, one hash of them all, which a new pinned revision or an edit to any manifest changes.
    """
    manifest = _digest(folder / "lake-manifest.json")
    packages = _pinned(folder) if packages is None else packages
    hashes = {n: e["hash"] for n, e in packages.items()}
    return {"hash": _hash([manifest, hashes]), "manifest": manifest, "packages": {n: {"rev": e["rev"], "hash": e["hash"]} for n, e in packages.items()}}  # fmt: skip


def _fenceable() -> None:
    """Refuse (`Refused`) where Lean cannot run fenced: off macOS, the one system with the fence, and where it cannot be put up."""
    if sys.platform != "darwin":
        raise Refused("loom runs Lean only inside macOS's sandbox, which this system lacks, and never runs it unfenced")
    why = fence.lean_state()
    if why is not None:
        raise Refused(f"the sandbox Lean runs in cannot be put up here ({why}), and loom never runs Lean unfenced")


@contextlib.contextmanager
def _running(p: Project) -> Iterator[None]:
    """Hold loom's lock on running Lean for the project, its run folder's home and temporary folder made empty; refused while another run holds it."""
    p.run.mkdir(parents=True, exist_ok=True)
    with open(p.run / "lock", "a+b") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("loom is already running Lean for this quilt; ask again once it is done") from None
        for sub in ("home", "tmp"):
            shutil.rmtree(p.run / sub, ignore_errors=True)
            (p.run / sub).mkdir()
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _build(p: Project, mods: list[str], aim: list[str]) -> tuple[subprocess.CompletedProcess[str], list[str], set[str], list[str]]:  # fmt: skip
    """Build the modules `aim` names, or the project's libraries; Lake's run, Lean's errors, the modules that failed or import one that did, and those to read: `aim` with the project's modules it imports, or every module, less those failed."""
    built = _lake(p, ["build", "--no-cache", *((f"+{m}" for m in aim) if aim else p.libraries)])
    said = built.stdout + built.stderr
    errors, failed = _failures(said)
    if built.returncode != 0 and (not failed or _DENIED.search(said)):
        raise _refusal(said, "Lake could not build lean/ writing only its own output")
    imports = dict(zip(mods, _query(p, [f"+{m}:imports" for m in mods]), strict=True)) if failed or aim else {}
    while failed and (more := {m for m in mods if m not in failed and set(imports[m]) & failed}):
        failed |= more
    wanted, todo = set(aim), list(aim)
    while todo:
        for m in imports[todo.pop()]:
            if m in imports and m not in wanted:
                wanted.add(m)
                todo.append(m)
    return built, errors, failed, [m for m in mods if (m in wanted or not aim) and m not in failed]


def _lake(p: Project, args: list[str], *, fetching: bool = False) -> subprocess.CompletedProcess[str]:
    """Run the toolchain's own `lake` with `args` in the project, fenced (`_fenced`)."""
    return _fenced(p, [str(p.tools / "bin" / "lake"), *args], fetching=fetching)


def _fenced(p: Project, argv: list[str], *, fetching: bool = False) -> subprocess.CompletedProcess[str]:
    """Run one of Lean's tools in the project inside the fence, in its own process group, stopped whole past `TIMEOUT`, or where loom is stopped first; `fetching` opens the network, the packages and Mathlib's cache folder for a fetch, stopped too where git fetches from inside its own fetches without end (`_endless`)."""
    dev = fence.devdir()
    env = {
        "PATH": os.pathsep.join([str(p.tools / "bin"), f"{dev}/usr/bin", "/usr/bin", "/bin"]),
        "HOME": str(p.run / "home"),
        "TMPDIR": str(p.run / "tmp"),
        "LANG": "en_US.UTF-8",
        "PWD": str(p.folder),
    }
    cache = None
    if fetching:
        cache = Path(os.environ.get("MATHLIB_CACHE_DIR") or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mathlib")  # fmt: skip
        cache.mkdir(parents=True, exist_ok=True)
        env["MATHLIB_CACHE_DIR"] = str(cache)
    else:
        env["GIT_NO_LAZY_FETCH"] = "1"  # the network is shut, so git says what it lacks and never tries
    argv = fence.lean(argv, project=p.folder, packages=_packages(p.folder), toolchain=p.tools, run=p.run, probe=PROBE, fetch=cache)  # fmt: skip
    proc = subprocess.Popen(argv, cwd=p.folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)  # fmt: skip
    end = time.monotonic() + TIMEOUT
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=0.5 if fetching else TIMEOUT)
                break
            except subprocess.TimeoutExpired:
                if fetching and (url := _endless(proc.pid)):
                    raise Refused(
                        f"{url} serves its repository as plain files, from which the partial clone Lake makes has git fetch without end, so loom stopped it; pin that dependency at a server that runs git"
                    ) from None
                if time.monotonic() >= end:
                    raise Refused(f"a run of Lean went past {TIMEOUT // 60} minutes and was stopped") from None
    except BaseException:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise
    return subprocess.CompletedProcess(argv, proc.returncode, out, err)


def _endless(group: int) -> str | None:
    """The address git is fetching from where more than `NESTED` of its own fetches run at once in the process group, each started by the one before; None where they do not.

    Git's reader of a repository served as plain files looks each object up in the clone first, and in a partial clone that lookup is itself a fetch.
    """
    listed = subprocess.run(["/bin/ps", "-axo", "pgid=,command="], capture_output=True, text=True, errors="replace", check=False).stdout  # fmt: skip
    own = [c for g, _, c in (x.strip().partition(" ") for x in listed.splitlines()) if g == str(group)]
    if sum("fetch.negotiationAlgorithm=noop" in c for c in own) <= NESTED:
        return None
    return next((c.split()[-1] for c in own if "remote-http" in c), "a dependency's server")


def _query(p: Project, targets: list[str], *, fetching: bool = False) -> list[list[str]]:
    """Lake's answer for each of `targets`, as `lake query --json` gives one list of names a line."""
    if not targets:
        return []
    got = _lake(p, ["query", "--json", *targets], fetching=fetching)
    try:
        rows = [json.loads(line) for line in got.stdout.splitlines() if line.strip()]
        if got.returncode != 0 or len(rows) != len(targets) or not all(isinstance(r, list) for r in rows):
            raise ValueError
    except ValueError:
        raise _refusal(got.stdout + got.stderr, "Lake could not say what lean/ holds", fetching) from None
    return [[str(x) for x in r] for r in rows]


def _refusal(said: str, what: str, fetching: bool = False) -> Refused:
    """Why a run of Lake failed, in loom's words: in a check, where it reached for a dependency not fetched as pinned, that the person fetches it."""
    if not fetching and (_FETCHING.search(said) or "manifest out of date" in said):
        what = "Lake needed to fetch or build a dependency, which a check never does; the person runs loom lean fetch"
    return Refused(f"{what}:\n" + _tail(said))


def _probe(p: Project, mods: list[str], names: tuple[str, ...], replay: bool) -> dict[str, Any]:
    """What loom's probe reads from the project's build of `mods`: each declaration, and with `replay` the kernel's replay of them all."""
    builds = [f"path={_packages(p.folder) / n / '.lake/build/lib/lean'}" for n in _pinned(p.folder)]
    argv = [str(p.tools / "bin" / "lean"), "--run", str(PROBE), f"own={p.folder / '.lake/build/lib/lean'}", *builds]
    got = _fenced(p, [*argv, *(["replay=yes"] if replay else []), *(f"decl={n}" for n in names), *mods])
    try:
        found: dict[str, Any] = json.loads(got.stdout.strip().splitlines()[-1])
        if got.returncode != 0 or not isinstance(found.get("declarations"), list):
            raise ValueError
    except (ValueError, IndexError):
        raise Refused("loom's probe of the build failed; check again:\n" + _tail(got.stdout + got.stderr)) from None
    return found


def _verdicts(found: dict[str, Any], names: tuple[str, ...], failed: bool) -> list[dict[str, Any]]:
    """A row for each declaration asked, or each of the project's own where none was: its statement's hash with the statements it names folded in (`statement`) and alone (`own`), the project's own declarations its statement names, and those theirs name, in turn, each with its module and its own statement's hash (`means`), its axioms, those beyond `STANDARD`, and Lean's verdict."""
    decls = {d["name"]: d for d in found["declarations"]}
    statements = _statements(decls)
    replayed = found["replay"] is None or found["replay"].get("exit") == 0
    rows: list[dict[str, Any]] = []
    for name in names or [n for n, d in decls.items() if not d["internal"] and d["axioms"] is not None]:
        d = decls.get(name)
        if d is None or d["internal"]:
            rows.append({"name": name, "verdict": "failed" if failed else "missing"})
            continue
        beyond = [a for a in d["axioms"] if a not in STANDARD]
        verdict = "rejected" if not replayed else "sorry" if "sorryAx" in beyond else "axioms" if beyond else "accepted"
        means = {
            n: {"module": decls[n]["module"], "statement": _hash(decls[n]["statement"])} for n in _meant(decls, name)
        }
        row = {"name": name, "module": d["module"], "kind": d["kind"], "statement": statements[name]}
        row |= {"own": _hash(d["statement"]), "means": means, "axioms": d["axioms"], "beyond": beyond}
        rows.append({**row, "verdict": verdict})
    return rows


def _meant(decls: dict[str, dict[str, Any]], name: str) -> list[str]:
    """The project's own declarations `name`'s statement names, then those their statements name, in turn; one Lean made for another is followed and not listed."""
    seen, queue = [name], [name]
    while queue:
        for n in decls[queue.pop(0)]["means"]:
            if n in decls and n not in seen:
                seen.append(n)
                queue.append(n)
    return [n for n in seen[1:] if not decls[n]["internal"]]


def _statements(decls: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Each declaration's statement hash: what it says, with the statement of each declaration of the project it names there, in turn, so that a theorem stated with a helper definition stops matching once that definition says something else."""
    out: dict[str, str] = {}

    def of(name: str, seen: frozenset[str]) -> str:
        if name in out:
            return out[name]
        d = decls[name]
        named = sorted((n, of(n, seen | {name})) for n in d["means"] if n in decls and n not in seen and n != name)
        digest = _hash([d["statement"], named])
        if not seen:
            out[name] = digest
        return digest

    for name in decls:
        of(name, frozenset())
    return out


def _failures(output: str) -> tuple[list[str], set[str]]:
    """Lean's errors in a build's output, each with the lines that continue it, and the modules Lake lists as failed."""
    errors: list[list[str]] = []
    failed: set[str] = set()
    block: list[str] | None = None
    listing = False
    for line in output.splitlines():
        if listing and line.startswith("- "):
            failed.add(line[2:].strip())
            continue
        listing = line.startswith("Some required targets logged failures:")
        if _ERROR.match(line):
            block = [line.removeprefix("error: ")]
            errors.append(block)
        elif block is not None and not line.startswith(_ENDS):
            block.append(line)
        else:
            block = None
    return ["\n".join(b) for b in errors], failed


def _config(p: Project) -> dict[str, Any]:
    """The project's Lake configuration as TOML: its `lakefile.toml`, else what Lake translates its `lakefile.lean`, a program, into, fenced."""
    try:
        if (p.folder / "lakefile.toml").is_file():
            return tomllib.loads((p.folder / "lakefile.toml").read_text(encoding="utf-8"))
        with _running(p):
            got = _lake(p, ["translate-config", "toml", str(p.run / "tmp" / "lakefile.toml")])
            if got.returncode != 0:
                raise Refused("Lake could not read lean/lakefile.lean:\n" + _tail(got.stdout + got.stderr))
            return tomllib.loads((p.run / "tmp" / "lakefile.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise Refused(f"lean/'s Lake configuration does not read: {e}") from None


def _sources(folder: Path) -> str:
    """One hash of the project's own sources: each `.lean` file outside `.lake/` and hidden folders, and `CONFIG`, by path."""
    files = {c: _digest(folder / c) for c in CONFIG}
    for here, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]  # never into .lake, whose packages hold thousands
        for n in names:
            if n.endswith(".lean") and not n.startswith("."):
                files[(Path(here) / n).relative_to(folder).as_posix()] = _digest(Path(here) / n)
    return _hash(files)


def _toolchain(folder: Path) -> str:
    """The toolchain the project's `lean-toolchain` names, refused unless it is one of Lean's own releases."""
    try:
        name = (folder / "lean-toolchain").read_text(encoding="utf-8").strip()
    except OSError:
        raise Refused(f"{LEAN}/ has no lean-toolchain naming its Lean") from None
    if not OFFICIAL.fullmatch(name):
        raise Refused(f"{LEAN}/lean-toolchain names {name!r}, which is not one of Lean's own releases")
    return name


def _elan_home() -> Path:
    """elan's home: `$ELAN_HOME`, else `~/.elan`."""
    return Path(os.environ.get("ELAN_HOME") or Path.home() / ".elan")


def _folder_of(name: str) -> str:
    """The folder elan keeps the toolchain `name` in: `leanprover/lean4:v4.36.0` is `leanprover--lean4---v4.36.0`."""
    return name.replace(":", "---").replace("/", "--")


def _digest(path: Path) -> str | None:
    try:
        return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _hash(value: Any) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _tail(text: str, lines: int = 12) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])
