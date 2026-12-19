"""Compile a document of a quilt with latexmk, fenced, in a staged copy of its folder, keeping the last good PDF.

Every derived file sits in the document's build folder under loom's cache (`fence.cache_dir`): the stage, a mirror of the document's folder that latexmk runs in, so nothing is written beside the person's files and no editor's leftovers enter a compile, with a copy of the last good `.aux` of each other document of the quilt the source names by `\\externaldocument`, where LaTeX looks for it; `out`, the last compile that made a PDF, with the `.tex` files it read (`sources`); and the document's own TeX cache. A run works in a copy of `out` and replaces it only when it made a PDF, so a failed save leaves the last good PDF, and its aux, as they were. The server and the commands compile in the one folder, so a run holds its lock (`LOCK`) from staging to replacing `out`.
"""

from __future__ import annotations

import contextlib
import fcntl
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from loom import fence, quiltfile, texreport

#: What kpathsea holds every TeX program loom starts to, whatever the distribution's configuration says: it writes only in or below the folder it runs in, and runs no command but the few TeX Live lists as safe, which is how pdflatex converts an EPS figure.
LIMITS = {"openout_any": "p", "shell_escape": "p"}
#: How long a line TeX writes to its log before breaking it, so an error and a file's name read whole.
LOG_WIDTH = {"max_print_line": "10000"}
#: Files a compile makes, which a document's folder may hold from the person's own editor and the stage leaves out; a `.bbl` stays where the folder has no `.bib`, as an arXiv source ships only that.
BUILD_PRODUCTS: tuple[str, ...] = (".aux", ".bbl", ".bcf", ".blg", ".fdb_latexmk", ".fls", ".log", ".out", ".run.xml")
BUILD_PRODUCTS += (".synctex.gz", ".toc", ".lof", ".lot", ".nav", ".snm", ".idx", ".ilg", ".ind", ".xdv", ".dvi")
#: The file in a build's output naming the engine that made it.
ENGINE = ".engine"
#: Where luaotfload keeps its list of fonts in a TeX cache.
FONT_NAMES = Path("luatex-cache") / "generic" / "names"
#: The file in a build's output holding the times and sizes of the files it was made from (`Build.files`).
MADE = ".made.json"
#: The file in a build's output holding a digest of the numbers it was given of other documents (`Build.numbers`), where its source names any.
NUMBERS = ".numbers.json"
#: What TeX and BibTeX read, so that one added beside a document may change what it prints.
TEXS = (".tex", ".sty", ".cls", ".bib", ".bst", ".bbl", ".def", ".cfg")
#: Seconds a compile may run before it is stopped.
TIMEOUT = 300
#: The file in a build's folder a compile holds locked; the lock goes with the process, however it ends.
LOCK = "lock"
#: Seconds a compile waits for another process's of the same document, longer than one may run.
PATIENCE = TIMEOUT + 30
#: A file TeX reads where this stands, and a label, in text without its comments.
_READS = re.compile(r"\\(?:input|include|subfile)(?![A-Za-z@])\s*(?:\{([^{}]*)\}|([^\s{}\\%]+))")
#: Another document whose numbers a document prints, as `xr` and `xr-hyper` name it after their optional arguments, and the commands that print a page of it.
_OTHER = re.compile(r"\\external(?:cite)?document(?![A-Za-z@])\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]*)\}")
_PAGES = re.compile(r"pageref|\\[vV]ref|\\fullref")
#: In an `.aux`: the lines `xr` reads, a file one `\include`d wrote, and a label's page after its number, or as its anchor.
_GIVES = re.compile(r"^\\(?:newlabel|bibcite|new@label@record)\{.*", re.M)
_PART = re.compile(r"^\\@input\{([^{}]*)\}", re.M)
_PAGE = re.compile(r"(^\\newlabel\{[^{}]*\}\{\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})\{[^{}]*\}|\{page\.\w+\}", re.M)
_LABEL = re.compile(r"\\label(?![A-Za-z@])\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
#: A line TeX starts an error with, under `-file-line-error`: the file, its line and the message; or `!` and the message where TeX has no file.
_ERROR = re.compile(r"^(?:(?P<file>[^\s:][^:]*):(?P<line>\d+): |! )(?P<what>.+)$")
#: A line a package's error goes on over: its name in parentheses, then more of the message.
_GOES_ON = re.compile(r"^\(([\w@.-]+)\)\s+(\S.*?)\s*$")
#: The line of context TeX prints after every error: the line it stopped at, or what it was reading instead.
_CONTEXT = re.compile(
    r"^(l\.\d+ |<(\*|insert|read [*\d]+|argument|template|recently read|to be read again|inserted text|output|every\w+|mark|write)> )"
)


def documents(folder: Path) -> list[str]:
    """Each `.tex` file under `folder` that begins a document (`begins`), hidden folders aside, relative to it and sorted."""
    found = []
    for at, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        found += [(Path(at) / n).relative_to(folder).as_posix() for n in names if n.endswith(".tex")]
    return sorted(f for f in found if begins(folder / f, folder))


class Scan(NamedTuple):
    """What a `.tex` file holds outside its comments: the files it names to be read where it stands, as it names them, its labels, whether it has `\\documentclass` and `\\begin{document}`, the other documents whose numbers it prints, as it names them, and whether it prints a page's number."""

    names: frozenset[str] = frozenset()
    labels: frozenset[str] = frozenset()
    classed: bool = False
    opens: bool = False
    others: frozenset[str] = frozenset()
    pages: bool = False


def scan(path: Path) -> Scan:
    """What the `.tex` file at `path` holds (`Scan`), nothing where it cannot be read; read again only when its time or size changes."""
    try:
        st = path.stat()
        return _scanned(path, st.st_mtime_ns, st.st_size)
    except OSError:
        return Scan()


@functools.lru_cache(maxsize=4096)
def _scanned(path: Path, mtime: int, size: int) -> Scan:
    text = re.sub(r"(?<!\\)%.*", "", path.read_text(encoding="utf-8", errors="replace"))
    named = ((m[1] if m[1] is not None else m[2]).strip() for m in _READS.finditer(text))
    labels = frozenset(m[1].strip() for m in _LABEL.finditer(text))
    opens = re.search(r"\\begin\s*\{document\}", text) is not None
    others = frozenset(m[1].strip() for m in _OTHER.finditer(text))
    classed = re.search(r"\\documentclass\b", text) is not None
    return Scan(frozenset(n for n in named if n), labels, classed, opens, others, _PAGES.search(text) is not None)


def follow(top: Path, document: str, known: Iterable[str] = ()) -> Iterator[str]:
    r"""The `.tex` files under `top` that `document` reads as its source stands, each once and itself first: those it and they name by `\input`, `\include` and `\subfile`, at any depth, and after it those `known` already, with what they name."""
    folder, seen = os.path.dirname(document), {document, *known}
    waiting = [*(seen - {document}), document]
    while waiting:
        rel = waiting.pop()
        yield rel
        for name in scan(top / rel).names:
            read = os.path.normpath(os.path.join(folder, name if name.endswith(".tex") else f"{name}.tex"))
            if read not in seen and not read.startswith(("..", "/")) and (top / read).is_file():
                seen.add(read)
                waiting.append(read)


def begins(path: Path, top: Path) -> bool:
    """Whether the `.tex` file at `path` begins a document: `\\begin{document}` stands in it, and `\\documentclass` in it or in a file under `top` it reads (`follow`), neither in a comment."""
    if not scan(path).opens:
        return False
    return any(scan(top / f).classed for f in follow(top, path.relative_to(top).as_posix()))


@dataclass(frozen=True)
class Outcome:
    """How a compile ended: `ok` when it made a PDF, or, with `by_another`, when another process made the one it was to make; otherwise TeX's `message`, with the `file` (quilt-relative where it is the person's, else its name) and `line` it stopped at where TeX says them."""

    ok: bool
    seconds: float
    message: str = ""
    file: str | None = None
    line: int | None = None
    new_pdf: bool = False
    by_another: bool = False


class Unwritable(OSError):
    """The build's folder, in loom's cache, cannot be written, so TeX was never run."""


class Build:
    """One document's build: its stage, its last good output and its TeX cache, in loom's cache.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The document, quilt-relative.
    carry : callable, optional
        Called with the last good output (None before one) and a run that made a PDF, before the run replaces it, so what is kept beside a compile's sources is of that compile (`records.carry`); an error in it leaves the PDF to replace the last.
    folder : Path, optional
        Where the build is kept; default a folder of its own under loom's cache, named by the document's path.
    among : Path, optional
        The quilt whose other documents' numbers it prints; default `quilt`, for a copy of one document the quilt it was copied from.
    """

    def __init__(
        self,
        quilt: Path,
        document: str,
        carry: Callable[[Path | None, Path], None] | None = None,
        folder: Path | None = None,
        among: Path | None = None,
    ) -> None:
        self.quilt = quilt.resolve()
        self.among = (among or quilt).resolve()
        self.document = document
        self.carry = carry
        self.source = (self.quilt / document).parent
        key = hashlib.sha256(str(self.quilt / document).encode()).hexdigest()[:12]
        self.folder = folder or fence.cache_dir() / "builds" / f"{Path(document).stem}-{key}"
        self.root, self.out, self.var = self.folder / "stage", self.folder / "out", self.folder / "texmf-var"
        self._proc: subprocess.Popen[str] | None = None
        self._stopped = False
        self.given: dict[str, str] = {}

    @property
    def stage(self) -> Path:
        """Where the last good compile ran (`_stage`)."""
        return self._stage((self.out / NUMBERS).is_file())

    def _stage(self, others: object) -> Path:
        """The folder latexmk runs in, under `root`, all the fence shows it: at the document's own place in the quilt where its source names `others`, so that a path to one leads there as it would in the quilt."""
        return self.root / Path(self.document).parent if others else self.root

    @property
    def pdf(self) -> Path:
        """Where the last good PDF is, whether or not one has been made."""
        return self.out / f"{Path(self.document).stem}.pdf"

    @property
    def report(self) -> Path:
        """Where TeX's report of the last good PDF is (`loom.texreport`), whether or not one has been made."""
        return self.out / f"{Path(self.document).stem}.loom"

    @property
    def sources(self) -> Path:
        """A copy of the document's folder as the last good compile read it, its `.tex` files alone: what `texsource.read` takes as `compiled`."""
        return self.out / ".sources"

    def inputs(self) -> set[str]:
        """The quilt's files the last good compile read, quilt-relative, from TeX's record of it (its `.fls`) and latexmk's (its `.fdb_latexmk`), which adds what BibTeX and biber read; none before one. Another document it was given the numbers of is one only where TeX read its source too."""
        stem = self.out / Path(self.document).stem
        try:
            st = stem.with_name(f"{stem.name}.fls").stat()
        except OSError:
            return set()
        base = Path(self.document).parent
        given = tuple(os.path.relpath(f, base) for f in json.loads(_read(self.out / NUMBERS) or "{}"))
        return {(base / f).as_posix() for f in _inputs(stem, self.stage, st.st_mtime_ns, st.st_size, given)}

    def files(self) -> dict[str, tuple[int, int]]:
        """Each file of the document's folder the stage mirrors, by its path there: its modification time and size.

        Left out: hidden folders, `BUILD_PRODUCTS`, the quilt's own settings, whose change compiles nothing, and a link that reaches outside the quilt or into a hidden folder of it, which the fence would refuse anyway; a link inside the quilt is mirrored as what it reaches.
        """
        out: dict[str, tuple[int, int]] = {}
        has_bib = False
        for folder, dirs, names in os.walk(self.source):
            dirs[:] = [d for d in dirs if not d.startswith(".") and self._reachable(Path(folder) / d)]
            for name in names:
                path = Path(folder) / name
                has_bib |= name.endswith(".bib")
                if name.startswith(".") or not self._reachable(path):
                    continue
                with contextlib.suppress(OSError):
                    st = path.stat()
                    out[path.relative_to(self.source).as_posix()] = (st.st_mtime_ns, st.st_size)
        if self.source == self.quilt:
            out.pop(quiltfile.FILE, None)
        return {f: s for f, s in out.items() if not f.endswith(BUILD_PRODUCTS) or (f.endswith(".bbl") and not has_bib)}

    def _reachable(self, path: Path) -> bool:
        """Whether `path` is no link, or a link to a place in the quilt under no hidden folder."""
        return not path.is_symlink() or _inside(path, self.quilt)

    def _others(self) -> tuple[dict[str, Build | None], bool]:
        r"""Each other document the source names by `\externaldocument`, its path read from the document's own folder as LaTeX reads it, with its build, None where the quilt has no such document; and whether the source prints a page's number. A path that leads out of the quilt, or into a hidden folder of it, names none."""
        known = (f for f in self.inputs() if f.endswith(".tex"))
        read = [scan(self.quilt / f) for f in follow(self.quilt, self.document, known)]
        base = os.path.dirname(self.document)
        named = {os.path.normpath(os.path.join(base, f"{n}.tex")) for s in read for n in s.others} - {self.document}
        inside = sorted(f for f in named if not f.startswith(("..", "/")) and _inside(self.among / f, self.among))
        builds = {f: Build(self.among, f) if begins(self.among / f, self.among) else None for f in inside}
        return builds, any(s.pages for s in read)

    def numbers(self) -> dict[str, str]:
        """Each other document whose numbers this one's source asks for (`_others`), and a digest of the labels, numbers and titles its last good compile gives, with their pages only where this one prints a page's number; '' before one."""
        others, pages = self._others()
        return {f: b.digest(pages) if b else "" for f, b in others.items()}

    def digest(self, pages: bool) -> str:
        """The digest of what the last good compile gives a document that prints its numbers (`_digest`), read again only when its `.aux` changes; '' before one."""
        for aux in self._auxes():
            with contextlib.suppress(OSError):
                return _digested(aux, aux.stat().st_mtime_ns, pages)
        return ""

    def aux(self) -> str:
        """The `.aux` of the last good compile, with those of the files it reads by `\\include` in their places; '' before one."""
        for aux in self._auxes():
            with contextlib.suppress(OSError):
                return _aux(aux)
        return ""

    def _auxes(self) -> list[Path]:
        """Where the last good compile's `.aux` is looked for, in turn, as `_run` moves one compile's folder away and the next into its place."""
        return [at / f"{Path(self.document).stem}.aux" for at in (self.out, self.folder / "old", self.out)]

    def sync(self) -> dict[str, tuple[int, int]]:
        """Make the stage a copy of the document's folder: copy each file whose time or size differs there, and remove what the folder no longer holds. Gives the files as they stood before it copied any (`files`).

        The `.aux` of each other document the source names is put where LaTeX looks for it, and what it gives is kept as `given`, as `numbers` says it; an empty one where that document has none, which latexmk sees change once it has."""
        want, (others, pages) = self.files(), self._others()
        stage = self._stage(others)
        stage.mkdir(parents=True, exist_ok=True)
        auxes = {f: b.aux() if b else "" for f, b in others.items()}
        self.given = {f: _digest(text, pages) for f, text in auxes.items()}
        kept = {stage / f for f in want}
        for f, text in auxes.items():
            at = (self.root / f).with_suffix(".aux")
            kept.add(at)
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text(text or "\\relax\n", encoding="utf-8", errors="surrogateescape")
        for rel, (mtime, size) in want.items():
            dest = stage / rel
            try:
                st = dest.stat()
                same = (st.st_mtime_ns, st.st_size) == (mtime, size)
            except OSError:
                same = False
            if not same:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(OSError):  # gone since it was listed: the next save lists it again
                    shutil.copy2(self.source / rel, dest)
        for folder, _, names in os.walk(self.root):
            for name in names:
                if (path := Path(folder) / name) not in kept:
                    path.unlink()
        return want

    def current(self) -> bool:
        """Whether the last good compile is of the document as its files stand: none it read or the source names has changed, no file TeX reads was added beside them, the numbers it prints of other documents are those it was given, and the engine is the same; False before one."""
        try:
            was = {f: tuple(s) for f, s in json.loads(_read(self.out / MADE) or "null").items()}
            given = json.loads(_read(self.out / NUMBERS) or "{}")
        except (AttributeError, ValueError):
            return False
        if not self.report.is_file() or _read(self.out / ENGINE) != quiltfile.engine(self.quilt, self.document):
            return False
        if given != self.numbers():
            return False
        now, base = self.files(), Path(self.document).parent
        changed = {(base / f).as_posix() for f in {*now, *was} if now.get(f) != was.get(f)}
        if not changed:
            return True
        inputs = self.inputs()
        reads = inputs | set(follow(self.quilt, self.document, (f for f in inputs if f.endswith(".tex"))))
        added = (self.source / f for f in now.keys() - was.keys() if f.endswith(TEXS))
        return not changed & reads and all(p.suffix == ".tex" and begins(p, self.quilt) for p in added)

    def compile(self, *, anew: bool = True, waits: Callable[[], None] = lambda: None) -> Outcome:
        """Compile the document once no other process is compiling it (`_run`), or find that one has made what this was to make.

        Parameters
        ----------
        anew : bool, default True
            Whether to compile though the last good compile is of the document as it stands (`current`); one that waited for another's never does.
        waits : callable, optional
            Called once where another process is compiling the document, before waiting for it.

        Returns
        -------
        Outcome
            Failed where `stop` ended it, or another process held the document for `PATIENCE` seconds.

        Raises
        ------
        Unwritable
            Where its folder cannot be made or locked, which is no fault of the document's.
        """
        self._proc, self._stopped = None, False
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            locked = open(self.folder / LOCK, "a")  # noqa: SIM115
        except OSError as exc:
            raise Unwritable(f"loom's cache cannot be written at {self.folder} ({exc.strerror or exc}), so nothing was compiled: set XDG_CACHE_HOME to a folder it may write") from exc  # fmt: skip
        with locked as f:
            end, waited = time.monotonic() + PATIENCE, False
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    pass
                if not waited:
                    waited = True
                    waits()
                if self._stopped:
                    return Outcome(False, 0.0, "the compile was stopped")
                if time.monotonic() > end:
                    return Outcome(False, 0.0, f"another loom has been compiling {self.document} for {PATIENCE} s, so this one gave up waiting")  # fmt: skip
                time.sleep(0.05)
            if (waited or not anew) and self.current():
                return Outcome(True, 0.0, by_another=True)
            return self._run()

    def _run(self) -> Outcome:
        """Stage the document's folder and run latexmk on it with loom's report hooks, fenced where the fence is up; the PDF and the report it makes replace the last good ones.

        A run works in `run`, a copy of `out`, so latexmk runs only the passes it needs, and the copy replaces `out` only when latexmk succeeded; a failed run leaves `out` as it was. `new_pdf` says whether the PDF differs from the last good one, which it does not when latexmk found nothing to do.
        """
        began = time.monotonic()
        staged = self.sync()
        stage = self._stage(self.given)
        run, tmp = self.folder / "run", self.folder / "run" / ".tmp"
        shutil.rmtree(run, ignore_errors=True)
        engine = quiltfile.engine(self.quilt, self.document)
        if self.out.is_dir() and _read(self.out / ENGINE) == engine:  # another engine's aux would mislead this one
            shutil.copytree(self.out, run)
        tmp.mkdir(parents=True, exist_ok=True)
        self.var.mkdir(parents=True, exist_ok=True)
        name = Path(self.document).name
        argv = [shutil.which("latexmk") or "latexmk", "-norc", quiltfile.ENGINES[engine], "-interaction=nonstopmode"]
        argv += ["-halt-on-error"]
        argv += [
            "-file-line-error",
            "-synctex=1",
            f"-outdir={run}",
            f"-jobname={Path(name).stem}",
            f"-usepretex={texreport.pretex()}",
        ]
        argv += [name]
        env = {
            **os.environ,
            **LIMITS,
            **LOG_WIDTH,
            "TEXMFVAR": str(self.var),
            "TEXMFCACHE": str(self.var),  # luaotfload's too, whichever of TeX's trees it could write
            "TMPDIR": str(tmp),
            "PWD": str(stage),
        }
        env["PAR_GLOBAL_TMPDIR"] = str(biber_folder(env) if _uses_biblatex(stage) else tmp)
        names = self.var / FONT_NAMES
        if engine == "lualatex" and not names.is_dir() and (made := font_names(env)) is not None:
            with contextlib.suppress(OSError):
                shutil.copytree(made, names)
        argv = fence.fenced(argv, env, stage=self.root, out=run, var=self.var, biber=Path(env["PAR_GLOBAL_TMPDIR"]))
        if self._stopped:
            return Outcome(False, time.monotonic() - began, "the compile was stopped")
        try:
            self._proc = subprocess.Popen(
                argv,
                cwd=stage,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                start_new_session=True,
            )
        except OSError as exc:
            return Outcome(False, time.monotonic() - began, f"latexmk could not start: {exc.strerror or exc}")
        try:
            said, _ = self._proc.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            self.stop()
            said, _ = self._proc.communicate()
            return Outcome(False, time.monotonic() - began, f"the compile ran for {TIMEOUT} s and was stopped")
        except BaseException:  # the command was interrupted, and latexmk, in a session of its own, was not
            self.stop()
            raise
        if self._stopped:
            return Outcome(False, time.monotonic() - began, "the compile was stopped")
        stem = Path(self.document).stem
        log = (
            (run / f"{stem}.log").read_text(encoding="utf-8", errors="replace")
            if (run / f"{stem}.log").is_file()
            else ""
        )
        if self._proc.returncode == 0 and (run / f"{stem}.pdf").is_file():
            shutil.rmtree(tmp)
            (run / ENGINE).write_text(engine, encoding="utf-8")
            (run / MADE).write_text(json.dumps(staged), encoding="utf-8")
            (run / NUMBERS).unlink(missing_ok=True)
            if self.given:
                (run / NUMBERS).write_text(json.dumps(self.given), encoding="utf-8")
            shutil.rmtree(run / self.sources.name, ignore_errors=True)
            shutil.copytree(stage, run / self.sources.name, ignore=_not_tex)
            if self.carry is not None:
                with contextlib.suppress(OSError, ValueError):
                    self.carry(self.out if self.out.is_dir() else None, run)
            new = not self.pdf.is_file() or self.pdf.read_bytes() != (run / f"{stem}.pdf").read_bytes()
            if not new:  # the same PDF keeps its time, by which the server tells one from the next
                shutil.copystat(self.pdf, run / f"{stem}.pdf")
            old = self.folder / "old"
            shutil.rmtree(old, ignore_errors=True)
            if self.out.is_dir():
                self.out.rename(old)
            run.rename(self.out)
            shutil.rmtree(old, ignore_errors=True)
            return Outcome(True, time.monotonic() - began, new_pdf=new)
        outcome = first_error(log, said, stage, self.document)
        return Outcome(False, time.monotonic() - began, outcome.message, outcome.file, outcome.line)

    def stop(self) -> None:
        """End the compile under way, or its wait for another process's, with every program latexmk ran: TERM to its process group, then KILL after two seconds."""
        proc = self._proc
        if proc is not None and proc.poll() is not None:
            return
        self._stopped = True
        if proc is None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)


def first_error(log: str, said: str, stage: Path, document: str) -> Outcome:
    """The first error a failed compile reports, as TeX says it: its message and the context line it stopped at, without TeX's help text.

    An error is a line TeX begins with a file and line under `-file-line-error`, or with `!`, that TeX follows with its context; a line a document writes that only looks like one is not. A file in the stage is named quilt-relative, any other by its name. Where the log holds no error, as when biber failed, latexmk's own summary is said, else its last line.
    """
    lines = log.splitlines()
    for i, line in enumerate(lines):
        m = _ERROR.match(line)
        if m is None:
            continue
        following = range(i + 1, min(i + 16, len(lines)))
        context = next((j for j in following if _CONTEXT.match(lines[j]) or _ERROR.match(lines[j])), None)
        if context is None or not _CONTEXT.match(lines[context]):
            continue
        # a package's error goes on over lines that start with its name in parentheses, where fontspec says which font it missed
        message = [m.group("what").strip(), *(c[2] for c in map(_GOES_ON.match, lines[i + 1 : context]) if c)]
        shown = [" ".join(message), lines[context]]
        if context + 1 < len(lines) and lines[context + 1].strip():
            shown.append(lines[context + 1])
        file, at = m.group("file"), m.group("line")
        if file is not None:
            place, top = Path(os.path.realpath(stage / file)), Path(os.path.realpath(stage))
            inside = place.is_relative_to(top)
            file = (Path(document).parent / place.relative_to(top)).as_posix() if inside else place.name
        return Outcome(False, 0.0, "\n".join(shown), file, int(at) if at else None)
    out = said.splitlines()
    for i, line in enumerate(out):
        if line.startswith("Collected error summary"):
            summary = [x.strip() for x in out[i + 1 :] if x.startswith(" ") and x.strip()]
            if summary:
                return Outcome(False, 0.0, "\n".join(summary))
    last = [x for x in out if x.strip()]
    return Outcome(False, 0.0, last[-1].strip() if last else "latexmk failed and said nothing")


@functools.lru_cache(maxsize=32)
def _inputs(stem: Path, stage: Path, mtime: int, size: int, given: tuple[str, ...]) -> frozenset[str]:
    """The files of `stage` the compile whose output is `stem` read, relative to it; an `.aux` there is another document's (`Build.sync`) and none of them, nor is the source of one `given`, which `xr` has LaTeX look for, unless the log says TeX read it."""
    fls, fdb = (_read(stem.with_name(stem.name + s), "replace") or "" for s in (".fls", ".fdb_latexmk"))
    named = {x[6:] for x in fls.splitlines() if x.startswith("INPUT ")} | set(re.findall(r'^  "([^"]+)" \d', fdb, re.M))
    top = Path(os.path.realpath(stage))
    real = (Path(os.path.realpath(top / n)) for n in named)
    log = (_read(stem.with_name(f"{stem.name}.log"), "replace") or "") if given else ""
    unread = {g for g in given if f"({g}" not in log and f"(./{g}" not in log}
    found = {p.relative_to(top).as_posix() for p in real if p.is_relative_to(top) and p != top and p.suffix != ".aux"}
    return frozenset(found - unread)


def _inside(path: Path, quilt: Path) -> bool:
    """Whether `path`, its links followed, is in `quilt` under no hidden folder."""
    real = Path(os.path.realpath(path))
    return real.is_relative_to(quilt) and not any(p.startswith(".") for p in real.relative_to(quilt).parts)


def _aux(path: Path) -> str:
    """The `.aux` at `path`, each one in its folder that it reads by `\\@input` in that line's place."""
    top = Path(os.path.realpath(path.parent))

    def part(m: re.Match[str]) -> str:
        at = Path(os.path.realpath(top / m[1]))
        return (_read(at, "surrogateescape") or "") if at.is_relative_to(top) else ""

    return _PART.sub(part, path.read_text(encoding="utf-8", errors="surrogateescape"))


def _digest(aux: str, pages: bool) -> str:
    """The digest of what `xr` reads of an `.aux`, each label without its page unless `pages`; '' where it reads nothing."""
    gives = "\n".join(_GIVES.findall(aux))
    gives = gives if pages else _PAGE.sub(lambda m: m[1] or "", gives)
    return hashlib.sha256(gives.encode("utf-8", "surrogateescape")).hexdigest()[:16] if gives else ""


@functools.lru_cache(maxsize=256)
def _digested(aux: Path, mtime: int, pages: bool) -> str:
    return _digest(_aux(aux), pages)


def _read(path: Path, errors: str = "strict") -> str | None:
    """The text of `path`, or None where it cannot be read."""
    try:
        return path.read_text(encoding="utf-8", errors=errors)
    except OSError:
        return None


def _not_tex(folder: str, names: list[str]) -> list[str]:
    """The names in `folder` that are neither a `.tex` file nor a folder, for `shutil.copytree` to leave out."""
    return [n for n in names if not n.endswith(".tex") and not os.path.isdir(os.path.join(folder, n))]


def _uses_biblatex(folder: Path) -> bool:
    """Whether a TeX source in `folder` names biblatex, whose biber the run may start."""
    for f in folder.rglob("*"):
        if f.suffix in (".tex", ".sty", ".cls") and f.is_file():
            with contextlib.suppress(OSError):
                if b"biblatex" in f.read_bytes():
                    return True
    return False


def font_names(env: dict[str, str]) -> Path | None:
    """The machine's list of fonts for LuaLaTeX, which `luaotfload-tool --update` makes outside the fence once, reading fonts and no document; a LuaLaTeX document's first compile copies it into its own TeX cache rather than spending half a minute listing every font there. None where it cannot be made, and the compile lists them itself.

    A font installed later is not on it; luaotfload lists the fonts again, in the document's own cache, when a document asks for one it cannot find.
    """
    folder = fence.cache_dir() / "luaotfload"
    tool = shutil.which("luaotfload-tool", path=env.get("PATH"))
    if not (folder / FONT_NAMES).is_dir() and tool is not None:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            run = {**env, "TEXMFVAR": str(folder), "TEXMFCACHE": str(folder)}
            subprocess.run([tool, "--update"], env=run, capture_output=True, timeout=300, check=True)
    return folder / FONT_NAMES if (folder / FONT_NAMES).is_dir() else None


def biber_folder(env: dict[str, str]) -> Path:
    """The machine's folder TeX Live's biber unpacks itself into, filled by running `biber --version` outside the fence, which reads no document, once for each biber; a fenced run only reads it, and could not unpack there.

    A marker names the biber that filled it, by path, size and time, so a new TeX's biber fills it again. Where no biber is on PATH, the folder is left as it is.
    """
    folder = fence.cache_dir() / "biber"
    folder.mkdir(parents=True, exist_ok=True)
    biber = shutil.which("biber", path=env.get("PATH"))
    if biber is None:
        return folder
    st = Path(biber).stat()
    which = f"{biber} {st.st_size} {st.st_mtime_ns}\n"
    marker = folder / ".filled"
    if not marker.is_file() or marker.read_text(encoding="utf-8") != which:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                [biber, "--version"],
                env={**env, "PAR_GLOBAL_TMPDIR": str(folder)},
                capture_output=True,
                timeout=300,
                check=True,
            )
            marker.write_text(which, encoding="utf-8")
    return folder
