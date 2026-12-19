"""The fence around a TeX compile and an Org export on macOS: Apple's `sandbox-exec` with the profile `assets/fence/tex.sb`, so a document loom compiles, one the person did not write among them, reads only its staged sources, with loom's copies of the `.aux` files it names of the quilt's other documents, its own output and the TeX in use, writes only its own folders, and reaches no network; and with `assets/fence/emacs.sb`, so Emacs exporting a note reads only the quilt, loom's `export.el`, its own installation and the empty home it is given, and writes only its run's folder.

Where the fence is not up (`state`) a compile or an export runs as it would without it. A fenced run that fails is never tried again unfenced, since a document could fail on purpose to get the unfenced run. Lean's tools run under `assets/fence/lean.sb` (`lean`), reading the Lake project, its toolchain and loom's probe, writing only Lake's output for the project and loom's folder for the run, and reaching no network but in a fetch; they run fenced or not at all (`lean_state`).
"""

from __future__ import annotations

import functools
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from loom.texreport import HOOKS

#: Apple's program that runs a command under a profile; macOS ships it, and no other system has it.
SANDBOX = "/usr/bin/sandbox-exec"
#: The profile every fenced TeX compile runs under.
PROFILE = Path(__file__).parent / "assets" / "fence" / "tex.sb"
#: The profile every Org export's Emacs runs under (`emacs`); Emacs's installation is its `.app` whole, whose folder Emacs lists to find its own lisp, else the prefix above its `bin`.
EMACS_PROFILE = Path(__file__).parent / "assets" / "fence" / "emacs.sb"
#: The profile every run of Lean's tools runs under (`lean`).
LEAN_PROFILE = Path(__file__).parent / "assets" / "fence" / "lean.sb"
#: The environment variable that turns the fence off, set to `off`: for a person whose honest paper it breaks.
OFF = "LOOM_FENCE"
#: `sandbox-exec`'s exit when it may not apply a profile, as inside another sandbox.
_NESTED = 71
#: What a parameter is given when the machine has no such place, so the profile names nothing real.
_NOWHERE = "/var/empty"
#: The places kpsewhich names that the profile reads, by the profile's names and kpsewhich's.
_TREES = (
    ("TEXBIN", "SELFAUTOLOC"),
    ("TEXPARENT", "SELFAUTOPARENT"),
    ("TEXDIST", "TEXMFDIST"),
    ("TEXLOCAL", "TEXMFLOCAL"),
    ("TEXSYSVAR", "TEXMFSYSVAR"),
    ("TEXSYSCONFIG", "TEXMFSYSCONFIG"),
    ("TEXMFHOME", "TEXMFHOME"),
)


def cache_dir() -> Path:
    """Loom's folder of derived files on this machine, all of which may be deleted: `$XDG_CACHE_HOME/loom`, else `~/Library/Caches/loom` on a Mac and `~/.cache/loom` elsewhere; where that cannot be written, as in an agent's sandbox, `loom-UID` in the system's temporary folder, which such sandboxes allow. Tried once a process for each place."""
    if base := os.environ.get("XDG_CACHE_HOME"):
        wanted = Path(base) / "loom"
    else:
        wanted = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache") / "loom"
    if wanted not in _CHOSEN:
        _CHOSEN[wanted] = wanted if _writable(wanted) else Path(tempfile.gettempdir()) / f"loom-{os.getuid()}"
    return _CHOSEN[wanted]


#: The folder `cache_dir` chose, by the one it wanted.
_CHOSEN: dict[Path, Path] = {}


def _writable(folder: Path) -> bool:
    """Whether a file can be made in `folder`, made first where it is not there."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        tempfile.TemporaryFile(dir=folder).close()
    except OSError:
        return False
    return True


def state() -> str | None:
    """Whether a TeX compile loom starts is fenced on this machine.

    Returns
    -------
    str or None
        None when it is; otherwise why not, in a word: `off`, the person turned it off (`OFF`); `absent`, this system has no `sandbox-exec` or its profile does not run, as on Linux; `nested`, loom runs inside another sandbox, which may not hold a second; `leaks`, the fence let a program read outside its run, or a TeX folder it would read holds the person's files. Found once in a process by trying (`_tried`), but for `off`, read each time.
    """
    if os.environ.get(OFF, "").strip().lower() == "off":
        return "off"
    return _tried()


@functools.cache
def _tried() -> str | None:
    """`state` but `off`, found by trying the real profile once (`_trial`)."""
    if not os.access(SANDBOX, os.X_OK) or not PROFILE.is_file():
        return "absent"
    env = dict(os.environ)
    if _holds_the_person_s(_machine(env)):
        return "leaks"
    return _trial(lambda a, argv: _argv(argv, env, stage=a, out=a, var=a, biber=Path(_NOWHERE)))


def lean_state() -> str | None:
    """Whether Lean's tools can run fenced on this machine.

    Returns
    -------
    str or None
        None when they can; otherwise why not, as `state` words it: `absent`, `nested` or `leaks`. Never `off`: Lean runs fenced or not at all, so the switch that turns the TeX fence off does not reach it.
    """
    return _lean_tried()


@functools.cache
def _lean_tried() -> str | None:
    """`lean_state`, found once in a process by trying the Lean profile (`_trial`)."""
    if not os.access(SANDBOX, os.X_OK) or not LEAN_PROFILE.is_file():
        return "absent"
    nowhere = Path(_NOWHERE)
    return _trial(lambda a, argv: lean(argv, project=a, packages=a, toolchain=nowhere, run=a, probe=nowhere))


def _trial(argv_in: Callable[[Path, list[str]], list[str]]) -> str | None:
    """Try a profile once: `/bin/cat` run as `argv_in(folder, argv)` must read a file in `folder` and fail to read one outside it; None when it does, else `absent`, `nested` or `leaks`."""
    with tempfile.TemporaryDirectory(prefix="loom-fence-") as a, tempfile.TemporaryDirectory(prefix="loom-fence-") as b:
        inside, outside = Path(a) / "inside", Path(b) / "outside"
        inside.write_text("inside\n", encoding="utf-8")
        outside.write_text("outside\n", encoding="utf-8")

        def cat(p: Path) -> subprocess.CompletedProcess[bytes] | None:
            try:
                return subprocess.run(
                    argv_in(Path(a), ["/bin/cat", str(p)]), capture_output=True, timeout=30, check=False
                )
            except (OSError, subprocess.SubprocessError):
                return None

        read = cat(inside)
        if read is None:
            return "absent"
        if read.returncode == _NESTED:
            return "nested"
        if read.returncode != 0 or read.stdout != b"inside\n":
            return "absent"
        leaked = cat(outside)
        if leaked is None or leaked.returncode == 0 or b"outside" in leaked.stdout:
            return "leaks"
    return None


def fenced(argv: list[str], env: dict[str, str], *, stage: Path, out: Path, var: Path, biber: Path) -> list[str]:
    """`argv` run inside the fence where it is up (`state`), and `argv` itself where it is not.

    Parameters
    ----------
    argv : list of str
        The command, its program an absolute path.
    env : dict of str to str
        The environment it runs in, whose PATH, HOME and TEXMFHOME say which TeX it reads.
    stage : Path
        The folder of staged sources, and of copies of other documents' `.aux` files, the run reads, and may write.
    out : Path
        The folder the run writes its output into.
    var : Path
        The document's own TeX cache, which the run reads and writes.
    biber : Path
        The folder biber unpacked itself into, which the run only reads.

    Returns
    -------
    list of str
        `sandbox-exec` with the profile and its parameters, then `argv`; or `argv` unchanged.
    """
    return argv if state() is not None else _argv(argv, env, stage=stage, out=out, var=var, biber=biber)


def emacs(argv: list[str], *, quilt: Path, script: Path, home: Path, run: Path) -> list[str]:
    """`argv`, an Org export by Emacs, run inside the fence where it is up (`state`), and `argv` itself where it is not.

    Parameters
    ----------
    argv : list of str
        The command, its program the Emacs to run, which the fence runs by its real path.
    quilt : Path
        The quilt the note is in, which the run reads.
    script : Path
        Loom's `export.el`, the one file of loom's the run reads.
    home : Path
        The HOME and XDG folders Emacs is given, which the run only reads.
    run : Path
        The run's temporary folder, holding the note handed over and the HTML written back: all the run writes.

    Returns
    -------
    list of str
        `sandbox-exec` with `EMACS_PROFILE` and its parameters, then `argv`; or `argv` unchanged.
    """
    if state() is not None:
        return argv
    program = Path(os.path.realpath(argv[0]))
    installed = next((p for p in program.parents if p.suffix == ".app"), program.parent.parent)
    given = {"QUILT": quilt, "SCRIPT": script, "EMACS": installed, "EMACSHOME": home, "RUN": run}
    params = (x for name, at in given.items() for x in ("-D", f"{name}={os.path.realpath(at)}"))
    return [SANDBOX, "-f", str(EMACS_PROFILE), *params, str(program), *argv[1:]]


def lean(
    argv: list[str],
    *,
    project: Path,
    packages: Path,
    toolchain: Path,
    run: Path,
    probe: Path,
    fetch: Path | None = None,
) -> list[str]:
    """`argv`, one of Lean's tools, run inside the fence under `LEAN_PROFILE`; never `argv` alone, since Lean runs fenced or not at all (`lean_state`).

    Parameters
    ----------
    argv : list of str
        The command, its program an absolute path in `toolchain`.
    project : Path
        The Lake project, which the run reads whole, its packages among it, and writes only in Lake's folder, `.lake/`.
    packages : Path
        The project's packages, which the run never writes but in a fetch.
    toolchain : Path
        The toolchain's folder, which the run reads.
    run : Path
        Loom's folder for the run, its home and temporary files, which the run reads and writes.
    probe : Path
        Loom's probe, the one file of loom's the run reads.
    fetch : Path, optional
        Mathlib's cache folder, for a fetch: the run may then also write `packages` and that folder, and reach the network. Default: no fetch, so the run writes only Lake's output for the project itself and reaches no network.

    Returns
    -------
    list of str
        `sandbox-exec` with the profile and its parameters, then `argv`.
    """
    given = {
        "PROJECT": project,
        "LAKE": project / ".lake",
        "PACKAGES": Path(_NOWHERE) if fetch else packages,
        "TOOLCHAIN": toolchain,
        "DEVDIR": Path(devdir()),
        "RUN": run,
        "PROBE": probe,
        "CACHE": fetch or Path(_NOWHERE),
    }
    params = (x for name, at in given.items() for x in ("-D", f"{name}={os.path.realpath(at)}"))
    return [SANDBOX, "-f", str(LEAN_PROFILE), *params, "-D", f"NETWORK={'open' if fetch else 'shut'}", *argv]


def lean_leaks(folders: list[Path]) -> bool:
    """Whether a folder the Lean profile reads whole holds the home folder, `~/Library` or loom's cache, as a project at the root of the home folder would."""
    return _holds_the_person_s({str(i): os.path.realpath(f) for i, f in enumerate(folders)})


@functools.cache
def devdir() -> str:
    """The developer tools' folder, `xcode-select -p`, whose git Lake runs; `_NOWHERE` where there is none."""
    return _ask(["/usr/bin/xcode-select", "-p"], {"PATH": "/usr/bin:/bin"}).strip() or _NOWHERE


def _argv(argv: list[str], env: dict[str, str], *, stage: Path, out: Path, var: Path, biber: Path) -> list[str]:
    """`sandbox-exec` running `argv` under the profile, each place a `-D` parameter, resolved: a path is never written into the profile's text. HOOKS is loom's report hooks, which every compile reads, and FONTS the person's own fonts (`fonts`)."""
    given = (("STAGE", stage), ("OUT", out), ("TEXMFVAR", var), ("BIBER", biber), ("HOOKS", HOOKS), ("FONTS", fonts()))
    places = {**_machine(env), **{k: os.path.realpath(p) for k, p in given}}
    return [SANDBOX, "-f", str(PROFILE), *(x for name, at in places.items() for x in ("-D", f"{name}={at}")), *argv]


def fonts() -> Path:
    """The person's own fonts, `~/Library/Fonts`, which a XeLaTeX or LuaLaTeX compile reads; a document using a font they installed finds it there."""
    return Path.home() / "Library" / "Fonts"


def _machine(env: dict[str, str]) -> dict[str, str]:
    """The profile's parameters for this machine's TeX, as `env` names it."""
    return dict(_places(tuple(env.get(k, "") for k in ("PATH", "HOME", "TEXMFHOME"))))


@functools.cache
def _places(key: tuple[str, str, str]) -> tuple[tuple[str, str], ...]:
    """`_machine` for one PATH, HOME and TEXMFHOME, asked once each.

    The TeX in use is given as its trees and its programs, as kpsewhich names them, and never a folder above them, which for a TinyTeX in `~/Library` would hold the person's files; DEVDIR is Xcode's bundle, or the Command Line Tools; USERTMP is the per-user temporary folder, for `xcrun`'s cache.
    """
    path, home, texmfhome = key
    env = {**os.environ, "PATH": path, "HOME": home, **({"TEXMFHOME": texmfhome} if texmfhome else {})}
    asked = "\n".join(f"${name}" for _, name in _TREES)
    found = _ask(["kpsewhich", f"-expand-var={asked}"], env).splitlines()
    at = dict(zip((param for param, _ in _TREES), (*found, *[""] * len(_TREES)), strict=False))
    dev = _ask(["/usr/bin/xcode-select", "-p"], env).strip()
    if dev.endswith(".app/Contents/Developer"):
        dev = str(Path(dev).parents[1])
    at |= {"DEVDIR": dev, "USERTMP": _ask(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"], env).strip()}
    return tuple((name, os.path.realpath(place).rstrip("/") if place else _NOWHERE) for name, place in at.items())


def _holds_the_person_s(places: dict[str, str]) -> bool:
    """Whether a folder the profile reads whole holds the home folder, `~/Library` or loom's cache, where the person's files, cookies and other documents' builds are: a TeX laid out so would leave the fence open to them."""
    home = Path(os.path.realpath(os.path.expanduser("~")))
    theirs = (home, home / "Library", Path(os.path.realpath(cache_dir())))
    whole = (at for name, at in places.items() if name not in ("TEXPARENT", "USERTMP") and at != _NOWHERE)
    return any(p.is_relative_to(at) for at in whole for p in theirs)


def _ask(argv: list[str], env: dict[str, str]) -> str:
    """What `argv` prints, or '' when it cannot be run or fails."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=30, env=env, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""
