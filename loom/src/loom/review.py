"""The review copy: the document compiled from a copy of its source in loom's cache, each pending suggestion applied where Keep would write it and its new text in red; the person's files are only read.

Where a suggestion lands is found by keeping it on a snapshot of the document's folder and putting the snapshot's bytes back (`records.keep`), so the copy takes it exactly where the person's Keep would, and one Keep refuses (stale, on a label two results carry) is left out with Keep's reason. The copy compiles as every compile does (`tex.Build`, fenced), in a folder beside the document's own build, seeded from that build's output so latexmk runs only the passes the changes need, and removed once compiled: the PDF lives only in what `build` returns, so no review copy outlasts the request for it.

Red is a push and a pop on pdfTeX's main colour stack (the driver's `color push` and `color pop` under another engine) around each new text, defined ahead of `\\documentclass`: they need no group and no package, so they hold inside a display and across the end of a paragraph or an environment, where `\\textcolor` cannot, and load nothing that could clash with the paper's own `xcolor` options; a colour the new text sets returns to red where it ends. A new text a push or a pop would change (in a comment or a name, braces unbalanced, opening or closing on a script or an argument), or whose marked compile fails where its unmarked one does not, is applied unmarked. One that still breaks the compile is left out: the one whose lines hold TeX's error, else the one found by halving.
"""

from __future__ import annotations

import contextlib
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from loom import door, records
from loom.tex import Build, Outcome

#: Who keeps a suggestion on the snapshot, whose logs alone say so.
BY = "review"
#: The most compiles one review copy takes, finding what breaks it included.
COMPILES = 10
#: The marks around a new text, each closed by `/` so that a letter after it is not read into its name.
ON, OFF = "\\loomredon/", "\\loomredoff/"
#: Their definitions, put ahead of the main file's first line, so no line moves.
DEFS = (
    "\\protected\\def\\loomredon/{\\ifdefined\\pdfcolorstack\\pdfcolorstack0 push{1 0 0 rg 1 0 0 RG}"
    "\\else\\special{color push rgb 1 0 0}\\fi}"
    "\\protected\\def\\loomredoff/{\\ifdefined\\pdfcolorstack\\pdfcolorstack0 pop\\else\\special{color pop}\\fi}"
)
#: What a mark must not follow: a comment, or a name left open (a label, a reference, a citation, an environment, a file).
_OPEN = re.compile(
    r"(?<!\\)%[^\n]*$|\\(?:[A-Za-z]*(?:ref|cite)[A-Za-z]*|label|begin|end|input|include)\*?\s*(?:\[[^\]]*\]\s*)*\{[^{}]*$"
)
#: A control sequence ending a text, whose argument a mark would take.
_COMMAND = re.compile(r"\\(?:[A-Za-z@]+|.)\s*$", re.S)


@dataclass
class Review:
    """A review copy: its `pdf`, None where no compile made one, with why in `failed`; the suggestions applied in `red` and `unmarked`, in the order they stand, and each one left out with a code (Keep's, `overlaps` or `breaks`) and its words."""

    pdf: bytes | None
    red: list[str] = field(default_factory=list)
    unmarked: list[str] = field(default_factory=list)
    left: dict[str, tuple[str, str]] = field(default_factory=dict)
    failed: str = ""


def folder(main: Build) -> Path:
    """Where the document's review copy compiles: beside its build in loom's cache, the snapshot under `quilt`; there only while `build` runs."""
    return main.folder.with_name(f"{main.folder.name}-review")


def build(main: Build, *, budget: int = COMPILES) -> Review:
    """Compile the document's review copy from its source as it stands, each pending suggestion applied in red.

    Parameters
    ----------
    main : Build
        The document's own build, whose last good compile places the suggestions as Keep does.
    budget : int, default COMPILES
        The most compiles to take; past it the copy has no PDF.

    Returns
    -------
    Review
        Its PDF and what each pending suggestion became; no PDF where the paper does not compile as it stands, or nothing compiled within `budget`.
    """
    shutil.rmtree(folder(main), ignore_errors=True)
    try:
        return _build(main, budget)
    finally:
        shutil.rmtree(folder(main), ignore_errors=True)


def _build(main: Build, budget: int) -> Review:
    """`build`, in a folder of its own."""
    root, snap = folder(main), folder(main) / "quilt"
    base = (snap / main.document).parent
    for rel in main.files():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(main.source / rel, base / rel)
    for log in records.EVENTS:
        if (main.quilt / log).is_file():
            (snap / log).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(main.quilt / log, snap / log)
    texts = {main.document: (snap / main.document).read_bytes().decode("utf-8", errors="surrogateescape")}
    made = Review(None)
    chosen: list[door.Act] = []
    for a in sorted(_places(snap, main, texts, made.left), key=lambda a: (a.file, a.at)):
        if chosen and chosen[-1].file == a.file and a.at < chosen[-1].at + len(chosen[-1].old):
            made.left[a.record] = ("overlaps", f"its words overlap those of {chosen[-1].record}, which is shown")
        else:
            chosen.append(a)
    plain = {
        a.record for a in chosen if not _markable(texts[a.file][: a.at], a.new, texts[a.file][a.at + len(a.old) :])
    }
    copy = Build(snap, main.document, folder=root)
    if main.out.is_dir():
        # latexmk's record names the run's folder, the copy's in place of the document's; where the document's own compile swaps its output meanwhile, the copy runs every pass
        with contextlib.suppress(OSError):
            shutil.copytree(main.out, copy.out, ignore=shutil.ignore_patterns(".sources", records.PLACED))
            fdb = copy.out / f"{Path(main.document).stem}.fdb_latexmk"
            fdb.write_text(fdb.read_text("utf-8").replace(str(main.folder / "run"), str(root / "run")), "utf-8")
    tried = 0

    def attempt(some: list[door.Act]) -> tuple[Outcome, dict[str, tuple[str, int, int]]]:
        nonlocal tried
        tried += 1
        lines = _write(snap, main.document, texts, some, plain)
        return copy.compile(), lines

    while True:
        outcome, lines = attempt(chosen)
        if outcome.ok or tried >= budget:
            break
        hit = [a for a in chosen if lines[a.record][0] == outcome.file and _holds(lines[a.record], outcome.line)]
        good: list[door.Act] = []
        rest = chosen
        if not hit:  # halve: `good` compiles, and `good` with `rest` does not
            alone = attempt([])[0] if chosen else outcome
            if not alone.ok:
                made.failed = f"the paper as it stands does not compile: {alone.message}"
                return made
            while len(rest) > 1:
                half = rest[: len(rest) // 2]
                good, rest = (good + half, rest[len(half) :]) if attempt(good + half)[0].ok else (good, half)
        culprit = hit[0] if hit else rest[0]
        if culprit.record not in plain:
            plain.add(culprit.record)
            if hit:  # the next compile tries it unmarked
                continue
            outcome = attempt([*good, culprit])[0]
            if outcome.ok:
                continue
        chosen = [a for a in chosen if a is not culprit]
        made.left[culprit.record] = ("breaks", outcome.message)
    if not outcome.ok:
        made.failed = f"it did not compile within {budget} compiles: {outcome.message}"
        return made
    made.pdf = copy.pdf.read_bytes()
    made.red = [a.record for a in chosen if a.record not in plain]
    made.unmarked = [a.record for a in chosen if a.record in plain]
    return made


def _places(snap: Path, main: Build, texts: dict[str, str], left: dict[str, tuple[str, str]]) -> list[door.Act]:
    """Where Keep writes each pending suggestion of the document, found by keeping it on the snapshot and splicing its old text back; `texts` takes each file so written as it stands, and `left` each suggestion Keep refuses, with its code and words."""
    out: list[door.Act] = []
    for s in records.read(snap).suggestions.values():
        if s.document != main.document or not s.pending:
            continue
        try:
            act = records.keep(snap, main.document, main.out, s.id, by=BY)
        except records.Refused as no:
            left[s.id] = (no.code, str(no))
            continue
        a = next(x for x in door.acts(snap) if x.act == act)
        text = (snap / a.file).read_bytes().decode("utf-8")
        texts[a.file] = text[: a.at] + a.old + text[a.at + len(a.new) :]
        (snap / a.file).write_bytes(texts[a.file].encode("utf-8"))
        out.append(a)
    return out


def _write(
    snap: Path, document: str, texts: dict[str, str], acts: list[door.Act], plain: set[str]
) -> dict[str, tuple[str, int, int]]:
    """Write each file of `texts` with `acts` applied, red but those in `plain`, and the marks' definitions ahead of the main file; the file and lines each new text stands on, by suggestion."""
    lines: dict[str, tuple[str, int, int]] = {}
    for rel, text in texts.items():
        done, last = DEFS if rel == document else "", 0
        for a in sorted((a for a in acts if a.file == rel), key=lambda a: a.at):
            done += text[last : a.at]
            first = done.count("\n") + 1
            core = a.new.strip()
            lead = a.new[: a.new.index(core)] if core else a.new
            done += a.new if a.record in plain else lead + ON + core + OFF + a.new[len(lead) + len(core) :]
            lines[a.record] = (rel, first, done.count("\n") + 1)
            last = a.at + len(a.old)
        (snap / rel).write_bytes((done + text[last:]).encode("utf-8", errors="surrogateescape"))
    return lines


def _holds(lines: tuple[str, int, int], line: int | None) -> bool:
    """Whether a new text standing on `lines` holds the line TeX stopped at."""
    return line is not None and lines[1] <= line <= lines[2]


def _markable(before: str, new: str, after: str) -> bool:
    """Whether a push before `new` and a pop after it, between `before` and `after`, leave it read as unmarked: in no comment or name, its braces balanced, opening and closing on no script and no argument."""
    core, depth = new.strip(), 0
    lead, rest = before + new[: len(new) - len(new.lstrip())], (new[len(new.rstrip()) :] + after).lstrip()
    for m in re.finditer(r"\\.|[{}]", core, re.S):
        depth += {"{": 1, "}": -1}.get(m.group(), 0)
        if depth < 0:
            return False
    return not (
        not core
        or depth
        or _OPEN.search(lead[-500:])
        or core[0] in "^_'"
        or rest[:1] in ("^", "_", "'")
        or (core[0] in "[{*" and _COMMAND.search(lead[-100:]))
        or (rest[:1] in ("[", "{", "*") and _COMMAND.search(core))
    )
