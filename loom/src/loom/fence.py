"""The fence around a TeX compile and an Org export on macOS: Apple's `sandbox-exec` with the profile `assets/fence/tex.sb`, so a document loom compiles, one the person did not write among them, reads only its staged sources, its own output and the TeX in use, writes only its own folders, and reaches no network; and with `assets/fence/emacs.sb`, so Emacs exporting a note reads only the quilt, loom's `export.el`, its own installation and the empty home it is given, and writes only its run's folder.

Where the fence is not up (`state`) a compile or an export runs as it would without it. A fenced run that fails is never tried again unfenced, since a document could fail on purpose to get the unfenced run.
"""

from __future__ import annotations

import functools
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from loom.texreport import HOOKS

#: Apple's program that runs a command under a profile; macOS ships it, and no other system has it.
SANDBOX = "/usr/bin/sandbox-exec"
#: The profile every fenced TeX compile runs under.
PROFILE = Path(__file__).parent / "assets" / "fence" / "tex.sb"
#: The profile every Org export's Emacs runs under (`emacs`); Emacs's installation is its `.app` whole, whose folder Emacs lists to find its own lisp, else the prefix above its `bin`.
EMACS_PROFILE = Path(__file__).parent / "assets" / "fence" / "emacs.sb"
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
    """Loom's folder of derived files on this machine, all of which may be deleted: `$XDG_CACHE_HOME/loom`, else `~/Library/Caches/loom` on a Mac and `~/.cache/loom` elsewhere."""
    if base := os.environ.get("XDG_CACHE_HOME"):
        return Path(base) / "loom"
    return Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache") / "loom"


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
    """`state` but `off`, found by trying the real profile once: `/bin/cat` must read a file in its run's folder and fail to read one outside it."""
    if not os.access(SANDBOX, os.X_OK) or not PROFILE.is_file():
        return "absent"
    env = dict(os.environ)
    if _holds_the_person_s(_machine(env)):
        return "leaks"
    with tempfile.TemporaryDirectory(prefix="loom-fence-") as a, tempfile.TemporaryDirectory(prefix="loom-fence-") as b:
        inside, outside = Path(a) / "inside", Path(b) / "outside"
        inside.write_text("inside\n", encoding="utf-8")
        outside.write_text("outside\n", encoding="utf-8")

        def cat(p: Path) -> subprocess.CompletedProcess[bytes] | None:
            argv = _argv(["/bin/cat", str(p)], env, stage=Path(a), out=Path(a), var=Path(a), biber=Path(_NOWHERE))
            try:
                return subprocess.run(argv, capture_output=True, timeout=30, check=False)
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
        The folder of staged sources the run reads, and may write.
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


def _argv(argv: list[str], env: dict[str, str], *, stage: Path, out: Path, var: Path, biber: Path) -> list[str]:
    """`sandbox-exec` running `argv` under the profile, each place a `-D` parameter, resolved: a path is never written into the profile's text. HOOKS is loom's report hooks, which every compile reads."""
    given = (("STAGE", stage), ("OUT", out), ("TEXMFVAR", var), ("BIBER", biber), ("HOOKS", HOOKS))
    places = {**_machine(env), **{k: os.path.realpath(p) for k, p in given}}
    return [SANDBOX, "-f", str(PROFILE), *(x for name, at in places.items() for x in ("-D", f"{name}={at}")), *argv]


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
